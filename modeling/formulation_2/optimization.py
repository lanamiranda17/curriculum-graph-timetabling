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
from typing import cast

from pulp import (GUROBI, LpBinary, LpMinimize, LpProblem, LpStatusInfeasible,
                  LpStatusOptimal, LpVariable, PULP_CBC_CMD, lpSum)

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from data.load_courses import (DIAS, HORAS, adicionar_argumentos_instancia,
                               carregar_disciplinas, ler_periodos, parametros_instancia, peso_par,
                               quantidade_encontros, raiz_experimento, registrar_instancia)
from modeling.formulation_1.optimization import acompanhar_solver, interpretar_gurobi, interpretar_log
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


def reduzir_horarios(horas):
    """Representantes gulosos e mapa h -> representante (dominância exata).

    O guloso escolhe o menor horário livre r e salta todo h <= r+1. A pré-imagem
    de r é {r, r+1} ∩ H, uma clique; representantes distintos diferem em mais de
    uma hora e não colidem. Ao mover todos os encontros para o representante, um
    par só colide depois se já colidia antes, e choques na grade de referência
    não são criados. Logo existe solução ótima usando só os representantes.
    """
    representantes, mapa, atual = [], {}, None
    for h in sorted(horas):
        if atual is None or h - atual > 1:
            atual = h
            representantes.append(h)
        mapa[h] = atual
    return tuple(representantes), mapa


def separar_subconjunto_violado(disciplinas, codigos, z_relaxado, capacidade, usados):
    """Busca gulosa determinística de um corte A10 violado na solução do PL."""
    encontros = {i: quantidade_encontros(disciplinas[i]) for i in codigos}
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
    if sum(quantidade_encontros(disciplinas[i]) for i in codigos) <= capacidade:
        return 0
    relaxado = copy.deepcopy(modelo)
    variaveis_relaxadas = {v.name: v for v in relaxado.variables()}
    for variavel in variaveis_relaxadas.values():
        variavel.cat = 'Continuous'
    z_relaxado = {(i, j): variaveis_relaxadas[v.name] for (i, j), v in z.items()}
    usados = set()
    solver = PULP_CBC_CMD(msg=False, threads=1)
    for numero in range(max_cortes):
        status = relaxado.solve(solver)
        if status == LpStatusInfeasible:
            break
        if status != LpStatusOptimal:
            raise RuntimeError('Falha ao resolver o PL usado na separação de cortes.')
        subconjunto, _ = separar_subconjunto_violado(
            disciplinas, codigos, z_relaxado, capacidade, usados)
        if subconjunto is None:
            break
        usados.add(frozenset(subconjunto))
        encontros = {i: quantidade_encontros(disciplinas[i]) for i in subconjunto}
        pares = [(i, j) for i, j in combinations(subconjunto, 2) if (i, j) in z]
        excesso = sum(encontros.values()) - capacidade
        nome = f'subconjunto_{numero}'
        modelo += (lpSum(min(encontros[i], encontros[j]) * z[i, j] for i, j in pares)
                   >= excesso, nome)
        relaxado += (lpSum(min(encontros[i], encontros[j]) * z_relaxado[i, j]
                           for i, j in pares) >= excesso, nome)
    return len(usados)


