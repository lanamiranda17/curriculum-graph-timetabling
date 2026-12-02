"""Carregamento comum das disciplinas a partir dos CSVs preparados."""

import csv
from fractions import Fraction
import json
import math
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[1]
DIAS = range(5)
HORAS = (7, 8, 9, 10, 13, 14, 15, 16, 17)
ARQUIVO_INSTANCIA = 'instancia.json'


def adicionar_argumentos_instancia(parser):
    parser.add_argument('--turmas', type=Path, help='CSV com codigo_disciplina,quantidade_turmas')
    parser.add_argument('--encontros', type=Path, help='CSV com codigo_disciplina,quantidade_encontros')
    parser.add_argument('--pesos', type=Path, help='CSV com disciplina_i,disciplina_j,peso')
    parser.add_argument('--dias', nargs='+', type=int, metavar='DIA',
                        help='Dias disponíveis de 1 (segunda) a 7 (domingo)')
    parser.add_argument('--horas', nargs='+', type=int, metavar='HORA',
                        help='Horas de início entre 0 e 22, iguais para todos os dias')


def parametros_instancia(args):
    dias = tuple(sorted(dia - 1 for dia in args.dias)) if args.dias else tuple(DIAS)
    horas = tuple(sorted(args.horas)) if args.horas else HORAS
    if len(set(dias)) != len(dias) or any(dia not in range(7) for dia in dias):
        raise ValueError('--dias deve conter dias distintos entre 1 e 7.')
    if len(set(horas)) != len(horas) or any(hora not in range(23) for hora in horas):
        raise ValueError('--horas deve conter inícios distintos entre 0 e 22.')
    return dict(dias=dias, horas=horas, arquivo_encontros=args.encontros, arquivo_pesos=args.pesos)


def quantidade_encontros(dados):
    if 'encontros' in dados:
        return dados['encontros']
    return dados['creditos'] // 2


def peso_par(disciplinas, i, j):
    i, j = sorted((i, j))
    dados_i, dados_j = disciplinas[i], disciplinas[j]
    distancia = abs(dados_i['periodo'] - dados_j['periodo'])
    if distancia == 0:
        return Fraction(0)
    pesos = dados_i.get('pesos', {})
    if j in pesos:
        return pesos[j]
    return Fraction(1 + dados_i['criticidade'] + dados_j['criticidade'], distancia)


