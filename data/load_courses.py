"""Carregamento comum das disciplinas a partir dos CSVs preparados."""

import csv
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[1]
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
