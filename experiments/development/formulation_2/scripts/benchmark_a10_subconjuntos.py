"""Compara quatro configurações da Formulação 2 sem sobrescrever resultados.

Exemplo: python experiments/development/formulation_2/scripts/benchmark_a10_subconjuntos.py
         --instancias 3 7 --tempo 300 --threads 1 --seed 1
"""

import argparse
import copy
from datetime import datetime
from pathlib import Path
import sys
from time import perf_counter
import traceback
from uuid import uuid4

RAIZ = Path(__file__).resolve().parents[4]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pulp import PULP_CBC_CMD, value
from modeling.formulation_1.optimization import carregar_disciplinas
from modeling.formulation_2.optimization import construir_modelo
from experiments.formulation_2.scripts.benchmark_a9_capacidade import csv_escrever, executar, graficos

CONFIGURACOES = {
    'sem_cortes': (False, False),
    'A9': (True, False),
    'A10': (False, True),
    'A9_A10': (True, True),
}


def medir_relaxacao(periodos, capacidade, subconjuntos, max_cortes):
    disciplinas = carregar_disciplinas(range(1, periodos + 1))
    modelo, _, contagens, construcao = construir_modelo(
        disciplinas, fortalecer_capacidade=capacidade,
        fortalecer_subconjuntos=subconjuntos, max_cortes_subconjuntos=max_cortes)
    relaxado = copy.deepcopy(modelo)
    for variavel in relaxado.variables():
        variavel.cat = 'Continuous'
    inicio = perf_counter()
    status = relaxado.solve(PULP_CBC_CMD(msg=False, threads=1))
    tempo = perf_counter() - inicio
    if status != 1:
        raise RuntimeError(f'PL não resolvido para {periodos} períodos.')
    return dict(periodos=periodos, configuracao=(
        'A9_A10' if capacidade and subconjuntos else
        'A9' if capacidade else 'A10' if subconjuntos else 'sem_cortes'),
        valor_relaxacao=value(relaxado.objective), tempo_relaxacao_s=tempo,
        tempo_construcao_s=construcao, variaveis=len(modelo.variables()),
        restricoes=len(modelo.constraints), cortes_A9=contagens['capacidade_arestas'],
        cortes_A10=contagens['subconjuntos'])



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instancias', type=int, nargs='+', choices=(3, 7), default=[3, 7])
    parser.add_argument('--configuracoes', nargs='+', choices=tuple(CONFIGURACOES),
                        default=list(CONFIGURACOES))
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--threads', type=int, default=1)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--max-cortes', type=int, default=10)
    parser.add_argument('--somente-relaxacoes', action='store_true')
    parser.add_argument('--saida', type=Path,
                        default=RAIZ / 'experiments/development/formulation_2/resultados/novas_execucoes')
    args = parser.parse_args()
    if (args.tempo <= 0 or args.threads <= 0 or args.max_cortes < 0 or
            len(set(args.instancias)) != len(args.instancias) or
            len(set(args.configuracoes)) != len(args.configuracoes)):
        parser.error('Parâmetros numéricos inválidos ou opções repetidas.')
    versao = None
    if not args.somente_relaxacoes:
        try:
            import gurobipy as gp
            with gp.Env(params={'OutputFlag': 0}) as env:
                with gp.Model(env=env) as teste:
                    teste.Params.OutputFlag = 0
                    teste.addVar(vtype=gp.GRB.BINARY)
                    teste.optimize()
                    if teste.Status != gp.GRB.OPTIMAL:
                        raise RuntimeError('Gurobi não resolveu o teste de licença.')
            versao = gp.gurobi.version()
        except Exception as erro:
            raise SystemExit(f'Gurobi indisponível ou licença inválida: {erro}') from erro

    args.saida.mkdir(parents=True, exist_ok=True)
    destino = args.saida / f'a10_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}'
    destino.mkdir(exist_ok=False)
    relaxacoes, metricas = [], []
    try:
        for p in args.instancias:
            for nome in args.configuracoes:
                capacidade, subconjuntos = CONFIGURACOES[nome]
                medida = medir_relaxacao(p, capacidade, subconjuntos, args.max_cortes)
                relaxacoes.append(medida)
                csv_escrever(destino / 'relaxacoes.csv', list(medida), relaxacoes)
                print(f'PL: {p} períodos, {nome}, valor={medida["valor_relaxacao"]:.4f}', flush=True)
                if args.somente_relaxacoes:
                    continue
                pasta = destino / f'P{p}_{nome}'
                pasta.mkdir(exist_ok=False)
                try:
                    resultado = executar(p, capacidade, args, pasta, versao,
                                         subconjuntos=subconjuntos)
                except (Exception, KeyboardInterrupt) as erro:
                    (pasta / 'erro.txt').write_text(traceback.format_exc(), encoding='utf-8')
                    metricas.append(dict(periodos=p, versao=nome, status='erro',
                                         erro=str(erro), pasta=str(pasta)))
                    raise
                resultado['versao'] = nome
                metricas.append(resultado)
                csv_escrever(destino / 'metricas.csv',
                             sorted({k for m in metricas for k in m}), metricas)
                print(f'MIP: {p} períodos, {nome}, incumbente={resultado["incumbent"]}, '
                      f'bound={resultado["best_bound"]}, gap={resultado["gap_percentual"]}',
                      flush=True)
    finally:
        if relaxacoes:
            csv_escrever(destino / 'relaxacoes.csv', list(relaxacoes[0]), relaxacoes)
        if metricas:
            csv_escrever(destino / 'metricas.csv',
                         sorted({k for m in metricas for k in m}), metricas)
            graficos(metricas, destino)
        print(f'Resultados em {destino}', flush=True)


if __name__ == '__main__':
    main()
