"""Compara a grade adaptada da UFLA com F2, H2 e H2 seguida de busca local."""

import argparse
import fcntl
import json
import sys
from collections import defaultdict
from datetime import datetime

from data.load_courses import AVALIACAO, carregar_disciplinas, conferir_instancia, ler_instancia
from experiments.local_search_results import escrever_csv
from experiments.run_calibration import F2, H2, comando_metodo, configuracoes, opcoes_cli
from experiments.run_local_search_calibration import LIMITES
from experiments.run_sensitivity import (
    BUSCA, DADOS, ERROS, MATRIZ, PERIODOS, consolidar, obter_resultado,
)
from experiments.validate_fixed_schedule import ler_csv, ler_horarios
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, validar_grade


DESTINO = AVALIACAO / 'real_schedule'
ENTRADAS = DESTINO / 'inputs'
ANALISE = DESTINO / 'analysis'
FASE = 'evaluation'
METODOS = ('grade_real', F2, H2, BUSCA)
CRITICIDADE_MINIMA = 5
COLUNAS = (
    'metodo', 'id_instancia', 'id_execucao', 'pasta_resultados', 'objetivo', 'pares_penalizados',
    'conflitos_efetivos_com_disciplina_critica', 'reducao_objetivo_percentual', 'tempo_total_s',
    'status_execucao', 'status_viabilidade', 'status_validacao', 'status', 'limite_inferior',
    'desvio_limite_inferior_percentual', 'erro',
)


def carregar_referencia():
    registro = ler_instancia(ENTRADAS)
    instancia = registro['instancia']
    if (registro['metodo'] != 'grade_real' or registro['fase'] != FASE or
            instancia['matriz'] != MATRIZ or tuple(instancia['periodos']) != PERIODOS or
            instancia['pesos']):
        raise ValueError('A referência deve usar a G010 adaptada com os pesos originais.')

    dias = tuple(d - 1 for d in instancia['dias'])
    horas = tuple(instancia['horas'])
    turmas, encontros = (ENTRADAS / nome for nome in ('turmas.csv', 'encontros.csv'))
    excluir = sorted(carregar_disciplinas(PERIODOS, dados=DADOS).keys() - instancia['componentes'].keys())
    opcoes = dict(dados=DADOS, dias=dias, horas=horas, arquivo_encontros=encontros, excluir=excluir)
    disciplinas = carregar_disciplinas(PERIODOS, turmas, **opcoes)
    conferir_instancia(ENTRADAS, disciplinas, dias, horas, dados=DADOS, periodos=PERIODOS)

    agenda = defaultdict(list)
    for codigo, turma, dia, hora in ler_horarios(ENTRADAS, disciplinas, turmas, dias=dias, horas=horas):
        agenda[codigo, turma].append((dia, hora))
    pesos = OrdenacaoDinamica(disciplinas)
    objetivo, _ = avaliar_solucao(agenda, disciplinas, pesos)
    conflitos = validar_grade(dict(agenda=agenda, nao_alocada=None, objetivo=objetivo, pesos=pesos),
                              disciplinas, dias, horas)
    comuns = opcoes_cli(dict(dados=DADOS, fase=FASE, dias=instancia['dias'], horas=horas,
                             turmas=turmas, encontros=encontros, excluir=excluir or None))
    return registro, disciplinas, opcoes, comuns, objetivo, conflitos


def conflitos_criticos(pares, disciplinas):
    return sum(any(disciplinas[codigo]['criticidade'] >= CRITICIDADE_MINIMA for codigo in par)
               for par in pares)


