"""Desenha a melhor grade viável geral e a melhor entre sete períodos.

Executar da raiz: python experiments/development/analysis/generate_best_schedule_figure.py
Lê resultados existentes; não executa os modelos nem os solvers.
"""

import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


RAIZ = Path(__file__).resolve().parents[3]
METRICAS = RAIZ / 'experiments/development/analysis/tables/consolidated_metrics.csv'
FIGURAS = RAIZ / 'experiments/development/analysis/figures'
DIAS = ('Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta')
HORAS_INICIO = {7, 8, 9, 10, 13, 14, 15, 16, 17}
STATUS_VIAVEIS = {'otimo_comprovado', 'viavel_sem_otimalidade_comprovada'}


def numero(valor, padrao):
    if valor is None or str(valor).strip() == '':
        return padrao
    numero_lido = float(valor)
    return numero_lido if math.isfinite(numero_lido) else padrao


def chave_escolha(registro):
    """Objetivo, prova, gap, limite, tempo e ID nessa ordem."""
    return (float(registro['objetivo']),
            0 if registro['status'] == 'otimo_comprovado' else 1,
            numero(registro['gap_percentual'], math.inf),
            -numero(registro['melhor_limite'], -math.inf),
            numero(registro['tempo_resolucao_s'], math.inf),
            registro['execucao_id'], registro['log'])


def escolher_execucao(numero_periodos=None):
    with METRICAS.open(encoding='utf-8-sig', newline='') as arquivo:
        registros = list(csv.DictReader(arquivo))
    candidatos = [r for r in registros if r['status'] in STATUS_VIAVEIS
                  and numero(r['objetivo'], None) is not None
                  and (numero_periodos is None or int(r['numero_periodos']) == numero_periodos)]
    if not candidatos:
        raise ValueError(f'Nenhuma execução viável com objetivo registrado em {METRICAS} '
                         f'para {numero_periodos or "qualquer número de"} períodos')
    return min(candidatos, key=chave_escolha)


def localizar_horarios(registro):
    fonte = Path(registro['arquivo_origem'])
    if fonte.name != 'metrics.csv' or fonte.parent.name not in {'formulation_1', 'formulation_2'}:
        raise ValueError(f'Origem de métricas inesperada: {fonte}')
    pasta_execucao = Path(registro['log']).parent.name
    if not pasta_execucao or pasta_execucao == '.':
        raise ValueError(f'Log sem pasta de execução: {registro["log"]}')
    horarios = RAIZ / fonte.parent / 'runs' / pasta_execucao / 'horarios.csv'
    if not horarios.is_file():
        raise FileNotFoundError(f'A melhor execução não possui horários exportados: {horarios}')
    return horarios, fonte.parent.name


def carregar_referencia(arquivo, periodos_esperados):
    with arquivo.open(encoding='utf-8-sig', newline='') as f:
        leitor = csv.DictReader(f)
        campos = {'codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'}
        if not campos <= set(leitor.fieldnames or ()):
            raise ValueError(f'Colunas ausentes em {arquivo}: {campos - set(leitor.fieldnames or ())}')
        linhas = list(leitor)
    referencia = []
    ocupacao = set()
    for r in linhas:
        if int(r['referencia']) != 1:
            continue
        periodo, turma, dia, hora = (int(r[c]) for c in ('periodo', 'turma', 'dia', 'hora'))
        if periodo not in periodos_esperados or dia not in range(1, 6) or hora not in HORAS_INICIO:
            raise ValueError(f'Encontro fora da instância ou da grade padrão: {r}')
        for slot in (hora, hora + 1):
            chave = (periodo, dia, slot)
            if chave in ocupacao:
                raise ValueError(f'Sobreposição na grade de referência: {chave}')
            ocupacao.add(chave)
        referencia.append(dict(codigo=r['codigo_disciplina'], periodo=periodo,
                               turma=turma, dia=dia, hora=hora))
    if not referencia or {r['periodo'] for r in referencia} != set(periodos_esperados):
        raise ValueError('Grade de referência vazia ou sem algum período selecionado.')
    return referencia


def posicao_hora(hora):
    # Duas unidades para os dois tempos consecutivos; faixa separa manhã e tarde.
    return hora - 7 if hora <= 11 else 5.55 + hora - 13


def texto_numero(valor, casas=2):
    return f'{float(valor):.{casas}f}'.replace('.', ',') if valor else 'não registrado'


