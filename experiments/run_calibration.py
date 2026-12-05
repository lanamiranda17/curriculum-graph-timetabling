"""Executa a calibração construtiva de F2, H1 e H2 para matrizes preparadas."""

import argparse
from collections import defaultdict
from copy import deepcopy
from datetime import datetime
import fcntl
from itertools import combinations, product
import json
import math
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

from data.load_courses import (
    ARQUIVO_MATRIZ, EXPERIMENTOS, RAIZ, adicionar_argumentos_instancia,
    carregar_disciplinas, configuracao_instancia, id_matriz, identificador_instancia,
    ler_instancia, metadados_matriz, parametros_instancia, peso_par,
)
from experiments.consolidate_results import COLUNAS, carregar_fase, ler_metricas
from experiments.local_search_results import escrever_csv
from experiments.validate_fixed_schedule import COLUNAS_RESULTADO, ler_csv, ler_horarios
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, validar_grade


FASE = 'calibration'
DESTINO = EXPERIMENTOS / FASE
F2 = 'formulation_2'
H1 = 'heuristic_h1'
H2 = 'heuristic_h2'
METODOS = {
    F2: ('F2', 'modeling.formulation_2.optimization'),
    H1: ('H1', 'heuristics.greedy'),
    H2: ('H2', 'heuristics.lookahead'),
}
STATUS_F2 = {
    'otimo_comprovado', 'otimo_dentro_tolerancia', 'viavel_sem_otimalidade_comprovada',
    'sem_solucao_viavel', 'inviavel',
}
COLUNAS_CALIBRACAO = (*COLUNAS, 'disciplinas', 'encontros', 'k', 'N',
                      'gap_exato_percentual', 'diferenca_limite_inferior',
                      'desvio_limite_inferior_percentual', 'status_execucao',
                      'status_validacao', 'erro')


def opcoes_cli(parametros):
    comando = []
    for nome, valor in parametros.items():
        if valor is None or valor is False:
            continue
        comando.append('--' + nome.replace('_', '-'))
        if valor is True:
            continue
        valores = valor if isinstance(valor, (list, tuple)) else [valor]
        comando.extend(map(str, valores))
    return comando


def configuracoes(args):
    exato = dict(solver='gurobi', threads=1, tempo=args.tempo_exato, gurobi_param={'Seed': 1},
                 formulacao='agregada', horarios_reduzidos=True, fortalecer_capacidade=True,
                 fortalecer_subconjuntos=True, max_cortes_subconjuntos=10,
                 cortes_lider=True, quebrar_simetria=True)
    return [(F2, exato), (H1, {}),
            *((H2, dict(k=k, candidatos=n, selecao='custo'))
              for k, n in product(sorted(set(args.k)), sorted(set(args.candidatos))))]


def argumentos_comuns(args, dados, quantidade):
    return opcoes_cli(dict(dados=dados, fase=FASE,
                           periodos='-'.join(map(str, range(1, quantidade + 1))),
                           dias=args.dias, horas=args.horas, turmas=args.turmas,
                           encontros=args.encontros, pesos=args.pesos, excluir=args.excluir))


def comando_metodo(comuns, metodo, parametros):
    opcoes = dict(parametros)
    if metodo == F2:
        opcoes['gurobi_param'] = [f'{chave}={valor}'
                                 for chave, valor in parametros['gurobi_param'].items()]
    return [sys.executable, '-m', METODOS[metodo][1], *comuns, *opcoes_cli(opcoes)]


def comando_validacao(pasta, comuns):
    return [sys.executable, '-m', 'experiments.validate_fixed_schedule', str(pasta), *comuns]


def preparar_instancias(args, matrizes, quantidades):
    """Confere todos os recortes antes de iniciar qualquer método."""
    instancias = {}
    erros = []
    ids_matriz = set()
    for dados in matrizes:
        try:
            obrigatorios = (ARQUIVO_MATRIZ, 'courses.csv', 'curriculum_relations.csv',
                            'stats/criticality_courses.csv')
            ausentes = [nome for nome in obrigatorios if not (dados / nome).is_file()]
            if ausentes:
                raise ValueError(f'arquivos ausentes: {", ".join(ausentes)}. '
                                 'Extraia e valide a matriz e gere a criticidade.')
            matriz = id_matriz(metadados_matriz(dados))
            if matriz in ids_matriz:
                raise ValueError(f'identificador de matriz duplicado: {matriz}.')
            ids_matriz.add(matriz)
            opcoes = parametros_instancia(argparse.Namespace(**{**vars(args), 'dados': dados}))
            for quantidade in quantidades:
                periodos = range(1, quantidade + 1)
                try:
                    disciplinas = carregar_disciplinas(periodos, args.turmas, **opcoes)
                    instancia = configuracao_instancia(disciplinas, opcoes['dias'], opcoes['horas'],
                                                       dados=dados, periodos=periodos)
                    instancias[dados, quantidade] = instancia, disciplinas, opcoes
                except (OSError, ValueError, KeyError, TypeError) as erro:
                    erros.append(f'{dados}, períodos 1 a {quantidade}: {erro}')
        except (OSError, ValueError, KeyError, TypeError) as erro:
            erros.append(f'{dados}: {erro}')
    if erros:
        raise ValueError('\n'.join(erros))
    return instancias


