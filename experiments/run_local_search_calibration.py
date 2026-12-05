"""Compara combinada e relocate_swap sobre grades H2 aprovadas na calibração.

As duas estratégias usam 30 s, 30 varreduras completas e 20.000 avaliações.
A composta mantém o limite da CLI de 10.000 grades finais distintas avaliadas.
"""

import argparse
from collections import defaultdict
from copy import deepcopy
from datetime import datetime
import fcntl
from itertools import product
import json
import math
from pathlib import Path
import shlex
import subprocess
import sys

from data.load_courses import (
    EXPERIMENTOS, RAIZ, adicionar_argumentos_instancia, carregar_disciplinas,
    configuracao_instancia, id_matriz, identificador_instancia, ler_instancia,
    metadados_matriz, parametros_instancia, peso_par,
)
from experiments.consolidate_results import carregar_fase, ler_metricas
from experiments.heuristic_metrics import ler_consolidado
from experiments.local_search_results import METRIC_COLUMNS, escrever_csv, instancia_curta, ler_csv
from experiments.validate_fixed_schedule import ler_horarios, ler_resultados_h1
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, validar_grade
from heuristics.local_search import referencia_exata


FASE = 'calibration'
DESTINO = EXPERIMENTOS / FASE
ANALISE = DESTINO / 'analysis'
ESTRATEGIAS = ('combinada', 'relocate_swap')
LIMITES = dict(politica_aceitacao='melhor_parcial', tempo=30.0, iteracoes=30,
               avaliacoes=20000, sequencias=10000)
ERROS_DADOS = (OSError, ValueError, KeyError, TypeError)
COLUNAS = ('fase', 'matriz', 'curso', 'base_curricular', 'periodos', 'id_instancia',
           'k', 'n', 'selecao', 'id_solucao_inicial', 'pasta_solucao_inicial',
           'id_execucao', 'pasta_resultados', 'estrategia', 'politica_aceitacao',
           'limite_tempo_s', 'limite_iteracoes', 'limite_avaliacoes', 'limite_sequencias',
           'objetivo_inicial', 'objetivo_final', 'melhoria_absoluta', 'melhoria_percentual',
           'tempo_construcao_segundos', 'tempo_busca_segundos', 'tempo_total_segundos',
           'candidatos_avaliados', 'viaveis_avaliados', 'sequencias_avaliadas', 'iteracoes',
           'melhorias_aceitas', 'movimentos_realizados', 'criterio_parada',
           'limite_inferior', 'diferenca_limite_inferior', 'desvio_limite_inferior_percentual',
           'status_execucao', 'status_validacao', 'erro')


def opcoes_cli(valores):
    argumentos = []
    for chave, valor in valores.items():
        if valor is not None:
            argumentos.append('--' + chave.replace('_', '-'))
            argumentos.extend(map(str, valor if isinstance(valor, list) else [valor]))
    return argumentos


def pasta_execucao(raiz, metrica):
    nome = metrica['id_execucao']
    if not nome or nome in ('.', '..') or Path(nome).name != nome:
        raise ValueError(f'Identificador de execução inválido: {nome!r}')
    if metrica['pasta_resultados'] != f'runs/{nome}':
        raise ValueError(f'Caminho incompatível com a execução {nome}.')
    return raiz / 'runs' / nome


def validacao_registrada(raiz, metodo, pasta, id_instancia, metrica, periodos):
    arquivo = raiz / 'validation' / metodo / 'resultado.csv'
    encontradas = [r for r in ler_metricas(arquivo)
                   if (r['instancia'], r.get('id_instancia')) == (pasta.name, id_instancia)]
    if not encontradas:
        return ''
    if len(encontradas) != 1:
        raise ValueError(f'Validações duplicadas para {pasta.name}.')
    validacao = encontradas[0]
    if validacao['resultado'] == 'REPROVADA':
        return 'REPROVADA'
    objetivo = metrica['objetivo' if metodo == 'h2' else 'objetivo_final']
    if (validacao['resultado'] != 'APROVADA' or validacao['status_solver'] != 'Optimal' or
            validacao['divergencias'] != '0' or validacao['periodos'] != periodos or
            validacao['selecao'] != 'custo' or validacao['k'] != metrica['k'] or
            validacao['n'] != metrica['candidatos' if metodo == 'h2' else 'n'] or
            not math.isclose(float(validacao['objetivo_heuristica']), float(objetivo), abs_tol=1e-6) or
            not math.isclose(float(validacao['objetivo_horarios_fixos']), float(objetivo), abs_tol=1e-6)):
        raise ValueError(f'Validação incompatível com a métrica de {pasta.name}.')
    return 'APROVADA'


