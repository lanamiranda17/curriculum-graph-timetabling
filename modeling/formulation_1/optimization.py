"""Otimização de horários curriculares com PuLP, CBC ou Gurobi."""
import argparse
import csv
from datetime import datetime
from itertools import combinations
import math
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time

from pulp import (GUROBI, LpBinary, LpMinimize, LpProblem, LpSolutionIntegerFeasible,
                  LpSolutionOptimal, LpVariable, PULP_CBC_CMD, lpSum, value)

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from modeling.hardware import identificar_hardware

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
    if len(set(horas)) != len(horas):
        raise ValueError('Horários repetidos não são permitidos.')
    modelo = LpProblem('grade_curricular', LpMinimize)
    codigos = sorted(disciplinas)
    turmas = {i: range(1, disciplinas[i]['turmas'] + 1) for i in codigos}
    mesmos = [(i, j) for i, j in combinations(codigos, 2) if disciplinas[i]['periodo'] == disciplinas[j]['periodo']]
    diferentes = [(i, j) for i, j in combinations(codigos, 2) if disciplinas[i]['periodo'] != disciplinas[j]['periodo']]
    # Cliques máximas dos horários de início que se sobrepõem. R2 garante
    # no máximo um encontro por turma e dia; assim, uma clique substitui
    # todas as desigualdades de pares de horários que ela contém.
    cliques = [{h, k} for h in horas for k in horas if abs(h-k) <= 1]
    cliques = tuple(tuple(h for h in horas if h in c) for c in cliques
                    if not any(c < outra for outra in cliques))
    cliques = tuple(dict.fromkeys(cliques))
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
                    for clique in cliques:
                        modelo += (lpSum(a[i, t, s, h] + a[j, u, s, h] for h in clique)
                                   + y[i, t] + y[j, u] <= 3)
                        contagens['R4'] += 1
    # R5 e R6: escolher uma combinação e penalizar se ela apresentar conflito.
    for i, j in diferentes:
        modelo += lpSum(q[i, j, t, u] for t in turmas[i] for u in turmas[j]) == 1
        contagens['R5'] += 1
        for t in turmas[i]:
            for u in turmas[j]:
                for s in dias:
                    for clique in cliques:
                        modelo += (lpSum(a[i, t, s, h] + a[j, u, s, h] for h in clique)
                                   + q[i, j, t, u] <= 2 + z[i, j])
                        contagens['R6'] += 1
    return modelo, (a, y, q, z), contagens, time.perf_counter() - inicio


def calcular_gap_percentual(objetivo, limite):
    """Gap relativo à solução viável, em porcentagem."""
    if objetivo is None or limite is None:
        return None
    objetivo, limite = float(objetivo), float(limite)
    if not math.isfinite(objetivo) or not math.isfinite(limite):
        return None
    if objetivo == 0:
        return 0.0 if limite == 0 else None
    return 100 * (abs(objetivo - limite) / abs(objetivo))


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
    gap = 0.0 if otimo and viavel else calcular_gap_percentual(objetivo, limite)
    return status, objetivo, limite, gap


def interpretar_gurobi(modelo):
    """Consulta diretamente os atributos do modelo gurobipy após a resolução."""
    from gurobipy import GRB

    resultado = modelo.solverModel
    viavel = resultado.SolCount > 0
    objetivo = resultado.ObjVal if viavel else None
    limite = resultado.ObjBound
    if not math.isfinite(limite) or abs(limite) >= GRB.INFINITY:
        limite = None
    if resultado.Status == GRB.OPTIMAL and viavel:
        # Gurobi também usa OPTIMAL quando satisfaz a tolerância de gap padrão.
        status = 'otimo_comprovado' if objetivo == limite else 'otimo_dentro_tolerancia'
    elif viavel:
        status = 'viavel_sem_otimalidade_comprovada'
    elif resultado.Status == GRB.INFEASIBLE:
        status = 'inviavel'
    else:
        status = 'sem_solucao_viavel'
    gap = 0.0 if status == 'otimo_comprovado' else calcular_gap_percentual(objetivo, limite)
    return status, objetivo, limite, gap


