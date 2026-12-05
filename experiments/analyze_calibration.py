"""Resume a calibração da H2 a partir do CSV consolidado."""

import csv
import math
import sys
from collections import defaultdict
from statistics import fmean

from data.load_courses import EXPERIMENTOS
from experiments.local_search_results import escrever_csv


ANALISE = EXPERIMENTOS / 'calibration' / 'analysis'
COLUNAS = ('k', 'N', 'desvio_medio_limite_inferior_f2_percentual', 'tempo_medio_s', 'tempo_maximo_s',
           'instancias_melhor_objetivo')


def carregar_h2(caminho):
    resultados = defaultdict(dict)
    instancias = {}
    referencias = {}
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        obrigatorias = {'metodo', 'id_instancia', 'k', 'N', 'objetivo', 'tempo_total_s', 'limite_inferior',
                        'status_execucao', 'status_validacao'}
        ausentes = obrigatorias.difference(leitor.fieldnames or ())
        if ausentes:
            raise ValueError(f'Colunas ausentes no consolidado: {", ".join(sorted(ausentes))}.')
        for linha in leitor:
            instancia = linha['id_instancia']
            if linha['metodo'] == 'formulation_2' and linha['status_execucao'] == 'concluida':
                try:
                    limite = float(linha['limite_inferior'])
                except (ValueError, TypeError):
                    continue
                if instancia and linha.get('status') != 'inviavel' and math.isfinite(limite) and limite > 0:
                    referencias[instancia] = max(referencias.get(instancia, limite), limite)
            if linha['metodo'] != 'heuristic_h2':
                continue
            try:
                configuracao = int(linha['k']), int(linha['N'])
                if min(configuracao) < 1 or not instancia:
                    raise ValueError('k, N ou identidade da instância inválidos')
                execucoes = resultados[configuracao]
                instancias[instancia] = (linha.get('matriz', ''), linha.get('periodos', ''))
                if (linha['status_execucao'], linha['status_validacao']) != ('concluida', 'APROVADA'):
                    continue
                objetivo, tempo = float(linha['objetivo']), float(linha['tempo_total_s'])
                if not all(math.isfinite(v) and v >= 0 for v in (objetivo, tempo)):
                    raise ValueError('objetivo ou tempo inválido')
                if instancia in execucoes:
                    raise ValueError(f'execuções válidas duplicadas para k={configuracao[0]}, '
                                     f'N={configuracao[1]} e instância {instancia}')
                execucoes[instancia] = objetivo, tempo
            except (ValueError, TypeError) as erro:
                raise ValueError(f'Linha {leitor.line_num}: {erro}.') from erro

    if not resultados:
        raise ValueError('Nenhuma execução da H2 no consolidado.')
    problemas = []
    incompletas = [f'k={k}, N={n}: {len(instancias.keys() - execucoes.keys())} sem execução aprovada'
                   for (k, n), execucoes in sorted(resultados.items())
                   if execucoes.keys() != instancias.keys()]
    if incompletas:
        problemas.extend(['As configurações não têm a mesma cobertura válida de instâncias.', *incompletas])
    for instancia, (matriz, periodos) in instancias.items():
        if instancia not in referencias:
            problemas.append(f'Limite inferior da F2 indisponível ou inválido para {matriz} '
                             f'(períodos {periodos}, id {instancia}). É necessário um valor positivo e finito.')
    if problemas:
        raise ValueError('\n'.join(problemas))
    return resultados, {i: referencias[i] for i in instancias}


def resumir(resultados, referencias):
    melhores = {i: min(execucoes[i][0] for execucoes in resultados.values()) for i in referencias}
    tabela = []
    for (k, n), execucoes in resultados.items():
        desvios, tempos = [], []
        vitorias = 0
        for instancia, (objetivo, tempo) in execucoes.items():
            limite = referencias[instancia]
            desvios.append(100 * ((objetivo - limite) / limite))
            vitorias += math.isclose(objetivo, melhores[instancia], rel_tol=1e-9, abs_tol=1e-9)
            tempos.append(tempo)
        tabela.append(dict(k=k, N=n, desvio_medio_limite_inferior_f2_percentual=fmean(desvios),
                           tempo_medio_s=fmean(tempos), tempo_maximo_s=max(tempos),
                           instancias_melhor_objetivo=vitorias))
    return sorted(tabela, key=lambda r: (round(r['desvio_medio_limite_inferior_f2_percentual'], 9),
                                         r['tempo_medio_s'], r['k'], r['N']))


def main():
    try:
        resultados, referencias = carregar_h2(ANALISE / 'consolidated_metrics.csv')
        tabela = resumir(resultados, referencias)
        escrever_csv(ANALISE / 'h2_calibration_summary.csv', tabela, COLUNAS)
    except (OSError, ValueError) as erro:
        print(f'Análise da calibração H2: {erro}', file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