def conferir_grade(pasta, disciplinas, args, opcoes):
    """Confere os arquivos da grade usando as verificações existentes, sem solver."""
    copia = deepcopy(disciplinas)
    dias, horas = opcoes['dias'], opcoes['horas']
    agenda = defaultdict(list)
    for i, t, d, h in ler_horarios(pasta, copia, args.turmas, dias=dias, horas=horas):
        agenda[i, t].append((d, h))
    if any(copia[i]['turmas'] != d['turmas'] for i, d in disciplinas.items()):
        raise ValueError('Turmas da grade divergentes da instância.')
    pesos = OrdenacaoDinamica(disciplinas)
    objetivo, conflitos = avaliar_solucao(agenda, disciplinas, pesos)
    validar_grade(dict(agenda=agenda, nao_alocada=None, objetivo=objetivo, pesos=pesos),
                  disciplinas, dias, horas)
    valor, penalizados, efetivos, pesos_csv, _ = ler_resultados_h1(pasta, disciplinas)
    pares = {(i, j) for i, j, _ in conflitos}
    if (not math.isclose(valor, float(objetivo), abs_tol=1e-6) or
            penalizados != pares or efetivos != pares or
            any(not math.isclose(peso, float(peso_par(disciplinas, *par)))
                for par, peso in pesos_csv.items())):
        raise ValueError('Objetivo, conflitos ou pesos divergentes na grade.')


def escolher_h2(raiz, registro, disciplinas, args, opcoes):
    """Usa a primeira grade compatível aprovada na ordem do histórico H2."""
    origem = raiz / 'heuristic_h2'
    id_instancia = registro['id_instancia']
    periodos = ' '.join(map(str, registro['instancia']['periodos']))
    motivos = []
    for metrica in ler_consolidado(origem / 'metrics.csv', 'H2'):
        if (metrica['periodos'] != periodos or metrica['k'] != str(args.k) or
                metrica['candidatos'] != str(args.candidatos) or
                metrica['metodo'] != 'H2 - sem diversidade'):
            continue
        try:
            pasta = pasta_execucao(origem, metrica)
            if ler_instancia(pasta) != registro:
                raise ValueError('Identidade da instância ou configuração incompatível.')
            if metrica['status_validacao'] != 'valida':
                raise ValueError(metrica['status_validacao'] or 'Grade incompleta.')
            if not 0 <= float(metrica['tempo_segundos']) < math.inf:
                raise ValueError('Tempo da H2 inválido.')
            if validacao_registrada(raiz, 'h2', pasta, id_instancia, metrica, periodos) != 'APROVADA':
                raise ValueError('Grade sem validação cruzada aprovada.')
            conferir_grade(pasta, disciplinas, args, opcoes)
        except ERROS_DADOS as erro:
            motivos.append(f'{metrica["id_execucao"]}: {erro}')
            continue
        return pasta, metrica
    detalhe = ' | '.join(motivos) if motivos else 'nenhum registro compatível no histórico H2'
    raise ValueError(f'Grade H2 por custo indisponível (k={args.k}, N={args.candidatos}): {detalhe}.')


def executar(comando, trava):
    return subprocess.run(comando, cwd=RAIZ, pass_fds=(trava.fileno(),),
                          stdout=subprocess.DEVNULL, check=False).returncode


