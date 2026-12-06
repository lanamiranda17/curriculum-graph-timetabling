"""Executa a análise de sensibilidade da G010. O progresso fica em analysis/execucoes.jsonl."""

import argparse
import fcntl
import json
import math
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from data.load_courses import (
    AVALIACAO, DIAS, HORAS, DADOS_PROCESSADOS, EXPERIMENTOS, RAIZ, carregar_disciplinas,
    configuracao_instancia, id_matriz, identificador_instancia, ler_instancia,
    metadados_matriz, peso_par,
)
from experiments.consolidate_results import COLUNAS as COLUNAS_CONSOLIDADO, ler_metricas
from experiments.heuristic_metrics import ler_consolidado
from experiments.local_search_results import METRIC_COLUMNS, escrever_csv, instancia_curta, ler_csv
from experiments.run_calibration import (
    F2, H2, STATUS_F2, comando_metodo, comando_validacao, conferir_grade,
    configuracoes, ler_validacao, metricas_metodo, opcoes_cli, validacao_aprovada,
)
from experiments.run_local_search_calibration import LIMITES, pasta_execucao
from experiments.validate_fixed_schedule import ler_csv as ler_grade_csv
from heuristics.local_search import ESTRATEGIAS, POLITICAS_ACEITACAO


MATRIZ = 'g010_202301'
DADOS = DADOS_PROCESSADOS / MATRIZ
PERIODOS = tuple(range(1, 8))
PERIODOS_CLI = '-'.join(map(str, PERIODOS))
DESTINO = AVALIACAO / 'sensitivity'
ANALISE = DESTINO / 'analysis'
CALIBRACAO = EXPERIMENTOS / 'calibration'
BUSCA = 'local_search'
METODOS = (F2, H2, BUSCA)
VALIDACAO = {H2: 'h2', BUSCA: BUSCA}
HORARIOS = {
    'reduced_hours': (7, 8, 9, 10, 13, 14, 15),
    'extended_hours': (7, 8, 9, 10, 13, 14, 15, 16, 17, 19, 20, 21),
}
DEMANDA = {
    'increased_initial_demand': ('GAC124', 'GMM104', 'GMM102'),
    'increased_critical_demand': ('GAC124', 'GCC260', 'GCC261'),
}
CRITICIDADE = ('uniform_criticality', 'intensified_criticality')
CENARIOS = ('original', *CRITICIDADE, *DEMANDA, *HORARIOS)
COLUNAS_REMANEJAMENTO = (
    'encontros_preexistentes_alterados', 'encontros_preexistentes_alterados_percentual',
    'encontros_adicionais',
)
COLUNAS = (*COLUNAS_CONSOLIDADO, 'cenario', 'disciplinas', 'turmas', 'encontros',
           'pares_penalizados', 'desvio_limite_inferior_percentual', 'custo_pesos_originais',
           'conflitos_efetivos_com_disciplina_critica', 'criterio_disciplina_critica',
           'id_solucao_inicial', 'status_execucao', 'status_validacao', 'erro',
           *COLUNAS_REMANEJAMENTO)
ERROS = (OSError, ValueError, KeyError, TypeError, RuntimeError)


class ParserSilencioso(argparse.ArgumentParser):
    def error(self, message):
        raise argparse.ArgumentError(None, message)


def entradas(cenario, disciplinas):
    if cenario in CRITICIDADE:
        linhas = []
        for i, j in combinations(sorted(disciplinas), 2):
            a, b = disciplinas[i], disciplinas[j]
            distancia = abs(a['periodo'] - b['periodo'])
            if distancia:
                numerador = 1
                if cenario == 'intensified_criticality':
                    numerador = (1 + a['criticidade'] + b['criticidade']) ** 2
                linhas.append(dict(disciplina_i=i, disciplina_j=j,
                                   peso=str(Fraction(numerador, distancia))))
        if len(linhas) != 455:
            raise ValueError(f'Esperava 455 pares penalizáveis em {MATRIZ}. Obtive {len(linhas)}.')
        return 'pesos', linhas
    if cenario in DEMANDA:
        codigos = DEMANDA[cenario]
        if set(codigos) - disciplinas.keys():
            raise ValueError(f'Disciplinas de {cenario} ausentes na instância.')
        return 'turmas', [dict(codigo_disciplina=i, quantidade_turmas='2') for i in codigos]
    return None, []


