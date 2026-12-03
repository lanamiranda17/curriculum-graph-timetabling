"""F2-B: decomposição de Benders baseada em lógica, resolvida por branch-and-cut.

O objetivo da Formulação 2 depende apenas de z. O mestre tem z binário e
desigualdades válidas em z: A7, A9, A11, cobertura por período e, separados
dinamicamente, A10 e cortes estrela. Cada solução inteira do mestre é
verificada por um subproblema de viabilidade (CP-SAT): existe uma grade, com
horários representantes, em que só colidem pares com z = 1? Se não existir, um
corte "no-good" restrito a um subconjunto inviável de disciplinas é
acrescentado como restrição preguiçosa (lazy). Ao final, o incumbente é
viável (o subproblema o certificou) e o best bound é um limite válido; com gap
zero, a solução é ótima para a Formulação 2. Provas em model.md, seção 10.

Requer gurobipy e ortools. Supõe uma turma por disciplina.

Exemplo: python modeling/formulation_2/benders.py --periodos 7 --tempo 1800
"""

import argparse
import csv
from datetime import datetime
from itertools import combinations
from pathlib import Path
import sys
import time

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pulp import GUROBI, LpBinary, LpMinimize, LpProblem, LpVariable, lpSum
from data.load_courses import DIAS, HORAS, carregar_disciplinas, peso_par, quantidade_encontros
from modeling.formulation_2.optimization import (_Valor, adicionar_cortes_capacidade,
                                                  adicionar_cortes_lider, construir_agenda,
                                                  disciplina_ancora, reduzir_horarios,
                                                  validar_e_exportar)


def chave(i, j):
    return (i, j) if i < j else (j, i)


class Subproblema:
    """Viabilidade de uma grade com colisões permitidas só nos pares dados.

    Modelo CP-SAT por dia, sem identidade de horário (como a F2-D): x_is indica
    encontro de i no dia s; y_ijs, só para pares permitidos, indica que i e j
    dividem horário no dia s. As classes de y num dia são os horários; a líder
    (maior período) de cada classe é contada, no máximo |R| por dia. Isso
    elimina a simetria entre horários do mesmo dia; os dias são fixados pela
    âncora.
    """

    def __init__(self, disciplinas, dias=DIAS, horas=HORAS, tempo=60.0, workers=4):
        self.d = disciplinas
        self.dias = tuple(dias)
        self.horarios = reduzir_horarios(horas)[0]
        self.tempo = tempo
        self.workers = workers
        self.chamadas = 0
        self.indeterminados = 0
        self.segundos = 0.0

    def resolver(self, cursos, permitidos, tempo=None):
        """(True, agenda), (False, None) ou (None, None) se indeterminado."""
        from ortools.sat.python import cp_model

        inicio = time.perf_counter()
        self.chamadas += 1
        cursos = sorted(cursos)
        per = {i: self.d[i]['periodo'] for i in cursos}
        m = {i: quantidade_encontros(self.d[i]) for i in cursos}
        modelo = cp_model.CpModel()
        x = {(i, s): modelo.NewBoolVar(f'x_{i}_{s}') for i in cursos for s in self.dias}
        pares = [(i, j) for i, j in combinations(cursos, 2)
                 if per[i] != per[j] and chave(i, j) in permitidos]
        y = {(i, j, s): modelo.NewBoolVar(f'y_{i}_{j}_{s}') for i, j in pares for s in self.dias}

        def yy(i, j, s):
            return y.get((i, j, s)) if i < j else y.get((j, i, s))

        for i in cursos:
            modelo.Add(sum(x[i, s] for s in self.dias) == m[i])
        for i, j in pares:
            for s in self.dias:
                modelo.AddImplication(y[i, j, s], x[i, s])
                modelo.AddImplication(y[i, j, s], x[j, s])
        vizinhos = {i: [j for j in cursos if j != i and yy(i, j, self.dias[0]) is not None]
                    for i in cursos}
        for s in self.dias:
            for j in cursos:
                # no máximo uma parceira de cada outro período
                por_periodo = {}
                for i in vizinhos[j]:
                    por_periodo.setdefault(per[i], []).append(yy(i, j, s))
                for grupo in por_periodo.values():
                    if len(grupo) > 1:
                        modelo.AddAtMostOne(grupo)
                # transitividade: j ligada a i e k obriga i-k ligadas (ou proíbe)
                for i, k in combinations(vizinhos[j], 2):
                    if per[i] == per[k]:
                        continue
                    ik = yy(i, k, s)
                    if ik is None:
                        modelo.AddBoolOr([yy(i, j, s).Not(), yy(j, k, s).Not()])
                    else:
                        modelo.AddBoolOr([yy(i, j, s).Not(), yy(j, k, s).Not(), ik])
            lideres = []
            for i in cursos:
                acima = [yy(i, j, s) for j in vizinhos[i] if per[j] > per[i]]
                lider = modelo.NewBoolVar(f'l_{i}_{s}')
                modelo.AddBoolOr(acima + [lider, x[i, s].Not()])
                lideres.append(lider)
            modelo.Add(sum(lideres) <= len(self.horarios))
        ancora = disciplina_ancora({i: self.d[i] for i in cursos})
        for k, s in enumerate(self.dias):
            modelo.Add(x[ancora, s] == int(k < m[ancora]))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.tempo if tempo is None else tempo
        solver.parameters.num_workers = self.workers
        status = solver.Solve(modelo)
        self.segundos += time.perf_counter() - inicio
        if status == cp_model.INFEASIBLE:
            return False, None
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            self.indeterminados += 1
            return None, None
        agenda = {i: [] for i in cursos}
        for s in self.dias:
            presentes = [i for i in cursos if solver.Value(x[i, s])]
            pai = {i: i for i in presentes}

            def raiz(i):
                while pai[i] != i:
                    i = pai[i]
                return i

            for i, j in pares:
                if solver.Value(y[i, j, s]):
                    a, b = raiz(i), raiz(j)
                    if a != b:
                        pai[a] = b
            classes = sorted({raiz(i) for i in presentes})
            if len(classes) > len(self.horarios):
                raise RuntimeError('Subproblema devolveu classes demais.')
            horario = {c: self.horarios[k] for k, c in enumerate(classes)}
            for i in presentes:
                agenda[i].append((s, horario[raiz(i)]))
        return True, agenda

    def nucleo_inviavel(self, permitidos, tempo=10.0):
        """Filtro de remoção: retira c só se o resto for PROVADAMENTE inviável."""
        nucleo = sorted(self.d, key=lambda i: (quantidade_encontros(self.d[i]), i))
        for c in list(nucleo):
            resto = [i for i in nucleo if i != c]
            if resto and self.resolver(resto, permitidos, tempo)[0] is False:
                nucleo = resto
        return nucleo