def buscar_ou_retomar(raiz, registro, disciplinas, args, opcoes, origem, h2, comuns,
                      estrategia, comando, trava, linha):
    destino = raiz / 'local_search'
    arquivo = destino / 'metrics.csv'
    parametros = dict(LIMITES, estrategia=estrategia, heuristica='H2',
                      id_solucao_inicial=origem.name, configuracao_inicial=registro['parametros'])
    esperado = dict(registro, metodo='local_search', parametros=parametros)
    anteriores = ler_csv(arquivo, METRIC_COLUMNS)
    id_instancia, periodos = linha['id_instancia'], linha['periodos']

    def conferir(metrica, pasta):
        if ler_instancia(pasta) != esperado:
            raise ValueError('Identidade, origem ou parâmetros da busca local incompatíveis.')
        limite_sequencias = str(LIMITES['sequencias']) if estrategia == 'relocate_swap' else ''
        if (None in metrica.values() or metrica['status_validacao'] != 'valida' or
                metrica['heuristica'] != 'H2' or metrica['selecao'] != 'custo' or
                metrica['instancia'] != instancia_curta(periodos) or
                metrica['estrategia'] != estrategia or metrica['n'] != h2['candidatos'] or
                metrica['k'] != h2['k'] or metrica['id_solucao_inicial'] != origem.name or
                metrica['politica_aceitacao'] != LIMITES['politica_aceitacao'] or
                float(metrica['limite_tempo_s']) != LIMITES['tempo'] or
                int(metrica['limite_iteracoes']) != LIMITES['iteracoes'] or
                int(metrica['limite_avaliacoes']) != LIMITES['avaliacoes'] or
                metrica['limite_sequencias'] != limite_sequencias or
                not math.isclose(float(metrica['objetivo_inicial']), float(h2['objetivo']), abs_tol=1e-6) or
                not math.isclose(float(metrica['tempo_construcao_segundos']), float(h2['tempo_segundos'])) or
                not 0 <= float(metrica['tempo_busca_segundos']) < math.inf or
                not metrica['criterio_parada']):
            raise ValueError('Métricas da busca local incompletas ou incompatíveis.')
        inicial, final = float(metrica['objetivo_inicial']), float(metrica['objetivo_final'])
        melhoria = inicial - final
        tempo_total = float(metrica['tempo_construcao_segundos']) + float(metrica['tempo_busca_segundos'])
        if (not math.isclose(float(metrica['melhoria_absoluta']), melhoria, abs_tol=1e-6) or
                not math.isclose(float(metrica['melhoria_percentual']),
                                 100 * melhoria / inicial if inicial else 0.0, abs_tol=1e-6) or
                not math.isclose(float(metrica['tempo_total_segundos']), tempo_total)):
            raise ValueError('Melhoria ou tempo total incompatível em metrics.csv.')
        for campo in ('iteracoes', 'candidatos_avaliados', 'viaveis_avaliados', 'melhorias_aceitas'):
            if int(metrica[campo]) < 0:
                raise ValueError(f'Contagem inválida em {campo}.')
        conferir_grade(pasta, disciplinas, args, opcoes)

    def concluir(pasta, metrica, status):
        linha.update({k: metrica[k] for k in COLUNAS if k in metrica})
        linha.update(pasta_resultados=str(pasta), status_validacao=status or 'pendente',
                     movimentos_realizados=int(metrica['melhorias_aceitas']) *
                     (2 if estrategia == 'relocate_swap' else 1))
        if not status:
            validacao = [sys.executable, '-m', 'experiments.validate_fixed_schedule',
                         str(pasta), *comuns]
            codigo = executar(validacao, trava)
            status = validacao_registrada(raiz, 'local_search', pasta, id_instancia, metrica, periodos)
            linha['status_validacao'] = status or 'erro'
            if codigo:
                raise ValueError(f'Validação cruzada terminou com código {codigo}.')
        if status != 'APROVADA':
            raise ValueError('Validação cruzada da grade final sem aprovação.')

    pendente = None
    for metrica in reversed(anteriores):
        if (metrica['estrategia'], metrica['id_solucao_inicial']) != (estrategia, origem.name):
            continue
        try:
            pasta = pasta_execucao(destino, metrica)
            conferir(metrica, pasta)
            status = validacao_registrada(raiz, 'local_search', pasta, id_instancia, metrica, periodos)
        except ERROS_DADOS:
            continue
        if status == 'APROVADA':
            concluir(pasta, metrica, status)
            return
        if not status and pendente is None:
            pendente = pasta, metrica
    if pendente is not None:
        concluir(*pendente, '')
        return

    codigo = executar(comando, trava)
    ids_anteriores = {r['id_execucao'] for r in anteriores}
    novas = [r for r in ler_csv(arquivo, METRIC_COLUMNS)
             if r['id_execucao'] not in ids_anteriores and
             (r['estrategia'], r['id_solucao_inicial']) == (estrategia, origem.name)]
    if codigo or len(novas) != 1:
        raise ValueError(f'Busca local terminou com código {codigo} e {len(novas)} registros novos compatíveis.')
    metrica = novas[0]
    pasta = pasta_execucao(destino, metrica)
    linha.update(id_execucao=pasta.name, pasta_resultados=str(pasta), status_validacao='pendente')
    conferir(metrica, pasta)
    concluir(pasta, metrica, '')


