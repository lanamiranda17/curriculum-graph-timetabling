"""Carregamento comum das disciplinas a partir dos CSVs preparados."""

import csv
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import re


RAIZ = Path(__file__).resolve().parents[1]
DADOS_PROCESSADOS = RAIZ / 'data/output_files'
DADOS_PADRAO = DADOS_PROCESSADOS / 'g010_202301'
EXPERIMENTOS = RAIZ / 'experiments'
AVALIACAO = EXPERIMENTOS / 'evaluation'
FASES = ('development', 'calibration', 'evaluation')
ARQUIVO_MATRIZ = 'matriz.json'
DIAS = range(5)
HORAS = (7, 8, 9, 10, 13, 14, 15, 16, 17)
ARQUIVO_INSTANCIA = 'instancia.json'


def adicionar_argumentos_instancia(parser, *, com_fase=True):
    parser.add_argument('--dados', type=Path, help='Diretório processado da matriz')
    if com_fase:
        parser.add_argument('--fase', choices=FASES, help='Etapa experimental (padrão com --dados: evaluation)')
    parser.add_argument('--excluir', nargs='+', metavar='CODIGO',
                        help='Componentes adicionais a excluir do agendamento')
    parser.add_argument('--turmas', type=Path, help='CSV com codigo_disciplina,quantidade_turmas')
    parser.add_argument('--encontros', type=Path, help='CSV com codigo_disciplina,quantidade_encontros')
    parser.add_argument('--pesos', type=Path, help='CSV com disciplina_i,disciplina_j,peso')
    parser.add_argument('--dias', nargs='+', type=int, metavar='DIA',
                        help='Dias disponíveis de 1 (segunda) a 7 (domingo)')
    parser.add_argument('--horas', nargs='+', type=int, metavar='HORA',
                        help='Horas de início entre 0 e 22, iguais para todos os dias')


def parametros_instancia(args):
    if args.excluir and args.dados is None:
        raise ValueError('Informe --dados ao usar --excluir.')
    dias = tuple(sorted(dia - 1 for dia in args.dias)) if args.dias else tuple(DIAS)
    horas = tuple(sorted(args.horas)) if args.horas else HORAS
    if len(set(dias)) != len(dias) or any(dia not in range(7) for dia in dias):
        raise ValueError('--dias deve conter dias distintos entre 1 e 7.')
    if len(set(horas)) != len(horas) or any(hora not in range(23) for hora in horas):
        raise ValueError('--horas deve conter inícios distintos entre 0 e 22.')
    return dict(dias=dias, horas=horas, arquivo_encontros=args.encontros, arquivo_pesos=args.pesos,
                dados=args.dados, excluir=args.excluir or ())


def metadados_matriz(dados):
    caminho = Path(dados) / ARQUIVO_MATRIZ
    metadados = json.loads(caminho.read_text(encoding='utf-8'))
    if (not isinstance(metadados, dict) or
            not re.fullmatch(r'[A-Z]+\d+', str(metadados.get('curso', ''))) or
            not re.fullmatch(r'\d{4}/\d{2}', str(metadados.get('base_curricular', '')))):
        raise ValueError(f'Código do curso ou base curricular inválidos em {caminho}.')
    return metadados


def id_matriz(metadados):
    return f"{metadados['curso'].lower()}_{metadados['base_curricular'].replace('/', '')}"


def assinatura_dados(dados):
    assinatura = sha256()
    for nome in ('courses.csv', 'curriculum_relations.csv'):
        assinatura.update(sha256((Path(dados) / nome).read_bytes()).digest())
    return assinatura.hexdigest()


def componentes_excluidos(dados, codigos, excluir=()):
    configurados = metadados_matriz(dados).get('excluir', [])
    if not isinstance(configurados, list) or any(not isinstance(i, str) for i in configurados):
        raise ValueError('Use uma lista de códigos em "excluir" no arquivo matriz.json.')
    excluidos = set(configurados).union(excluir)
    desconhecidos = excluidos.difference(codigos)
    if desconhecidos:
        raise ValueError(f'Componentes excluídos ausentes na matriz: {sorted(desconhecidos)}')
    return excluidos


