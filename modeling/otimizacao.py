"""Otimização de horários curriculares com PuLP e CBC."""
import argparse
import csv
from datetime import datetime
from itertools import combinations
from pathlib import Path
import re
import time

from pulp import (LpBinary, LpMinimize, LpProblem, LpSolutionIntegerFeasible,
                  LpSolutionOptimal, LpVariable, PULP_CBC_CMD, lpSum, value)

RAIZ = Path(__file__).resolve().parents[1]
DIAS = range(5)
HORAS = (7, 8, 9, 10, 13, 14, 15, 16, 17)


def carregar_disciplinas(periodos, arquivo_turmas=None):
    with (RAIZ / 'data/output_files/stats/criticality_courses.csv').open(encoding='utf-8-sig', newline='') as f:
        criticidade = {r['codigo_disciplina']: int(r['criticidade_estrutural']) for r in csv.DictReader(f)}
    turmas = {}
    if arquivo_turmas:
        with open(arquivo_turmas, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                codigo = r['codigo_disciplina'].strip()
                if codigo in turmas:
                    raise ValueError(f'Turma duplicada: {codigo}')
                turmas[codigo] = int(r['quantidade_turmas'])
                if turmas[codigo] < 1:
                    raise ValueError(f'Quantidade de turmas inválida: {codigo}')
    disciplinas = {}
    with (RAIZ / 'data/output_files/courses.csv').open(encoding='utf-8-sig', newline='') as f:
        linhas = list(csv.DictReader(f))
    codigos = {r['course_code'] for r in linhas}
    desconhecidos = set(turmas) - codigos
    if desconhecidos:
        raise ValueError(f'Disciplinas desconhecidas no arquivo de turmas: {sorted(desconhecidos)}')
    for r in linhas:
        codigo = r['course_code']
        if codigo in {'TCC1070', 'TCC1071'} or int(r['recommended_semester']) not in periodos:
            continue
        creditos = int(r['credits'])
        if creditos <= 0 or creditos % 2 or creditos // 2 > len(DIAS):
            raise ValueError(f'Créditos incompatíveis com o modelo: {codigo}')
        if codigo not in criticidade:
            raise ValueError(f'Criticidade ausente: {codigo}')
        disciplinas[codigo] = dict(nome=r['course_name'], periodo=int(r['recommended_semester']),
                                  creditos=creditos, criticidade=criticidade[codigo],
                                  turmas=turmas.get(codigo, 1))
    if not disciplinas:
        raise ValueError('Nenhuma disciplina regular nos períodos escolhidos.')
    return disciplinas


def construir_modelo(disciplinas, dias=DIAS, horas=HORAS):
    inicio = time.perf_counter()
    dias, horas = tuple(dias), tuple(horas)
    modelo = LpProblem('grade_curricular', LpMinimize)
    codigos = sorted(disciplinas)
    turmas = {i: range(1, disciplinas[i]['turmas'] + 1) for i in codigos}
    mesmos = [(i, j) for i, j in combinations(codigos, 2) if disciplinas[i]['periodo'] == disciplinas[j]['periodo']]
    diferentes = [(i, j) for i, j in combinations(codigos, 2) if disciplinas[i]['periodo'] != disciplinas[j]['periodo']]
    sobreposicoes = [(h, k) for h in horas for k in horas if abs(h-k) <= 1]
    a = {(i, t, s, h): LpVariable(f'a_{i}_{t}_{s}_{h}', cat=LpBinary)
         for i in codigos for t in turmas[i] for s in dias for h in horas}
    y = {(i, t): LpVariable(f'y_{i}_{t}', cat=LpBinary) for i in codigos for t in turmas[i]}
    q = {(i, j, t, u): LpVariable(f'q_{i}_{j}_{t}_{u}', cat=LpBinary)
         for i, j in diferentes for t in turmas[i] for u in turmas[j]}
    z = {(i, j): LpVariable(f'z_{i}_{j}', cat=LpBinary) for i, j in diferentes}
    modelo += lpSum((1 + disciplinas[i]['criticidade'] + disciplinas[j]['criticidade']) /
                    abs(disciplinas[i]['periodo'] - disciplinas[j]['periodo']) * z[i, j]
                    for i, j in diferentes)
    contagens = dict.fromkeys(('R1', 'R2', 'R3', 'R4', 'R5', 'R6'), 0)
    # R1 e R2: encontros semanais e limite diário por turma.
    for i in codigos:
        for t in turmas[i]:
            modelo += lpSum(a[i, t, s, h] for s in dias for h in horas) == disciplinas[i]['creditos'] // 2
            contagens['R1'] += 1
            for s in dias:
                modelo += lpSum(a[i, t, s, h] for h in horas) <= 1
                contagens['R2'] += 1
        # R3: uma turma por disciplina na grade de referência.
        modelo += lpSum(y[i, t] for t in turmas[i]) == 1
        contagens['R3'] += 1
    # R4: turmas representativas do mesmo período não se sobrepõem.
    for i, j in mesmos:
        for t in turmas[i]:
            for u in turmas[j]:
                for s in dias:
                    for h, k in sobreposicoes:
                        modelo += a[i, t, s, h] + a[j, u, s, k] + y[i, t] + y[j, u] <= 3
                        contagens['R4'] += 1
    # R5 e R6: escolher uma combinação e penalizar se ela apresentar conflito.
    for i, j in diferentes:
        modelo += lpSum(q[i, j, t, u] for t in turmas[i] for u in turmas[j]) == 1
        contagens['R5'] += 1
        for t in turmas[i]:
            for u in turmas[j]:
                for s in dias:
                    for h, k in sobreposicoes:
                        modelo += a[i, t, s, h] + a[j, u, s, k] + q[i, j, t, u] <= 2 + z[i, j]
                        contagens['R6'] += 1
    return modelo, (a, y, q, z), contagens, time.perf_counter() - inicio


def interpretar_log(log, modelo):
    # PuLP pode rotular como ótimo um incumbente obtido ao atingir o tempo.
    otimo = bool(re.search(r'^Result - Optimal solution found\s*$', log, re.M))
    viavel = modelo.sol_status in (LpSolutionOptimal, LpSolutionIntegerFeasible)
    if otimo and viavel:
        status = 'otimo_comprovado'
    elif viavel:
        status = 'viavel_sem_otimalidade_comprovada'
    elif 'infeasible' in log.lower():
        status = 'inviavel' if re.search(r'(problem is infeasible|result - problem proven infeasible)', log, re.I) else 'sem_solucao_viavel'
    else:
        status = 'sem_solucao_viavel'
    def numero(rotulo):
        m = re.search(r'^' + rotulo + r':\s*([-+\d.eE]+)', log, re.M | re.I)
        return float(m.group(1)) if m else None
    limite = numero('Lower bound')
    objetivo = value(modelo.objective) if viavel else None
    if viavel and objetivo is None:  # objetivo constante zero, sem pares entre períodos
        objetivo = 0.0
    if otimo and viavel:
        limite = objetivo
    gap = numero('Gap')
    if otimo and viavel:
        gap = 0.0
    return status, objetivo, limite, gap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', type=int, default=list(range(1, 9)), choices=range(1, 9))
    parser.add_argument('--turmas', help='CSV com colunas codigo_disciplina,quantidade_turmas')
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--saida', type=Path, default=RAIZ / 'resultados')
    args = parser.parse_args()
    if args.tempo <= 0:
        parser.error('--tempo deve ser positivo')
    disciplinas = carregar_disciplinas(args.periodos, args.turmas)
    modelo, variaveis, restricoes, construcao = construir_modelo(disciplinas)

    identificador = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    modelo.writeLP(str(args.saida / f'instancia_{identificador}.lp'))

    args.saida.mkdir(parents=True, exist_ok=True)
    identificador = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    log = args.saida / f'cbc_{identificador}.log'
    inicio = time.perf_counter()
    modelo.solve(PULP_CBC_CMD(msg=False, timeLimit=args.tempo, logPath=str(log)))
    resolucao = time.perf_counter() - inicio
    status, objetivo, limite, gap = interpretar_log(log.read_text(encoding='utf-8', errors='replace'), modelo)
    metricas = dict(id=identificador, periodos=' '.join(map(str, sorted(set(args.periodos)))),
                    turmas=' '.join(f'{i}:{d["turmas"]}' for i, d in disciplinas.items()),
                    limite_tempo_s=args.tempo, tempo_construcao_s=construcao, tempo_resolucao_s=resolucao,
                    disciplinas=len(disciplinas), **{f'variaveis_{n}': len(v) for n, v in zip(('a', 'y', 'q', 'z'), variaveis)},
                    variaveis_total=sum(map(len, variaveis)), **{f'restricoes_{k}': v for k, v in restricoes.items()},
                    restricoes_total=sum(restricoes.values()), status=status, objetivo=objetivo, melhor_limite=limite, gap=gap, log=log.name)
    arquivo = args.saida / 'metricas.csv'
    with arquivo.open('a', encoding='utf-8', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=metricas.keys())
        if f.tell() == 0:
            escritor.writeheader()
        escritor.writerow(metricas)
    if objetivo is not None:
        a, y, q, z = variaveis
        with (args.saida / f'horarios_{identificador}.csv').open('w', encoding='utf-8', newline='') as f:
            escritor = csv.writer(f)
            escritor.writerow(['codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'])
            for (i, t, s, h), var in a.items():
                if var.value() > 0.5:
                    escritor.writerow([i, disciplinas[i]['periodo'], t, s + 1, h, round(y[i, t].value())])
    print(f'Status: {status}; objetivo: {objetivo}; métricas: {arquivo}; log: {log}')


if __name__ == '__main__':
    main()
