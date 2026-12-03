"""Audita, sem alterar a busca, as vizinhanças de grades H1 e H2 salvas.

Exemplo: python -m experiments.diagnose_local_search --tempo 30 --avaliacoes 20000
    experiments/development/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070
"""

import argparse
from datetime import datetime
from pathlib import Path
import time

from data.load_courses import DIAS, HORAS
from experiments.local_search_results import (
    DIAGNOSTIC_COLUMNS, ITERATION_COLUMNS, acrescentar_csv,
    data_do_identificador, instancia_curta,
)
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, colidem, validar_grade
from heuristics.local_search import (ESTRATEGIAS_SIMPLES, POLITICAS_ACEITACAO,
                                     aplicar_movimento, carregar_solucao,
                                     gerar_movimentos, inverter_movimento,
                                     movimento_viavel)


RAIZ = Path(__file__).resolve().parents[1]
TIPOS = ('relocate', 'swap')
CONTAGENS = ('gerados', 'processados', 'inviaveis', 'viaveis', 'melhores',
             'equivalentes', 'piores', 'carga', 'dia_repetido',
             'horario_invalido', 'choque_referencia')


def motivo_inviabilidade(agenda, movimento, disciplinas):
    """Primeira restrição violada, na mesma ordem de movimento_viavel."""
    afetadas = (movimento.primeira,) if movimento.segunda is None else (
        movimento.primeira, movimento.segunda)
    for codigo, turma in afetadas:
        encontros = agenda[codigo, turma]
        if len(encontros) != disciplinas[codigo]['creditos'] // 2:
            return 'carga'
        if len({dia for dia, _ in encontros}) != len(encontros):
            return 'dia_repetido'
        if any(dia not in DIAS or hora not in HORAS for dia, hora in encontros):
            return 'horario_invalido'
        if turma == 1:
            for (outro, outra_turma), demais in agenda.items():
                if (outro != codigo and outra_turma == 1 and
                        disciplinas[outro]['periodo'] == disciplinas[codigo]['periodo'] and
                        colidem(encontros, demais)):
                    return 'choque_referencia'
    return None