def metricas_metodo(raiz, metodo):
    metricas = {}
    for linha in ler_metricas(raiz / 'metrics.csv'):
        caminho = Path(linha['log']) if metodo == F2 else Path('runs') / linha['id_execucao']
        pasta = caminho.parent if metodo == F2 else caminho
        if len(pasta.parts) != 2 or pasta.parts[0] != 'runs' or pasta.name == '..':
            raise ValueError(f'Caminho de execução inválido em {raiz / "metrics.csv"}: {caminho}')
        if pasta in metricas:
            raise ValueError(f'Métrica duplicada em {raiz / "metrics.csv"}: {pasta}')
        metricas[pasta] = linha
    return metricas


def conferir_grade(pasta, metrica, instancia, disciplinas, opcoes, metodo):
    """Confere a grade e os CSVs salvos sem chamar novamente um solver."""
    disciplinas = deepcopy(disciplinas)
    dias, horas = opcoes['dias'], opcoes['horas']
    agenda = defaultdict(list)
    for codigo, turma, dia, hora in ler_horarios(pasta, disciplinas, dias=dias, horas=horas):
        agenda[codigo, turma].append((dia, hora))
    if {i: d['turmas'] for i, d in disciplinas.items()} != instancia['turmas']:
        raise ValueError('Turmas da grade divergem da instância.')
    pesos = OrdenacaoDinamica(disciplinas)
    custo, conflitos = avaliar_solucao(agenda, disciplinas, pesos)
    validar_grade(dict(agenda=agenda, objetivo=custo, pesos=pesos, nao_alocada=None),
                  disciplinas, dias, horas)

    efetivos = {(i, j) for i, j, _ in conflitos}
    esperados = {(i, j) for i, j in combinations(sorted(disciplinas), 2)
                 if disciplinas[i]['periodo'] != disciplinas[j]['periodo']}
    linhas = ler_csv(pasta, 'conflitos.csv', ('disciplina_i', 'disciplina_j', 'peso',
                     'conflito_efetivo', 'penalizado_z'))
    penalizados = set()
    for linha in linhas:
        par = linha['disciplina_i'], linha['disciplina_j']
        penalizado = int(linha['penalizado_z'])
        if (par not in esperados or penalizado not in (0, 1) or
                int(linha['conflito_efetivo']) != int(par in efetivos) or
                not math.isclose(float(linha['peso']), float(peso_par(disciplinas, *par)))):
            raise ValueError('Pares ou pesos incompatíveis em conflitos.csv.')
        esperados.remove(par)
        if penalizado:
            penalizados.add(par)
    if esperados or not efetivos <= penalizados or (metodo != F2 and efetivos != penalizados):
        raise ValueError('Conflitos ausentes ou inconsistentes em conflitos.csv.')
    objetivo = sum(peso_par(disciplinas, *par) for par in penalizados)
    tolerancia = 1e-5 if metodo == F2 else 1e-6
    if not math.isclose(float(objetivo), float(metrica['objetivo']), abs_tol=tolerancia):
        raise ValueError('Objetivo da grade diverge da métrica registrada.')


