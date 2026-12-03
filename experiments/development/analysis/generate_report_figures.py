"""Consolida métricas existentes e gera tabelas e figuras para o relatório.

Execução, a partir da raiz: python experiments/development/analysis/generate_report_figures.py
Este script lê somente os CSVs de experimentos; não invoca solvers.
"""

import csv
from collections import Counter, defaultdict
from pathlib import Path
import math

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt


RAIZ = Path(__file__).resolve().parents[3]
ANALISE = Path(__file__).resolve().parent
TABELAS = ANALISE / 'tables'
FIGURAS = ANALISE / 'figures'
FONTES = (
    ('Formulação 1 — Modelo por pares de conflitos', RAIZ / 'experiments/development/formulation_1/metrics.csv'),
    ('Formulação 2 — Modelo agregado com fortalecimento', RAIZ / 'experiments/development/formulation_2/metrics.csv'),
)
COLUNAS = (
    'execucao_id', 'formulacao', 'numero_periodos', 'periodos', 'solver',
    'hardware_usado', 'limite_tempo_s', 'tempo_construcao_s', 'tempo_resolucao_s',
    'objetivo', 'melhor_limite', 'gap_percentual', 'status', 'disciplinas',
    'variaveis_a', 'variaveis_total', 'restricoes_total', 'threads', 'warm_start',
    'turmas', 'log', 'arquivo_origem',
)
CORES_SOLVER = {'cbc': '#355C7D', 'gurobi': '#A66032'}
CORES_FORMULACAO = {
    FONTES[0][0]: '#355C7D',
    FONTES[1][0]: '#397A78',
}


def numero(valor):
    """Converte número registrado; campo vazio continua ausente, não vira zero."""
    if valor is None or str(valor).strip() == '':
        return None
    resultado = float(valor)
    return resultado if math.isfinite(resultado) else None


def nome_curto(formulacao):
    return 'F1' if formulacao == FONTES[0][0] else 'F2'


def identificador(linha, posicao):
    if linha.get('id'):
        return linha['id']
    log = linha.get('log', '')
    pasta = Path(log).parent.name if log else ''
    return pasta if pasta and pasta != '.' else f'linha_{posicao}'


def carregar_metricas():
    registros = []
    for formulacao, arquivo in FONTES:
        with arquivo.open(encoding='utf-8-sig', newline='') as f:
            leitor = csv.DictReader(f)
            campos = set(leitor.fieldnames or ())
            obrigatorios = {'periodos', 'solver', 'status', 'log'}
            if not obrigatorios <= campos:
                raise ValueError(f'Colunas obrigatórias ausentes em {arquivo}: {obrigatorios - campos}')
            for posicao, linha in enumerate(leitor, 1):
                periodos = tuple(int(p) for p in linha['periodos'].split())
                if not periodos:
                    raise ValueError(f'Sem períodos em {arquivo}, linha {posicao + 1}')
                registro = {coluna: linha.get(coluna, '') or '' for coluna in COLUNAS}
                registro.update(execucao_id=identificador(linha, posicao),
                                 formulacao=formulacao,
                                 numero_periodos=str(len(periodos)),
                                 periodos=' '.join(map(str, periodos)),
                                 arquivo_origem=str(arquivo.relative_to(RAIZ)))
                registros.append(registro)
    return registros


def gravar_csv(arquivo, colunas, linhas):
    with arquivo.open('w', encoding='utf-8', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=colunas)
        escritor.writeheader()
        escritor.writerows({chave: linha.get(chave, '') for chave in colunas} for linha in linhas)


def chave_coorte(r):
    """Agrupa repetições sem juntar hardware, orçamento ou configuração."""
    return (r['formulacao'], r['periodos'], r['solver'], r['hardware_usado'],
            r['limite_tempo_s'], r['threads'], r['warm_start'], r['turmas'],
            r['disciplinas'], r['variaveis_a'], r['variaveis_total'],
            r['restricoes_total'])