def adicionar_cortes_lider(modelo, disciplinas, z, capacidade, orientacoes=(1, -1)):
    """A11: cortes líder/seguidor para disciplinas de turma única.

    Exige horários disjuntos (cada clique é um único horário). Em cada posição
    (dia, horário) ocupada, a líder é a disciplina de maior chave de período
    (chave = sinal * período); as demais são seguidoras. g_ij conta encontros de
    i que seguem a líder j. Ver a prova em model.md (A11).
    """
    codigos = [i for i in sorted(disciplinas) if disciplinas[i]['turmas'] == 1]
    m = {i: quantidade_encontros(disciplinas[i]) for i in codigos}
    p = {i: disciplinas[i]['periodo'] for i in codigos}
    total = 0
    variaveis = {}
    for sinal in orientacoes:
        chave = {i: sinal * p[i] for i in codigos}
        rotulo = 'gM' if sinal > 0 else 'gm'
        g = {(i, j): LpVariable(f'{rotulo}_{i}_{j}', lowBound=0)
             for i in codigos for j in codigos if chave[i] < chave[j]}
        variaveis[rotulo] = g
        seguidas = {i: [] for i in codigos}
        lideradas = {j: [] for j in codigos}
        for (i, j), var in g.items():
            seguidas[i].append(var)
            lideradas[j].append(var)
            modelo += var <= min(m[i], m[j]) * z[tuple(sorted((i, j)))]
            total += 1
        for i in codigos:
            if seguidas[i]:
                modelo += lpSum(seguidas[i]) <= m[i]
                total += 1
        for j in codigos:
            abaixo = len({p[i] for i in codigos if chave[i] < chave[j]})
            if lideradas[j]:
                modelo += lpSum(lideradas[j]) <= abaixo * (m[j] - lpSum(g[j, k] for k in codigos
                                                                         if (j, k) in g))
                total += 1
        for limiar in sorted(set(chave.values())):
            superior = {i for i in codigos if chave[i] >= limiar}
            excesso = sum(m[i] for i in superior) - capacidade
            if excesso > 0:
                modelo += lpSum(v for (i, _), v in g.items() if i in superior) >= excesso
                total += 1
    return total, variaveis


def adicionar_cortes_capacidade(modelo, disciplinas, z, capacidade, fortalecer_capacidade):
    """A7 (sempre) e A9 (opcional) sobre as disciplinas de turma única."""
    periodos = sorted({d['periodo'] for d in disciplinas.values()})
    unicas = {p: [i for i in sorted(disciplinas) if disciplinas[i]['periodo'] == p
                  and disciplinas[i]['turmas'] == 1] for p in periodos}
    encontros_p = {p: sum(quantidade_encontros(disciplinas[i]) for i in unicas[p]) for p in periodos}
    a7 = a9 = 0
    for tamanho in range(2, len(periodos) + 1):
        for grupo in combinations(periodos, tamanho):
            cursos = [i for p in grupo for i in unicas[p]]
            encontros = {i: quantidade_encontros(disciplinas[i]) for i in cursos}
            excesso = sum(encontros.values()) - capacidade
            if excesso <= 0:
                continue
            pares_grupo = [(i, j) for i, j in combinations(sorted(cursos), 2) if (i, j) in z]
            if not pares_grupo:
                continue
            # A7: só grupos minimamente excedentes.
            if not any(sum(encontros_p[p] for p in sub) > capacidade
                       for sub in combinations(grupo, tamanho - 1)):
                modelo += lpSum(z[i, j] for i, j in pares_grupo) >= 1
                a7 += 1
            if fortalecer_capacidade:
                modelo += lpSum(min(encontros[i], encontros[j]) * z[i, j]
                                for i, j in pares_grupo) >= excesso
                a9 += 1
    return a7, a9


def disciplina_ancora(disciplinas):
    """Disciplina de turma única com mais encontros (desempate pelo código)."""
    candidatas = [i for i in disciplinas if disciplinas[i]['turmas'] == 1]
    if not candidatas:
        return None
    return min(candidatas, key=lambda i: (-quantidade_encontros(disciplinas[i]), i))