def conferir_resultado(pasta, metrica, instancia, disciplinas, opcoes, metodo, parametros):
    """Confere identidade, parâmetros e evidências de conclusão da execução."""
    registro = dict(instancia=instancia, id_instancia=identificador_instancia(instancia),
                    fase=FASE, metodo=metodo, parametros=parametros)
    if ler_instancia(pasta) != registro:
        raise ValueError('Identidade ou parâmetros incompatíveis em instancia.json.')
    if None in metrica or None in metrica.values():
        raise ValueError('Linha incompleta em metrics.csv.')
    if (metrica['periodos'].split() != list(map(str, instancia['periodos'])) or
            int(metrica['disciplinas']) != len(disciplinas)):
        raise ValueError('Dimensão incompatível em metrics.csv.')

    if metodo == F2:
        if (metrica['log'] != f'runs/{pasta.name}/gurobi.log' or
                not (pasta / 'gurobi.log').stat().st_size or
                metrica['status'] not in STATUS_F2 or metrica['solver'] != 'gurobi'):
            raise ValueError('Status ou log do Gurobi incompleto.')
        tempos = ('tempo_construcao_s', 'tempo_resolucao_s')
        viavel = metrica['status'] not in ('sem_solucao_viavel', 'inviavel')
        if viavel != bool(metrica['objetivo']):
            raise ValueError('Status do Gurobi incompatível com o objetivo registrado.')
        for campo in ('melhor_limite', 'gap_percentual'):
            if metrica[campo] and not math.isfinite(float(metrica[campo])):
                raise ValueError(f'Valor inválido para {campo}.')
    else:
        tempos = ('tempo_segundos',)
        viavel = True
        if (metrica['status_validacao'] != 'valida' or metrica['disciplinas_nao_agendadas'] != '0' or
                int(metrica['disciplinas_agendadas']) != len(disciplinas) or
                metrica['pasta_resultados'] != f'runs/{pasta.name}'):
            raise ValueError(metrica['status_validacao'] or 'Grade incompleta.')
        if metodo == H2 and (metrica['metodo'] != 'H2 - sem diversidade' or
                             any(int(metrica[k]) != parametros[k] for k in ('k', 'candidatos'))):
            raise ValueError('Parâmetros da H2 incompatíveis em metrics.csv.')
        if metodo == H1 and metrica['metodo'] != 'H1':
            raise ValueError('Método incompatível em metrics.csv.')

    if any(not 0 <= float(metrica[campo]) < math.inf for campo in tempos):
        raise ValueError('Tempos de execução inválidos.')
    if viavel:
        conferir_grade(pasta, metrica, instancia, disciplinas, opcoes, metodo)
    return viavel


def ler_validacao(arquivo, pasta, identificador):
    linhas = [linha for linha in ler_metricas(arquivo)
              if (linha.get('instancia'), linha.get('id_instancia')) == (pasta.name, identificador)]
    if len(linhas) > 1:
        raise ValueError(f'Validações duplicadas para {pasta}.')
    if linhas and any(linhas[0].get(campo) is None for campo in COLUNAS_RESULTADO):
        raise ValueError(f'Validação incompleta para {pasta}.')
    return linhas[0] if linhas else None


def validacao_aprovada(validacao, metrica):
    return (validacao['resultado'] == 'APROVADA' and validacao['status_solver'] == 'Optimal' and
            validacao['divergencias'] == '0' and validacao['periodos'] == metrica['periodos'] and
            validacao['disciplinas'] == metrica['disciplinas'] and
            validacao['k'] == metrica.get('k', '') and
            validacao['n'] == metrica.get('candidatos', '') and
            math.isclose(float(validacao['objetivo_heuristica']), float(metrica['objetivo']),
                         abs_tol=1e-6) and
            math.isclose(float(validacao['objetivo_horarios_fixos']), float(metrica['objetivo']),
                         abs_tol=1e-6))


def executar(comando, trava):
    return subprocess.run(comando, cwd=RAIZ, pass_fds=(trava.fileno(),),
                          stdout=subprocess.DEVNULL, check=False).returncode