def auditar(pasta, estrategia, *, tempo=30.0, iteracoes=30,
            avaliacoes=20000, politica_aceitacao='melhor_parcial'):
    """Reproduz a seleção determinística e conta todos os desfechos por varredura."""
    agenda, disciplinas, metrica, heuristica = carregar_solucao(pasta)
    configuracao = {
        'selecao': ('diversidade' if metrica['metodo'] == 'H2 - com diversidade'
                    else 'custo' if heuristica == 'H2' else ''),
        'n': metrica.get('candidatos', ''), 'k': metrica.get('k', ''),
    }
    pesos = OrdenacaoDinamica(disciplinas)
    objetivo, _ = avaliar_solucao(agenda, disciplinas, pesos)
    inicio = time.perf_counter()
    linhas = []
    completos = processados = melhorias_aceitas = 0
    parada = None
    melhoria_parcial_aceita = False
    while parada is None:
        if completos >= iteracoes:
            parada = 'limite_iteracoes'
            break
        melhor = None
        melhor_valor = objetivo
        por_tipo = {tipo: {nome: 0 for nome in CONTAGENS} for tipo in TIPOS}
        total_previsto = sum(1 for _ in gerar_movimentos(agenda, estrategia))
        fim_varredura = None
        for movimento in gerar_movimentos(agenda, estrategia):
            tipo = movimento.tipo
            por_tipo[tipo]['gerados'] += 1
            if time.perf_counter() - inicio >= tempo:
                fim_varredura = 'limite_tempo'
                break
            if processados >= avaliacoes:
                fim_varredura = 'limite_avaliacoes'
                break
            processados += 1
            contagem = por_tipo[tipo]
            contagem['processados'] += 1
            vizinha = aplicar_movimento(agenda, movimento)
            motivo = motivo_inviabilidade(vizinha, movimento, disciplinas)
            viavel = movimento_viavel(vizinha, movimento, disciplinas)
            if viavel != (motivo is None):
                raise AssertionError(f'Filtro de viabilidade divergente: {movimento}')
            if motivo is not None:
                contagem['inviaveis'] += 1
                contagem[motivo] += 1
                continue
            if aplicar_movimento(vizinha, inverter_movimento(movimento)) != agenda:
                raise AssertionError(f'Movimento viável não reversível: {movimento}')
            contagem['viaveis'] += 1
            valor, _ = avaliar_solucao(vizinha, disciplinas, pesos)
            if valor < objetivo:
                contagem['melhores'] += 1
            elif valor == objetivo:
                contagem['equivalentes'] += 1
            else:
                contagem['piores'] += 1
            if valor < melhor_valor:
                melhor = vizinha
                melhor_valor = valor
        if fim_varredura is None:
            completos += 1
        for tipo in TIPOS:
            if tipo not in estrategia and estrategia != 'combinada':
                continue
            registro = {**{nome: por_tipo[tipo][nome] for nome in CONTAGENS},
                        'instancia': instancia_curta(metrica['periodos']),
                        'heuristica': heuristica, **configuracao,
                        'id_solucao_inicial': metrica['id_execucao'],
                        'estrategia': estrategia,
                        'politica_aceitacao': politica_aceitacao,
                        'iteracao': completos + int(fim_varredura is not None),
                        'tipo_movimento': tipo, 'objetivo_antes': float(objetivo),
                        'melhor_vizinho': float(melhor_valor),
                        'varredura_completa': int(fim_varredura is None),
                        'total_previsto': total_previsto,
                        'motivo_interrupcao': fim_varredura or ''}
            linhas.append(registro)
        if fim_varredura is not None:
            parada = fim_varredura
            if politica_aceitacao == 'varredura_completa' or melhor is None:
                break
        if melhor is None:
            parada = 'otimo_local'
            break
        validar_grade({'agenda': melhor, 'nao_alocada': None,
                       'objetivo': melhor_valor, 'pesos': pesos}, disciplinas)
        agenda, objetivo = melhor, melhor_valor
        melhorias_aceitas += 1
        if fim_varredura is not None:
            melhoria_parcial_aceita = True
            break
    resumo = {nome: sum(linha[nome] for linha in linhas) for nome in CONTAGENS}
    resumo.update({'instancia': instancia_curta(metrica['periodos']),
                   'heuristica': heuristica, **configuracao,
                   'id_solucao_inicial': metrica['id_execucao'],
                   'estrategia': estrategia,
                   'politica_aceitacao': politica_aceitacao,
                   'objetivo_inicial': float(metrica['objetivo']),
                   'objetivo_final': float(objetivo), 'melhorias_aceitas': melhorias_aceitas,
                   'iteracoes_completas': completos, 'criterio_parada': parada,
                   'varredura_interrompida': int(parada in
                                                ('limite_tempo', 'limite_avaliacoes')),
                   'melhoria_parcial_aceita': int(melhoria_parcial_aceita),
                   'tempo_diagnostico_segundos': time.perf_counter() - inicio,
                   'limite_tempo_s': tempo, 'limite_iteracoes': iteracoes,
                   'limite_avaliacoes': avaliacoes,
                   'varreduras_parciais': sum(not linha['varredura_completa']
                                             for linha in linhas if linha['tipo_movimento'] ==
                                             ('swap' if estrategia == 'swap' else 'relocate'))})
    if resumo['processados'] != resumo['inviaveis'] + resumo['viaveis']:
        raise AssertionError('Contagens de viabilidade inconsistentes.')
    if resumo['viaveis'] != sum(resumo[nome] for nome in ('melhores', 'equivalentes', 'piores')):
        raise AssertionError('Contagens do objetivo inconsistentes.')
    return linhas, resumo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('execucoes', nargs='+', type=Path)
    parser.add_argument('--tempo', type=float, default=30.0)
    parser.add_argument('--iteracoes', type=int, default=30)
    parser.add_argument('--avaliacoes', type=int, default=20000)
    parser.add_argument('--politica-aceitacao', choices=POLITICAS_ACEITACAO,
                        default='melhor_parcial')
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/development/local_search/diagnostics')
    args = parser.parse_args()
    if args.tempo <= 0 or args.iteracoes < 1 or args.avaliacoes < 1:
        parser.error('Limites devem ser positivos.')
    iteracoes = []
    resumos = []
    auditoria = f'{datetime.now():%Y%m%d_%H%M%S_%f}'
    for pasta in args.execucoes:
        for estrategia in ESTRATEGIAS_SIMPLES:
            linhas, resumo = auditar(pasta, estrategia, tempo=args.tempo,
                                    iteracoes=args.iteracoes,
                                    avaliacoes=args.avaliacoes,
                                    politica_aceitacao=args.politica_aceitacao)
            for linha in linhas:
                linha.update({'id_auditoria': auditoria,
                              'data_hora': data_do_identificador(auditoria),
                              'limite_tempo_s': args.tempo,
                              'limite_iteracoes': args.iteracoes,
                              'limite_avaliacoes': args.avaliacoes})
            resumo.update({'id_auditoria': auditoria,
                           'data_hora': data_do_identificador(auditoria)})
            iteracoes.extend(linhas)
            resumos.append(resumo)
            print(f'{resumo["heuristica"]} {resumo["instancia"]} {estrategia}: '
                  f'{resumo["objetivo_inicial"]:.6f} -> {resumo["objetivo_final"]:.6f}; '
                  f'{resumo["viaveis"]}/{resumo["processados"]} viáveis; '
                  f'{resumo["melhores"]} melhoram; {resumo["criterio_parada"]}')
    acrescentar_csv(args.saida / 'diagnostics.csv', resumos, DIAGNOSTIC_COLUMNS,
                    ('id_auditoria', 'id_solucao_inicial', 'estrategia'))
    acrescentar_csv(args.saida / 'iterations.csv', iteracoes, ITERATION_COLUMNS,
                    ('id_auditoria', 'id_solucao_inicial', 'estrategia',
                     'iteracao', 'tipo_movimento'))
    print(f'Diagnóstico: {args.saida / "diagnostics.csv"}')


if __name__ == '__main__':
    main()