def preparar(cenario, disciplinas, gerar):
    original = cenario == 'original'
    raiz = CALIBRACAO if original else DESTINO / cenario
    fase = 'calibration' if original else 'evaluation'
    campo, registros = entradas(cenario, disciplinas)
    pasta_inputs = raiz / 'inputs'
    caminho = pasta_inputs / f'{campo}.csv' if campo else None
    if gerar:
        pasta_inputs.mkdir(parents=True, exist_ok=True)
    if caminho and ler_metricas(caminho) != registros:
        if not gerar:
            return None
        escrever_csv(caminho, registros, tuple(registros[0]))

    horas = HORARIOS.get(cenario, HORAS)
    turmas = caminho if campo == 'turmas' else None
    pesos = caminho if campo == 'pesos' else None
    opcoes = dict(dados=DADOS, dias=tuple(DIAS), horas=horas, arquivo_pesos=pesos)
    dados = carregar_disciplinas(PERIODOS, turmas, **opcoes)
    instancia = configuracao_instancia(dados, opcoes['dias'], horas, dados=DADOS, periodos=PERIODOS)
    comuns = opcoes_cli(dict(dados=DADOS, fase=fase, pesos=pesos, turmas=turmas, horas=horas))
    return raiz, fase, comuns, opcoes, dados, instancia


def executar(comando, trava):
    processo = subprocess.run(comando, cwd=RAIZ, pass_fds=(trava.fileno(),),
                               stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, errors='replace', check=False)
    if processo.returncode:
        detalhe = processo.stderr.strip() or '\n'.join(processo.stdout.splitlines()[-10:])
        raise ValueError(f'{comando[2]} terminou com código {processo.returncode}. {detalhe}'.strip())


def historico(pasta, metodo):
    if metodo == F2:
        return {pasta / relativa: metrica
                for relativa, metrica in metricas_metodo(pasta, metodo).items()}
    arquivo = pasta / 'metrics.csv'
    metricas = (ler_consolidado(arquivo, 'H2') if metodo == H2
                else ler_csv(arquivo, METRIC_COLUMNS))
    return {pasta_execucao(pasta, metrica): metrica for metrica in metricas}


def conferir(pasta, metrica, registro, disciplinas, opcoes, origem):
    if ler_instancia(pasta) != registro or None in metrica or None in metrica.values():
        raise ValueError('Identidade, parâmetros ou métricas incompatíveis.')
    metodo = registro['metodo']
    periodos = ' '.join(map(str, PERIODOS))
    if metodo == F2:
        if (metrica['solver'] != 'gurobi' or metrica['periodos'] != periodos or
                int(metrica['disciplinas']) != len(disciplinas) or metrica['status'] not in STATUS_F2 or
                metrica['log'] != f'runs/{pasta.name}/gurobi.log' or
                not (pasta / 'gurobi.log').stat().st_size):
            raise ValueError('Métrica ou log da F2 incompatível.')
        for campo in ('melhor_limite', 'gap_percentual'):
            if metrica[campo] and not math.isfinite(float(metrica[campo])):
                raise ValueError(f'Métrica inválida da F2: {campo}.')
        tempos = ('tempo_construcao_s', 'tempo_resolucao_s')
        viavel = metrica['status'] not in ('inviavel', 'sem_solucao_viavel')
        if viavel != bool(metrica['objetivo']):
            raise ValueError('Objetivo incompatível com o status da F2.')
    elif metodo == H2:
        tempos, viavel = ('tempo_segundos',), True
        parametros = registro['parametros']
        if (metrica['status_validacao'] != 'valida' or metrica['periodos'] != periodos or
                int(metrica['disciplinas']) != len(disciplinas) or
                int(metrica['disciplinas_agendadas']) != len(disciplinas) or
                metrica['disciplinas_nao_agendadas'] != '0' or metrica['metodo'] != 'H2 - sem diversidade' or
                (int(metrica['k']), int(metrica['candidatos'])) !=
                (parametros['k'], parametros['candidatos'])):
            raise ValueError('Grade ou parâmetros da H2 incompatíveis.')
    else:
        tempos, viavel = ('tempo_busca_segundos', 'tempo_total_segundos'), True
        pasta_h2, h2 = origem
        parametros = registro['parametros']
        sequencias = str(parametros['sequencias']) if parametros['estrategia'] == 'relocate_swap' else ''
        if (metrica['status_validacao'] != 'valida' or metrica['heuristica'] != 'H2' or
                metrica['selecao'] != 'custo' or metrica['id_solucao_inicial'] != pasta_h2.name or
                metrica['instancia'] != instancia_curta(periodos) or
                (metrica['k'], metrica['n']) != (h2['k'], h2['candidatos']) or
                metrica['estrategia'] != parametros['estrategia'] or
                metrica['politica_aceitacao'] != parametros['politica_aceitacao'] or
                float(metrica['limite_tempo_s']) != parametros['tempo'] or
                int(metrica['limite_iteracoes']) != parametros['iteracoes'] or
                int(metrica['limite_avaliacoes']) != parametros['avaliacoes'] or
                metrica['limite_sequencias'] != sequencias or
                not metrica['criterio_parada'] or
                not math.isclose(float(metrica['objetivo_inicial']), float(h2['objetivo']), abs_tol=1e-6) or
                not math.isclose(float(metrica['tempo_total_segundos']),
                                 float(h2['tempo_segundos']) + float(metrica['tempo_busca_segundos']))):
            raise ValueError('Busca local ou origem H2 incompatível.')
    if any(not 0 <= float(metrica[campo]) < math.inf for campo in tempos):
        raise ValueError('Tempo inválido.')
    if viavel:
        grade = dict(metrica, objetivo=metrica.get('objetivo', metrica.get('objetivo_final')))
        conferir_grade(pasta, grade, registro['instancia'], disciplinas, opcoes, metodo)
    return viavel