def raiz_fase(fase):
    return AVALIACAO / 'benchmark' if fase == 'evaluation' else EXPERIMENTOS / fase


def raiz_experimento(dados=None, fase=None):
    if dados is None:
        if fase and fase != 'development':
            raise ValueError(f'Informe --dados para executar na fase {fase}.')
        return raiz_fase('development')
    return raiz_fase(fase or 'evaluation') / id_matriz(metadados_matriz(dados))


def ler_periodos(valores):
    """Aceita a lista histórica e a mesma lista separada por hífens."""
    if valores is None:
        return None
    try:
        periodos = {int(p) for valor in valores for p in str(valor).split('-')}
    except ValueError as erro:
        raise ValueError('Informe períodos como 1 2 3 ou 1-2-3.') from erro
    if not periodos or min(periodos) < 1:
        raise ValueError('Os períodos devem ser inteiros positivos.')
    return sorted(periodos)


def periodo_componente(linha):
    try:
        periodo = int(linha['recommended_semester'])
        if periodo >= 1:
            return periodo
    except (ValueError, TypeError):
        pass
    raise ValueError(f"Período recomendado inválido: {linha['course_code']}")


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


def carregar_disciplinas(periodos=None, arquivo_turmas=None, *, dias=DIAS, horas=HORAS,
                         arquivo_encontros=None, arquivo_pesos=None, dados=None, excluir=()):
    pasta = Path(dados) if dados is not None else DADOS_PADRAO
    metadados = metadados_matriz(pasta)
    if dados is not None and 'pdf_sha256' in metadados:
        if metadados.get('fonte_criticidade') != assinatura_dados(pasta):
            raise ValueError(f'Gere a criticidade para os dados atuais com data/stats.py --dados {pasta}.')
    with (pasta / 'stats/criticality_courses.csv').open(encoding='utf-8-sig', newline='') as f:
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
    with (pasta / 'courses.csv').open(encoding='utf-8-sig', newline='') as f:
        linhas = list(csv.DictReader(f))
    codigos = {r['course_code'] for r in linhas}
    if len(codigos) != len(linhas):
        raise ValueError('Códigos de componentes repetidos em courses.csv.')
    excluidos = componentes_excluidos(pasta, codigos, excluir)
    periodos_curriculares = {r['course_code']: periodo_componente(r) for r in linhas
                             if r['course_code'] not in excluidos}
    disponiveis = set(periodos_curriculares.values())
    selecionados = set(periodos) if periodos is not None else disponiveis
    # Os comandos históricos podem incluir períodos da matriz sem disciplinas regulares.
    if dados is not None:
        periodos_matriz = {int(r['recommended_semester']) for r in linhas
                           if (r['recommended_semester'] or '').isdigit()}
        if selecionados - periodos_matriz:
            raise ValueError(f'Períodos ausentes na matriz: {sorted(selecionados - periodos_matriz)}')
    desconhecidos = set(turmas) - codigos
    if desconhecidos:
        raise ValueError(f'Disciplinas desconhecidas no arquivo de turmas: {sorted(desconhecidos)}')
    encontros = ler_encontros(arquivo_encontros)
    desconhecidos = set(encontros) - codigos
    if desconhecidos:
        raise ValueError(f'Disciplinas desconhecidas no arquivo de encontros: {sorted(desconhecidos)}')
    periodos_de_pesos = periodos_curriculares | {
        r['course_code']: int(r['recommended_semester']) for r in linhas
        if r['course_code'] in excluidos and (r['recommended_semester'] or '').isdigit()
    }
    pesos = ler_pesos(arquivo_pesos, periodos_de_pesos)
    if not dias or not horas:
        raise ValueError('Informe dias e horários disponíveis.')
    for r in linhas:
        codigo = r['course_code']
        if codigo in excluidos or periodos_curriculares[codigo] not in selecionados:
            continue
        try:
            creditos = int(r['credits'])
        except (TypeError, ValueError) as erro:
            raise ValueError(f'Créditos inválidos: {codigo}') from erro
        if dados is not None and (creditos <= 0 or creditos % 2):
            raise ValueError(f'Créditos devem ser positivos e pares: {codigo}. '
                             'Exclua o componente se ele estiver fora do escopo do agendamento.')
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