def consolidar(linhas, instancias):
    # Lê o consolidado da fase em memória para usar a mesma referência da F2.
    # A tabela da calibração construtiva continua sendo administrada pelo outro script.
    referencias = {}
    try:
        for linha in carregar_fase(DESTINO, FASE):
            if linha['metodo'] == 'formulation_2':
                referencias[linha['id_instancia']] = linha.get('limite_inferior', '')
    except ERROS_DADOS:
        for identificador, (periodos, disciplinas, opcoes) in instancias.items():
            try:
                referencia = referencia_exata(periodos, disciplinas, opcoes['dias'], opcoes['horas'],
                                              dados=opcoes['dados'], fase=FASE)
                referencias[identificador] = referencia['limite_inferior']
            except ERROS_DADOS:
                continue

    for linha in linhas:
        limite = referencias.get(linha.get('id_instancia'), '')
        linha['limite_inferior'] = limite
        if limite != '' and linha['status_execucao'] == 'concluida':
            diferenca = float(linha['objetivo_final']) - float(limite)
            linha['diferenca_limite_inferior'] = diferenca
            if float(limite) > 0:
                linha['desvio_limite_inferior_percentual'] = 100 * diferenca / float(limite)
    saida = ANALISE / 'local_search_calibration.csv'
    escrever_csv(saida, linhas, COLUNAS)


