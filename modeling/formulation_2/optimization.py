"""Formulação experimental agregada para horários curriculares (PuLP/CBC/Gurobi).

Mantém os pesos e o significado de conflito do modelo original. Como as turmas
de uma mesma disciplina têm parâmetros idênticos, fixa a turma 1 como representante
da grade do período: qualquer solução antiga pode ser renomeada dessa forma.
"""

import argparse
import copy
import csv
from datetime import datetime
from itertools import combinations
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time

from pulp import GUROBI, LpBinary, LpMinimize, LpProblem, LpVariable, PULP_CBC_CMD, lpSum

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from modeling.formulation_1.optimization import (DIAS, HORAS, acompanhar_solver,
                                                   carregar_disciplinas, interpretar_gurobi,
                                                   interpretar_log)
from modeling.hardware import identificar_hardware


def cliques_horarios(horas):
    """Cliques máximas do grafo em que dois inícios colidem se |h-k| <= 1."""
    horas = tuple(horas)
    if not horas or len(set(horas)) != len(horas):
        raise ValueError('Informe horários distintos e não vazios.')
    candidatos = {frozenset((h, k)) for h in horas for k in horas if abs(h-k) <= 1}
    return tuple(tuple(h for h in horas if h in c) for c in candidatos
                 if not any(c < outro for outro in candidatos))


def capacidade_sem_conflitos(dias, horas):
    """Máximo de encontros mutuamente disjuntos no calendário."""
    ultimo = -math.inf
    por_dia = 0
    for h in sorted(horas):
        if h - ultimo > 1:
            por_dia += 1
            ultimo = h
    return len(dias) * por_dia