def configuracao_instancia(disciplinas, dias, horas, *, dados=None, periodos=None):
    configuracao = {
        'dias': [dia + 1 for dia in dias], 'horas': list(horas),
        'turmas': {i: d['turmas'] for i, d in disciplinas.items()},
        'encontros': {i: quantidade_encontros(d) for i, d in disciplinas.items()},
        'pesos': {i: {j: str(peso) for j, peso in d['pesos'].items()}
                  for i, d in disciplinas.items() if 'pesos' in d},
    }
    if dados is not None:
        matriz = metadados_matriz(dados)
        configuracao.update(
            matriz=id_matriz(matriz), curso=matriz['curso'], base_curricular=matriz['base_curricular'],
            periodos=sorted(set(periodos if periodos is not None
                                else (d['periodo'] for d in disciplinas.values()))),
            componentes={i: {'periodo': d['periodo'], 'creditos': d['creditos'],
                             'criticidade': d['criticidade']} for i, d in disciplinas.items()},
        )
    return configuracao


def identificador_instancia(configuracao):
    return sha256(json.dumps(configuracao, sort_keys=True).encode('utf-8')).hexdigest()


def ler_instancia(pasta):
    caminho = Path(pasta) / ARQUIVO_INSTANCIA
    if caminho.is_file():
        registro = json.loads(caminho.read_text(encoding='utf-8'))
        if not isinstance(registro, dict):
            raise ValueError(f'Registro de instância inválido: {caminho}')
        return registro
    return {}


def registrar_instancia(pasta, disciplinas, dias, horas, *, dados=None, periodos=None,
                        metodo=None, parametros=None, fase=None):
    if dados is not None or instancia_personalizada(disciplinas, dias, horas):
        configuracao = configuracao_instancia(disciplinas, dias, horas, dados=dados, periodos=periodos)
        if dados is not None:
            configuracao = {'instancia': configuracao, 'id_instancia': identificador_instancia(configuracao),
                            'fase': fase or 'evaluation', 'metodo': metodo, 'parametros': parametros or {}}
        (pasta / ARQUIVO_INSTANCIA).write_text(
            json.dumps(configuracao, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def conferir_instancia(pasta, disciplinas, dias, horas, *, dados=None, periodos=None):
    caminho = pasta / ARQUIVO_INSTANCIA
    if caminho.is_file():
        registrada = ler_instancia(pasta)
        if 'instancia' in registrada and dados is None:
            raise ValueError('Informe --dados com a matriz usada na execução original.')
        configuracao = configuracao_instancia(disciplinas, dias, horas, dados=dados, periodos=periodos)
        if dados is not None or 'instancia' in registrada:
            if (registrada.get('instancia') != configuracao or
                    registrada.get('id_instancia') != identificador_instancia(configuracao)):
                raise ValueError('A matriz ou os parâmetros divergem da instância registrada.')
        elif registrada != configuracao:
            raise ValueError('Parâmetros diferentes dos registrados em instancia.json.')
    elif dados is not None:
        raise ValueError(f'Identificação da instância ausente: {caminho}.')
    elif instancia_personalizada(disciplinas, dias, horas, incluir_turmas=False):
        raise ValueError('A execução usou os parâmetros padrão de calendário, encontros e pesos.')