def acompanhar_solver(inicio, limite_tempo, log, parar):
    """Atualiza o terminal sem alterar a execução nem a escrita do CBC."""
    terminal = sys.stdout.isatty()
    posicao = 0
    trecho_incompleto = ''
    dados = {}
    dados_exibidos = {}
    numero = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
    while not parar.is_set():
        try:
            with log.open(encoding='utf-8', errors='replace') as f:
                f.seek(posicao)
                trecho = trecho_incompleto + f.read()
                posicao = f.tell()
            linhas = trecho.split('\n')
            trecho_incompleto = linhas.pop()
            for linha in linhas:
                solucao = re.search(r'Cbc00(?:12|16)I Integer solution of (' + numero + r')', linha)
                progresso = re.search(r'Cbc0010I.*,\s*(' + numero + r') best solution, best possible (' + numero + r')', linha)
                limite = re.search(r'^Lower bound:\s*(' + numero + r')', linha)
                if solucao:
                    dados['solução'] = solucao.group(1)
                if progresso:
                    # CBC usa valores sentinela muito grandes enquanto não há incumbente.
                    if abs(float(progresso.group(1))) < 1e40:
                        dados['solução'] = progresso.group(1)
                    if abs(float(progresso.group(2))) < 1e40:
                        dados['limite'] = progresso.group(2)
                if limite:
                    dados['limite'] = limite.group(1)
        except OSError:
            pass  # O arquivo pode ainda não ter sido criado pelo CBC.
        decorrido = time.perf_counter() - inicio
        fracao = min(decorrido / limite_tempo, 1.0)
        preenchido = int(fracao * 20)
        barra = '#' * preenchido + '-' * (20 - preenchido)
        texto = (f'Resolvendo | {decorrido:.1f}s / {limite_tempo:g}s | [{barra}] '
                 f'{fracao * 100:.0f}% do tempo, não da otimização')
        detalhes = ' | '.join(f'{nome}: {valor}' for nome, valor in dados.items())
        gap = calcular_gap_percentual(dados.get('solução'), dados.get('limite'))
        if gap is not None:
            detalhes += f' | gap: {gap:.2f}%'
        if terminal:
            if dados and dados != dados_exibidos:
                print('\r\x1b[2K' + 'CBC: ' + detalhes, flush=True)
                dados_exibidos = dados.copy()
            largura = shutil.get_terminal_size().columns
            print('\r\x1b[2K' + texto[:max(1, largura - 1)], end='', flush=True)
        else:
            print(texto + (' | ' + detalhes if detalhes else ''), flush=True)
        parar.wait(1)


