"""Consolida execuções identificadas e associa referências da mesma instância."""

import argparse
import csv
import json
from pathlib import Path

from data.load_courses import FASES, identificador_instancia, ler_instancia, raiz_fase
from experiments.local_search_results import escrever_csv
from heuristics.local_search import configuracao_exata_de_referencia, resumir_referencia_exata


EXATOS = ('formulation_1', 'formulation_2')
HEURISTICAS = {'heuristic_h1': 'h1', 'heuristic_h2': 'h2', 'local_search': 'local_search'}
COLUNAS = (
    'fase', 'matriz', 'curso', 'base_curricular', 'periodos', 'id_instancia',
    'metodo', 'parametros', 'id_execucao', 'pasta_resultados', 'status',
    'validacao_cruzada', 'objetivo', 'melhor_limite', 'gap_percentual', 'solver',
    'tempo_construcao_s', 'tempo_execucao_s', 'tempo_total_s',
    'objetivo_exato', 'status_exato', 'limite_inferior', 'solver_exato',
)


def ler_metricas(arquivo):
    if not arquivo.is_file():
        return []
    with arquivo.open(encoding='utf-8-sig', newline='') as entrada:
        return list(csv.DictReader(entrada))


def carregar_fase(raiz, fase):
    linhas, referencias = [], {}
    for arquivo in sorted(raiz.glob('*/*/metrics.csv')):
        matriz, metodo, _ = arquivo.relative_to(raiz).parts
        if metodo not in EXATOS and metodo not in HEURISTICAS:
            continue
        validacoes = {}
        if metodo in HEURISTICAS:
            arquivo_validacao = raiz / matriz / 'validation' / HEURISTICAS[metodo] / 'resultado.csv'
            validacoes = {(r['instancia'], r.get('id_instancia')): r['resultado']
                          for r in ler_metricas(arquivo_validacao)}
        for metrica in ler_metricas(arquivo):
            pasta = ((arquivo.parent / metrica['log']).parent if metodo in EXATOS
                     else arquivo.parent / 'runs' / metrica['id_execucao'])
            registro = ler_instancia(pasta)
            instancia = registro.get('instancia', {})
            identificador = registro.get('id_instancia')
            if (instancia.get('matriz') != matriz or registro.get('fase') != fase or
                    registro.get('metodo') != metodo or identificador != identificador_instancia(instancia)):
                raise ValueError(f'Identificação incompatível ou ausente: {pasta / "instancia.json"}')
            linha = dict(
                fase=fase, matriz=matriz, curso=instancia['curso'], base_curricular=instancia['base_curricular'],
                periodos=' '.join(map(str, instancia['periodos'])), id_instancia=identificador,
                metodo=metodo, parametros=json.dumps(registro['parametros'], ensure_ascii=False, sort_keys=True),
                id_execucao=pasta.name, pasta_resultados=str(pasta),
                status=metrica.get('status', metrica.get('status_validacao', '')),
                validacao_cruzada=validacoes.get((pasta.name, identificador), ''),
                objetivo=metrica.get('objetivo', metrica.get('objetivo_final', '')),
                melhor_limite=metrica.get('melhor_limite', ''),
                gap_percentual=metrica.get('gap_percentual', ''), solver=metrica.get('solver', ''),
                tempo_construcao_s=metrica.get('tempo_construcao_s', metrica.get('tempo_construcao_segundos', '')),
                tempo_execucao_s=metrica.get('tempo_resolucao_s', metrica.get('tempo_busca_segundos', '')),
                tempo_total_s=metrica.get('tempo_total_segundos', metrica.get('tempo_segundos', '')),
            )
            if metodo in EXATOS:
                linha['tempo_total_s'] = float(linha['tempo_construcao_s']) + float(linha['tempo_execucao_s'])
                if linha['status'] != 'inviavel' and configuracao_exata_de_referencia(registro):
                    candidato = dict(linha)
                    if not (pasta / 'horarios.csv').is_file():
                        candidato['objetivo'] = ''
                    referencias.setdefault(identificador, []).append(candidato)
            linhas.append(linha)
    por_instancia = {chave: resumir_referencia_exata(candidatos)
                     for chave, candidatos in referencias.items()}
    for linha in linhas:
        linha.update(por_instancia.get(linha['id_instancia'], {}))
    return linhas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fase', choices=FASES, default='evaluation')
    parser.add_argument('--raiz', type=Path,
                        help='Pasta dos resultados, com uma subpasta por matriz (evaluation: benchmark)')
    parser.add_argument('--saida', type=Path, help='Caminho do CSV consolidado')
    args = parser.parse_args()
    raiz = args.raiz or raiz_fase(args.fase)
    saida = args.saida or raiz / 'analysis/consolidated_metrics.csv'
    try:
        linhas = carregar_fase(raiz, args.fase)
        if not linhas:
            raise ValueError(f'Nenhuma execução identificada em {raiz}.')
        escrever_csv(saida, linhas, COLUNAS)
    except (KeyError, OSError, ValueError) as erro:
        parser.error(str(erro))
    print(f'{len(linhas)} execuções consolidadas em {saida}')


if __name__ == '__main__':
    main()