def executar_comparacao(referencia, trava, log):
    registro, disciplinas, opcoes, comuns, objetivo_real, conflitos = referencia
    objetivo_real = float(objetivo_real)
    base = dict(cenario='grade_real', id_instancia=registro['id_instancia'])
    observada = dict(base, metodo=METODOS[0], pasta_resultados=str(ENTRADAS),
                     objetivo=objetivo_real, pares_penalizados=len(conflitos),
                     conflitos_efetivos_com_disciplina_critica=conflitos_criticos(
                         ((i, j) for i, j, _ in conflitos), disciplinas),
                     status_execucao='concluida', status_viabilidade='viavel',
                     status_validacao='conferida_sem_solver')
    linhas = [observada]
    aceitas = {}
    parametros = dict(configuracoes(argparse.Namespace(tempo_exato=300.0, k=[15], candidatos=[10])))
    parametros[BUSCA] = dict(LIMITES, estrategia='combinada')

    def registrar(linha):
        log.write(json.dumps(dict(linha, data_hora=datetime.now().astimezone().isoformat()),
                             ensure_ascii=False) + '\n')

    registrar(observada)
    for metodo in METODOS[1:]:
        linha = dict(base, metodo=metodo, status_viabilidade='indeterminada',
                     status_validacao='nao_executada')
        linhas.append(linha)
        origem = None
        configuracao = parametros[metodo]
        destino = DESTINO / MATRIZ / metodo
        if metodo == BUSCA:
            if H2 not in aceitas:
                linha.update(status_execucao='bloqueada', erro='Grade H2 aprovada indisponível.')
                registrar(linha)
                continue
            pasta_h2, metrica_h2, _ = aceitas[H2]
            origem = pasta_h2, metrica_h2
            configuracao = dict(configuracao, heuristica='H2', id_solucao_inicial=pasta_h2.name,
                                 configuracao_inicial=parametros[H2])
            comando = [sys.executable, '-m', 'heuristics.local_search', str(pasta_h2), *comuns,
                       *opcoes_cli(parametros[BUSCA])]
        else:
            recorte = '-'.join(map(str, PERIODOS))
            comando = comando_metodo([*comuns, '--periodos', recorte], metodo, configuracao)
        comando += ['--saida', str(destino)]
        esperado = dict(registro, metodo=metodo, parametros=configuracao)
        registrar(dict(linha, status_execucao='iniciada', parametros=configuracao))
        try:
            resultado = obter_resultado(destino, esperado, disciplinas, opcoes, origem,
                                        (comuns, comando), trava, linha)
        except ERROS as erro:
            linha.update(status_execucao='falha', erro=str(erro))
        else:
            aceitas[metodo] = resultado
            metrica = resultado[1]
            if metodo == F2:
                linha['status_viabilidade'] = {
                    'inviavel': 'inviavel', 'sem_solucao_viavel': 'sem_incumbente',
                }.get(metrica['status'], 'viavel')
            else:
                linha['status_viabilidade'] = 'viavel'
        registrar(linha)

    consolidar(linhas, aceitas, FASE, disciplinas, trava)
    for linha in linhas:
        metodo = linha['metodo']
        if metodo in aceitas:
            pasta, _, _ = aceitas[metodo]
            if linha['status_viabilidade'] == 'viavel':
                pares = ler_csv(pasta, 'conflitos.csv', (
                    'disciplina_i', 'disciplina_j', 'conflito_efetivo'))
                linha['conflitos_efetivos_com_disciplina_critica'] = conflitos_criticos(
                    ((p['disciplina_i'], p['disciplina_j']) for p in pares if p['conflito_efetivo'] == '1'),
                    disciplinas)
        objetivo = linha.get('objetivo', '')
        if objetivo != '' and objetivo_real > 0:
            linha['reducao_objetivo_percentual'] = 100 * (objetivo_real - float(objetivo)) / objetivo_real
    limite = observada.get('limite_inferior', '')
    if limite != '' and float(limite) > 0:
        limite = float(limite)
        observada['desvio_limite_inferior_percentual'] = 100 * (objetivo_real - limite) / limite
    escrever_csv(ANALISE / 'comparison_summary.csv', linhas, COLUNAS)
    return int(len(aceitas) != len(METODOS) - 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true',
                        help='Confere a referência sem executar métodos ou gravar arquivos')
    args = parser.parse_args()
    try:
        if args.dry_run:
            carregar_referencia()
            return 0
        ANALISE.mkdir(parents=True, exist_ok=True)
        with (ANALISE / '.real_schedule.lock').open('a') as trava:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with (ANALISE / 'execucoes.jsonl').open('a', encoding='utf-8', buffering=1) as log:
                try:
                    return executar_comparacao(carregar_referencia(), trava, log)
                except ERROS as erro:
                    log.write(json.dumps(dict(status_execucao='falha', erro=str(erro)),
                                         ensure_ascii=False) + '\n')
                    return 1
    except ERROS:
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
