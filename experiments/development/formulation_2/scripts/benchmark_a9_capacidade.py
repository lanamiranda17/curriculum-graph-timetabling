"""Benchmark controlado dos cortes A9 da Formulação 2 (requer Gurobi).

Exemplo: python experiments/development/formulation_2/scripts/benchmark_a9_capacidade.py
         --instancias 3 7 --tempo 300 --threads 1 --seed 1
"""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import traceback
from uuid import uuid4

RAIZ = Path(__file__).resolve().parents[4]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pulp import GUROBI, LpInteger
from modeling.formulation_1.optimization import carregar_disciplinas
from modeling.formulation_2.optimization import construir_modelo, inicializar_solucao, validar_e_exportar

PONTOS = (0, 10, 30, 60, 120, 180, 240, 300)
CAMPOS_TEMPO = ('tempo_s', 'tipo', 'incumbent', 'best_bound', 'gap_percentual', 'nos', 'solucoes')


def numero(valor):
    return valor if valor is not None and math.isfinite(valor) and abs(valor) < 1e99 else None


def gap(incumbent, bound):
    if incumbent is None or bound is None:
        return None
    if abs(incumbent) < 1e-9:
        return 0.0 if abs(bound) < 1e-9 else None
    return max(0.0, 100 * (incumbent - bound) / abs(incumbent))


def csv_escrever(caminho, campos, linhas):
    with caminho.open('w', encoding='utf-8', newline='') as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(linhas)


def amostrar(eventos, duracao, pontos=PONTOS):
    """Mantém o último estado observado; nunca preenche após o término."""
    linhas = []
    for ponto in pontos:
        if ponto > duracao + 1e-6:
            linhas.append(dict(tempo_s=ponto, tipo='fora_da_execucao'))
            continue
        anteriores = [evento for evento in eventos if evento['tempo_s'] <= ponto + 1e-9]
        estado = anteriores[-1] if anteriores else {}
        linhas.append(dict(tempo_s=ponto, tipo='amostra',
                           incumbent=estado.get('incumbent'),
                           best_bound=estado.get('best_bound'),
                           gap_percentual=gap(estado.get('incumbent'), estado.get('best_bound')),
                           nos=estado.get('nos'), solucoes=estado.get('solucoes')))
    return linhas


def callback_gurobi(eventos):
    """Registra mudanças reais de incumbente/bound e progresso de nós."""
    from gurobipy import GRB

    estado = dict(incumbent=None, best_bound=None, nos=0, solucoes=0)
    tempos = dict(primeiro_incumbent_s=None, melhor_incumbent_s=None,
                  raiz_s=None, bound_raiz=None)

    def callback(modelo, where):
        if where not in (GRB.Callback.MIP, GRB.Callback.MIPSOL):
            return
        tempo = modelo.cbGet(GRB.Callback.RUNTIME)
        if where == GRB.Callback.MIPSOL:
            candidato = numero(modelo.cbGet(GRB.Callback.MIPSOL_OBJ))
            # MIPSOL_SOLCNT ainda não inclui a solução deste próprio evento.
            solucoes = int(modelo.cbGet(GRB.Callback.MIPSOL_SOLCNT)) + 1
            if candidato is not None and (estado['incumbent'] is None or
                                          candidato < estado['incumbent'] - 1e-7):
                estado['incumbent'] = candidato
                if tempos['primeiro_incumbent_s'] is None:
                    tempos['primeiro_incumbent_s'] = tempo
                tempos['melhor_incumbent_s'] = tempo
                estado['solucoes'] = max(estado['solucoes'], solucoes)
                eventos.append(dict(tempo_s=tempo, tipo='incumbent', **estado,
                                    gap_percentual=gap(estado['incumbent'], estado['best_bound'])))
            return

        incumbent = numero(modelo.cbGet(GRB.Callback.MIP_OBJBST))
        bound = numero(modelo.cbGet(GRB.Callback.MIP_OBJBND))
        nos = int(modelo.cbGet(GRB.Callback.MIP_NODCNT))
        solucoes = int(modelo.cbGet(GRB.Callback.MIP_SOLCNT))
        if nos > 0 and tempos['raiz_s'] is None:
            tempos['raiz_s'] = tempo
            tempos['bound_raiz'] = estado['best_bound']
        mudou = False
        if incumbent is not None and (estado['incumbent'] is None or
                                      incumbent < estado['incumbent'] - 1e-7):
            estado['incumbent'] = incumbent
            if tempos['primeiro_incumbent_s'] is None:
                tempos['primeiro_incumbent_s'] = tempo
            tempos['melhor_incumbent_s'] = tempo
            mudou = True
        if bound is not None and (estado['best_bound'] is None or
                                  bound > estado['best_bound'] + 1e-7):
            estado['best_bound'] = bound
            mudou = True
        if nos > estado['nos']:
            estado['nos'] = nos
            # Registrar nós em intervalos curtos; os valores finais são exatos.
            if not eventos or tempo - eventos[-1]['tempo_s'] >= 1:
                mudou = True
        estado['solucoes'] = max(estado['solucoes'], solucoes)
        if mudou:
            eventos.append(dict(tempo_s=tempo, tipo='progresso', **estado,
                                gap_percentual=gap(estado['incumbent'], estado['best_bound'])))

    return callback, tempos