def melhor_execucao(linhas):
    """Menor objetivo viável; empate: maior limite; empate: identificador."""
    viaveis = [r for r in linhas if numero(r['objetivo']) is not None]
    if viaveis:
        return min(viaveis, key=lambda r: (numero(r['objetivo']),
                                          -(numero(r['melhor_limite']) if numero(r['melhor_limite']) is not None else -math.inf),
                                          r['execucao_id'], r['log']))
    return min(linhas, key=lambda r: (-(numero(r['melhor_limite']) if numero(r['melhor_limite']) is not None else -math.inf),
                                      r['execucao_id'], r['log']))


def selecionar_representantes(registros):
    grupos = defaultdict(list)
    for r in registros:
        grupos[chave_coorte(r)].append(r)
    return [melhor_execucao(grupos[chave]) for chave in sorted(grupos)], len(registros) - len(grupos)


def comparacoes_controladas(representantes):
    grupos = defaultdict(dict)
    for r in representantes:
        if (r['hardware_usado'] in ('', 'não identificado') or
                r['threads'] == '' or r['warm_start'] == ''):
            continue
        chave = (r['formulacao'], r['periodos'], r['hardware_usado'],
                 r['limite_tempo_s'], r['threads'], r['warm_start'],
                 r['turmas'], r['disciplinas'], r['variaveis_a'],
                 r['variaveis_total'], r['restricoes_total'])
        grupos[chave][r['solver'].lower()] = r
    pares = []
    for chave, por_solver in sorted(grupos.items()):
        if not {'cbc', 'gurobi'} <= por_solver.keys():
            continue
        cbc, gurobi = por_solver['cbc'], por_solver['gurobi']
        if numero(cbc['objetivo']) is None or numero(gurobi['objetivo']) is None:
            continue
        linha = {k: cbc[k] for k in ('formulacao', 'numero_periodos', 'periodos',
                                     'hardware_usado', 'limite_tempo_s', 'threads',
                                     'warm_start', 'disciplinas', 'variaveis_total',
                                     'restricoes_total')}
        for solver, registro in (('cbc', cbc), ('gurobi', gurobi)):
            for campo in ('execucao_id', 'objetivo', 'melhor_limite',
                          'gap_percentual', 'tempo_resolucao_s', 'status'):
                linha[f'{campo}_{solver}'] = registro[campo]
        linha['diferenca_objetivo_cbc_menos_gurobi'] = str(
            numero(cbc['objetivo']) - numero(gurobi['objetivo']))
        pares.append(linha)
    return pares


def tamanhos_observados(registros):
    unicos = {}
    for r in registros:
        chave = (r['formulacao'], r['periodos'], r['disciplinas'],
                 r['variaveis_a'], r['variaveis_total'], r['restricoes_total'])
        unicos.setdefault(chave, r)
    return [unicos[chave] for chave in sorted(unicos)]


def salvar_figura(figura, nome):
    figura.patch.set_facecolor('white')
    figura.savefig(FIGURAS / f'{nome}.png', dpi=300, bbox_inches='tight', facecolor='white')
    plt.close(figura)


def remover_figura(nome):
    (FIGURAS / f'{nome}.png').unlink(missing_ok=True)


def grafico_objetivo(pares):
    nome = 'objective_comparison'
    if not pares:
        remover_figura(nome)
        return False
    figura, eixo = plt.subplots(figsize=(8.27, 5.2), layout='constrained')
    posicoes = range(len(pares))
    largura = 0.32
    maior = 0
    for deslocamento, solver in ((-largura / 2, 'cbc'), (largura / 2, 'gurobi')):
        valores = [numero(r[f'objetivo_{solver}']) for r in pares]
        maior = max(maior, *valores)
        barras = eixo.bar([x + deslocamento for x in posicoes], valores, width=largura,
                          label=solver.upper(), color=CORES_SOLVER[solver])
        eixo.bar_label(barras, labels=[f'{v:.2f}'.replace('.', ',') for v in valores],
                       padding=3, fontsize=8)
    eixo.set_xticks(list(posicoes),
                    [f"{nome_curto(r['formulacao'])} · {r['numero_periodos']} períodos\n"
                     f"{r['limite_tempo_s']} s · {r['threads']} threads" for r in pares])
    eixo.set_ylabel('Função objetivo viável (pontos de penalização)')
    hardwares = {r['hardware_usado'].split(' (')[0] for r in pares}
    subtitulo = next(iter(hardwares)) if len(hardwares) == 1 else 'hardware indicado na tabela'
    eixo.set_title(f'Melhores objetivos em comparações controladas\n{subtitulo} · warm start igual por grupo')
    eixo.set_ylim(0, maior * 1.12 if maior > 0 else 1)
    eixo.grid(axis='y', color='#D9DFE3', linewidth=0.7)
    eixo.set_axisbelow(True)
    eixo.legend(frameon=False)
    salvar_figura(figura, nome)
    return True


