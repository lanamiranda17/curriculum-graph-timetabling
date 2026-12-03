"""Esquemas e gravação dos históricos consolidados da busca local."""

import csv
from datetime import datetime
import os
from pathlib import Path
import re
from statistics import mean, median
import tempfile


MAIN_COLUMNS = (
    'heuristica', 'instancia', 'estrategia', 'busca_interna',
    'politica_aceitacao', 'selecao', 'n', 'k',
    'objetivo_inicial', 'objetivo_final', 'melhoria_absoluta',
    'melhoria_percentual', 'tempo_busca_segundos', 'criterio_parada',
    'varredura_interrompida', 'melhoria_parcial_aceita',
    'iteracoes', 'candidatos_avaliados', 'viaveis_avaliados',
    'melhorias_aceitas', 'tempo_total_segundos', 'tempo_construcao_segundos',
)
LIMIT_COLUMNS = ('limite_tempo_s', 'limite_iteracoes', 'limite_avaliacoes',
                 'limite_sequencias')
COMPOUND_COLUMNS = ('relocates_neutros_avaliados',
                    'relocates_melhoradores_avaliados',
                    'relocates_piora_avaliados', 'swaps_apos_relocate',
                    'sequencias_viaveis', 'sequencias_avaliadas',
                    'sequencias_repetidas', 'sequencias_melhorias',
                    'sequencias_aceitas',
                    'sequencias_melhorias_apos_relocate_neutro',
                    'sequencias_melhorias_apos_relocate_melhorador',
                    'sequencias_melhorias_apos_relocate_piora',
                    'sequencias_aceitas_apos_relocate_neutro',
                    'sequencias_aceitas_apos_relocate_melhorador',
                    'sequencias_aceitas_apos_relocate_piora')
ILS_COLUMNS = ('ils_seed', 'ils_estrategia_interna', 'ils_perturbacoes',
               'ils_iteracoes', 'ils_perturbacoes_bem_sucedidas',
               'ils_melhorias_globais', 'ils_perturbacoes_incompletas',
               'ils_tentativas', 'ils_avaliacoes_busca_local',
               'ils_avaliacoes_perturbacao', 'ils_limite_iteracoes',
               'ils_limite_tentativas_perturbacao')
METRIC_COLUMNS = (*MAIN_COLUMNS, *LIMIT_COLUMNS, *COMPOUND_COLUMNS, *ILS_COLUMNS,
                  'status_validacao', 'id_experimento', 'id_execucao',
                  'id_solucao_inicial', 'pasta_resultados', 'data_hora')
RESULT_COLUMNS = (*MAIN_COLUMNS, *LIMIT_COLUMNS, *COMPOUND_COLUMNS, *ILS_COLUMNS,
                  'status_validacao', 'objetivo_exato', 'status_exato',
                  'limite_inferior', 'solver_exato', 'id_experimento',
                  'id_execucao', 'id_solucao_inicial', 'pasta_resultados',
                  'data_hora')
SUMMARY_COLUMNS = ('heuristica', 'estrategia', 'busca_interna', 'politica_aceitacao',
                   'instancias', 'qtde_periodos',
                   'melhoria_media_percentual', 'melhoria_mediana_percentual',
                   'melhor_melhoria_percentual', 'proporcao_melhoradas',
                   'tempo_medio_busca_segundos', 'instancias_melhoradas',
                   'tempo_mediano_busca_segundos', 'id_experimento',
                   'instancias_sem_melhoria')
DIAGNOSTIC_COLUMNS = ('heuristica', 'instancia', 'estrategia', 'politica_aceitacao',
                      'selecao', 'n', 'k',
                      'objetivo_inicial', 'objetivo_final', 'gerados', 'processados',
                      'inviaveis', 'viaveis', 'melhores', 'equivalentes', 'piores',
                      'carga', 'dia_repetido', 'horario_invalido',
                      'choque_referencia', 'melhorias_aceitas',
                      'iteracoes_completas', 'varreduras_parciais',
                      'criterio_parada', 'varredura_interrompida',
                      'melhoria_parcial_aceita', 'tempo_diagnostico_segundos',
                      'limite_tempo_s', 'limite_iteracoes', 'limite_avaliacoes',
                      'id_auditoria', 'id_solucao_inicial', 'data_hora')