def obter_resultado(pasta_metodo, registro, disciplinas, opcoes, origem, comandos, trava, linha):
    metodo = registro['metodo']
    anteriores = historico(pasta_metodo, metodo)
    local = pasta_metodo.parent
    comum, executar_novo = comandos
    saida_validacao = local / 'validation' / VALIDACAO[metodo] if metodo in VALIDACAO else None

    def validar(pasta, metrica):
        if saida_validacao is None:
            return None
        relatorio = ler_validacao(saida_validacao / 'resultado.csv', pasta, registro['id_instancia'])
        if relatorio:
            dados = dict(metrica, periodos=' '.join(map(str, PERIODOS)), disciplinas=str(len(disciplinas)))
            if metodo == BUSCA:
                dados.update(objetivo=metrica['objetivo_final'], candidatos=metrica['n'])
            if relatorio['selecao'] != 'custo' or not validacao_aprovada(relatorio, dados):
                raise ValueError(f'Validação cruzada reprovada ou incompatível em {pasta.name}.')
        return relatorio

    def concluir(pasta, metrica, viavel, relatorio, reaproveitada):
        linha.update(id_execucao=pasta.name, pasta_resultados=str(pasta))
        if saida_validacao is not None and relatorio is None:
            linha['status_validacao'] = 'pendente'
            try:
                executar(comando_validacao(pasta, comum) + ['--saida', str(saida_validacao)], trava)
                relatorio = validar(pasta, metrica)
            except ERROS:
                relatorio = ler_validacao(saida_validacao / 'resultado.csv', pasta, registro['id_instancia'])
                linha['status_validacao'] = (relatorio or {}).get('resultado', 'erro')
                raise
            if relatorio is None:
                raise ValueError('Validação cruzada sem resultado.')
        linha['status_validacao'] = (relatorio['resultado'] if relatorio else
                                     'valida' if viavel else 'sem_incumbente')
        linha['status_execucao'] = 'reutilizada' if reaproveitada else 'concluida'
        return pasta, metrica, relatorio

    pendente = None
    for pasta, metrica in anteriores.items():
        try:
            if ler_instancia(pasta) != registro:
                continue
            viavel = conferir(pasta, metrica, registro, disciplinas, opcoes, origem)
            relatorio = validar(pasta, metrica)
        except ERROS:
            continue
        if saida_validacao is None or relatorio is not None:
            return concluir(pasta, metrica, viavel, relatorio, True)
        if pendente is None:
            pendente = pasta, metrica, viavel, relatorio
    if executar_novo is None:
        raise ValueError('Resultado concluído e validado compatível indisponível.')
    if pendente:
        return concluir(*pendente, True)

    executar(executar_novo, trava)
    novas = historico(pasta_metodo, metodo)
    pastas = novas.keys() - anteriores.keys()
    if len(pastas) != 1:
        raise ValueError(f'Esperava uma nova execução de {metodo}. Foram registradas {len(pastas)}.')
    pasta = pastas.pop()
    linha.update(id_execucao=pasta.name, pasta_resultados=str(pasta))
    metrica = novas[pasta]
    viavel = conferir(pasta, metrica, registro, disciplinas, opcoes, origem)
    return concluir(pasta, metrica, viavel, None, False)