def coortes_gap(representantes):
    grupos = defaultdict(lambda: defaultdict(list))
    for r in representantes:
        if numero(r['gap_percentual']) is None or r['hardware_usado'] in ('', 'não identificado'):
            continue
        if r['threads'] == '' or r['warm_start'] == '':
            continue
        base = (r['formulacao'], r['hardware_usado'], r['limite_tempo_s'], r['warm_start'])
        serie = (r['solver'].lower(), r['threads'])
        grupos[base][serie].append(r)
    candidatos = []
    for base, series in grupos.items():
        validas = {s: rows for s, rows in series.items()
                   if len({r['numero_periodos'] for r in rows}) >= 2}
        if validas:
            pontos = sum(len({r['numero_periodos'] for r in rows}) for rows in validas.values())
            candidatos.append((pontos, base, validas))
    if not candidatos:
        return None
    # Mais números de períodos observados; desempate lexicográfico estável.
    return sorted(candidatos, key=lambda item: (-item[0], item[1]))[0][1:]


def grafico_gap(representantes):
    nome = 'optimality_gap'
    escolhido = coortes_gap(representantes)
    if escolhido is None:
        remover_figura(nome)
        return None
    base, series = escolhido
    series_ordenadas = sorted(series.items())
    figura, eixos = plt.subplots(1, len(series_ordenadas), figsize=(8.27, 4.9),
                                 sharey=True, squeeze=False, layout='constrained')
    maximo = max(numero(r['gap_percentual']) for rows in series.values() for r in rows)
    for eixo, ((solver, threads), rows) in zip(eixos[0], series_ordenadas):
        por_periodo = defaultdict(list)
        for r in rows:
            por_periodo[int(r['numero_periodos'])].append(r)
        pontos = [(n, melhor_execucao(linhas)) for n, linhas in sorted(por_periodo.items())]
        eixo.plot([n for n, _ in pontos], [numero(r['gap_percentual']) for _, r in pontos],
                  marker='o', linewidth=1.6, color=CORES_SOLVER.get(solver, '#555555'))
        eixo.set_title(f'{solver.upper()} · {threads} threads')
        eixo.set_xlabel('Número de períodos')
        eixo.set_xticks([n for n, _ in pontos])
        eixo.set_ylim(0, max(100, math.ceil(maximo / 10) * 10))
        eixo.grid(axis='y', color='#D9DFE3', linewidth=0.7)
    eixos[0][0].set_ylabel('Gap de otimalidade (%)')
    figura.suptitle(f'Gap por períodos — {nome_curto(base[0])}, {base[2]} s, '
                    f'{base[1].split(" (")[0]}')
    salvar_figura(figura, nome)
    return base, series_ordenadas


def grafico_tamanho(tamanhos):
    nome = 'model_size'
    if len({int(r['numero_periodos']) for r in tamanhos}) < 2:
        remover_figura(nome)
        return False
    figura, eixos = plt.subplots(1, 2, figsize=(8.27, 4.9), layout='constrained')
    for formulacao, _ in FONTES:
        rows = [r for r in tamanhos if r['formulacao'] == formulacao]
        if not rows:
            continue
        for eixo, campo, titulo in zip(eixos, ('variaveis_total', 'restricoes_total'),
                                       ('Variáveis', 'Restrições')):
            pontos = [(int(r['numero_periodos']), numero(r[campo])) for r in rows
                      if numero(r[campo]) is not None]
            eixo.scatter([x for x, _ in pontos], [y for _, y in pontos], s=42,
                         label=nome_curto(formulacao), color=CORES_FORMULACAO[formulacao])
            eixo.set_title(titulo)
            eixo.set_xlabel('Número de períodos')
            eixo.grid(axis='y', color='#D9DFE3', linewidth=0.7)
    for eixo in eixos:
        eixo.set_ylim(bottom=0)
    eixos[0].set_ylabel('Quantidade')
    eixos[1].legend(frameon=False)
    figura.suptitle('Tamanho observado dos modelos — variantes históricas preservadas')
    salvar_figura(figura, nome)
    return True