def relaxacao_log(texto):
    achado = re.search(r'Root relaxation: objective\s+([\d.eE+-]+)', texto)
    return float(achado.group(1)) if achado else None


def unidades_trabalho_log(texto):
    achado = re.search(r'^Explored .*?\(([\d.eE+-]+) work units\)', texto, re.M)
    return float(achado.group(1)) if achado else None


def executar(periodos, forte, args, pasta, versao, subconjuntos=False):
    from gurobipy import GRB

    dados = carregar_disciplinas(range(1, periodos + 1))
    hash_dados = hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()
    modelo, variaveis, contagens, construcao = construir_modelo(
        dados, fortalecer_capacidade=forte, fortalecer_subconjuntos=subconjuntos,
        max_cortes_subconjuntos=getattr(args, 'max_cortes', 10))
    if bool(contagens['capacidade_arestas']) != forte:
        raise RuntimeError('Ativação dos cortes diferente da configuração solicitada.')
    hash_objetivo = hashlib.sha256(json.dumps(
        sorted((v.name, coef) for v, coef in modelo.objective.items())).encode()).hexdigest()
    inicial = inicializar_solucao(dados, variaveis)
    total_binarias = sum(v.cat == LpInteger and v.lowBound == 0 and v.upBound == 1
                         for v in modelo.variables())
    if subconjuntos:
        nome_versao = 'A9_A10' if forte else 'A10'
    else:
        nome_versao = 'A9' if forte else 'sem_cortes'
    linha = dict(periodos=periodos, versao=nome_versao,
                 solver='Gurobi', gurobi_versao='.'.join(map(str, versao)),
                 threads=args.threads, seed=args.seed, tempo_limite_s=args.tempo,
                 mip_gap_parametro='default', tolerancias='default',
                 warm_start=inicial, hash_dados=hash_dados,
                 hash_objetivo=hash_objetivo,
                 disciplinas=len(dados), variaveis=len(modelo.variables()),
                 variaveis_binarias=total_binarias, restricoes=len(modelo.constraints),
                 cortes_adicionados=contagens['capacidade_arestas'],
                 cortes_subconjuntos=contagens['subconjuntos'],
                 tempo_construcao_s=construcao, status='erro', pasta=str(pasta))
    (pasta / 'configuracao.json').write_text(
        json.dumps(linha, ensure_ascii=False, indent=2), encoding='utf-8')
    eventos = []
    callback, tempos = callback_gurobi(eventos)
    solver = GUROBI(msg=False, timeLimit=args.tempo, logPath=str(pasta / 'gurobi.log'),
                    warmStart=inicial, manageEnv=True, envOptions={'LogToConsole': 0},
                    OutputFlag=1, LogToConsole=0, Threads=args.threads, Seed=args.seed)
    try:
        modelo.solve(solver, callback=callback)
        resultado = modelo.solverModel
        duracao = resultado.Runtime
        incumbent = resultado.ObjVal if resultado.SolCount else None
        bound = numero(resultado.ObjBound)
        solucoes_encontradas = max((e['solucoes'] for e in eventos), default=0)
        eventos.append(dict(tempo_s=duracao, tipo='final', incumbent=incumbent,
                            best_bound=bound, gap_percentual=gap(incumbent, bound),
                            nos=int(resultado.NodeCount), solucoes=solucoes_encontradas))
        texto_log = (pasta / 'gurobi.log').read_text(encoding='utf-8', errors='replace')
        nomes_status = {GRB.OPTIMAL: 'OPTIMAL', GRB.TIME_LIMIT: 'TIME_LIMIT',
                        GRB.INFEASIBLE: 'INFEASIBLE', GRB.INTERRUPTED: 'INTERRUPTED',
                        GRB.INF_OR_UNBD: 'INF_OR_UNBD'}
        linha.update(status=nomes_status.get(resultado.Status, str(resultado.Status)),
                     tempo_otimizacao_s=duracao, incumbent=incumbent, best_bound=bound,
                     gap_percentual=gap(incumbent, bound), nos=int(resultado.NodeCount),
                     solucoes=solucoes_encontradas, solucoes_armazenadas=int(resultado.SolCount),
                     tempo_primeiro_incumbent_s=tempos['primeiro_incumbent_s'],
                     tempo_melhor_incumbent_s=tempos['melhor_incumbent_s'],
                     tempo_raiz_s=tempos['raiz_s'], bound_raiz=tempos['bound_raiz'],
                     relaxacao_inicial=relaxacao_log(texto_log),
                     unidades_trabalho=unidades_trabalho_log(texto_log),
                     iteracoes_simplex=resultado.IterCount,
                     segundos_por_no=duracao / resultado.NodeCount if resultado.NodeCount else None,
                     iteracoes_por_no=resultado.IterCount / resultado.NodeCount
                     if resultado.NodeCount else None)
        if incumbent is not None:
            validar_e_exportar(pasta, dados, variaveis, incumbent)
    finally:
        solver.close()
        csv_escrever(pasta / 'temporal.csv', CAMPOS_TEMPO, eventos)
        csv_escrever(pasta / 'amostras.csv', CAMPOS_TEMPO,
                     amostrar(eventos, linha.get('tempo_otimizacao_s', 0)))
    return linha