def consolidar(linhas, aceitas, fase, originais, trava):
    """Executa o consolidador sobre as execuções selecionadas, em uma raiz temporária."""
    if not aceitas:
        return
    with TemporaryDirectory(prefix='sensibilidade-') as temporario:
        raiz = Path(temporario)
        for metodo, (pasta, metrica, validacao) in aceitas.items():
            destino = raiz / MATRIZ / metodo
            (destino / 'runs').mkdir(parents=True)
            (destino / 'runs' / pasta.name).symlink_to(pasta, target_is_directory=True)
            escrever_csv(destino / 'metrics.csv', [metrica], tuple(metrica))
            if validacao is not None:
                arquivo = raiz / MATRIZ / 'validation' / VALIDACAO[metodo] / 'resultado.csv'
                escrever_csv(arquivo, [validacao], tuple(validacao))
        saida = raiz / 'consolidado.csv'
        executar([sys.executable, '-m', 'experiments.consolidate_results', '--fase', fase,
                  '--raiz', str(raiz), '--saida', str(saida)], trava)
        metricas = {linha['metodo']: linha for linha in ler_metricas(saida)}

    referencia = metricas.get(F2, {})
    # O critério inclui as cinco maiores criticidades da instância original
    # e todas as disciplinas empatadas com a quinta.
    corte = sorted((d['criticidade'] for d in originais.values()), reverse=True)[4]
    for linha in linhas:
        metodo = linha['metodo']
        if linha['id_instancia'] == referencia.get('id_instancia'):
            for campo in ('limite_inferior', 'objetivo_exato', 'status_exato', 'solver_exato'):
                linha[campo] = referencia[campo]
        if metodo not in aceitas:
            continue
        pasta, _, _ = aceitas[metodo]
        linha.update(metricas[metodo], pasta_resultados=str(pasta))
        if linha['objetivo'] and linha['limite_inferior'] and float(linha['limite_inferior']) > 0:
            limite = float(linha['limite_inferior'])
            linha['desvio_limite_inferior_percentual'] = 100 * (float(linha['objetivo']) - limite) / limite
        if not (pasta / 'conflitos.csv').is_file():
            continue
        pares = ler_grade_csv(pasta, 'conflitos.csv',
                              ('disciplina_i', 'disciplina_j', 'penalizado_z', 'conflito_efetivo'))
        linha['pares_penalizados'] = sum(int(par['penalizado_z']) for par in pares)
        if linha['cenario'] in ('original', *CRITICIDADE):
            efetivos = [(par['disciplina_i'], par['disciplina_j'])
                        for par in pares if par['conflito_efetivo'] == '1']
            linha['custo_pesos_originais'] = float(sum(peso_par(originais, *par) for par in efetivos))
            linha['conflitos_efetivos_com_disciplina_critica'] = sum(
                any(originais[i]['criticidade'] >= corte for i in par) for par in efetivos)
            linha['criterio_disciplina_critica'] = f'criticidade estrutural >= {corte}'


def ler_encontros_por_turma(linha):
    raiz = CALIBRACAO if linha['cenario'] == 'original' else DESTINO / linha['cenario']
    pasta = raiz / linha['matriz'] / linha['metodo'] / 'runs' / linha['id_execucao']
    registros = ler_grade_csv(pasta, 'horarios.csv', ('codigo_disciplina', 'turma', 'dia', 'hora'))
    grade = defaultdict(lambda: defaultdict(set))
    for registro in registros:
        grade[registro['codigo_disciplina']][registro['turma']].add(
            (int(registro['dia']), int(registro['hora'])))

    turmas = [horarios for disciplina in grade.values() for horarios in disciplina.values()]
    if (len(turmas) != int(linha['turmas']) or len(grade) != int(linha['disciplinas']) or
            len(registros) != int(linha['encontros']) or sum(map(len, turmas)) != len(registros)):
        raise ValueError(f'Contagem de disciplinas, turmas ou encontros incompatível em {pasta}.')
    return grade


