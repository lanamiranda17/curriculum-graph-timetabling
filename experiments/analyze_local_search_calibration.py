"""Resume a calibração da busca local sobre grades iniciais da H2."""

import csv
import math
import sys
from collections import defaultdict
from statistics import fmean

from data.load_courses import EXPERIMENTOS
from experiments.local_search_results import escrever_csv


ANALISE = EXPERIMENTOS / 'calibration' / 'analysis'
COLUNAS = ('estrategia', 'desvio_medio_limite_inferior_f2_percentual', 'melhoria_media_percentual',
           'tempo_medio_busca_s', 'tempo_maximo_busca_s', 'tempo_medio_total_s',
           'instancias_com_melhoria', 'instancias_melhor_objetivo')


def equivalente(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def carregar_buscas(caminho):
    resultados = defaultdict(dict)
    instancias, referencias = set(), {}
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        campos = {'estrategia', 'id_instancia', 'id_solucao_inicial', 'objetivo_inicial',
                  'objetivo_final', 'limite_inferior', 'tempo_busca_segundos',
                  'tempo_total_segundos', 'status_execucao', 'status_validacao'}
        ausentes = campos.difference(leitor.fieldnames or ())
        if ausentes:
            raise ValueError(f'Colunas ausentes: {", ".join(sorted(ausentes))}.')
        for linha in leitor:
            try:
                estrategia, instancia = linha['estrategia'], linha['id_instancia']
                if not estrategia or not instancia:
                    raise ValueError('Estratégia ou identidade da instância ausente.')
                execucoes = resultados[estrategia]
                instancias.add(instancia)
                if (linha['status_execucao'], linha['status_validacao']) != ('concluida', 'APROVADA'):
                    continue
                grade = linha['id_solucao_inicial']
                inicial, final, limite, busca, total = (float(linha[c]) for c in (
                    'objetivo_inicial', 'objetivo_final', 'limite_inferior',
                    'tempo_busca_segundos', 'tempo_total_segundos'))
                if not grade or not all(math.isfinite(v) and v >= 0 for v in (inicial, final, busca, total)):
                    raise ValueError('Grade inicial, objetivos ou tempos inválidos.')
                if not math.isfinite(limite) or limite <= 0:
                    raise ValueError(f'Limite inferior da F2 inválido para a instância {instancia}.')
                if inicial == 0 and not equivalente(final, inicial):
                    raise ValueError('Melhoria relativa indefinida com objetivo inicial nulo.')
                if instancia in execucoes:
                    raise ValueError(f'Execuções aprovadas duplicadas para {estrategia} e {instancia}.')
                origem, objetivo, lb = referencias.setdefault(instancia, (grade, inicial, limite))
                if origem != grade or not equivalente(objetivo, inicial) or not equivalente(lb, limite):
                    raise ValueError(f'Grade inicial, objetivo inicial ou referência F2 divergente para {instancia}.')
                execucoes[instancia] = final, busca, total
            except (ValueError, TypeError) as erro:
                raise ValueError(f'Linha {leitor.line_num}. {erro}') from erro

    if not resultados:
        raise ValueError('Nenhuma execução de busca local no CSV.')
    faltantes = [f'{nome}: {len(instancias - execucoes.keys())} instância(s) sem execução aprovada'
                 for nome, execucoes in sorted(resultados.items()) if execucoes.keys() != instancias]
    if faltantes:
        raise ValueError('As estratégias não cobrem as mesmas instâncias com validação aprovada.\n' +
                         '\n'.join(faltantes))
    return resultados, referencias


def resumir(resultados, referencias):
    melhores = {i: min(execucao[i][0] for execucao in resultados.values()) for i in referencias}
    tabela = []
    for estrategia, execucoes in resultados.items():
        desvios, melhorias, tempos_busca, tempos_totais = [], [], [], []
        melhoradas = vitorias = 0
        for instancia, (final, tempo_busca, tempo_total) in execucoes.items():
            _, inicial, limite = referencias[instancia]
            desvios.append(100 * (final - limite) / limite)
            melhorias.append(100 * (inicial - final) / inicial if inicial else 0.0)
            tempos_busca.append(tempo_busca)
            tempos_totais.append(tempo_total)
            melhoradas += final < inicial and not equivalente(final, inicial)
            vitorias += equivalente(final, melhores[instancia])
        tabela.append(dict(estrategia=estrategia,
                           desvio_medio_limite_inferior_f2_percentual=fmean(desvios),
                           melhoria_media_percentual=fmean(melhorias),
                           tempo_medio_busca_s=fmean(tempos_busca),
                           tempo_maximo_busca_s=max(tempos_busca),
                           tempo_medio_total_s=fmean(tempos_totais),
                           instancias_com_melhoria=melhoradas,
                           instancias_melhor_objetivo=vitorias))
    return sorted(tabela, key=lambda r: (round(r['desvio_medio_limite_inferior_f2_percentual'], 9),
                                         r['tempo_medio_busca_s'], r['estrategia']))


def main():
    try:
        resultados, referencias = carregar_buscas(ANALISE / 'local_search_calibration.csv')
        tabela = resumir(resultados, referencias)
        escrever_csv(ANALISE / 'local_search_calibration_summary.csv', tabela, COLUNAS)
    except (OSError, ValueError) as erro:
        print(f'Análise da busca local: {erro}', file=sys.stderr)
        return 1

    print(f'{"Estratégia":<18} {"Desvio F2 (%)":>14} {"Melhoria (%)":>14} {"Busca média (s)":>16} '
          f'{"Busca máxima (s)":>17} {"Total médio (s)":>16} {"Melhorias":>10} {"Melhores":>9}')
    for linha in tabela:
        print(f'{linha["estrategia"]:<18} {linha["desvio_medio_limite_inferior_f2_percentual"]:>14.2f} '
              f'{linha["melhoria_media_percentual"]:>14.2f} {linha["tempo_medio_busca_s"]:>16.2f} '
              f'{linha["tempo_maximo_busca_s"]:>17.2f} {linha["tempo_medio_total_s"]:>16.2f} '
              f'{linha["instancias_com_melhoria"]:>10} {linha["instancias_melhor_objetivo"]:>9}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