def gerar_notas(registros, representantes, repeticoes, pares, gap_escolhido, tamanhos, graficos):
    ausencias = Counter()
    for campo in ('objetivo', 'melhor_limite', 'gap_percentual', 'threads',
                  'warm_start', 'hardware_usado'):
        ausencias[campo] = sum(r[campo] == '' for r in registros)
    variantes = defaultdict(set)
    for r in tamanhos:
        variantes[(r['formulacao'], r['periodos'])].add((r['variaveis_total'], r['restricoes_total']))
    notas = [
        ('consolidacao', 'execucoes', len(registros), 'Todas as execuções são preservadas.'),
        ('selecao', 'repeticoes', repeticoes,
         'Coorte: mesma formulação, períodos, solver, hardware, limite, threads, warm start, disciplinas e tamanho do modelo.'),
        ('selecao', 'criterio', '',
         'Menor objetivo viável; empate: maior limite inferior; novo empate: menor identificador. Sem incumbente: maior limite conhecido. Sem médias.'),
        ('selecao', 'dados_ausentes', '', 'Campo vazio é ausente; zero é valor válido.'),
        ('comparacao', 'pares_controlados', len(pares),
         'Cada par tem duas linhas em solver_comparisons.csv. Instância, formulação, hardware, limite, threads, warm start e tamanho do modelo coincidem.'),
        ('comparacao', 'configuracoes', '',
         'Configurações não registradas não são presumidas iguais. selected_results.csv é descritivo.'),
        ('modelo', 'tamanho', '',
         'model_size.csv preserva todos os tamanhos distintos observados para a mesma instância.'),
        ('comparacao', 'turmas', '',
         'A Formulação 2 não registra a lista de turmas; igualdade entre formulações não foi presumida.'),
    ]
    for nome, gerado in graficos.items():
        notas.append(('figura', nome, 'gerado' if gerado else 'omitido',
                      '' if gerado else 'Dados comparáveis insuficientes.'))
    if gap_escolhido:
        base, series = gap_escolhido
        series_texto = ', '.join(f'{solver.upper()} ({threads} threads)' for (solver, threads), _ in series)
        notas.append(('figura', 'optimality_gap_configuracao', '',
                      f'{nome_curto(base[0])}; hardware {base[1]}; limite {base[2]} s; '
                      f'warm start {base[3]}; séries: {series_texto}. '
                      'Painéis com threads distintas são apenas descritivos.'))
    for (formulacao, periodos), valores in sorted(variantes.items()):
        if len(valores) > 1:
            notas.append(('modelo', 'variantes_historicas', len(valores),
                          f'{nome_curto(formulacao)}, períodos {periodos}: todos os tamanhos aparecem na tabela e figura.'))
    for campo, quantidade in ausencias.items():
        notas.append(('dados_ausentes', campo, quantidade, 'Execuções sem valor registrado.'))
    gravar_csv(TABELAS / 'selection_notes.csv', ('categoria', 'item', 'valor', 'observacao'),
               [dict(zip(('categoria', 'item', 'valor', 'observacao'), nota)) for nota in notas])