def executar_item(raiz, metodo, parametros, comuns, dados_instancia, trava, linha):
    instancia, disciplinas, opcoes = dados_instancia
    raiz_metodo = raiz / metodo
    anteriores = metricas_metodo(raiz_metodo, metodo)
    arquivo_validacao = raiz / 'validation' / METODOS[metodo][0].lower() / 'resultado.csv'
    identificador = linha['id_instancia']

    def concluir(pasta, metrica, viavel, validacao):
        linha.update(id_execucao=pasta.name, pasta_resultados=str(pasta),
                     status=metrica.get('status', metrica.get('status_validacao')))
        if metodo != F2:
            linha.update(objetivo=metrica['objetivo'], tempo_total_s=metrica['tempo_segundos'])
            if validacao is None:
                codigo = executar(comando_validacao(pasta, comuns), trava)
                validacao = ler_validacao(arquivo_validacao, pasta, identificador)
                if codigo and validacao is None:
                    linha['status_validacao'] = 'erro'
                    raise ValueError(f'Validação cruzada terminou com código {codigo}.')
            linha['status_validacao'] = (validacao or {}).get('resultado', 'ausente')
            if validacao is None or not validacao_aprovada(validacao, metrica):
                if linha['status_validacao'] == 'APROVADA':
                    linha['status_validacao'] = 'inconsistente'
                raise ValueError('Validação cruzada sem aprovação compatível com a métrica.')
        else:
            linha['status_validacao'] = 'valida' if viavel else 'sem_incumbente'
        return pasta, metrica, validacao

    # Uma interrupção entre a construção e a validação só exige concluir a validação.
    pendente = None
    for relativa, metrica in reversed(list(anteriores.items())):
        pasta = raiz_metodo / relativa
        try:
            registro = ler_instancia(pasta)
            if (registro.get('id_instancia') != identificador or
                    registro.get('parametros') != parametros):
                continue
            viavel = conferir_resultado(pasta, metrica, instancia, disciplinas, opcoes,
                                        metodo, parametros)
            validacao = (ler_validacao(arquivo_validacao, pasta, identificador)
                         if metodo != F2 else None)
            if metodo != F2 and validacao is None:
                if pendente is None:
                    pendente = pasta, metrica, viavel, validacao
                continue
            if validacao is not None and not validacao_aprovada(validacao, metrica):
                continue
        except (OSError, ValueError, KeyError, TypeError):
            continue
        return concluir(pasta, metrica, viavel, validacao)
    if pendente is not None:
        return concluir(*pendente)

    codigo = executar(comando_metodo(comuns, metodo, parametros), trava)
    novas = [(raiz_metodo / relativa, metrica)
             for relativa, metrica in metricas_metodo(raiz_metodo, metodo).items()
             if relativa not in anteriores]
    if len(novas) != 1:
        raise ValueError(f'Processo terminou com código {codigo} e gerou {len(novas)} registros novos.')
    pasta, metrica = novas[0]
    linha.update(id_execucao=pasta.name, pasta_resultados=str(pasta),
                 status=metrica.get('status', metrica.get('status_validacao')),
                 status_validacao=metrica.get('status_validacao', ''),
                 tempo_total_s=metrica.get('tempo_segundos', ''))
    if codigo:
        raise ValueError(f'Processo terminou com código {codigo}: {linha["status"]}.')
    linha['status_validacao'] = 'incompleta'
    viavel = conferir_resultado(pasta, metrica, instancia, disciplinas, opcoes, metodo, parametros)
    return concluir(pasta, metrica, viavel, None)


def consolidar(linhas, resultados):
    # O consolidador percorre uma fase inteira. Fornece apenas as execuções aceitas
    # desta bateria, usando links temporários para preservar as grades e os históricos.
    agrupadas = defaultdict(list)
    for pasta, metrica, validacao in resultados:
        agrupadas[pasta.parent.parent].append((pasta, metrica, validacao))
    with TemporaryDirectory(prefix='calibracao-') as temporario:
        raiz = Path(temporario)
        for origem, execucoes in agrupadas.items():
            destino = raiz / origem.relative_to(DESTINO)
            (destino / 'runs').mkdir(parents=True)
            for pasta, _, _ in execucoes:
                (destino / 'runs' / pasta.name).symlink_to(pasta, target_is_directory=True)
            metricas = [metrica for _, metrica, _ in execucoes]
            escrever_csv(destino / 'metrics.csv', metricas, list(metricas[0]))
            validacoes = [validacao for _, _, validacao in execucoes if validacao is not None]
            if validacoes:
                metodo = METODOS[origem.name][0].lower()
                escrever_csv(destino.parent / 'validation' / metodo / 'resultado.csv',
                             validacoes, list(validacoes[0]))
        consolidadas = {}
        referencias = {}
        for metrica in carregar_fase(raiz, FASE):
            pasta = DESTINO / Path(metrica.pop('pasta_resultados')).relative_to(raiz)
            consolidadas[str(pasta)] = metrica
            if metrica['metodo'] == F2:
                referencias[metrica['id_instancia']] = metrica

    for linha in linhas:
        metrica = consolidadas.get(linha.get('pasta_resultados'))
        if metrica:
            linha.update(metrica)
        referencia = referencias.get(linha['id_instancia'])
        if referencia is None:
            continue
        linha.update(objetivo_exato=referencia.get('objetivo_exato', ''),
                     limite_inferior=referencia.get('limite_inferior', ''),
                     status_exato=referencia['status'], solver_exato=referencia['solver'],
                     gap_exato_percentual=referencia['gap_percentual'])
        if (linha['metodo'] != F2 and linha['status_execucao'] == 'concluida' and
                linha['limite_inferior'] != ''):
            limite = float(linha['limite_inferior'])
            diferenca = float(linha['objetivo']) - limite
            linha['diferenca_limite_inferior'] = diferenca
            if limite > 0:
                linha['desvio_limite_inferior_percentual'] = 100 * diferenca / limite
    caminho = DESTINO / 'analysis/consolidated_metrics.csv'
    escrever_csv(caminho, linhas, COLUNAS_CALIBRACAO)