def medir_alteracoes(original, perturbada):
    """Compara a única turma original de cada disciplina com uma turma inteira do cenário."""
    if original.keys() != perturbada.keys():
        raise ValueError('As grades devem conter as mesmas disciplinas.')
    alterados = adicionais = 0
    for codigo, turmas_originais in original.items():
        (horarios_originais,) = turmas_originais.values()
        turmas = perturbada[codigo].values()
        if not turmas or any(len(horarios) != len(horarios_originais) for horarios in turmas):
            raise ValueError(f'Quantidade de encontros por turma incompatível em {codigo}.')
        preservados = max(len(horarios_originais & horarios) for horarios in turmas)
        alterados += len(horarios_originais) - preservados
        adicionais += (len(turmas) - 1) * len(horarios_originais)
    return alterados, adicionais


def acrescentar_remanejamentos(linhas):
    com_grade = [
        linha for linha in linhas
        if linha['metodo'] in (F2, BUSCA)
        and linha['status_execucao'] in ('reutilizada', 'concluida')
        and linha['objetivo'] != ''
    ]
    referencias = {linha['metodo']: (ler_encontros_por_turma(linha), int(linha['encontros']))
                   for linha in com_grade if linha['cenario'] == 'original'}
    for linha in com_grade:
        metodo = linha['metodo']
        if metodo not in referencias:
            continue
        original, total = referencias[metodo]
        alterados, adicionais = (0, 0) if linha['cenario'] == 'original' else medir_alteracoes(
            original, ler_encontros_por_turma(linha))
        linha.update(encontros_preexistentes_alterados=alterados,
                     encontros_preexistentes_alterados_percentual=100 * alterados / total,
                     encontros_adicionais=adicionais)


def rodar_cenario(cenario, gerar, originais, parametros, trava, log):
    linhas = [dict(cenario=cenario, matriz=MATRIZ, curso='G010', base_curricular='2023/01',
                   periodos=' '.join(map(str, PERIODOS)), metodo=metodo, id_instancia='',
                   status_execucao='nao_executada') for metodo in METODOS]
    aceitas = {}

    def registrar(linha):
        log.write(json.dumps(dict(linha, data_hora=datetime.now().astimezone().isoformat()),
                             ensure_ascii=False) + '\n')

    try:
        dados_cenario = preparar(cenario, originais, gerar)
    except ERROS as erro:
        for linha in linhas:
            linha.update(status_execucao='falha', erro=str(erro))
            registrar(linha)
        return linhas
    if dados_cenario is None:
        return linhas
    raiz, fase, comuns, opcoes, disciplinas, instancia = dados_cenario
    identificador = identificador_instancia(instancia)
    for linha in linhas:
        metodo = linha['metodo']
        linha.update(fase=fase, id_instancia=identificador, disciplinas=len(disciplinas),
                     turmas=sum(instancia['turmas'].values()),
                     encontros=sum(n * instancia['turmas'][i] for i, n in instancia['encontros'].items()))
        pasta_metodo = raiz / MATRIZ / metodo
        origem = None
        opcoes_metodo = parametros[metodo]
        if metodo == BUSCA:
            if H2 not in aceitas:
                linha.update(status_execucao='bloqueada' if gerar or cenario == 'original' else 'nao_executada',
                             erro='Grade H2 aprovada indisponível.')
                if gerar or cenario == 'original':
                    registrar(linha)
                continue
            pasta_h2, metrica_h2, _ = aceitas[H2]
            origem = pasta_h2, metrica_h2
            linha['id_solucao_inicial'] = pasta_h2.name
            opcoes_metodo = dict(opcoes_metodo, heuristica='H2', id_solucao_inicial=pasta_h2.name,
                                 configuracao_inicial=parametros[H2])
            comando = [sys.executable, '-m', 'heuristics.local_search', str(pasta_h2), *comuns,
                       *opcoes_cli(parametros[BUSCA])]
        else:
            metodo_comuns = [*comuns, '--periodos', PERIODOS_CLI]
            comando = comando_metodo(metodo_comuns, metodo, opcoes_metodo)
        comando += ['--saida', str(pasta_metodo)]
        registro = dict(instancia=instancia, id_instancia=identificador, fase=fase,
                        metodo=metodo, parametros=opcoes_metodo)
        linha['parametros'] = json.dumps(opcoes_metodo, sort_keys=True)
        if gerar:
            registrar(dict(linha, status_execucao='iniciada'))
        try:
            aceitas[metodo] = obter_resultado(pasta_metodo, registro, disciplinas, opcoes, origem,
                                             (comuns, comando if gerar else None), trava, linha)
        except ERROS as erro:
            if gerar or cenario == 'original':
                linha.update(status_execucao='falha', erro=str(erro))
            else:
                linha['erro'] = str(erro)
        if gerar or cenario == 'original':
            registrar(linha)
    try:
        consolidar(linhas, aceitas, fase, originais, trava)
    except ERROS as erro:
        registrar(dict(cenario=cenario, status_execucao='falha_consolidacao', erro=str(erro)))
        for linha in linhas:
            if linha['metodo'] in aceitas:
                linha.update(status_execucao='falha_consolidacao', erro=str(erro))
    return linhas


