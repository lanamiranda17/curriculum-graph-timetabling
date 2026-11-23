"""Registro das métricas consolidadas das heurísticas."""

import csv
from datetime import datetime
import math
import os
from pathlib import Path
import re
import tempfile


COLUNAS_INICIAIS = [
    'id_execucao', 'data_hora', 'periodos', 'disciplinas', 'turmas', 'metodo',
    'status_validacao', 'objetivo', 'pares_penalizados', 'tempo_segundos',
]
COLUNAS_H2 = [
    'k', 'candidatos', 'alternativas_viaveis', 'avaliacoes_imediatas',
    'candidatas_simuladas', 'simulacoes', 'simulacoes_malsucedidas',
    'falha_simulacao',
]
COLUNAS_FINAIS = [
    'disciplinas_agendadas', 'disciplinas_nao_agendadas',
    'disciplina_nao_alocada', 'pasta_resultados',
]
COLUNAS_ORIGINAIS = [
    'status_validacao', 'disciplinas_agendadas', 'disciplinas_nao_agendadas',
    'disciplina_nao_alocada', 'objetivo', 'pares_penalizados', 'tempo_segundos',
]


def colunas_do_metodo(metodo):
    """Devolve o cabeçalho esperado para H1 ou H2."""
    if metodo == 'H1':
        return COLUNAS_INICIAIS + COLUNAS_FINAIS
    if metodo == 'H2':
        return [
            'id_execucao', 'data_hora', 'periodos', 'disciplinas', 'metodo',
            'k', 'candidatos', 'objetivo', 'pares_penalizados', 'tempo_segundos',
            'status_validacao', 'alternativas_viaveis', 'avaliacoes_imediatas',
            'candidatas_simuladas', 'simulacoes', 'simulacoes_malsucedidas',
            'falha_simulacao', 'disciplinas_agendadas',
            'disciplinas_nao_agendadas', 'disciplina_nao_alocada', 'turmas',
            'pasta_resultados',
        ]
    raise ValueError(f'Método desconhecido: {metodo}')


def ler_csv(caminho, colunas_obrigatorias):
    """Lê um CSV e verifica cabeçalho e linhas antes de usar seus dados."""
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        if not leitor.fieldnames or not set(colunas_obrigatorias).issubset(leitor.fieldnames):
            raise ValueError(f'Cabeçalho incompleto: {caminho}')
        linhas = list(leitor)
    if any(None in linha for linha in linhas):
        raise ValueError(f'Linha com colunas excedentes: {caminho}')
    return linhas


def periodos_da_pasta(pasta):
    """Recupera a seleção curricular codificada no identificador da execução."""
    encontrado = re.match(r'^P(\d+(?:-\d+)*)_', pasta.name)
    if not encontrado:
        return ''
    return ' '.join(encontrado.group(1).split('-'))


def data_da_pasta(pasta):
    """Recupera a data e hora registradas no identificador da execução."""
    encontrado = re.search(r'(\d{8}_\d{6}_\d{6})$', pasta.name)
    if not encontrado:
        return ''
    instante = datetime.strptime(encontrado.group(1), '%Y%m%d_%H%M%S_%f')
    return instante.isoformat(sep=' ', timespec='microseconds')


def configuracao_turmas(pasta, disciplinas=None):
    """Resume as quantidades de turmas conhecidas da instância."""
    if disciplinas is not None:
        quantidades = {codigo: dados['turmas'] for codigo, dados in disciplinas.items()}
    else:
        caminho = pasta / 'horarios.csv'
        if not caminho.is_file():
            return ''
        linhas = ler_csv(caminho, ['codigo_disciplina', 'turma'])
        quantidades = {}
        for linha in linhas:
            codigo = linha['codigo_disciplina']
            turma = int(linha['turma'])
            if turma < 1:
                raise ValueError(f'Turma inválida em {caminho}: {turma}')
            quantidades[codigo] = max(turma, quantidades.get(codigo, 0))
    if not quantidades:
        return ''
    return ';'.join(f'{codigo}:{quantidades[codigo]}' for codigo in sorted(quantidades))


def preparar_registro(pasta, metodo, metrica, disciplinas=None, identificacao=None):
    """Acrescenta identidade e contexto da execução à métrica original."""
    colunas = colunas_do_metodo(metodo)
    identificacao = identificacao or ('H2 - com diversidade' if metodo == 'H2' else 'H1')
    permitidas = {'H1': {'H1'},
                  'H2': {'H2 - com diversidade', 'H2 - sem diversidade'}}
    if identificacao not in permitidas[metodo]:
        raise ValueError(f'Identificação desconhecida: {identificacao}')
    for coluna in COLUNAS_ORIGINAIS:
        if coluna not in metrica or metrica[coluna] is None:
            raise ValueError(f'Métrica ausente ({coluna}): {pasta}')
    if not metrica['status_validacao']:
        raise ValueError(f'Status de validação ausente: {pasta}')
    for coluna in ('disciplinas_agendadas', 'disciplinas_nao_agendadas'):
        if int(metrica[coluna]) < 0:
            raise ValueError(f'Métrica negativa ({coluna}): {pasta}')
    tempo = float(metrica['tempo_segundos'])
    if not math.isfinite(tempo) or tempo < 0:
        raise ValueError(f'Tempo inválido: {pasta}')
    if metrica['status_validacao'] == 'valida':
        if not math.isfinite(float(metrica['objetivo'])):
            raise ValueError(f'Objetivo inválido: {pasta}')
        if int(metrica['pares_penalizados']) < 0:
            raise ValueError(f'Pares penalizados inválidos: {pasta}')
    if metodo == 'H2':
        for coluna in COLUNAS_H2:
            if coluna not in metrica or metrica[coluna] is None:
                raise ValueError(f'Métrica H2 ausente ({coluna}): {pasta}')
        for coluna in COLUNAS_H2[:-1]:
            if int(metrica[coluna]) < 0:
                raise ValueError(f'Métrica H2 negativa ({coluna}): {pasta}')
    agendadas = int(metrica['disciplinas_agendadas'])
    nao_agendadas = int(metrica['disciplinas_nao_agendadas'])
    registro = {coluna: metrica.get(coluna, '') for coluna in colunas}
    registro.update({
        'id_execucao': pasta.name,
        'data_hora': data_da_pasta(pasta),
        'periodos': periodos_da_pasta(pasta),
        'disciplinas': str(agendadas + nao_agendadas),
        'turmas': configuracao_turmas(pasta, disciplinas),
        'metodo': identificacao,
        'pasta_resultados': f'runs/{pasta.name}',
    })
    return {coluna: '' if valor is None else str(valor)
            for coluna, valor in registro.items()}


