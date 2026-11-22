"""Compara quatro configurações da Formulação 2 sem sobrescrever resultados.

Exemplo: python experiments/formulation_2/benchmark_second_stage.py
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

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pulp import PULP_CBC_CMD, value
from modeling.formulation_1.optimization import carregar_disciplinas
from modeling.formulation_2.optimization import construir_modelo
from experiments.formulation_2.benchmark_capacity_cuts import csv_escrever, executar, graficos

CONFIGURACOES = {
    'original': (False, False),
    'capacidade': (True, False),
    'subconjuntos': (False, True),
    'ambos': (True, True),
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
        'ambos' if capacidade and subconjuntos else
        'capacidade' if capacidade else 'subconjuntos' if subconjuntos else 'original'),
        valor_relaxacao=value(relaxado.objective), tempo_relaxacao_s=tempo,
        tempo_construcao_s=construcao, variaveis=len(modelo.variables()),
        restricoes=len(modelo.constraints), cortes_A9=contagens['capacidade_arestas'],
        cortes_A10=contagens['subconjuntos'])


def relatorio(relaxacoes, metricas, destino, args):
    linhas = ['# Segunda etapa de fortalecimento da Formulação 2', '',
              f'Gurobi, {args.threads} thread(s), seed {args.seed}, limite {args.tempo} s por configuração. '
              'A seleção de A10 usa uma relaxação CBC de uma thread durante a construção. '
              f'Máximo de {args.max_cortes} cortes A10. O valor de relaxação listado abaixo '
              'é do modelo final, após a seleção desses cortes.', '',
              '| Períodos | Configuração | LP | Construção (s) | LP (s) | Variáveis | Restrições | A9 | A10 |',
              '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in relaxacoes:
        linhas.append(f'| {r["periodos"]} | {r["configuracao"]} | '
                      f'{r["valor_relaxacao"]:.4f} | {r["tempo_construcao_s"]:.2f} | '
                      f'{r["tempo_relaxacao_s"]:.2f} | {r["variaveis"]} | '
                      f'{r["restricoes"]} | {r["cortes_A9"]} | {r["cortes_A10"]} |')
    linhas += ['', '## Resolução inteira', '',
              '| Períodos | Configuração | Status | Incumbente | Best bound | Gap (%) | Nós | Otimização (s) | Construção (s) |',
              '|---|---|---|---:|---:|---:|---:|---:|---:|']
    for m in metricas:
        def fmt(chave):
            valor = m.get(chave)
            return '—' if valor is None else f'{valor:.4f}' if isinstance(valor, float) else str(valor)
        linhas.append('| ' + ' | '.join(fmt(k) for k in (
            'periodos', 'versao', 'status', 'incumbent', 'best_bound',
            'gap_percentual', 'nos', 'tempo_otimizacao_s', 'tempo_construcao_s')) + ' |')
    for p in sorted({r['periodos'] for r in relaxacoes}):
        lp = {r['configuracao']: r for r in relaxacoes if r['periodos'] == p}
        mip = {m['versao']: m for m in metricas if m['periodos'] == p}
        if 'capacidade' in lp and 'ambos' in lp:
            linhas += ['', f'### {p} períodos: A9 versus A9 + A10', '',
                      f'LP: {lp["capacidade"]["valor_relaxacao"]:.4f} → '
                      f'{lp["ambos"]["valor_relaxacao"]:.4f} '
                      f'(+{lp["ambos"]["valor_relaxacao"]-lp["capacidade"]["valor_relaxacao"]:.4f}).']
        if 'capacidade' in mip and 'ambos' in mip:
            a, b = mip['capacidade'], mip['ambos']
            if a.get('incumbent') is not None and b.get('incumbent') is not None:
                linhas += [f'Incumbente: {a["incumbent"]:.4f} → {b["incumbent"]:.4f}; '
                          f'best bound: {a["best_bound"]:.4f} → {b["best_bound"]:.4f}; '
                          f'gap: {a["gap_percentual"]:.2f}% → {b["gap_percentual"]:.2f}%. '
                          'Essas diferenças são observações de uma única seed.']
    linhas += ['', '## Interpretação', '',
              'O best bound é limite inferior global do Branch-and-Bound, não uma solução viável. '
              'O LP é o valor da relaxação do modelo construído. O custo total deve somar '
              'construção e otimização; A10 resolve LPs auxiliares durante a construção. '
              'Mais cortes ou um LP mais forte não garantem resolução inteira mais rápida. '
              'Uma única seed e tempos de execução curtos não demonstram superioridade geral.', '']
    (destino / 'relatorio.md').write_text('\n'.join(linhas), encoding='utf-8')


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
                        default=RAIZ / 'experiments/formulation_2/second_stage')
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
    destino = args.saida / f'second_stage_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}'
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
                pasta = destino / f'P1-{p}_{nome}'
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
        relatorio(relaxacoes, metricas, destino, args)
        print(f'Resultados em {destino}', flush=True)


if __name__ == '__main__':
    main()