def ler_parametros_csv(caminho, colunas):
    if caminho is None:
        return
    with open(caminho, encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        if not set(colunas).issubset(leitor.fieldnames or ()):
            raise ValueError(f'Colunas esperadas em {caminho}: {", ".join(colunas)}')
        for linha in leitor:
            if None in linha or any(linha[c] is None for c in colunas):
                raise ValueError(f'Linha inválida em {caminho}: {leitor.line_num}')
            yield tuple(linha[c].strip() for c in colunas)


def ler_encontros(caminho):
    encontros = {}
    for codigo, valor in ler_parametros_csv(caminho, ('codigo_disciplina', 'quantidade_encontros')):
        if codigo in encontros:
            raise ValueError(f'Quantidade de encontros duplicada: {codigo}')
        encontros[codigo] = int(valor)
        if encontros[codigo] < 1:
            raise ValueError(f'Quantidade de encontros inválida: {codigo}')
    return encontros


def ler_pesos(caminho, periodos_curriculares):
    pesos = {}
    for i, j, valor in ler_parametros_csv(caminho, ('disciplina_i', 'disciplina_j', 'peso')):
        i, j = sorted((i, j))
        if i not in periodos_curriculares or j not in periodos_curriculares:
            raise ValueError(f'Disciplina desconhecida no arquivo de pesos: {i}, {j}')
        if periodos_curriculares[i] == periodos_curriculares[j]:
            raise ValueError(f'Peso exige disciplinas de períodos diferentes: {i}, {j}')
        if (i, j) in pesos:
            raise ValueError(f'Peso duplicado para o par: {i}, {j}')
        try:
            peso = Fraction(valor)
            coeficiente = float(peso)
        except (ValueError, OverflowError, ZeroDivisionError) as erro:
            raise ValueError(f'Peso deve ser positivo e finito: {i}, {j}') from erro
        if not math.isfinite(coeficiente) or coeficiente <= 0:
            raise ValueError(f'Peso deve ser positivo e finito: {i}, {j}')
        pesos[i, j] = peso
    return pesos


def carregar_disciplinas(periodos, arquivo_turmas=None, *, dias=DIAS, horas=HORAS,
                         arquivo_encontros=None, arquivo_pesos=None):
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
    periodos_curriculares = {r['course_code']: int(r['recommended_semester']) for r in linhas}
    codigos = periodos_curriculares.keys()
    desconhecidos = set(turmas) - codigos
    if desconhecidos:
        raise ValueError(f'Disciplinas desconhecidas no arquivo de turmas: {sorted(desconhecidos)}')
    encontros = ler_encontros(arquivo_encontros)
    desconhecidos = set(encontros) - codigos
    if desconhecidos:
        raise ValueError(f'Disciplinas desconhecidas no arquivo de encontros: {sorted(desconhecidos)}')
    pesos = ler_pesos(arquivo_pesos, periodos_curriculares)
    if not dias or not horas:
        raise ValueError('Informe dias e horários disponíveis.')
    for r in linhas:
        codigo = r['course_code']
        if codigo in {'TCC1070', 'TCC1071'} or int(r['recommended_semester']) not in periodos:
            continue
        creditos = int(r['credits'])
        if codigo not in encontros and (creditos <= 0 or creditos % 2):
            raise ValueError(f'Créditos incompatíveis com o modelo: {codigo}')
        demanda = encontros.get(codigo, creditos // 2)
        if demanda > len(dias):
            raise ValueError(f'Encontros semanais excedem os dias disponíveis: {codigo}')
        if codigo not in criticidade:
            raise ValueError(f'Criticidade ausente: {codigo}')
        disciplinas[codigo] = dict(nome=r['course_name'], periodo=int(r['recommended_semester']),
                                  creditos=creditos, criticidade=criticidade[codigo],
                                  turmas=turmas.get(codigo, 1))
        if codigo in encontros:
            disciplinas[codigo]['encontros'] = demanda
    if not disciplinas:
        raise ValueError('Nenhuma disciplina regular nos períodos escolhidos.')
    for (i, j), peso in pesos.items():
        if i in disciplinas and j in disciplinas:
            disciplinas[i].setdefault('pesos', {})[j] = peso
    return disciplinas


def instancia_personalizada(disciplinas, dias, horas, *, incluir_turmas=True):
    return (tuple(dias) != tuple(DIAS) or tuple(horas) != HORAS or
            any('encontros' in dados or 'pesos' in dados or (incluir_turmas and dados['turmas'] != 1)
                for dados in disciplinas.values()))


def configuracao_instancia(disciplinas, dias, horas):
    return {'dias': [dia + 1 for dia in dias], 'horas': list(horas),
            'turmas': {i: dados['turmas'] for i, dados in disciplinas.items()},
            'encontros': {i: quantidade_encontros(dados) for i, dados in disciplinas.items()},
            'pesos': {i: {j: str(peso) for j, peso in dados['pesos'].items()}
                      for i, dados in disciplinas.items() if 'pesos' in dados}}


def registrar_instancia(pasta, disciplinas, dias, horas):
    if instancia_personalizada(disciplinas, dias, horas):
        configuracao = configuracao_instancia(disciplinas, dias, horas)
        (pasta / ARQUIVO_INSTANCIA).write_text(
            json.dumps(configuracao, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def conferir_instancia(pasta, disciplinas, dias, horas):
    caminho = pasta / ARQUIVO_INSTANCIA
    if caminho.is_file():
        registrada = json.loads(caminho.read_text(encoding='utf-8'))
        if registrada != configuracao_instancia(disciplinas, dias, horas):
            raise ValueError('Parâmetros diferentes dos registrados em instancia.json.')
    elif instancia_personalizada(disciplinas, dias, horas, incluir_turmas=False):
        raise ValueError('A execução usou os parâmetros padrão de calendário, encontros e pesos.')