def carregar_original():
    if id_matriz(metadados_matriz(DADOS)) != MATRIZ:
        raise ValueError(f'A matriz em {DADOS} deve ser {MATRIZ}.')
    return carregar_disciplinas(PERIODOS, dados=DADOS)


def main():
    parser = ParserSilencioso(description=__doc__, add_help=False)
    parser.add_argument('--cenarios', nargs='+', choices=CENARIOS, default=CENARIOS)
    parser.add_argument('--k', type=int, default=15)
    parser.add_argument('--N', '--candidatos', dest='candidatos', type=int, default=10)
    parser.add_argument('--estrategia', choices=ESTRATEGIAS, default='combinada')
    parser.add_argument('--politica-aceitacao', choices=POLITICAS_ACEITACAO,
                        default=LIMITES['politica_aceitacao'])
    parser.add_argument('--tempo', type=float, default=LIMITES['tempo'])
    for campo in ('iteracoes', 'avaliacoes', 'sequencias'):
        parser.add_argument('--' + campo, type=int, default=LIMITES[campo])
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument('--dry-run', action='store_true')
    modo.add_argument('--somente-analise', action='store_true',
                      help='Atualiza os remanejamentos no consolidado a partir das grades salvas.')
    try:
        args = parser.parse_args()
        if (min(args.k, args.candidatos, args.iteracoes, args.avaliacoes, args.sequencias) < 1 or
                not 0 < args.tempo < math.inf):
            parser.error('Os parâmetros e limites devem ser positivos e finitos.')
    except argparse.ArgumentError:
        return 2

    try:
        if args.dry_run:
            originais = carregar_original()
            for cenario in args.cenarios:
                entradas(cenario, originais)
            return 0

        ANALISE.mkdir(parents=True, exist_ok=True)
        with (ANALISE / '.sensitivity.lock').open('a') as trava:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            resumo = ANALISE / 'sensitivity_summary.csv'
            if args.somente_analise:
                linhas = ler_metricas(resumo)
                if not linhas:
                    raise ValueError(f'Consolidado sem resultados em {resumo}.')
                acrescentar_remanejamentos(linhas)
                colunas = tuple(dict.fromkeys((*linhas[0], *COLUNAS_REMANEJAMENTO)))
                escrever_csv(resumo, linhas, colunas)
                return 0
            with (ANALISE / 'execucoes.jsonl').open('a', encoding='utf-8', buffering=1) as log:
                try:
                    originais = carregar_original()
                    grade = configuracoes(argparse.Namespace(tempo_exato=300.0, k=[args.k],
                                                             candidatos=[args.candidatos]))
                    parametros = {metodo: opcoes for metodo, opcoes in grade if metodo in (F2, H2)}
                    parametros[BUSCA] = {campo: getattr(args, campo) for campo in (*LIMITES, 'estrategia')}
                    linhas = []
                    for cenario in CENARIOS:
                        gerar = cenario != 'original' and cenario in args.cenarios
                        linhas.extend(rodar_cenario(cenario, gerar, originais, parametros, trava, log))
                    acrescentar_remanejamentos(linhas)
                    escrever_csv(resumo, linhas, COLUNAS)
                except ERROS as erro:
                    log.write(json.dumps(dict(status_execucao='falha', erro=str(erro)),
                                         ensure_ascii=False) + '\n')
                    return 1
        return int(any(r['status_execucao'].startswith(('falha', 'bloqueada')) for r in linhas
                       if r['cenario'] == 'original' or r['cenario'] in args.cenarios))
    except ERROS as erro:
        if args.somente_analise:
            print(erro, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