def ler_consolidado(caminho, metodo):
    """Lê o histórico consolidado e recusa cabeçalhos incompatíveis."""
    if not caminho.is_file():
        return []
    colunas = colunas_do_metodo(metodo)
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        if leitor.fieldnames != colunas:
            raise ValueError(f'Cabeçalho incompatível: {caminho}')
        linhas = list(leitor)
    if any(None in linha for linha in linhas):
        raise ValueError(f'Linha inválida: {caminho}')
    ids = [linha['id_execucao'] for linha in linhas]
    if len(ids) != len(set(ids)):
        raise ValueError(f'Identificadores duplicados: {caminho}')
    return linhas


def reordenar_consolidado(caminho, metodo):
    """Reordena apenas as colunas de um histórico existente, preservando as linhas."""
    caminho = Path(caminho)
    colunas = colunas_do_metodo(metodo)
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        antigas = leitor.fieldnames
        if not antigas or len(antigas) != len(colunas) or set(antigas) != set(colunas):
            raise ValueError(f'Colunas incompatíveis: {caminho}')
        linhas = list(leitor)
    if any(None in linha or None in linha.values() for linha in linhas):
        raise ValueError(f'Linha incompleta: {caminho}')
    if antigas == colunas:
        return False
    temporario = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                         dir=caminho.parent, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            escritor = csv.DictWriter(arquivo, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerows(linhas)
        with temporario.open(encoding='utf-8', newline='') as arquivo:
            conferidas = list(csv.DictReader(arquivo))
        if conferidas != linhas:
            raise ValueError(f'Valores alterados durante a reordenação: {caminho}')
        os.replace(temporario, caminho)
    finally:
        if temporario is not None and temporario.exists():
            temporario.unlink()
    return True


def identificar_h2_historica(caminho):
    """Identifica como diversidade apenas linhas históricas ainda marcadas H2."""
    caminho = Path(caminho)
    linhas = ler_consolidado(caminho, 'H2')
    if any(linha['metodo'] not in ('H2', 'H2 - com diversidade',
                                  'H2 - sem diversidade') for linha in linhas):
        raise ValueError(f'Identificação H2 ambígua: {caminho}')
    if not any(linha['metodo'] == 'H2' for linha in linhas):
        return False
    for linha in linhas:
        if linha['metodo'] == 'H2':
            linha['metodo'] = 'H2 - com diversidade'
    temporario = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                         dir=caminho.parent, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            escritor = csv.DictWriter(arquivo, fieldnames=colunas_do_metodo('H2'))
            escritor.writeheader()
            escritor.writerows(linhas)
        os.replace(temporario, caminho)
    finally:
        if temporario is not None and temporario.exists():
            temporario.unlink()
    return True


def registrar_metrica(pasta, metodo, metrica, disciplinas=None, identificacao=None):
    """Acrescenta uma execução ao metrics.csv sem duplicá-la ou perder o histórico."""
    pasta = Path(pasta)
    raiz = pasta.parent.parent
    if pasta.parent.name != 'runs':
        raise ValueError(f'Pasta de execução fora de runs/: {pasta}')
    registro = preparar_registro(pasta, metodo, metrica, disciplinas, identificacao)
    caminho = raiz / 'metrics.csv'
    anteriores = ler_consolidado(caminho, metodo)
    for anterior in anteriores:
        if anterior['id_execucao'] == pasta.name:
            if anterior != registro:
                raise ValueError(f'Registro existente diverge da execução: {pasta.name}')
            return False
    raiz.mkdir(parents=True, exist_ok=True)
    temporario = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                         dir=raiz, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            escritor = csv.DictWriter(arquivo, fieldnames=colunas_do_metodo(metodo))
            escritor.writeheader()
            escritor.writerows(anteriores)
            escritor.writerow(registro)
        os.replace(temporario, caminho)
    finally:
        if temporario is not None and temporario.exists():
            temporario.unlink()
    confirmados = ler_consolidado(caminho, metodo)
    if not any(linha == registro for linha in confirmados):
        raise OSError(f'Registro não confirmado após gravação: {pasta.name}')
    return True