def atualizar_csv_metricas(arquivo, colunas_esperadas):
    """Converte o formato antigo sem perder as linhas existentes."""
    if not arquivo.exists() or not arquivo.stat().st_size:
        return
    with arquivo.open(encoding='utf-8-sig', newline='') as f:
        leitor = csv.DictReader(f)
        colunas = leitor.fieldnames
        if colunas == colunas_esperadas:
            return
        colunas_atuais = ['gap_percentual' if c == 'gap' else c for c in colunas]
        formatos = [colunas_esperadas]
        if colunas_esperadas[-1] == 'solver':
            formatos.append(colunas_esperadas[:-1])
            if len(colunas_esperadas) > 1 and colunas_esperadas[-2] == 'hardware_usado':
                formatos.append(colunas_esperadas[:-2])
        elif colunas_esperadas[-1] == 'hardware_usado':
            formatos.append(colunas_esperadas[:-1])
        if colunas_atuais not in formatos:
            raise ValueError('Cabeçalho de métricas incompatível com o formato esperado.')
        linhas = list(leitor)
    guardar_original = False
    for linha in linhas:
        if 'solver' in colunas_esperadas and 'solver' not in linha:
            linha['solver'] = 'cbc'
        if 'hardware_usado' in colunas_esperadas and 'hardware_usado' not in linha:
            linha['hardware_usado'] = 'não identificado'
        if 'gap' in linha:
            gap_antigo = linha.pop('gap')
            if linha.get('status') == 'otimo_comprovado':
                gap = 0.0
            else:
                gap = calcular_gap_percentual(linha.get('objetivo') or None, linha.get('melhor_limite') or None)
            linha['gap_percentual'] = gap
            if gap_antigo and gap is None:
                guardar_original = True
    if guardar_original:
        # Um gap antigo sem UB ou LB não pode ser convertido com segurança.
        instante = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        shutil.copy2(arquivo, arquivo.with_name(f'{arquivo.stem}_anterior_{instante}.csv'))
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', dir=arquivo.parent, delete=False) as temporario:
        try:
            escritor = csv.DictWriter(temporario, fieldnames=colunas_esperadas)
            escritor.writeheader()
            escritor.writerows(linhas)
            nome_temporario = temporario.name
        except BaseException:
            os.unlink(temporario.name)
            raise
    os.replace(nome_temporario, arquivo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', type=int, default=list(range(1, 9)), choices=range(1, 9))
    parser.add_argument('--turmas', help='CSV com colunas codigo_disciplina,quantidade_turmas')
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--solver', choices=('cbc', 'gurobi'), default='cbc',
                        help='Solver utilizado (padrão: cbc)')
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/formulation_1')
    args = parser.parse_args()
    if args.tempo <= 0:
        parser.error('--tempo deve ser positivo')
    disciplinas = carregar_disciplinas(args.periodos, args.turmas)
    modelo, variaveis, restricoes, construcao = construir_modelo(disciplinas)

    args.saida.mkdir(parents=True, exist_ok=True)
    pasta_execucoes = args.saida / 'runs'
    pasta_execucoes.mkdir(exist_ok=True)
    instante = datetime.now()
    identificador = instante.strftime('%Y%m%d_%H%M%S_%f')
    periodos = '-'.join(f'P{p}' for p in sorted(set(args.periodos)))
    tempo_nome = str(args.tempo).removesuffix('.0')
    nome_pasta = f'{periodos}_{tempo_nome}s_{instante:%Y%m%d_%H%M%S}'
    pasta = pasta_execucoes / nome_pasta
    sufixo = 1
    while True:
        try:
            pasta.mkdir()
            break
        except FileExistsError:
            pasta = pasta_execucoes / f'{nome_pasta}_{sufixo}'
            sufixo += 1
    modelo.writeLP(str(pasta / 'instancia.lp'))
    log = pasta / f'{args.solver}.log'
    if args.solver == 'gurobi':
        try:
            import gurobipy
        except ImportError as erro:
            raise RuntimeError('Gurobi indisponível: instale gurobipy e configure uma licença válida.') from erro
        solver = GUROBI(
            msg=False,
            timeLimit=args.tempo,
            logPath=str(log),
            manageEnv=True,
            envOptions={'LogToConsole': 0},
            OutputFlag=1,
            LogToConsole=0,
            MIPFocus=1,
        )
    else:
        solver = PULP_CBC_CMD(msg=False, timeLimit=args.tempo, logPath=str(log))
    print('A barra representa o tempo utilizado do limite, não o progresso da otimização.', flush=True)
    inicio = time.perf_counter()
    parar = threading.Event()
    acompanhamento = threading.Thread(target=acompanhar_solver, args=(inicio, args.tempo, log, parar), daemon=True)
    acompanhamento.start()
    try:
        modelo.solve(solver)
    except BaseException:
        parar.set()
        acompanhamento.join()
        if args.solver == 'gurobi':
            if solver.model is None:
                solver.manage_env = False
            else:
                solver.close()
        if sys.stdout.isatty():
            print('\r\x1b[2K', end='')
        print(f'Estado: interrompido; status: execução interrompida; tempo: {time.perf_counter() - inicio:.2f}s; objetivo: indisponível; gap: indisponível')
        raise
    resolucao = time.perf_counter() - inicio
    parar.set()
    acompanhamento.join()
    if sys.stdout.isatty():
        print('\r\x1b[2K', end='')
    texto_log = log.read_text(encoding='utf-8', errors='replace')
    if args.solver == 'gurobi':
        from gurobipy import GRB
        status, objetivo, limite, gap = interpretar_gurobi(modelo)
        estado = 'interrompido' if modelo.solverModel.Status in (GRB.TIME_LIMIT, GRB.INTERRUPTED) else 'finalizado'
        solver.close()
    else:
        status, objetivo, limite, gap = interpretar_log(texto_log, modelo)
        estado = 'interrompido' if re.search(r'Result - Stopped', texto_log, re.I) else 'finalizado'
    metricas = dict(id=identificador, periodos=' '.join(map(str, sorted(set(args.periodos)))),
                    turmas=' '.join(f'{i}:{d["turmas"]}' for i, d in disciplinas.items()),
                    limite_tempo_s=args.tempo, tempo_construcao_s=construcao, tempo_resolucao_s=resolucao,
                    disciplinas=len(disciplinas), **{f'variaveis_{n}': len(v) for n, v in zip(('a', 'y', 'q', 'z'), variaveis)},
                    variaveis_total=sum(map(len, variaveis)), **{f'restricoes_{k}': v for k, v in restricoes.items()},
                    restricoes_total=sum(restricoes.values()), status=status, objetivo=objetivo, melhor_limite=limite, gap_percentual=gap,
                    log=str(log.relative_to(args.saida)), hardware_usado=identificar_hardware(), solver=args.solver)
    arquivo = args.saida / 'metrics.csv'
    atualizar_csv_metricas(arquivo, list(metricas))
    with arquivo.open('a', encoding='utf-8', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=metricas.keys())
        if f.tell() == 0:
            escritor.writeheader()
        escritor.writerow(metricas)
    if objetivo is not None:
        a, y, q, z = variaveis
        with (pasta / 'horarios.csv').open('w', encoding='utf-8', newline='') as f:
            escritor = csv.writer(f)
            escritor.writerow(['codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'])
            for (i, t, s, h), var in a.items():
                if var.value() > 0.5:
                    escritor.writerow([i, disciplinas[i]['periodo'], t, s + 1, h, round(y[i, t].value())])
    print(f'Estado: {estado}; status: {status}; tempo: {resolucao:.2f}s; '
          f'objetivo: {objetivo if objetivo is not None else "indisponível"}; '
          f'gap: {f"{gap:.2f}%" if gap is not None else "indisponível"}; métricas: {arquivo}; log: {log}')


if __name__ == '__main__':
    main()
