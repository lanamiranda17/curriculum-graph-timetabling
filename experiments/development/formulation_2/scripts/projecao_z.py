"""Limite inferior da projeção inteira em z (experimento da quarta etapa).

O objetivo da Formulação 2 depende só de z. Este script resolve um problema
mestre com z binário e apenas desigualdades válidas em z:
  A9 (implícito em A10), A11 (líder/seguidor, com g contínuo),
  A10 separado de forma EXATA para z inteiro (MIP auxiliar) e
  cortes estrela (para z inteiro: os vizinhos de i não têm conjunto
  independente maior que m_i).
Repete: resolve o mestre, separa cortes violados, adiciona-os. Quando não há
violação, o valor do mestre é o limite inferior dessas famílias juntas.

Validade dos cortes estrela: se i colide com T, cada vizinho divide um dos
m_i horários de i; vizinhos no mesmo horário colidem entre si (clique), e um
grafo coberto por c cliques tem |T| - |E(T)| <= c. Logo
  sum_{j in S} z_ij - sum_{j<k in S} z_jk <= m_i  para todo S,
sempre que z é o indicador exato de colisão, o que vale em TODA solução
ótima (pesos positivos). A cobertura por período (S = I_q) é o caso sem
arestas. Exige horários disjuntos (redução da seção 9.1 de model.md).

Todo valor ótimo do mestre é um limite inferior VÁLIDO para a Formulação 2:
o mestre é uma relaxação satisfeita por toda solução ótima.
Se o mestre parar por tempo, usa-se o seu best bound, também válido.

Exemplo: python experiments/development/formulation_2/scripts/projecao_z.py --periodos 7 --solver gurobi --tempo-total 1800
"""

import argparse
import csv
from itertools import combinations
from pathlib import Path
import sys
import time

RAIZ = Path(__file__).resolve().parents[4]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pulp import GUROBI, HiGHS, LpMaximize, LpMinimize, LpProblem, LpVariable, lpSum, value
from modeling.formulation_1.optimization import carregar_disciplinas
from modeling.formulation_2.optimization import adicionar_cortes_lider


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--periodos', type=int, default=7)
    parser.add_argument('--solver', choices=('gurobi', 'highs'), default='gurobi')
    parser.add_argument('--threads', type=int, default=1)
    parser.add_argument('--tempo-mestre', type=float, default=300,
                        help='limite por resolução do mestre (s)')
    parser.add_argument('--tempo-total', type=float, default=1800)
    parser.add_argument('--capacidade', type=int, default=25)
    parser.add_argument('--saida', type=Path,
                        default=RAIZ / 'experiments/development/formulation_2/resultados/novas_execucoes' / 'projecao_z.csv')
    args = parser.parse_args()

    def resolver(modelo, limite=None):
        if args.solver == 'gurobi':
            s = GUROBI(msg=False, timeLimit=limite, Threads=args.threads, manageEnv=True,
                       envOptions={'LogToConsole': 0}, LogToConsole=0)
            modelo.solve(s)
            r = modelo.solverModel
            limite_inf = r.ObjBound if modelo.sense == LpMinimize else None
            status = r.Status
            s.close()
            return limite_inf, status
        modelo.solve(HiGHS(msg=False, timeLimit=limite, threads=args.threads))
        return None, None

    d = carregar_disciplinas(range(1, args.periodos + 1))
    if any(v['turmas'] != 1 for v in d.values()):
        raise SystemExit('Este experimento supõe uma turma por disciplina.')
    B = args.capacidade
    m = {i: d[i]['creditos'] // 2 for i in d}
    p = {i: d[i]['periodo'] for i in d}
    C = sorted(d)
    pares = [(i, j) for i, j in combinations(C, 2) if p[i] != p[j]]
    w = {(i, j): (1 + d[i]['criticidade'] + d[j]['criticidade']) / abs(p[i] - p[j])
         for i, j in pares}

    def K(i, j):
        return (min(i, j), max(i, j))

    mestre = LpProblem('mestre_z', LpMinimize)
    z = {k: LpVariable(f'z_{k[0]}_{k[1]}', cat='Binary') for k in pares}
    mestre += lpSum(w[k] * z[k] for k in pares)
    adicionar_cortes_lider(mestre, d, z, B)
    for q in sorted(set(p.values())):  # cobertura: estrela com S = disciplinas de um período
        for i in C:
            S = [j for j in C if p[j] == q and q != p[i]]
            if len(S) > m[i]:
                mestre += lpSum(z[K(i, j)] for j in S) <= m[i]

    def separar_a10(zv):
        sub = LpProblem('a10', LpMaximize)
        u = {i: LpVariable(f'u_{i}', cat='Binary') for i in C}
        e = {k: LpVariable(f'e_{k[0]}_{k[1]}', lowBound=0) for k in pares if zv[k] > 0.5}
        sub += lpSum(m[i] * u[i] for i in C) - lpSum(min(m[i], m[j]) * e[i, j] for i, j in e)
        for i, j in e:
            sub += e[i, j] >= u[i] + u[j] - 1
        resolver(sub)
        return [i for i in C if u[i].value() > 0.5], value(sub.objective) - B

    def separar_estrelas(zv):
        cortes = []
        for i in C:
            N = [j for j in C if K(i, j) in z and zv[K(i, j)] > 0.5]
            if len(N) <= m[i]:
                continue
            sub = LpProblem('estrela', LpMaximize)
            s = {j: LpVariable(f's_{j}', cat='Binary') for j in N}
            sub += lpSum(s.values())
            for j, k in combinations(N, 2):
                if K(j, k) not in z or zv[K(j, k)] < 0.5:
                    sub += s[j] + s[k] <= 1
            resolver(sub)
            if value(sub.objective) > m[i] + 0.5:
                cortes.append((i, [j for j in N if s[j].value() > 0.5]))
        return cortes

    inicio = time.perf_counter()
    linhas = []
    for iteracao in range(10_000):
        restante = args.tempo_total - (time.perf_counter() - inicio)
        if restante <= 1:
            print('Tempo total esgotado.')
            break
        bound, status = resolver(mestre, min(args.tempo_mestre, restante))
        zv = {k: z[k].value() or 0 for k in pares}
        valor = value(mestre.objective)
        U, violacao = separar_a10(zv)
        estrelas = separar_estrelas(zv)
        linha = dict(iteracao=iteracao, mestre=valor, best_bound_mestre=bound,
                     status_mestre=status, violacao_a10=violacao, estrelas=len(estrelas),
                     restricoes=len(mestre.constraints),
                     tempo_s=time.perf_counter() - inicio)
        linhas.append(linha)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in linha.items()},
              flush=True)
        if violacao > 1e-6:
            mestre += (lpSum(min(m[i], m[j]) * z[K(i, j)] for i, j in combinations(U, 2)
                             if K(i, j) in z) >= sum(m[i] for i in U) - B)
        for i, S in estrelas:
            mestre += (lpSum(z[K(i, j)] for j in S) -
                       lpSum(z[K(j, k)] for j, k in combinations(S, 2) if K(j, k) in z) <= m[i])
        if violacao <= 1e-6 and not estrelas:
            print(f'Sem cortes violados: limite da projeção = {valor:.4f}')
            break
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    with args.saida.open('w', encoding='utf-8', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=list(linhas[0]))
        escritor.writeheader()
        escritor.writerows(linhas)
    print(f'Histórico em {args.saida}')


if __name__ == '__main__':
    main()