def rodar(args, matrizes, quantidades, trava=None, log=None):
    linhas, instancias = [], {}
    falhas = 0
    if args.dry_run:
        print(f'{len(matrizes) * len(quantidades) * len(ESTRATEGIAS)} execuções planejadas')
    for quantidade, (dados, matriz) in product(quantidades, matrizes):
        periodos = list(range(1, quantidade + 1))
        periodos_texto = ' '.join(map(str, periodos))
        base = dict(fase=FASE, matriz=id_matriz(matriz), curso=matriz['curso'],
                    base_curricular=matriz['base_curricular'], periodos=periodos_texto,
                    k=args.k, n=args.candidatos, selecao='custo',
                    politica_aceitacao=LIMITES['politica_aceitacao'], limite_tempo_s=LIMITES['tempo'],
                    limite_iteracoes=LIMITES['iteracoes'], limite_avaliacoes=LIMITES['avaliacoes'])
        raiz = DESTINO / base['matriz']
        comuns = opcoes_cli(dict(dados=dados, fase=FASE, excluir=args.excluir, dias=args.dias,
                                 horas=args.horas, turmas=args.turmas, encontros=args.encontros,
                                 pesos=args.pesos))
        erro_origem = None
        try:
            opcoes = parametros_instancia(argparse.Namespace(**{**vars(args), 'dados': dados}))
            disciplinas = carregar_disciplinas(periodos, args.turmas, **opcoes)
            instancia = configuracao_instancia(disciplinas, opcoes['dias'], opcoes['horas'],
                                               dados=dados, periodos=periodos)
            identificador = identificador_instancia(instancia)
            base['id_instancia'] = identificador
            instancias[identificador] = periodos_texto, disciplinas, opcoes
            registro = dict(instancia=instancia, id_instancia=identificador, fase=FASE,
                            metodo='heuristic_h2',
                            parametros=dict(k=args.k, candidatos=args.candidatos, selecao='custo'))
            origem, h2 = escolher_h2(raiz, registro, disciplinas, args, opcoes)
            base.update(id_solucao_inicial=origem.name, pasta_solucao_inicial=str(origem),
                        objetivo_inicial=h2['objetivo'], tempo_construcao_segundos=h2['tempo_segundos'])
        except ERROS_DADOS as erro:
            erro_origem = str(erro)

        for estrategia in ESTRATEGIAS:
            linha = dict(base, estrategia=estrategia,
                         limite_sequencias=LIMITES['sequencias'] if estrategia == 'relocate_swap' else '',
                         status_validacao='nao_executada')
            linhas.append(linha)
            try:
                if erro_origem is not None:
                    linha['status_validacao'] = 'grade_inicial_indisponivel'
                    raise ValueError(erro_origem)
                comando = [sys.executable, '-m', 'heuristics.local_search', str(origem),
                           *comuns, *opcoes_cli(dict(LIMITES, estrategia=estrategia))]
                if args.dry_run:
                    print(shlex.join(comando))
                    continue
                buscar_ou_retomar(raiz, registro, disciplinas, args, opcoes, origem, h2,
                                  comuns, estrategia, comando, trava, linha)
            except ERROS_DADOS as erro:
                linha.update(status_execucao='falha', erro=str(erro))
                falhas += 1
                if args.dry_run:
                    print(f'{dados.name}, períodos 1 a {quantidade}, {estrategia}. {erro}',
                          file=sys.stderr)
            else:
                linha['status_execucao'] = 'concluida'
            if not args.dry_run:
                log.write(json.dumps(dict(linha, data_hora=datetime.now().astimezone().isoformat()),
                                     ensure_ascii=False) + '\n')
    if not args.dry_run:
        consolidar(linhas, instancias)
    return int(falhas > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, conflict_handler='resolve')
    adicionar_argumentos_instancia(parser, com_fase=False)
    parser.add_argument('--dados', nargs='+', required=True, type=Path,
                        help='Diretórios processados das matrizes')
    parser.add_argument('--periodos', nargs='+', required=True, type=int,
                        help='Dimensões dos recortes, sempre a partir do período 1')
    parser.add_argument('--k', required=True, type=int)
    parser.add_argument('--candidatos', '--N', required=True, type=int)
    parser.add_argument('--dry-run', action='store_true', help='Mostra as origens e comandos sem executar')
    args = parser.parse_args()
    if min(args.periodos + [args.k, args.candidatos]) < 1:
        parser.error('--periodos, --k e --N devem ser positivos.')

    try:
        matrizes, identificadores = [], set()
        for dados in dict.fromkeys(pasta.resolve() for pasta in args.dados):
            matriz = metadados_matriz(dados)
            identificador = id_matriz(matriz)
            if identificador in identificadores:
                raise ValueError(f'Identificador de matriz duplicado: {identificador}.')
            identificadores.add(identificador)
            matrizes.append((dados, matriz))
        for nome in ('turmas', 'encontros', 'pesos'):
            caminho = getattr(args, nome)
            if caminho is not None:
                setattr(args, nome, caminho.resolve())

        quantidades = sorted(set(args.periodos))
        if args.dry_run:
            return rodar(args, matrizes, quantidades)
        ANALISE.mkdir(parents=True, exist_ok=True)
        with (ANALISE / '.local_search_calibration.lock').open('a') as trava:
            try:
                fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as erro:
                raise ValueError('Já existe uma calibração de busca local em execução.') from erro
            with (ANALISE / 'local_search_calibration.jsonl').open('a', encoding='utf-8', buffering=1) as log:
                return rodar(args, matrizes, quantidades, trava, log)
    except ERROS_DADOS as erro:
        parser.exit(1, f'Calibração de busca local: {erro}\n')
    except KeyboardInterrupt:
        parser.exit(130, '\nCalibração interrompida. Repita o comando para retomar.\n')


if __name__ == '__main__':
    sys.exit(main())