def main():
    TABELAS.mkdir(parents=True, exist_ok=True)
    FIGURAS.mkdir(parents=True, exist_ok=True)
    for nome in ('objective_comparison', 'optimality_gap', 'model_size'):
        (FIGURAS / f'{nome}.pdf').unlink(missing_ok=True)
    for nome in ('selected_results', 'solver_comparisons', 'model_size',
                 'selection_notes'):
        (TABELAS / f'{nome}.md').unlink(missing_ok=True)
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'figure.facecolor': 'white', 'axes.facecolor': 'white'})
    registros = carregar_metricas()
    gravar_csv(TABELAS / 'consolidated_metrics.csv', COLUNAS, registros)
    representantes, repeticoes = selecionar_representantes(registros)
    limites_relevantes = {r['limite_tempo_s'] for r in representantes
                         if len({x['solver'] for x in representantes if x['limite_tempo_s'] == r['limite_tempo_s']}) >= 2
                         or len({x['formulacao'] for x in representantes if x['limite_tempo_s'] == r['limite_tempo_s']}) >= 2}
    selecionados = [r for r in representantes if r['limite_tempo_s'] in limites_relevantes]
    selecionados.sort(key=lambda r: (r['formulacao'], int(r['numero_periodos']),
                                           numero(r['limite_tempo_s']) or math.inf,
                                           r['solver'], r['hardware_usado'], r['execucao_id']))
    campos_resultado = ('formulacao', 'periodos', 'solver', 'hardware_usado',
                        'limite_tempo_s', 'threads', 'warm_start', 'objetivo',
                        'melhor_limite', 'gap_percentual', 'status', 'execucao_id')
    gravar_csv(TABELAS / 'selected_results.csv', campos_resultado, selecionados)
    pares = comparacoes_controladas(representantes)
    # Cada par ocupa duas linhas, para que os dois experimentos sejam visíveis
    # também em leitores de CSV que não apresentam bem tabelas largas.
    linhas_pares = []
    for numero_par, par in enumerate(pares, 1):
        for solver in ('cbc', 'gurobi'):
            linha = {campo: par[campo] for campo in
                     ('formulacao', 'numero_periodos', 'periodos', 'hardware_usado',
                      'limite_tempo_s', 'threads', 'warm_start')}
            linha.update(comparacao_id=f'C{numero_par:03d}', solver=solver.upper(),
                         objetivo=par[f'objetivo_{solver}'],
                         melhor_limite=par[f'melhor_limite_{solver}'],
                         gap_percentual=par[f'gap_percentual_{solver}'],
                         tempo_resolucao_s=par[f'tempo_resolucao_s_{solver}'],
                         status=par[f'status_{solver}'],
                         execucao_id=par[f'execucao_id_{solver}'],
                         diferenca_objetivo_cbc_menos_gurobi=
                         par['diferenca_objetivo_cbc_menos_gurobi'])
            linhas_pares.append(linha)
    campos_pares = ('comparacao_id', 'formulacao', 'numero_periodos', 'periodos',
                    'hardware_usado', 'limite_tempo_s', 'threads', 'warm_start',
                    'solver', 'objetivo', 'melhor_limite', 'gap_percentual',
                    'tempo_resolucao_s', 'status',
                    'diferenca_objetivo_cbc_menos_gurobi', 'execucao_id')
    gravar_csv(TABELAS / 'solver_comparisons.csv', campos_pares, linhas_pares)
    tamanhos = tamanhos_observados(registros)
    campos_tamanho = ('formulacao', 'periodos', 'numero_periodos', 'disciplinas',
                      'variaveis_a', 'variaveis_total', 'restricoes_total')
    gravar_csv(TABELAS / 'model_size.csv', campos_tamanho, tamanhos)
    objetivo = grafico_objetivo(pares)
    gap_escolhido = grafico_gap(representantes)
    tamanho = grafico_tamanho(tamanhos)
    graficos = {'objective_comparison': objetivo,
                'optimality_gap': gap_escolhido is not None,
                'model_size': tamanho}
    gerar_notas(registros, representantes, repeticoes, pares, gap_escolhido, tamanhos, graficos)
    print(f'Consolidadas {len(registros)} execuções; {len(selecionados)} linhas na tabela selecionada; '
          f'{len(pares)} comparação(ões) controlada(s).')
    print('Figuras:', ', '.join(f'{nome} ({"PNG" if ok else "omitida"})'
                               for nome, ok in graficos.items()))
    print('Saídas em', ANALISE)


if __name__ == '__main__':
    main()