def construir_modelo_dia(disciplinas, dias=DIAS, horas=HORAS, fortalecer_capacidade=False,
                         fortalecer_subconjuntos=False, max_cortes_subconjuntos=10,
                         cortes_lider=False, quebrar_simetria=False):
    """F2-D: reformulação por dia, sem identidade de horário (ver model.md, seção 9).

    x_is: i tem encontro no dia s. y_ijs: i e j ocupam o mesmo horário no dia s.
    Cada classe de equivalência de y num dia é um horário; o número de classes é
    contado pelas líderes (disciplina de maior período da classe).
    """
    inicio = time.perf_counter()
    dias = tuple(dias)
    if any(d['turmas'] != 1 for d in disciplinas.values()):
        raise ValueError('A formulação por dia exige uma turma por disciplina.')
    representantes, _ = reduzir_horarios(horas)
    por_dia = len(representantes)
    capacidade = len(dias) * por_dia
    codigos = sorted(disciplinas)
    per = {i: disciplinas[i]['periodo'] for i in codigos}
    m = {i: quantidade_encontros(disciplinas[i]) for i in codigos}
    periodos = sorted(set(per.values()))
    pares = [(i, j) for i, j in combinations(codigos, 2) if per[i] != per[j]]
    modelo = LpProblem('grade_curricular_por_dia', LpMinimize)
    x = {(i, s): LpVariable(f'x_{i}_{s}', cat=LpBinary) for i in codigos for s in dias}
    y = {(i, j, s): LpVariable(f'y_{i}_{j}_{s}', cat=LpBinary) for i, j in pares for s in dias}
    l = {(i, s): LpVariable(f'l_{i}_{s}', lowBound=0, upBound=1) for i in codigos for s in dias}
    z = {(i, j): LpVariable(f'z_{i}_{j}', cat=LpBinary) for i, j in pares}
    modelo += lpSum(float(peso_par(disciplinas, i, j)) * z[i, j] for i, j in pares)
    contagens = dict(encontros=0, vinculo=0, parceiro=0, triangulo=0, lider=0, conflito=0,
                     capacidade=0, capacidade_arestas=0, subconjuntos=0, cortes_lider=0)

    def yy(i, j, s):
        return y[(i, j, s)] if i < j else y[(j, i, s)]

    for i in codigos:
        if m[i] < 1 or m[i] > len(dias):
            raise ValueError(f'Encontros incompatíveis com os dias: {i}')
        modelo += lpSum(x[i, s] for s in dias) == m[i]
        contagens['encontros'] += 1
    for i, j in pares:
        for s in dias:
            modelo += y[i, j, s] <= x[i, s]
            modelo += y[i, j, s] <= x[j, s]
            modelo += y[i, j, s] <= z[i, j]
            contagens['vinculo'] += 2
            contagens['conflito'] += 1
    # Cada encontro divide horário com no máximo uma disciplina de cada outro período.
    for j in codigos:
        for p in periodos:
            outros = [i for i in codigos if per[i] == p]
            if p == per[j] or not outros:
                continue
            for s in dias:
                modelo += lpSum(yy(i, j, s) for i in outros) <= x[j, s]
                contagens['parceiro'] += 1
    # Transitividade nas triplas de três períodos distintos.
    for i, j, k in combinations(codigos, 3):
        if len({per[i], per[j], per[k]}) < 3:
            continue
        for s in dias:
            modelo += yy(i, j, s) + yy(j, k, s) - yy(i, k, s) <= 1
            modelo += yy(i, j, s) + yy(i, k, s) - yy(j, k, s) <= 1
            modelo += yy(i, k, s) + yy(j, k, s) - yy(i, j, s) <= 1
            contagens['triangulo'] += 3
    # No máximo |representantes| horários por dia: conta-se uma líder por classe.
    for s in dias:
        for i in codigos:
            acima = [yy(i, j, s) for j in codigos if per[j] > per[i]]
            modelo += l[i, s] >= x[i, s] - lpSum(acima)
        modelo += lpSum(l[i, s] for i in codigos) <= por_dia
        contagens['lider'] += len(codigos) + 1
    if quebrar_simetria:
        ancora = disciplina_ancora(disciplinas)
        for indice, s in enumerate(dias):
            modelo += x[ancora, s] == int(indice < m[ancora])
    contagens['capacidade'], contagens['capacidade_arestas'] = adicionar_cortes_capacidade(
        modelo, disciplinas, z, capacidade, fortalecer_capacidade)
    if cortes_lider:
        contagens['cortes_lider'], _ = adicionar_cortes_lider(modelo, disciplinas, z, capacidade)
    if fortalecer_subconjuntos:
        contagens['subconjuntos'] = adicionar_cortes_subconjuntos(
            modelo, disciplinas, z, capacidade, max_cortes_subconjuntos)
    return modelo, (x, y, l, z), contagens, time.perf_counter() - inicio