def graficos(linhas, destino):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    for periodos in sorted({int(linha['periodos']) for linha in linhas}):
        pares = [linha for linha in linhas if int(linha['periodos']) == periodos
                 and linha.get('tempo_otimizacao_s') is not None]
        if not pares:
            continue
        for campo, titulo in (('best_bound', 'Limite inferior global'),
                              ('gap_percentual', 'Gap (%)')):
            figura, eixo = plt.subplots(figsize=(8, 4.5))
            for linha in pares:
                with (Path(linha['pasta']) / 'temporal.csv').open(newline='') as f:
                    eventos = list(csv.DictReader(f))
                pontos = [(float(e['tempo_s']), float(e[campo])) for e in eventos
                          if e.get(campo) not in (None, '')]
                if pontos:
                    eixo.step([p[0] for p in pontos], [p[1] for p in pontos],
                              where='post', label=linha['versao'])
            eixo.set(xlabel='Tempo de otimização (s)', ylabel=titulo,
                     title=f'{periodos} períodos — {titulo}', xlim=(0, max(float(p['tempo_otimizacao_s']) for p in pares)))
            eixo.grid(alpha=.25)
            eixo.legend()
            figura.tight_layout()
            figura.savefig(destino / f'P{periodos}_{campo}.png', dpi=150)
            plt.close(figura)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instancias', nargs='+', type=int, choices=(3, 7), default=[3, 7])
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--threads', type=int, default=1)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/development/formulation_2/resultados/novas_execucoes')
    args = parser.parse_args()
    if args.tempo <= 0 or args.threads <= 0 or len(set(args.instancias)) != len(args.instancias):
        parser.error('tempo e threads devem ser positivos; instâncias não podem repetir')

    try:
        import gurobipy as gp
        with gp.Env(params={'OutputFlag': 0}) as env:
            with gp.Model(env=env) as teste:
                teste.Params.OutputFlag = 0
                teste.addVar(vtype=gp.GRB.BINARY)
                teste.optimize()
                if teste.Status != gp.GRB.OPTIMAL:
                    raise RuntimeError('Gurobi não resolveu o teste de licença.')
    except Exception as erro:
        raise SystemExit(f'Gurobi indisponível ou licença inválida: {erro}') from erro

    args.saida.mkdir(parents=True, exist_ok=True)
    destino = args.saida / f'a9_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}'
    destino.mkdir(exist_ok=False)
    linhas = []
    try:
        for p in args.instancias:
            for forte in (False, True):
                pasta = destino / f'P{p}_{"A9" if forte else "sem_cortes"}'
                pasta.mkdir(exist_ok=False)
                try:
                    linha = executar(p, forte, args, pasta, gp.gurobi.version())
                except (Exception, KeyboardInterrupt) as erro:
                    (pasta / 'erro.txt').write_text(traceback.format_exc(), encoding='utf-8')
                    linha = dict(periodos=p, versao='A9' if forte else 'sem_cortes',
                                 status='erro', erro=str(erro), pasta=str(pasta))
                    linhas.append(linha)
                    raise
                linhas.append(linha)
                print(f'Concluído: {p} períodos, {linha["versao"]}, '
                      f'status={linha["status"]}, incumbent={linha.get("incumbent")}, '
                      f'bound={linha.get("best_bound")}', flush=True)
                pares = [l for l in linhas if l['periodos'] == p]
                if len(pares) == 2 and any(pares[0][chave] != pares[1][chave]
                                           for chave in ('hash_dados', 'hash_objetivo',
                                                         'threads', 'seed', 'tempo_limite_s')):
                    raise RuntimeError(f'Configurações incomparáveis para {p} períodos.')
                csv_escrever(destino / 'metricas.csv', sorted({k for l in linhas for k in l}), linhas)
    finally:
        if linhas:
            csv_escrever(destino / 'metricas.csv', sorted({k for l in linhas for k in l}), linhas)
            graficos(linhas, destino)
        print(f'Resultados preservados em {destino}', flush=True)


if __name__ == '__main__':
    main()
