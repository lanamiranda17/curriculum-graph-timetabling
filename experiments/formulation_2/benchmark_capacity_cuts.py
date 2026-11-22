"""Benchmark controlado dos cortes A9 da Formulação 2 (requer Gurobi).

Exemplo: python experiments/formulation_2/benchmark_capacity_cuts.py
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

RAIZ = Path(__file__).resolve().parents[2]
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
        nome_versao = 'ambos' if forte else 'subconjuntos'
    else:
        nome_versao = 'fortalecida' if forte else 'original'  # rótulos históricos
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
                              ('incumbent', 'Melhor solução viável'),
                              ('gap_percentual', 'Gap (%)'), ('nos', 'Nós explorados')):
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
            figura.savefig(destino / f'P1-{periodos}_{campo}.png', dpi=150)
            plt.close(figura)


def relatorio(linhas, destino):
    def fmt(valor):
        return '—' if valor is None else f'{valor:.4f}' if isinstance(valor, float) else str(valor)

    texto = ['# Benchmark dos cortes de capacidade', '',
             'Cada par usa os mesmos dados, solução inicial, parâmetros e limite de tempo. '
             'O limite inferior não é um horário viável. Uma seed por versão fornece evidência preliminar.', '',
             '| Períodos | Versão | Status Gurobi | Incumbente | Best bound | Gap (%) | Nós | Tempo (s) | s/nó |',
             '|---|---|---|---:|---:|---:|---:|---:|---:|']
    for l in linhas:
        texto.append('| ' + ' | '.join(fmt(l.get(k)) for k in
                     ('periodos', 'versao', 'status', 'incumbent', 'best_bound',
                      'gap_percentual', 'nos', 'tempo_otimizacao_s', 'segundos_por_no')) + ' |')
    texto += ['', '## Comparações', '']
    for p in sorted({l['periodos'] for l in linhas}):
        grupo = {l['versao']: l for l in linhas if l['periodos'] == p}
        if len(grupo) != 2 or any(l.get('tempo_otimizacao_s') is None for l in grupo.values()):
            continue
        a, b = grupo['original'], grupo['fortalecida']
        base, novo = a.get('best_bound'), b.get('best_bound')
        melhoria = 100 * (novo - base) / abs(base) if base not in (None, 0) and novo is not None else None
        texto += [f'### {p} períodos', '',
                  f'Variação do best bound: {fmt(melhoria)}%. '
                  f'Diferença no incumbent (fortalecida − original): '
                  f'{fmt(b["incumbent"] - a["incumbent"] if a.get("incumbent") is not None and b.get("incumbent") is not None else None)}. '
                  f'Diferença no gap: {fmt(b["gap_percentual"] - a["gap_percentual"] if a.get("gap_percentual") is not None and b.get("gap_percentual") is not None else None)} pontos percentuais. '
                  f'Diferença de nós: {fmt(b["nos"] - a["nos"] if a.get("nos") is not None and b.get("nos") is not None else None)}.', '',
                  '| Tempo (s) | Bound original | Bound fortalecido | Gap original (%) | Gap fortalecido (%) |',
                  '|---:|---:|---:|---:|---:|']
        amostras = {}
        for versao, linha in grupo.items():
            with (Path(linha['pasta']) / 'amostras.csv').open(newline='') as arquivo:
                amostras[versao] = {int(float(r['tempo_s'])): r for r in csv.DictReader(arquivo)}
        for ponto in PONTOS:
            origem = amostras['original'][ponto]
            forte = amostras['fortalecida'][ponto]
            texto.append(f'| {ponto} | {origem["best_bound"] or "—"} | '
                         f'{forte["best_bound"] or "—"} | '
                         f'{origem["gap_percentual"] or "—"} | '
                         f'{forte["gap_percentual"] or "—"} |')
        texto += ['', 'Os pontos vazios indicam ausência de informação conhecida ou término anterior ao instante. '
                  'Os eventos completos estão nos arquivos `temporal.csv`.',
                  f'Tempo até o melhor incumbente: {fmt(a.get("tempo_melhor_incumbent_s"))} s '
                  f'(original) e {fmt(b.get("tempo_melhor_incumbent_s"))} s (fortalecida). '
                  f'Tempo aproximado de processamento da raiz: {fmt(a.get("tempo_raiz_s"))} s '
                  f'e {fmt(b.get("tempo_raiz_s"))} s. '
                  f'Segundos por nó: {fmt(a.get("segundos_por_no"))} e '
                  f'{fmt(b.get("segundos_por_no"))}, respectivamente. '
                  f'Iterações simplex por nó: {fmt(a.get("iteracoes_por_no"))} e '
                  f'{fmt(b.get("iteracoes_por_no"))}. '
                  f'Unidades de trabalho reportadas pelo Gurobi: '
                  f'{fmt(a.get("unidades_trabalho"))} e '
                  f'{fmt(b.get("unidades_trabalho"))}.', '']
    texto += ['## Limitações', '',
              'Segundos por nó é uma média simples que inclui processamento da raiz e overhead; '
              'não mede isoladamente o custo de cada nó. Os callbacks não alteram a busca, mas '
              'podem acrescentar pequeno overhead. Comparações de uma única seed e execução '
              'não sustentam superioridade geral. `relaxacao_inicial` é o valor da linha '
              '`Root relaxation` do log, já após o presolve; não é o PL bruto. '
              '`bound_raiz` é o último bound observado antes do primeiro nó de ramificação. '
              'Ambos são distintos do best bound global final.', '']
    (destino / 'relatorio.md').write_text('\n'.join(texto), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instancias', nargs='+', type=int, choices=(3, 7), default=[3, 7])
    parser.add_argument('--tempo', type=float, default=300)
    parser.add_argument('--threads', type=int, default=1)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--saida', type=Path, default=RAIZ / 'experiments/formulation_2/benchmarks')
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
    destino = args.saida / f'capacity_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}'
    destino.mkdir(exist_ok=False)
    linhas = []
    try:
        for p in args.instancias:
            for forte in (False, True):
                pasta = destino / f'P1-{p}_{"fortalecida" if forte else "original"}'
                pasta.mkdir(exist_ok=False)
                try:
                    linha = executar(p, forte, args, pasta, gp.gurobi.version())
                except (Exception, KeyboardInterrupt) as erro:
                    (pasta / 'erro.txt').write_text(traceback.format_exc(), encoding='utf-8')
                    linha = dict(periodos=p, versao='fortalecida' if forte else 'original',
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
            relatorio(linhas, destino)
            graficos(linhas, destino)
        print(f'Resultados preservados em {destino}', flush=True)


if __name__ == '__main__':
    main()