class _Valor:
    """Valor fixo com a interface .value() das variáveis PuLP."""

    def __init__(self, valor):
        self._valor = valor

    def value(self):
        return self._valor


def solucao_dia_para_grade(disciplinas, variaveis, dias=DIAS, horas=HORAS):
    """Converte (x, y) em a[i,1,s,h]: cada classe de y recebe um horário representante."""
    x, y, _, z = variaveis
    representantes, _ = reduzir_horarios(horas)
    a = {}
    for s in dias:
        presentes = sorted(i for i in disciplinas if x[i, s].value() > 0.5)
        pai = {i: i for i in presentes}

        def raiz(i):
            while pai[i] != i:
                pai[i] = pai[pai[i]]
                i = pai[i]
            return i

        for (i, j, dia), var in y.items():
            if dia == s and var.value() > 0.5:
                pai[raiz(i)] = raiz(j)
        classes = sorted({raiz(i) for i in presentes})
        if len(classes) > len(representantes):
            raise ValueError(f'Dia {s} com mais classes que horários disponíveis.')
        horario = {c: representantes[k] for k, c in enumerate(classes)}
        for i in presentes:
            a[i, 1, s, horario[raiz(i)]] = _Valor(1)
    return a, {}, z


def construir_modelo(disciplinas, dias=DIAS, horas=HORAS, fortalecer_capacidade=False,
                     fortalecer_subconjuntos=False, max_cortes_subconjuntos=10,
                     cortes_lider=False, quebrar_simetria=False):
    inicio = time.perf_counter()
    dias, horas = tuple(dias), tuple(horas)
    if not dias or len(set(dias)) != len(dias):
        raise ValueError('Informe dias distintos e não vazios.')
    cliques = cliques_horarios(horas)
    if cortes_lider and any(len(c) > 1 for c in cliques):
        raise ValueError('Cortes líder/seguidor exigem horários reduzidos (disjuntos).')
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
    modelo += lpSum(float(peso_par(disciplinas, i, j)) * z[i, j]
                    for i, j in pares)
    contagens = dict(encontros=0, diario=0, grade=0, combinacao=0, conflito=0,
                     capacidade=0, capacidade_arestas=0, subconjuntos=0, cortes_lider=0,
                     simetria=0)

    for i in codigos:
        encontros = quantidade_encontros(disciplinas[i])
        if encontros < 1 or encontros > len(dias):
            raise ValueError(f'Encontros incompatíveis com os dias: {i}')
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
            if sum(quantidade_encontros(disciplinas[i]) for i in cursos) <= capacidade:
                continue
            # Um subconjunto menor já produz corte mais forte.
            if any(sum(quantidade_encontros(disciplinas[i]) for p in sub for i in unicas[p]) > capacidade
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
                encontros = {i: quantidade_encontros(disciplinas[i]) for i in cursos}
                excesso = sum(encontros.values()) - capacidade
                if excesso <= 0:
                    continue
                pares_grupo = [(i, j) for i, j in combinations(sorted(cursos), 2)
                               if (i, j) in z]
                if pares_grupo:
                    modelo += lpSum(min(encontros[i], encontros[j]) * z[i, j]
                                    for i, j in pares_grupo) >= excesso
                    contagens['capacidade_arestas'] += 1
    if cortes_lider:
        contagens['cortes_lider'], _ = adicionar_cortes_lider(modelo, disciplinas, z, capacidade)
    if quebrar_simetria:
        # Dias são intercambiáveis; com horários disjuntos, os horários de um dia também.
        ancora = disciplina_ancora(disciplinas)
        if ancora is not None:
            encontros = quantidade_encontros(disciplinas[ancora])
            disjuntos = all(len(c) == 1 for c in cliques)
            for indice, s in enumerate(dias):
                no_dia = lpSum(a[ancora, 1, s, h] for h in horas)
                modelo += no_dia == int(indice < encontros)
                if disjuntos and indice < encontros:
                    modelo += a[ancora, 1, s, horas[0]] == 1
            contagens['simetria'] = len(dias)
    if fortalecer_subconjuntos:
        contagens['subconjuntos'] = adicionar_cortes_subconjuntos(
            modelo, disciplinas, z, capacidade, max_cortes_subconjuntos)
    return modelo, (a, q, z), contagens, time.perf_counter() - inicio


def inicializar_solucao(disciplinas, variaveis, dias=DIAS, horas=HORAS, reduzir=False,
                        normalizar=False):
    """Entrega um incumbente viável ao MIP; o solver continua a otimizá-lo.

    Com reduzir=True, a agenda gulosa é construída nos horários completos e
    mapeada para os representantes (nenhuma colisão nova; objetivo não piora).
    Com normalizar=True, dias e horários são permutados para satisfazer a
    quebra de simetria da disciplina âncora.
    """
    agenda = construir_agenda(disciplinas, dias, horas)
    if agenda is None:
        return False
    dias = tuple(dias)
    if reduzir:
        representantes, mapa = reduzir_horarios(horas)
        agenda = {k: [(s, mapa[h]) for s, h in v] for k, v in agenda.items()}
        horas = representantes
    if normalizar:
        agenda = normalizar_agenda(disciplinas, agenda, dias, horas)
    a, q, z = variaveis
    return _aplicar_agenda(disciplinas, agenda, a, q, z)


def inicializar_solucao_dia(disciplinas, variaveis, dias=DIAS, horas=HORAS, normalizar=False):
    """Mesma agenda gulosa, expressa nas variáveis x, y, l, z da formulação por dia."""
    agenda = construir_agenda(disciplinas, dias, horas)
    if agenda is None:
        return False
    representantes, mapa = reduzir_horarios(horas)
    agenda = {k: [(s, mapa[h]) for s, h in v] for k, v in agenda.items()}
    if normalizar:
        agenda = normalizar_agenda(disciplinas, agenda, tuple(dias), representantes)
    x, y, l, z = variaveis
    posicao = {i: dict(agenda[i, 1]) for i in disciplinas}
    for (i, s), var in x.items():
        var.setInitialValue(int(s in posicao[i]))
    for (i, j, s), var in y.items():
        var.setInitialValue(int(s in posicao[i] and posicao[i][s] == posicao[j].get(s)))
    for (i, j), var in z.items():
        var.setInitialValue(int(any(posicao[j].get(s) == h for s, h in posicao[i].items())))
    for (i, s), var in l.items():
        lider = s in posicao[i] and not any(
            disciplinas[j]['periodo'] > disciplinas[i]['periodo'] and posicao[j].get(s) == posicao[i][s]
            for j in disciplinas)
        var.setInitialValue(int(lider))
    return True


def normalizar_agenda(disciplinas, agenda, dias, horas):
    """Permuta dias (e horários, se disjuntos) para a âncora ocupar o início."""
    ancora = disciplina_ancora(disciplinas)
    if ancora is None:
        return agenda
    dias_ancora = sorted(s for s, _ in agenda[ancora, 1])
    ordem = dias_ancora + [s for s in dias if s not in dias_ancora]
    novo_dia = {antigo: dias[k] for k, antigo in enumerate(ordem)}
    horario_ancora = dict(agenda[ancora, 1])
    disjuntos = all(abs(h - k) > 1 for h, k in combinations(sorted(horas), 2))

    def novo_horario(s, h):
        if not disjuntos or s not in horario_ancora:
            return h
        alvo = horas[0]
        if h == horario_ancora[s]:
            return alvo
        return horario_ancora[s] if h == alvo else h

    return {k: [(novo_dia[s], novo_horario(s, h)) for s, h in v] for k, v in agenda.items()}


def construir_agenda(disciplinas, dias=DIAS, horas=HORAS):
    """Agenda gulosa {(i, t): [(s, h), ...]} ou None se a construção falhar."""
    dias, horas = tuple(dias), tuple(sorted(horas))
    agenda = {}
    periodos = sorted({d['periodo'] for d in disciplinas.values()})
    for p in periodos:
        ocupados = {s: [] for s in dias}
        cursos = sorted((i for i in disciplinas if disciplinas[i]['periodo'] == p),
                        key=lambda i: (-quantidade_encontros(disciplinas[i]), i))
        for i in cursos:
            usados = set()
            agenda[i, 1] = []
            for _ in range(quantidade_encontros(disciplinas[i])):
                candidatos = [(len(ocupados[s]), s, h) for s in dias if s not in usados
                              for h in horas if all(abs(h - k) > 1 for k in ocupados[s])]
                if not candidatos:
                    return None
                def custo(candidato):
                    carga, s, h = candidato
                    adicional = 0.0
                    for (j, t), encontros in agenda.items():
                        if t != 1 or j == i or disciplinas[j]['periodo'] == p:
                            continue
                        if any(v == s and abs(k - h) <= 1 for v, k in encontros) and not any(
                                v == dia and abs(k - hora) <= 1
                                for dia, hora in agenda[i, 1] for v, k in encontros):
                            adicional += float(peso_par(disciplinas, i, j))
                    return adicional, carga, s, h

                _, s, h = min(candidatos, key=custo)
                agenda[i, 1].append((s, h))
                ocupados[s].append(h)
                usados.add(s)
    for i, dados in disciplinas.items():
        for t in range(2, dados['turmas'] + 1):
            agenda[i, t] = [(s, horas[0]) for s in dias[:quantidade_encontros(dados)]]
    return agenda


def _aplicar_agenda(disciplinas, agenda, a, q, z):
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


def validar_e_exportar(pasta, disciplinas, variaveis, objetivo, *, dias=None, horas=None):
    """Verifica o incumbente e exporta horários e conflitos calculados."""
    a, q, z = variaveis
    horarios = {(i, t): [] for i, d in disciplinas.items() for t in range(1, d['turmas'] + 1)}
    with (pasta / 'horarios.csv').open('w', encoding='utf-8', newline='') as f:
        escritor = csv.writer(f)
        escritor.writerow(['codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'])
        for (i, t, s, h), var in a.items():
            if var.value() is not None and var.value() > 0.5:
                if (dias is not None and s not in dias) or (horas is not None and h not in horas):
                    raise ValueError(f'Horário fora do calendário: {i}, turma {t}.')
                horarios[i, t].append((s, h))
                escritor.writerow([i, disciplinas[i]['periodo'], t, s + 1, h, int(t == 1)])
    for (i, t), encontros in horarios.items():
        if len(encontros) != quantidade_encontros(disciplinas[i]) or len({s for s, _ in encontros}) != len(encontros):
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
            peso = float(peso_par(disciplinas, i, j))
            efetivos += efetivo
            penalizados += penalizado
            valor_penalizado += peso * penalizado
            escritor.writerow([i, j, penalizado, efetivo, peso])
    if not math.isclose(valor_penalizado, objetivo, abs_tol=1e-5):
        raise ValueError('Objetivo incompatível com os horários exportados.')
    return efetivos, penalizados


def registrar_metricas(saida, metricas):
    """Acrescenta uma execução ao histórico consolidado sem duplicá-la."""
    saida = Path(saida)
    caminho = saida / 'metrics.csv'
    colunas = list(metricas)
    linhas = []
    if caminho.exists():
        with caminho.open(encoding='utf-8-sig', newline='') as f:
            leitor = csv.DictReader(f)
            if not leitor.fieldnames:
                raise ValueError(f'Cabeçalho ausente em {caminho}.')
            colunas = list(leitor.fieldnames) + [c for c in colunas if c not in leitor.fieldnames]
            linhas = list(leitor)
        if any(None in linha for linha in linhas):
            raise ValueError(f'Linha inválida em {caminho}.')
    registro = {coluna: '' if valor is None else str(valor)
                for coluna, valor in metricas.items()}
    for linha in linhas:
        if linha.get('log') == registro['log']:
            if any(linha.get(coluna, '') != registro.get(coluna, '') for coluna in colunas):
                raise ValueError(f'Métricas divergentes para {registro["log"]}.')
            return False
    saida.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                     dir=saida, delete=False) as temporario:
        try:
            escritor = csv.DictWriter(temporario, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerows(linhas)
            escritor.writerow(registro)
            nome_temporario = temporario.name
        except BaseException:
            os.unlink(temporario.name)
            raise
    os.replace(nome_temporario, caminho)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', help='Ex.: 1 2 3 ou 1-2-3. Padrão: todos os períodos agendáveis.')
    adicionar_argumentos_instancia(parser)
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--solver', choices=('cbc', 'gurobi'), default='cbc')
    parser.add_argument('--threads', type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument('--saida', type=Path)
    parser.add_argument('--fortalecer-capacidade', action='store_true',
                        help='adiciona cortes de capacidade por número de colisões')
    parser.add_argument('--fortalecer-subconjuntos', action='store_true',
                        help='separa cortes de colisão para subconjuntos de disciplinas')
    parser.add_argument('--max-cortes-subconjuntos', type=int, default=10)
    parser.add_argument('--formulacao', choices=('agregada', 'dia'), default='agregada',
                        help='agregada: modelo original (a, q, z); dia: reformulação F2-D')
    parser.add_argument('--horarios-reduzidos', action='store_true',
                        help='usa só os horários representantes (dominância exata)')
    parser.add_argument('--cortes-lider', action='store_true',
                        help='adiciona cortes líder/seguidor A11 (exige horários disjuntos)')
    parser.add_argument('--quebrar-simetria', action='store_true',
                        help='fixa dias (e horários, se disjuntos) da disciplina âncora')
    parser.add_argument('--gurobi-param', action='append', default=[], metavar='NOME=VALOR',
                        help='parâmetro extra do Gurobi, por exemplo Symmetry=2')
    args = parser.parse_args()
    if args.tempo <= 0 or args.threads <= 0 or args.max_cortes_subconjuntos < 0:
        parser.error('--tempo e --threads devem ser positivos; máximo de cortes não pode ser negativo')
    try:
        parametros = parametros_instancia(args)
        periodos = ler_periodos(args.periodos)
        raiz_saida = raiz_experimento(args.dados, args.fase)
        args.saida = args.saida or raiz_saida / 'formulation_2'
        disciplinas = carregar_disciplinas(periodos, args.turmas, **parametros)
        args.periodos = periodos or sorted({d['periodo'] for d in disciplinas.values()})
    except (ValueError, OSError) as erro:
        parser.error(str(erro))
    dias, horas = parametros['dias'], parametros['horas']
    opcoes = dict(fortalecer_capacidade=args.fortalecer_capacidade,
                  fortalecer_subconjuntos=args.fortalecer_subconjuntos,
                  max_cortes_subconjuntos=args.max_cortes_subconjuntos,
                  cortes_lider=args.cortes_lider, quebrar_simetria=args.quebrar_simetria)
    try:
        if args.formulacao == 'dia':
            modelo, variaveis, contagens, construcao = construir_modelo_dia(
                disciplinas, dias, horas, **opcoes)
            warm_start = inicializar_solucao_dia(
                disciplinas, variaveis, dias, horas, normalizar=args.quebrar_simetria)
        else:
            horas_modelo = reduzir_horarios(horas)[0] if args.horarios_reduzidos else horas
            modelo, variaveis, contagens, construcao = construir_modelo(
                disciplinas, dias, horas_modelo, **opcoes)
            warm_start = inicializar_solucao(
                disciplinas, variaveis, dias, horas, reduzir=args.horarios_reduzidos,
                normalizar=args.quebrar_simetria)
    except ValueError as erro:
        parser.error(str(erro))
    extras = {}
    for item in args.gurobi_param:
        nome, _, valor = item.partition('=')
        if not nome or not valor:
            parser.error(f'--gurobi-param inválido: {item}')
        extras[nome] = float(valor) if re.fullmatch(r'-?\d*\.\d+(e-?\d+)?', valor) else int(valor)
    args.saida.mkdir(parents=True, exist_ok=True)
    pasta_execucoes = args.saida / 'runs'
    pasta_execucoes.mkdir(exist_ok=True)
    pasta = pasta_execucoes / (f'P{"-".join(map(str, sorted(set(args.periodos))))}_'
                             f'{args.solver}_{datetime.now():%Y%m%d_%H%M%S_%f}')
    pasta.mkdir()
    registrar_instancia(pasta, disciplinas, dias, horas, dados=args.dados,
                        periodos=args.periodos, fase=args.fase, metodo='formulation_2',
                        parametros=dict(opcoes, formulacao=args.formulacao,
                                        horarios_reduzidos=args.horarios_reduzidos,
                                        solver=args.solver, threads=args.threads,
                                        tempo=args.tempo, gurobi_param=extras))
    log = pasta / f'{args.solver}.log'
    if args.solver == 'cbc':
        solver = PULP_CBC_CMD(msg=False, timeLimit=args.tempo, threads=args.threads,
                              warmStart=warm_start,
                              logPath=str(log))
    else:
        solver = GUROBI(msg=False, timeLimit=args.tempo, logPath=str(log),
                        warmStart=warm_start,
                        manageEnv=True, envOptions={'LogToConsole': 0},
                        OutputFlag=1, LogToConsole=0, Threads=args.threads, **extras)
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
            # O PuLP adiciona solverModel ao problema durante a resolução.
            nos = getattr(modelo, 'solverModel').NodeCount
    finally:
        if args.solver == 'gurobi':
            gurobi_solver = cast(GUROBI, solver)
            if getattr(gurobi_solver, 'model', None) is None:
                gurobi_solver.manage_env = False
            else:
                gurobi_solver.close()
    efetivos = penalizados = None
    if objetivo is not None:
        grade = (solucao_dia_para_grade(disciplinas, variaveis, dias, horas) if args.formulacao == 'dia'
                 else variaveis)
        efetivos, penalizados = validar_e_exportar(pasta, disciplinas, grade, objetivo,
                                                  dias=dias, horas=horas)
    metricas = dict(periodos=' '.join(map(str, sorted(set(args.periodos)))),
                    numero_periodos=len(set(args.periodos)), solver=args.solver,
                    threads=args.threads, warm_start=warm_start,
                    fortalecer_capacidade=args.fortalecer_capacidade,
                    fortalecer_subconjuntos=args.fortalecer_subconjuntos,
                    max_cortes_subconjuntos=args.max_cortes_subconjuntos,
                    formulacao=args.formulacao, horarios_reduzidos=args.horarios_reduzidos,
                    cortes_lider=args.cortes_lider, quebrar_simetria=args.quebrar_simetria,
                    gurobi_params=' '.join(args.gurobi_param),
                    restricoes_lider=contagens['cortes_lider'],
                    limite_tempo_s=args.tempo,
                    tempo_construcao_s=construcao, tempo_resolucao_s=resolucao,
                    disciplinas=len(disciplinas), variaveis_a=len(variaveis[0]),
                    variaveis_q=len(variaveis[1]), variaveis_z=len(variaveis[-1]),
                    variaveis_total=len(modelo.variables()), restricoes_total=len(modelo.constraints),
                    restricoes_capacidade=contagens['capacidade'],
                    restricoes_capacidade_arestas=contagens['capacidade_arestas'], status=status,
                    restricoes_subconjuntos=contagens['subconjuntos'],
                    objetivo=objetivo, melhor_limite=limite, gap_percentual=gap,
                    conflitos_efetivos=efetivos, conflitos_penalizados=penalizados,
                    nos=nos, hardware_usado=identificar_hardware(),
                    log=str(log.relative_to(args.saida)))
    registrar_metricas(args.saida, metricas)
    print(f'{status}; objetivo={objetivo}; limite={limite}; gap={gap}; '
          f'variaveis={metricas["variaveis_total"]}; restricoes={metricas["restricoes_total"]}; '
          f'construcao={construcao:.2f}s; resolucao={resolucao:.2f}s; '
          f'metricas={args.saida / "metrics.csv"}; pasta={pasta}')


if __name__ == '__main__':
    main()
