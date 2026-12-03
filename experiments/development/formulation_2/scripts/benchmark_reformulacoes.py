"""Benchmark da terceira etapa da Formulação 2 (requer Gurobi licenciado).

Compara, com as mesmas instâncias, threads, seed e limite de tempo:
  agregada_A9A10       linha de base da segunda etapa (A9+A10);
  reduzida_A9A10A11    horários representantes + A11 + quebra de simetria;
  dia_A9A11            reformulação por dia (F2-D) + A9 + A11 + simetria;
  dia_A9A10A11         F2-D + A9 + A10 + A11 + simetria.

Exemplo (curto): python experiments/development/formulation_2/scripts/benchmark_reformulacoes.py \
    --instancias 3 7 --tempo 300 --threads 1 --seed 1
Parâmetros extras do Gurobi: --gurobi-param Symmetry=2 --gurobi-param MIPFocus=3
"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import traceback
from uuid import uuid4

RAIZ = Path(__file__).resolve().parents[4]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pulp import GUROBI
from modeling.formulation_1.optimization import HORAS, carregar_disciplinas
from modeling.formulation_2.optimization import (construir_modelo, construir_modelo_dia,
                                                  inicializar_solucao, inicializar_solucao_dia,
                                                  reduzir_horarios, solucao_dia_para_grade,
                                                  validar_e_exportar)
from experiments.formulation_2.scripts.benchmark_a9_capacidade import (CAMPOS_TEMPO, amostrar,
                                                                callback_gurobi, csv_escrever,
                                                                gap, numero, relaxacao_log)

CONFIGURACOES = ('agregada_A9A10', 'reduzida_A9A10A11', 'dia_A9A11', 'dia_A9A10A11')


def preparar(nome, dados, max_cortes):
    """Retorna (modelo, variaveis, contagens, construcao, warm_start, grade)."""
    reduzidos = reduzir_horarios(HORAS)[0]
    if nome == 'agregada_A9A10':
        m, v, c, t = construir_modelo(dados, fortalecer_capacidade=True,
                                      fortalecer_subconjuntos=True,
                                      max_cortes_subconjuntos=max_cortes)
        return m, v, c, t, inicializar_solucao(dados, v), lambda: v
    if nome == 'reduzida_A9A10A11':
        m, v, c, t = construir_modelo(dados, horas=reduzidos, fortalecer_capacidade=True,
                                      fortalecer_subconjuntos=True,
                                      max_cortes_subconjuntos=max_cortes,
                                      cortes_lider=True, quebrar_simetria=True)
        return (m, v, c, t, inicializar_solucao(dados, v, reduzir=True, normalizar=True),
                lambda: v)
    subconjuntos = nome == 'dia_A9A10A11'
    m, v, c, t = construir_modelo_dia(dados, fortalecer_capacidade=True,
                                      fortalecer_subconjuntos=subconjuntos,
                                      max_cortes_subconjuntos=max_cortes,
                                      cortes_lider=True, quebrar_simetria=True)
    return (m, v, c, t, inicializar_solucao_dia(dados, v, normalizar=True),
            lambda: solucao_dia_para_grade(dados, v))


def executar(periodos, nome, args, pasta, extras):
    from gurobipy import GRB

    dados = carregar_disciplinas(range(1, periodos + 1))
    modelo, variaveis, contagens, construcao, inicial, grade = preparar(
        nome, dados, args.max_cortes)
    linha = dict(periodos=periodos, configuracao=nome, threads=args.threads, seed=args.seed,
                 tempo_limite_s=args.tempo, gurobi_params=json.dumps(extras),
                 warm_start=inicial, variaveis=len(modelo.variables()),
                 restricoes=len(modelo.constraints), cortes_a9=contagens['capacidade_arestas'],
                 cortes_a10=contagens['subconjuntos'], cortes_a11=contagens['cortes_lider'],
                 tempo_construcao_s=construcao, status='erro', pasta=str(pasta))
    eventos = []
    callback, tempos = callback_gurobi(eventos)
    solver = GUROBI(msg=False, timeLimit=args.tempo, logPath=str(pasta / 'gurobi.log'),
                    warmStart=inicial, manageEnv=True, envOptions={'LogToConsole': 0},
                    OutputFlag=1, LogToConsole=0, Threads=args.threads, Seed=args.seed,
                    **extras)
    try:
        modelo.solve(solver, callback=callback)
        r = modelo.solverModel
        incumbent = r.ObjVal if r.SolCount else None
        bound = numero(r.ObjBound)
        eventos.append(dict(tempo_s=r.Runtime, tipo='final', incumbent=incumbent,
                            best_bound=bound, gap_percentual=gap(incumbent, bound),
                            nos=int(r.NodeCount), solucoes=int(r.SolCount)))
        texto = (pasta / 'gurobi.log').read_text(encoding='utf-8', errors='replace')
        nomes = {GRB.OPTIMAL: 'OPTIMAL', GRB.TIME_LIMIT: 'TIME_LIMIT'}
        linha.update(status=nomes.get(r.Status, str(r.Status)), tempo_otimizacao_s=r.Runtime,
                     incumbent=incumbent, best_bound=bound, gap_percentual=gap(incumbent, bound),
                     nos=int(r.NodeCount), relaxacao_inicial=relaxacao_log(texto),
                     bound_raiz=tempos['bound_raiz'],
                     tempo_melhor_incumbent_s=tempos['melhor_incumbent_s'])
        if incumbent is not None:
            validar_e_exportar(pasta, dados, grade(), incumbent)
    finally:
        solver.close()
        csv_escrever(pasta / 'temporal.csv', CAMPOS_TEMPO, eventos)
        csv_escrever(pasta / 'amostras.csv', CAMPOS_TEMPO,
                     amostrar(eventos, linha.get('tempo_otimizacao_s', 0)))
    return linha


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instancias', nargs='+', type=int, default=[3, 7])
    parser.add_argument('--configuracoes', nargs='+', choices=CONFIGURACOES,
                        default=list(CONFIGURACOES))
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--threads', type=int, default=1)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--max-cortes', type=int, default=10)
    parser.add_argument('--gurobi-param', action='append', default=[], metavar='NOME=VALOR')
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/development/formulation_2/resultados/novas_execucoes')
    args = parser.parse_args()
    extras = {}
    for item in args.gurobi_param:
        nome, _, valor = item.partition('=')
        extras[nome] = float(valor) if '.' in valor else int(valor)
    destino = args.saida / f'reformulacoes_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}'
    destino.mkdir(parents=True)
    linhas = []
    for periodos in args.instancias:
        for nome in args.configuracoes:
            pasta = destino / f'P{periodos}_{nome}'
            pasta.mkdir()
            try:
                linha = executar(periodos, nome, args, pasta, extras)
            except Exception:
                (pasta / 'erro.txt').write_text(traceback.format_exc(), encoding='utf-8')
                linha = dict(periodos=periodos, configuracao=nome, status='erro', pasta=str(pasta))
            linhas.append(linha)
            print({k: linha.get(k) for k in ('periodos', 'configuracao', 'status', 'incumbent',
                                             'best_bound', 'gap_percentual', 'nos')}, flush=True)
            campos = list(dict.fromkeys(k for l in linhas for k in l))
            csv_escrever(destino / 'resultados.csv', campos, linhas)
    print(f'Resultados em {destino}')


if __name__ == '__main__':
    main()