def separar_a10(d, valores, capacidade, maximo=10, tol=1e-6):
    """Busca gulosa de subconjuntos com sum min(m)z < M(U)-B (z fracionário ou inteiro)."""
    m = {i: quantidade_encontros(d[i]) for i in d}
    p = {i: d[i]['periodo'] for i in d}
    achados = {}
    for semente in d:
        U, excesso = [semente], m[semente] - capacidade
        restantes = set(d) - {semente}
        while restantes:
            def ganho(i):
                return m[i] - sum(min(m[i], m[j]) * valores.get(chave(i, j), 0.0)
                                  for j in U if p[i] != p[j])
            proximo = max(restantes, key=lambda i: (ganho(i), i))
            excesso += ganho(proximo)
            U.append(proximo)
            restantes.remove(proximo)
            if excesso > tol:
                achados.setdefault(frozenset(U), excesso)
    return sorted(achados.items(), key=lambda kv: -kv[1])[:maximo]


def separar_estrelas(d, valores, tol=1e-6):
    """Estrelas violadas: sum_{j in S} z_ij - sum_{jk in S} z_jk > m_i (busca gulosa)."""
    m = {i: quantidade_encontros(d[i]) for i in d}
    cortes = []
    for i in d:
        candidatos = sorted((j for j in d if valores.get(chave(i, j), 0.0) > tol),
                            key=lambda j: -valores[chave(i, j)])
        melhor = (m[i] + tol, None)
        for semente in candidatos[:6]:
            S, total = [semente], valores[chave(i, semente)]
            for j in candidatos:
                if j in S:
                    continue
                g = valores[chave(i, j)] - sum(valores.get(chave(j, k), 0.0) for k in S)
                if g > tol:
                    S.append(j)
                    total += g
            if total > melhor[0]:
                melhor = (total, S)
        if melhor[1]:
            cortes.append((i, melhor[1]))
    return cortes