def separar_subconjunto_violado(disciplinas, codigos, z_relaxado, capacidade, usados):
    """Busca gulosa determinística de um corte A10 violado na solução do PL."""
    encontros = {i: disciplinas[i]['creditos'] // 2 for i in codigos}
    valores = {(i, j): z_relaxado[i, j].value() for i, j in z_relaxado}
    melhor_violacao, melhor_subconjunto = 1e-6, None
    for primeiro in codigos:
        escolhidos = [primeiro]
        restantes = set(codigos) - {primeiro}
        excesso = encontros[primeiro] - capacidade
        while restantes:
            def ganho(i):
                return encontros[i] - sum(
                    min(encontros[i], encontros[j]) * valores[tuple(sorted((i, j)))]
                    for j in escolhidos if disciplinas[i]['periodo'] != disciplinas[j]['periodo'])

            proximo = max(restantes, key=lambda i: (ganho(i), i))
            excesso += ganho(proximo)
            escolhidos.append(proximo)
            restantes.remove(proximo)
            if (sum(encontros[i] for i in escolhidos) > capacidade and
                    frozenset(escolhidos) not in usados and excesso > melhor_violacao):
                melhor_violacao, melhor_subconjunto = excesso, tuple(sorted(escolhidos))
    return melhor_subconjunto, melhor_violacao


def adicionar_cortes_subconjuntos(modelo, disciplinas, z, capacidade, max_cortes):
    """Separa cortes válidos A10 sobre uma cópia contínua do modelo."""
    if max_cortes < 0:
        raise ValueError('max_cortes_subconjuntos não pode ser negativo.')
    if not max_cortes:
        return 0
    from pulp import PULP_CBC_CMD

    codigos = [i for i in sorted(disciplinas) if disciplinas[i]['turmas'] == 1]
    if sum(disciplinas[i]['creditos'] // 2 for i in codigos) <= capacidade:
        return 0
    relaxado = copy.deepcopy(modelo)
    variaveis_relaxadas = {v.name: v for v in relaxado.variables()}
    for variavel in variaveis_relaxadas.values():
        variavel.cat = 'Continuous'
    z_relaxado = {(i, j): variaveis_relaxadas[v.name] for (i, j), v in z.items()}
    usados = set()
    solver = PULP_CBC_CMD(msg=False, threads=1)
    for numero in range(max_cortes):
        if relaxado.solve(solver) != 1:
            raise RuntimeError('Falha ao resolver o PL usado na separação de cortes.')
        subconjunto, _ = separar_subconjunto_violado(
            disciplinas, codigos, z_relaxado, capacidade, usados)
        if subconjunto is None:
            break
        usados.add(frozenset(subconjunto))
        encontros = {i: disciplinas[i]['creditos'] // 2 for i in subconjunto}
        pares = [(i, j) for i, j in combinations(subconjunto, 2) if (i, j) in z]
        excesso = sum(encontros.values()) - capacidade
        nome = f'subconjunto_{numero}'
        modelo += (lpSum(min(encontros[i], encontros[j]) * z[i, j] for i, j in pares)
                   >= excesso, nome)
        relaxado += (lpSum(min(encontros[i], encontros[j]) * z_relaxado[i, j]
                           for i, j in pares) >= excesso, nome)
    return len(usados)


def construir_modelo(disciplinas, dias=DIAS, horas=HORAS, fortalecer_capacidade=False,
                     fortalecer_subconjuntos=False, max_cortes_subconjuntos=10):
    inicio = time.perf_counter()
    dias, horas = tuple(dias), tuple(horas)
    if not dias or len(set(dias)) != len(dias):
        raise ValueError('Informe dias distintos e não vazios.')
    cliques = cliques_horarios(horas)
    codigos = sorted(disciplinas)
    turmas = {i: range(1, disciplinas[i]['turmas'] + 1) for i in codigos}
    periodos = sorted({disciplinas[i]['periodo'] for i in codigos})
    por_periodo = {p: [i for i in codigos if disciplinas[i]['periodo'] == p] for p in periodos}
    pares = [(i, j) for i, j in combinations(codigos, 2)
             if disciplinas[i]['periodo'] != disciplinas[j]['periodo']]
    modelo = LpProblem('grade_curricular_alternativa', LpMinimize)
    a = {(i, t, s, h): LpVariable(f'a_{i}_{t}_{s}_{h}', cat=LpBinary)
         for i in codigos for t in turmas[i] for s in dias for h in horas}
    z = {(i, j): LpVariable(f'z_{i}_{j}', cat=LpBinary) for i, j in pares}
    # Só há escolha de combinação quando pelo menos uma disciplina tem várias turmas.
    q = {(i, j, t, u): LpVariable(f'q_{i}_{j}_{t}_{u}', cat=LpBinary)
         for i, j in pares if len(turmas[i]) * len(turmas[j]) > 1
         for t in turmas[i] for u in turmas[j]}
    modelo += lpSum((1 + disciplinas[i]['criticidade'] + disciplinas[j]['criticidade']) /
                    abs(disciplinas[i]['periodo'] - disciplinas[j]['periodo']) * z[i, j]
                    for i, j in pares)
    contagens = dict(encontros=0, diario=0, grade=0, combinacao=0, conflito=0,
                     capacidade=0, capacidade_arestas=0, subconjuntos=0)

    for i in codigos:
        encontros = disciplinas[i]['creditos'] // 2
        if encontros < 1 or encontros > len(dias):
            raise ValueError(f'Créditos incompatíveis com os dias: {i}')
        for t in turmas[i]:
            modelo += lpSum(a[i, t, s, h] for s in dias for h in horas) == encontros
            contagens['encontros'] += 1
            for s in dias:
                modelo += lpSum(a[i, t, s, h] for h in horas) <= 1
                contagens['diario'] += 1

    # Uma única restrição por período, dia e clique. A turma 1 é representante.
    for p in periodos:
        for s in dias:
            for clique in cliques:
                modelo += lpSum(a[i, 1, s, h] for i in por_periodo[p] for h in clique) <= 1
                contagens['grade'] += 1

    # z=0 exige uma combinação de turmas sem colisão em toda a semana.
    for i, j in pares:
        if len(turmas[i]) * len(turmas[j]) > 1:
            modelo += lpSum(q[i, j, t, u] for t in turmas[i] for u in turmas[j]) == 1
            contagens['combinacao'] += 1
        for t in turmas[i]:
            for u in turmas[j]:
                escolha = q[i, j, t, u] if (i, j, t, u) in q else 1
                for s in dias:
                    for clique in cliques:
                        modelo += (lpSum(a[i, t, s, h] + a[j, u, s, h] for h in clique)
                                   + escolha <= 2 + z[i, j])
                        contagens['conflito'] += 1

    # Corte de capacidade: se um grupo de períodos tem mais encontros que a
    # grade comporta, pelo menos um par entre períodos deve sofrer conflito.
    # Válido apenas para disciplinas de turma única: com várias turmas, q pode
    # escolher turmas diferentes das representantes para cada comparação.
    capacidade = capacidade_sem_conflitos(dias, horas)
    unicas = {p: [i for i in por_periodo[p] if len(turmas[i]) == 1] for p in periodos}
    for tamanho in range(2, len(periodos) + 1):
        for grupo in combinations(periodos, tamanho):
            cursos = [i for p in grupo for i in unicas[p]]
            if sum(disciplinas[i]['creditos'] // 2 for i in cursos) <= capacidade:
                continue
            # Um subconjunto menor já produz corte mais forte.
            if any(sum(disciplinas[i]['creditos'] // 2 for p in sub for i in unicas[p]) > capacidade
                   for sub in combinations(grupo, tamanho - 1)):
                continue
            pares_grupo = [(i, j) for i, j in combinations(sorted(cursos), 2) if (i, j) in z]
            if pares_grupo:
                modelo += lpSum(z[i, j] for i, j in pares_grupo) >= 1
                contagens['capacidade'] += 1

    if fortalecer_capacidade:
        # Para um conjunto de M encontros, são necessárias ao menos M-B
        # colisões entre encontros. Um par (i,j) produz no máximo min(m_i,m_j)
        # colisões, pois cada turma tem no máximo um encontro por dia.
        # Aplicar somente às turmas únicas: seus z representam exatamente a
        # possível colisão das turmas que compõem a grade de referência.
        for tamanho in range(2, len(periodos) + 1):
            for grupo in combinations(periodos, tamanho):
                cursos = [i for p in grupo for i in unicas[p]]
                encontros = {i: disciplinas[i]['creditos'] // 2 for i in cursos}
                excesso = sum(encontros.values()) - capacidade
                if excesso <= 0:
                    continue
                pares_grupo = [(i, j) for i, j in combinations(sorted(cursos), 2)
                               if (i, j) in z]
                if pares_grupo:
                    modelo += lpSum(min(encontros[i], encontros[j]) * z[i, j]
                                    for i, j in pares_grupo) >= excesso
                    contagens['capacidade_arestas'] += 1
    if fortalecer_subconjuntos:
        contagens['subconjuntos'] = adicionar_cortes_subconjuntos(
            modelo, disciplinas, z, capacidade, max_cortes_subconjuntos)
    return modelo, (a, q, z), contagens, time.perf_counter() - inicio


def inicializar_solucao(disciplinas, variaveis, dias=DIAS, horas=HORAS):
    """Entrega um incumbente viável ao MIP; o solver continua a otimizá-lo."""
    a, q, z = variaveis
    dias, horas = tuple(dias), tuple(sorted(horas))
    agenda = {}
    periodos = sorted({d['periodo'] for d in disciplinas.values()})
    for p in periodos:
        ocupados = {s: [] for s in dias}
        cursos = sorted((i for i in disciplinas if disciplinas[i]['periodo'] == p),
                        key=lambda i: (-disciplinas[i]['creditos'], i))
        for i in cursos:
            usados = set()
            agenda[i, 1] = []
            for _ in range(disciplinas[i]['creditos'] // 2):
                candidatos = [(len(ocupados[s]), s, h) for s in dias if s not in usados
                              for h in horas if all(abs(h - k) > 1 for k in ocupados[s])]
                if not candidatos:
                    return False
                def custo(candidato):
                    carga, s, h = candidato
                    adicional = 0.0
                    for (j, t), encontros in agenda.items():
                        if t != 1 or j == i or disciplinas[j]['periodo'] == p:
                            continue
                        if any(v == s and abs(k - h) <= 1 for v, k in encontros) and not any(
                                v == dia and abs(k - hora) <= 1
                                for dia, hora in agenda[i, 1] for v, k in encontros):
                            adicional += (1 + disciplinas[i]['criticidade'] + disciplinas[j]['criticidade']) / abs(
                                p - disciplinas[j]['periodo'])
                    return adicional, carga, s, h

                _, s, h = min(candidatos, key=custo)
                agenda[i, 1].append((s, h))
                ocupados[s].append(h)
                usados.add(s)
    for i, dados in disciplinas.items():
        for t in range(2, dados['turmas'] + 1):
            agenda[i, t] = [(s, horas[0]) for s in dias[:dados['creditos'] // 2]]

    def colidem(i, t, j, u):
        return any(s == v and abs(h - k) <= 1
                   for s, h in agenda[i, t] for v, k in agenda[j, u])

    for (i, t, s, h), var in a.items():
        var.setInitialValue(int((s, h) in agenda[i, t]))
    for (i, j), var in z.items():
        combinacoes = [(t, u) for t in range(1, disciplinas[i]['turmas'] + 1)
                       for u in range(1, disciplinas[j]['turmas'] + 1)]
        escolha = next(((t, u) for t, u in combinacoes if not colidem(i, t, j, u)),
                       combinacoes[0])
        var.setInitialValue(int(colidem(i, escolha[0], j, escolha[1])))
        for t, u in combinacoes:
            if (i, j, t, u) in q:
                q[i, j, t, u].setInitialValue(int((t, u) == escolha))
    return True


def validar_e_exportar(pasta, disciplinas, variaveis, objetivo):
    """Verifica o incumbente e exporta horários e conflitos calculados."""
    a, q, z = variaveis
    horarios = {(i, t): [] for i, d in disciplinas.items() for t in range(1, d['turmas'] + 1)}
    with (pasta / 'horarios.csv').open('w', encoding='utf-8', newline='') as f:
        escritor = csv.writer(f)
        escritor.writerow(['codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'])
        for (i, t, s, h), var in a.items():
            if var.value() is not None and var.value() > 0.5:
                horarios[i, t].append((s, h))
                escritor.writerow([i, disciplinas[i]['periodo'], t, s + 1, h, int(t == 1)])
    for (i, t), encontros in horarios.items():
        if len(encontros) != disciplinas[i]['creditos'] // 2 or len({s for s, _ in encontros}) != len(encontros):
            raise ValueError(f'Horários inválidos para {i}, turma {t}.')

    def colidem(i, t, j, u):
        return any(s == v and abs(h - k) <= 1
                   for s, h in horarios[i, t] for v, k in horarios[j, u])

    for i, j in combinations(sorted(disciplinas), 2):
        if disciplinas[i]['periodo'] == disciplinas[j]['periodo'] and colidem(i, 1, j, 1):
            raise ValueError(f'Conflito na grade de referência: {i}, {j}.')
    efetivos = penalizados = 0
    valor_penalizado = 0.0
    with (pasta / 'conflitos.csv').open('w', encoding='utf-8', newline='') as f:
        escritor = csv.writer(f)
        escritor.writerow(['disciplina_i', 'disciplina_j', 'penalizado_z', 'conflito_efetivo', 'peso'])
        for (i, j), var in z.items():
            efetivo = int(all(colidem(i, t, j, u)
                              for t in range(1, disciplinas[i]['turmas'] + 1)
                              for u in range(1, disciplinas[j]['turmas'] + 1)))
            penalizado = int(var.value() > 0.5)
            if efetivo > penalizado:
                raise ValueError(f'Conflito não penalizado: {i}, {j}.')
            escolhas = [(t, u) for (ii, jj, t, u), escolha in q.items()
                        if (ii, jj) == (i, j) and escolha.value() > 0.5]
            if (i, j, 1, 1) in q and (len(escolhas) != 1 or
                                     (not penalizado and colidem(i, escolhas[0][0], j, escolhas[0][1]))):
                raise ValueError(f'Combinação de turmas inválida: {i}, {j}.')
            peso = (1 + disciplinas[i]['criticidade'] + disciplinas[j]['criticidade']) / abs(
                disciplinas[i]['periodo'] - disciplinas[j]['periodo'])
            efetivos += efetivo
            penalizados += penalizado
            valor_penalizado += peso * penalizado
            escritor.writerow([i, j, penalizado, efetivo, peso])
    if not math.isclose(valor_penalizado, objetivo, abs_tol=1e-5):
        raise ValueError('Objetivo incompatível com os horários exportados.')
    return efetivos, penalizados


def consolidar_metricas(saida, colunas):
    """Reúne as métricas de todas as execuções sem duplicar linhas."""
    saida = Path(saida)
    colunas = list(colunas)
    linhas = []
    for arquivo in sorted((saida / 'runs').glob('*/metricas.csv')):
        with arquivo.open(encoding='utf-8-sig', newline='') as f:
            leitor = csv.DictReader(f)
            if not leitor.fieldnames:
                raise ValueError(f'Cabeçalho ausente em {arquivo}.')
            colunas.extend(c for c in leitor.fieldnames if c not in colunas)
            linhas.extend(leitor)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                     dir=saida, delete=False) as temporario:
        try:
            escritor = csv.DictWriter(temporario, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerows(linhas)
            nome_temporario = temporario.name
        except BaseException:
            os.unlink(temporario.name)
            raise
    os.replace(nome_temporario, saida / 'metrics.csv')
    return len(linhas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', type=int, default=list(range(1, 9)), choices=range(1, 9))
    parser.add_argument('--turmas', help='CSV com codigo_disciplina,quantidade_turmas')
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--solver', choices=('cbc', 'gurobi'), default='cbc')
    parser.add_argument('--threads', type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/formulation_2')
    parser.add_argument('--fortalecer-capacidade', action='store_true',
                        help='adiciona cortes de capacidade por número de colisões')
    parser.add_argument('--fortalecer-subconjuntos', action='store_true',
                        help='separa cortes de colisão para subconjuntos de disciplinas')
    parser.add_argument('--max-cortes-subconjuntos', type=int, default=10)
    args = parser.parse_args()
    if args.tempo <= 0 or args.threads <= 0 or args.max_cortes_subconjuntos < 0:
        parser.error('--tempo e --threads devem ser positivos; máximo de cortes não pode ser negativo')
    disciplinas = carregar_disciplinas(args.periodos, args.turmas)
    modelo, variaveis, contagens, construcao = construir_modelo(
        disciplinas, fortalecer_capacidade=args.fortalecer_capacidade,
        fortalecer_subconjuntos=args.fortalecer_subconjuntos,
        max_cortes_subconjuntos=args.max_cortes_subconjuntos)
    warm_start = inicializar_solucao(disciplinas, variaveis)
    args.saida.mkdir(parents=True, exist_ok=True)
    pasta_execucoes = args.saida / 'runs'
    pasta_execucoes.mkdir(exist_ok=True)
    pasta = pasta_execucoes / (f'P{"-".join(map(str, sorted(set(args.periodos))))}_'
                             f'{args.solver}_{datetime.now():%Y%m%d_%H%M%S_%f}')
    pasta.mkdir()
    log = pasta / f'{args.solver}.log'
    if args.solver == 'cbc':
        solver = PULP_CBC_CMD(msg=False, timeLimit=args.tempo, threads=args.threads,
                              warmStart=warm_start,
                              logPath=str(log))
    else:
        solver = GUROBI(msg=False, timeLimit=args.tempo, logPath=str(log),
                        warmStart=warm_start,
                        manageEnv=True, envOptions={'LogToConsole': 0},
                        OutputFlag=1, LogToConsole=0, Threads=args.threads)
    print('A barra representa o tempo utilizado do limite, não o progresso da otimização.', flush=True)
    inicio = time.perf_counter()
    parar = threading.Event()
    acompanhamento = threading.Thread(target=acompanhar_solver,
                                     args=(inicio, args.tempo, log, parar), daemon=True)
    acompanhamento.start()
    try:
        try:
            modelo.solve(solver)
            resolucao = time.perf_counter() - inicio
        finally:
            parar.set()
            acompanhamento.join()
            if sys.stdout.isatty():
                print('\r\x1b[2K', end='')
        if args.solver == 'cbc':
            texto = log.read_text(encoding='utf-8', errors='replace')
            status, objetivo, limite, gap = interpretar_log(texto, modelo)
            achado = re.search(r'^Enumerated nodes:\s*(\d+)', texto, re.M)
            nos = int(achado.group(1)) if achado else None
        else:
            status, objetivo, limite, gap = interpretar_gurobi(modelo)
            nos = modelo.solverModel.NodeCount
    finally:
        if args.solver == 'gurobi':
            if getattr(solver, 'model', None) is None:
                solver.manage_env = False
            else:
                solver.close()
    efetivos = penalizados = None
    if objetivo is not None:
        efetivos, penalizados = validar_e_exportar(pasta, disciplinas, variaveis, objetivo)
    metricas = dict(periodos=' '.join(map(str, sorted(set(args.periodos)))),
                    numero_periodos=len(set(args.periodos)), solver=args.solver,
                    threads=args.threads, warm_start=warm_start,
                    fortalecer_capacidade=args.fortalecer_capacidade,
                    fortalecer_subconjuntos=args.fortalecer_subconjuntos,
                    max_cortes_subconjuntos=args.max_cortes_subconjuntos,
                    limite_tempo_s=args.tempo,
                    tempo_construcao_s=construcao, tempo_resolucao_s=resolucao,
                    disciplinas=len(disciplinas), variaveis_a=len(variaveis[0]),
                    variaveis_q=len(variaveis[1]), variaveis_z=len(variaveis[2]),
                    variaveis_total=len(modelo.variables()), restricoes_total=len(modelo.constraints),
                    restricoes_capacidade=contagens['capacidade'],
                    restricoes_capacidade_arestas=contagens['capacidade_arestas'], status=status,
                    restricoes_subconjuntos=contagens['subconjuntos'],
                    objetivo=objetivo, melhor_limite=limite, gap_percentual=gap,
                    conflitos_efetivos=efetivos, conflitos_penalizados=penalizados,
                    nos=nos, hardware_usado=identificar_hardware(),
                    log=str(log.relative_to(args.saida)))
    with (pasta / 'metricas.csv').open('w', encoding='utf-8', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=metricas)
        escritor.writeheader()
        escritor.writerow(metricas)
    consolidar_metricas(args.saida, metricas)
    print(f'{status}; objetivo={objetivo}; limite={limite}; gap={gap}; '
          f'variaveis={metricas["variaveis_total"]}; restricoes={metricas["restricoes_total"]}; '
          f'construcao={construcao:.2f}s; resolucao={resolucao:.2f}s; '
          f'metricas={args.saida / "metrics.csv"}; pasta={pasta}')


if __name__ == '__main__':
    main()