def desenhar_grade(registro, encontros, saida):
    periodos = sorted({r['periodo'] for r in encontros})
    ncol = 2 if len(periodos) > 1 else 1
    nlin = math.ceil(len(periodos) / ncol)
    multipainel = nlin > 1
    tamanho = (11.69, 16.54) if multipainel else (11.69, 6.5)
    figura, eixos = plt.subplots(nlin, ncol, figsize=tamanho,
                                 squeeze=False, facecolor='white')
    paleta = plt.get_cmap('tab20').colors
    codigos = sorted({r['codigo'] for r in encontros})
    cores = {codigo: paleta[(2 * i + 1) % len(paleta)] for i, codigo in enumerate(codigos)}
    marcas = list(range(7, 12)) + list(range(13, 20))
    for indice, periodo in enumerate(periodos):
        eixo = eixos.flat[indice]
        eixo.set_xlim(0, 5)
        eixo.set_ylim(posicao_hora(19), 0)
        eixo.set_xticks([i + 0.5 for i in range(5)], DIAS)
        eixo.tick_params(axis='x', labeltop=True, labelbottom=False, top=False,
                         bottom=False, pad=6, labelsize=8.5 if multipainel else 9)
        eixo.set_yticks([posicao_hora(h) for h in marcas],
                        [f'{h:02d}h' for h in marcas])
        eixo.tick_params(axis='y', length=0, pad=5, labelsize=7.5 if multipainel else 8)
        eixo.set_title(f'{periodo}º período', loc='left', fontsize=11 if multipainel else 12,
                       weight='bold', pad=25 if multipainel else 28)
        for x in range(6):
            eixo.axvline(x, color='#DCE2E7', linewidth=0.7, zorder=0)
        for h in marcas:
            eixo.axhline(posicao_hora(h), color='#E7EBEE', linewidth=0.7, zorder=0)
        eixo.axhspan(5, 5.55, color='#F2F4F5', zorder=0)
        for r in (e for e in encontros if e['periodo'] == periodo):
            x, y = r['dia'] - 1, posicao_hora(r['hora'])
            eixo.add_patch(Rectangle((x + 0.035, y + 0.035), 0.93, 1.93,
                                     facecolor=cores[r['codigo']], edgecolor='#6C7780',
                                     linewidth=0.7, zorder=2))
            eixo.text(x + 0.5, y + 1, f"{r['codigo']}\nTurma {r['turma']}",
                      ha='center', va='center', fontsize=9 if multipainel else 8.5,
                      color='#17232B', linespacing=1.25, zorder=3)
        for borda in eixo.spines.values():
            borda.set_color('#C8D0D5')
            borda.set_linewidth(0.8)
    for eixo in list(eixos.flat)[len(periodos):]:
        eixo.set_visible(False)
    formulacao = 'F1' if 'Formulação 1' in registro['formulacao'] else 'F2'
    periodo_texto = ', '.join(map(str, periodos))
    detalhes = (f'{formulacao} · {registro["solver"].upper()} · períodos {periodo_texto} · '
                f'limite {texto_numero(registro["limite_tempo_s"], 0)} s · '
                f'objetivo {texto_numero(registro["objetivo"])} · '
                f'gap {texto_numero(registro["gap_percentual"])}%')
    figura.suptitle('Melhor grade horária viável encontrada', fontsize=16,
                    weight='bold', y=0.98 if multipainel else 0.965)
    figura.text(0.5, 0.948 if multipainel else 0.915, detalhes,
                ha='center', fontsize=9.3, color='#33424D')
    figura.text(0.5, 0.926 if multipainel else 0.882, registro['hardware_usado'], ha='center',
                fontsize=8.5, color='#52616C')
    figura.text(0.5, 0.02 if multipainel else 0.025,
                'Grade de referência por período · cada bloco representa dois tempos consecutivos de 50 min',
                ha='center', fontsize=8.5, color='#52616C')
    figura.subplots_adjust(left=0.065, right=0.985,
                           top=0.865 if multipainel else 0.765,
                           bottom=0.055 if multipainel else 0.09,
                           wspace=0.13, hspace=0.42 if multipainel else 0.33)
    saida.parent.mkdir(parents=True, exist_ok=True)
    figura.savefig(saida, dpi=300, facecolor='white')
    plt.close(figura)


def main():
    for numero_periodos, nome in ((None, 'best_schedule_reference.png'),
                                  (7, 'best_schedule_7_periods.png')):
        registro = escolher_execucao(numero_periodos)
        horarios, formulacao = localizar_horarios(registro)
        periodos = [int(p) for p in registro['periodos'].split()]
        encontros = carregar_referencia(horarios, periodos)
        saida = FIGURAS / nome
        desenhar_grade(registro, encontros, saida)
        print(f'Figura: {saida.relative_to(RAIZ)}')
        print(f'Execução selecionada: {registro["execucao_id"]}')
        print(f'Formulação: {formulacao}; solver: {registro["solver"]}; períodos: {registro["periodos"]}')
        print(f'Status: {registro["status"]}; objetivo: {registro["objetivo"]}; '
              f'gap: {registro["gap_percentual"]}%; tempo: {registro["tempo_resolucao_s"]} s')
        print(f'Entradas: {METRICAS.relative_to(RAIZ)}, {horarios.relative_to(RAIZ)}')
        print(f'Encontros de referência: {len(encontros)}')


if __name__ == '__main__':
    main()