def construir_mestre(d, capacidade):
    codigos = sorted(d)
    per = {i: d[i]['periodo'] for i in codigos}
    m = {i: quantidade_encontros(d[i]) for i in codigos}
    pares = [(i, j) for i, j in combinations(codigos, 2) if per[i] != per[j]]
    mestre = LpProblem('mestre_benders', LpMinimize)
    z = {k: LpVariable(f'z_{k[0]}_{k[1]}', cat=LpBinary) for k in pares}
    pesos = {(i, j): float(peso_par(d, i, j))
             for i, j in pares}
    mestre += lpSum(pesos[k] * z[k] for k in pares)
    adicionar_cortes_capacidade(mestre, d, z, capacidade, True)
    adicionar_cortes_lider(mestre, d, z, capacidade)
    for i in codigos:  # cobertura: estrela com S = disciplinas de um período
        for q in sorted(set(per.values()) - {per[i]}):
            S = [j for j in codigos if per[j] == q]
            if len(S) > m[i]:
                mestre += lpSum(z[chave(i, j)] for j in S) <= m[i]
    return mestre, z, pesos


def resolver(d, dias=DIAS, horas=HORAS, tempo=300.0, threads=1, seed=1, log=None,
             tempo_subproblema=60.0, rodadas_raiz=50, extras=None, workers=4, inicial=None):
    from gurobipy import GRB, quicksum

    if any(v['turmas'] != 1 for v in d.values()):
        raise ValueError('F2-B exige uma turma por disciplina.')
    capacidade = len(tuple(dias)) * len(reduzir_horarios(horas)[0])
    m = {i: quantidade_encontros(d[i]) for i in d}
    mestre, z, pesos = construir_mestre(d, capacidade)
    sub = Subproblema(d, dias, horas, tempo_subproblema, workers)
    estat = dict(lazy_a10=0, lazy_estrela=0, lazy_nogood=0, user_a10=0, user_estrela=0,
                 rodadas_raiz=0, solucoes_aceitas=0)
    aceitas = {}

    # Solução inicial: grade informada (CSV horarios.csv de outra execução) ou
    # agenda gulosa, mapeada para os representantes (nenhuma colisão nova).
    # Ela passa pelo callback como qualquer solução e é certificada.
    if inicial is not None:
        agenda = {}
        with Path(inicial).open(encoding='utf-8') as arquivo:
            for linha in csv.DictReader(arquivo):
                if int(linha['turma']) == 1:
                    agenda.setdefault((linha['codigo_disciplina'], 1), []).append(
                        (int(linha['dia']) - 1, int(linha['hora'])))
        if set(agenda) != {(i, 1) for i in d}:
            raise ValueError('A grade inicial não cobre exatamente as disciplinas da instância.')
    else:
        agenda = construir_agenda(d, dias, horas)
    if agenda is not None:
        _, mapa = reduzir_horarios(horas)
        pos = {i: {s: mapa[h] for s, h in agenda[i, 1]} for i in d}
        for (i, j), var in z.items():
            var.setInitialValue(int(any(pos[j].get(s) == h for s, h in pos[i].items())))

    def termos_a10(U):
        return [(min(m[i], m[j]), z[chave(i, j)]) for i, j in combinations(sorted(U), 2)
                if chave(i, j) in z]

    erros = []

    def callback(modelo, onde):
        # Exceções dentro do callback são ignoradas pelo Gurobi e a solução seria
        # aceita sem certificação: captura-se, interrompe-se e relança-se depois.
        if erros:
            return
        try:
            _callback(modelo, onde)
        except Exception as erro:  # noqa: BLE001
            erros.append(erro)
            modelo.terminate()

    def _callback(modelo, onde):
        if onde == GRB.Callback.MIPSOL:
            variaveis = [z[k].solverVar for k in z]
            valores = dict(zip(z, modelo.cbGetSolution(variaveis)))
            cortou = False
            for U, _ in separar_a10(d, valores, capacidade):
                modelo.cbLazy(quicksum(c * v.solverVar for c, v in termos_a10(U))
                              >= sum(m[i] for i in U) - capacidade)
                estat['lazy_a10'] += 1
                cortou = True
            for i, S in separar_estrelas(d, valores):
                modelo.cbLazy(quicksum(z[chave(i, j)].solverVar for j in S) -
                              quicksum(z[chave(j, k)].solverVar for j, k in combinations(S, 2)
                                       if chave(j, k) in z) <= m[i])
                estat['lazy_estrela'] += 1
                cortou = True
            if cortou:
                return
            permitidos = frozenset(k for k, v in valores.items() if v > 0.5)
            viavel, grade = sub.resolver(list(d), permitidos)
            if viavel is None:
                raise RuntimeError('Subproblema indeterminado; aumente --tempo-subproblema.')
            if viavel:
                aceitas[permitidos] = grade
                estat['solucoes_aceitas'] += 1
                return
            nucleo = sub.nucleo_inviavel(permitidos)
            livres = [z[chave(i, j)].solverVar for i, j in combinations(nucleo, 2)
                      if chave(i, j) in z and chave(i, j) not in permitidos]
            if not livres:
                raise RuntimeError('Núcleo inviável sem pares livres: dados inconsistentes.')
            modelo.cbLazy(quicksum(livres) >= 1)
            estat['lazy_nogood'] += 1
        elif onde == GRB.Callback.MIPNODE:
            if (modelo.cbGet(GRB.Callback.MIPNODE_NODCNT) > 0 or
                    modelo.cbGet(GRB.Callback.MIPNODE_STATUS) != GRB.OPTIMAL or
                    estat['rodadas_raiz'] >= rodadas_raiz):
                return
            estat['rodadas_raiz'] += 1
            variaveis = [z[k].solverVar for k in z]
            valores = dict(zip(z, modelo.cbGetNodeRel(variaveis)))
            for U, _ in separar_a10(d, valores, capacidade):
                modelo.cbCut(quicksum(c * v.solverVar for c, v in termos_a10(U))
                             >= sum(m[i] for i in U) - capacidade)
                estat['user_a10'] += 1
            for i, S in separar_estrelas(d, valores):
                modelo.cbCut(quicksum(z[chave(i, j)].solverVar for j in S) -
                             quicksum(z[chave(j, k)].solverVar for j, k in combinations(S, 2)
                                      if chave(j, k) in z) <= m[i])
                estat['user_estrela'] += 1

    opcoes = dict(msg=False, timeLimit=tempo, warmStart=agenda is not None, manageEnv=True,
                  envOptions={'LogToConsole': 0}, LogToConsole=0, OutputFlag=1,
                  Threads=threads, Seed=seed, LazyConstraints=1, PreCrush=1)
    if log:
        opcoes['logPath'] = str(log)
    opcoes.update(extras or {})
    solver = GUROBI(**opcoes)
    inicio = time.perf_counter()
    try:
        mestre.solve(solver, callback=callback)
        r = mestre.solverModel
        resultado = dict(status=r.Status, incumbente=r.ObjVal if r.SolCount else None,
                         best_bound=r.ObjBound, gap=r.MIPGap * 100 if r.SolCount else None,
                         nos=int(r.NodeCount), tempo_s=time.perf_counter() - inicio)
    finally:
        solver.close()
    if erros:
        raise erros[0]
    grade = None
    if resultado['incumbente'] is not None:
        permitidos = frozenset(k for k, v in z.items() if v.value() > 0.5)
        grade = aceitas.get(permitidos)
        if grade is None:
            viavel, grade = sub.resolver(list(d), permitidos, tempo=10 * tempo_subproblema)
            if viavel is not True:
                raise RuntimeError('Incumbente final não certificado pelo subproblema.')
    resultado.update(estat, subproblemas=sub.chamadas, subproblemas_indeterminados=sub.indeterminados,
                     tempo_subproblemas_s=sub.segundos)
    return resultado, z, grade


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--periodos', nargs='+', type=int, default=list(range(1, 8)))
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--threads', type=int, default=1)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--tempo-subproblema', type=float, default=60)
    parser.add_argument('--rodadas-raiz', type=int, default=50)
    parser.add_argument('--inicial', type=Path,
                        help='horarios.csv de outra execução, usado como solução inicial')
    parser.add_argument('--workers-subproblema', type=int, default=4,
                        help='threads do CP-SAT no subproblema')
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/development/formulation_2/resultados/novas_execucoes')
    args = parser.parse_args()
    periodos = list(range(1, args.periodos[0] + 1)) if len(args.periodos) == 1 else args.periodos
    d = carregar_disciplinas(periodos)
    pasta = args.saida / f'benders_P{len(periodos)}_{datetime.now():%Y%m%d_%H%M%S}'
    pasta.mkdir(parents=True)
    resultado, z, grade = resolver(d, tempo=args.tempo, threads=args.threads, seed=args.seed,
                                   log=pasta / 'gurobi.log',
                                   tempo_subproblema=args.tempo_subproblema,
                                   rodadas_raiz=args.rodadas_raiz,
                                   workers=args.workers_subproblema, inicial=args.inicial)
    if grade is not None:
        a = {(i, 1, s, h): _Valor(1) for i, enc in grade.items() for s, h in enc}
        validar_e_exportar(pasta, d, (a, {}, z), resultado['incumbente'])
    resultado.update(periodos=' '.join(map(str, periodos)), threads=args.threads,
                     seed=args.seed, tempo_limite_s=args.tempo)
    with (pasta / 'resultado.csv').open('w', encoding='utf-8', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=list(resultado))
        escritor.writeheader()
        escritor.writerow(resultado)
    print(resultado)
    print(f'Resultados em {pasta}')


if __name__ == '__main__':
    main()