def rodar_bateria(plano, instancias, trava):
    linhas, resultados = [], []
    concluidas = 0
    arquivo_log = DESTINO / 'analysis/execucoes.jsonl'
    with arquivo_log.open('a', encoding='utf-8', buffering=1) as log:
        for dados, quantidade, comuns, metodo, parametros in plano:
            dados_instancia = instancias[dados, quantidade]
            instancia = dados_instancia[0]
            linha = {chave: instancia[chave] for chave in ('matriz', 'curso', 'base_curricular')}
            linha.update(fase=FASE, id_instancia=identificador_instancia(instancia),
                         periodos=' '.join(map(str, instancia['periodos'])),
                         disciplinas=len(instancia['componentes']),
                         encontros=sum(n * instancia['turmas'][i]
                                       for i, n in instancia['encontros'].items()),
                         metodo=metodo, parametros=json.dumps(parametros, sort_keys=True),
                         k=parametros.get('k', ''), N=parametros.get('candidatos', ''))
            try:
                resultados.append(executar_item(DESTINO / linha['matriz'], metodo, parametros,
                                               comuns, dados_instancia, trava, linha))
            except (OSError, ValueError, KeyError, TypeError) as erro:
                linha.update(status_execucao='falha', erro=str(erro))
            else:
                linha['status_execucao'] = 'concluida'
                concluidas += 1
            linhas.append(linha)
            log.write(json.dumps(dict(linha, data_hora=datetime.now().astimezone().isoformat()),
                                 ensure_ascii=False) + '\n')
    consolidar(linhas, resultados)
    return int(concluidas != len(plano))


def main():
    parser = argparse.ArgumentParser(description=__doc__, conflict_handler='resolve')
    adicionar_argumentos_instancia(parser, com_fase=False)
    parser.add_argument('--dados', nargs='+', required=True, type=Path,
                        help='Diretórios processados das matrizes')
    parser.add_argument('--periodos', nargs='+', required=True, type=int,
                        help='Dimensões dos recortes, sempre a partir do período 1')
    parser.add_argument('--k', nargs='+', required=True, type=int)
    parser.add_argument('--candidatos', '--N', nargs='+', required=True, type=int)
    parser.add_argument('--tempo-exato', type=float, default=300)
    parser.add_argument('--dry-run', action='store_true', help='Exibe o plano sem executar os métodos')
    args = parser.parse_args()
    if min(args.periodos + args.k + args.candidatos) < 1:
        parser.error('--periodos, --k e --N devem conter inteiros positivos.')
    if not 0 < args.tempo_exato < math.inf:
        parser.error('--tempo-exato deve ser positivo e finito.')

    matrizes = list(dict.fromkeys(pasta.resolve() for pasta in args.dados))
    for nome in ('turmas', 'encontros', 'pesos'):
        caminho = getattr(args, nome)
        if caminho is not None:
            setattr(args, nome, caminho.resolve())
    quantidades = sorted(set(args.periodos))
    grade = configuracoes(args)
    plano = [(dados, quantidade, argumentos_comuns(args, dados, quantidade), metodo, parametros)
             for quantidade, dados in product(quantidades, matrizes)
             for metodo, parametros in grade]
    if args.dry_run:
        print(f'{len(plano)} execuções planejadas')
        for comuns, metodo, parametros in (item[2:] for item in plano):
            print(shlex.join(comando_metodo(comuns, metodo, parametros)))
            if metodo != F2:
                print(shlex.join(comando_validacao('<PASTA_DA_GRADE>', comuns)))

    try:
        instancias = preparar_instancias(args, matrizes, quantidades)
        if args.dry_run:
            return 0
        (DESTINO / 'analysis').mkdir(parents=True, exist_ok=True)
        with (DESTINO / 'analysis/.calibration.lock').open('a') as trava:
            try:
                fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as erro:
                raise ValueError('Já existe uma bateria de calibração em execução.') from erro
            return rodar_bateria(plano, instancias, trava)
    except (OSError, ValueError) as erro:
        parser.exit(1, f'Calibração: {erro}\n')
    except KeyboardInterrupt:
        parser.exit(130, '\nCalibração interrompida. Repita o comando para retomar.\n')


if __name__ == '__main__':
    sys.exit(main())