ITERATION_COLUMNS = ('heuristica', 'instancia', 'estrategia',
                     'politica_aceitacao', 'selecao', 'n', 'k',
                     'iteracao', 'tipo_movimento', 'objetivo_antes',
                     'melhor_vizinho', 'gerados', 'processados', 'inviaveis',
                     'viaveis', 'melhores', 'equivalentes', 'piores', 'carga',
                     'dia_repetido', 'horario_invalido', 'choque_referencia',
                     'varredura_completa', 'total_previsto',
                     'motivo_interrupcao', 'limite_tempo_s',
                     'limite_iteracoes', 'limite_avaliacoes',
                     'id_auditoria', 'id_solucao_inicial', 'data_hora')


def instancia_curta(periodos):
    """Converte '1 2 3' em 'P1-2-3', sem perder a seleção de períodos."""
    if periodos.startswith('P'):
        return periodos
    return 'P' + '-'.join(periodos.split())


def data_do_identificador(identificador):
    encontrado = re.search(r'(\d{8}_\d{6}_\d{6})$', identificador)
    if not encontrado:
        return ''
    return datetime.strptime(encontrado.group(1), '%Y%m%d_%H%M%S_%f').isoformat(
        sep=' ', timespec='microseconds')


def ler_csv(caminho, colunas):
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        if leitor.fieldnames != list(colunas):
            raise ValueError(f'Cabeçalho incompatível: {caminho}')
        linhas = list(leitor)
    if any(None in linha for linha in linhas):
        raise ValueError(f'Linha com colunas excedentes: {caminho}')
    return linhas


def escrever_csv(caminho, linhas, colunas):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                     dir=caminho.parent, delete=False) as arquivo:
        temporario = Path(arquivo.name)
        escritor = csv.DictWriter(arquivo, fieldnames=colunas,
                                  lineterminator='\n')
        escritor.writeheader()
        for linha in linhas:
            escritor.writerow({coluna: linha.get(coluna, '') for coluna in colunas})
    os.replace(temporario, caminho)


def acrescentar_csv(caminho, novas, colunas, identidade):
    anteriores = ler_csv(caminho, colunas)
    chaves = {tuple(linha[coluna] for coluna in identidade) for linha in anteriores}
    for linha in novas:
        chave = tuple(linha[coluna] for coluna in identidade)
        if chave in chaves:
            raise ValueError(f'Registro duplicado em {caminho}: {chave}')
        chaves.add(chave)
    escrever_csv(caminho, [*anteriores, *novas], colunas)


def resumir_resultados(linhas):
    """Recalcula o resumo exclusivamente das linhas de results.csv."""
    grupos = {}
    for linha in linhas:
        chave = (linha['id_experimento'], linha['heuristica'], linha['estrategia'],
                 linha.get('busca_interna', ''), linha['politica_aceitacao'])
        if 'id_instancia' in linha:
            chave += tuple(linha[campo] for campo in ('id_instancia', 'selecao', 'n', 'k'))
        grupos.setdefault(chave, []).append(linha)
    resumo = []
    for (experimento, heuristica, estrategia, interna, politica, *configuracao), grupo in grupos.items():
        melhorias = [float(linha['melhoria_percentual']) for linha in grupo]
        tempos = [float(linha['tempo_busca_segundos']) for linha in grupo]
        melhoradas = [linha for linha in grupo if float(linha['melhoria_absoluta']) > 0]
        resumo.append({
            'heuristica': heuristica, 'estrategia': estrategia,
            'busca_interna': interna,
            'politica_aceitacao': politica,
            'instancias': len(grupo),
            'qtde_periodos': ','.join(str(len(instancia_curta(linha['instancia'])[1:].split('-')))
                                       for linha in grupo),
            'melhoria_media_percentual': mean(melhorias),
            'melhoria_mediana_percentual': median(melhorias),
            'melhor_melhoria_percentual': max(melhorias),
            'proporcao_melhoradas': len(melhoradas) / len(grupo),
            'tempo_medio_busca_segundos': mean(tempos),
            'instancias_melhoradas': len(melhoradas),
            'tempo_mediano_busca_segundos': median(tempos),
            'id_experimento': experimento,
            'instancias_sem_melhoria': ';'.join(
                linha['id_solucao_inicial'] for linha in grupo
                if float(linha['melhoria_absoluta']) <= 0),
        })
        if configuracao:
            resumo[-1].update(zip(('id_instancia', 'selecao', 'n', 'k'), configuracao))
    return resumo
