"""Compara uma grade heurística com a Formulação 2 de horários fixos."""

import argparse
import csv
from itertools import combinations
import math
import os
from pathlib import Path
import re
import tempfile

from data.load_courses import (DIAS, HORAS, adicionar_argumentos_instancia,
                               carregar_disciplinas, conferir_instancia, ler_instancia,
                               ler_periodos, parametros_instancia, raiz_experimento)
from experiments.heuristic_metrics import ler_consolidado
from experiments.local_search_results import METRIC_COLUMNS, ler_csv as ler_metricas_busca


COLUNAS_RESULTADO = [
    'instancia', 'selecao', 'n', 'k', 'periodos', 'disciplinas', 'status_solver',
    'objetivo_heuristica', 'objetivo_horarios_fixos', 'pares_heuristica',
    'pares_modelo', 'pares_obrigatorios', 'diferenca_objetivos',
    'divergencias', 'resultado',
]
COLUNAS_PARES = [
    'disciplina_i', 'disciplina_j', 'peso_heuristica', 'peso_modelo',
    'penalizado_heuristica', 'penalizado_modelo',
    'conflito_efetivo_heuristica', 'obrigatorio',
]


def ler_csv(pasta, nome, colunas):
    """Lê um CSV obrigatório e verifica seu cabeçalho."""
    caminho = pasta / nome
    if not caminho.is_file():
        raise ValueError(f'Arquivo obrigatório ausente: {caminho}')
    with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        if not leitor.fieldnames or not set(colunas).issubset(leitor.fieldnames):
            raise ValueError(f'Colunas obrigatórias ausentes em {caminho}: {colunas}')
        return list(leitor)


def identificar_periodos(pasta, informados=None):
    """Obtém os períodos do argumento ou do nome da execução H1."""
    if informados:
        return sorted(set(informados))
    periodos = ler_instancia(pasta).get('instancia', {}).get('periodos')
    if periodos:
        return periodos
    encontrado = re.match(r'^P(\d+(?:-\d+)*)_', pasta.name)
    if not encontrado:
        raise ValueError('Não foi possível identificar períodos; informe --periodos.')
    return [int(valor) for valor in encontrado.group(1).split('-')]


def ler_horarios(pasta, disciplinas, arquivo_turmas=None, *, dias=DIAS, horas=HORAS):
    """Lê todos os encontros exportados e reconstrói a configuração de turmas."""
    linhas = ler_csv(pasta, 'horarios.csv',
                     ['codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'])
    if not linhas:
        raise ValueError('horarios.csv está vazio.')
    horarios = set()
    turmas_encontradas = {}
    for linha in linhas:
        codigo = linha['codigo_disciplina']
        if codigo not in disciplinas:
            raise ValueError(f'Disciplina desconhecida em horarios.csv: {codigo}')
        try:
            periodo = int(linha['periodo'])
            turma = int(linha['turma'])
            dia = int(linha['dia']) - 1  # O CSV usa dias a partir de 1; o modelo usa 0.
            hora = int(linha['hora'])
            referencia = int(linha['referencia'])
        except ValueError as erro:
            raise ValueError(f'Valor inválido em horarios.csv: {linha}') from erro
        if periodo != disciplinas[codigo]['periodo'] or turma < 1:
            raise ValueError(f'Período ou turma inválidos em horarios.csv: {linha}')
        if dia not in dias or hora not in horas or referencia != int(turma == 1):
            raise ValueError(f'Dia, hora ou referência inválidos em horarios.csv: {linha}')
        chave = (codigo, turma, dia, hora)
        if chave in horarios:
            raise ValueError(f'Encontro duplicado em horarios.csv: {chave}')
        horarios.add(chave)
        turmas_encontradas.setdefault(codigo, set()).add(turma)
    for codigo, turmas in turmas_encontradas.items():
        if turmas != set(range(1, max(turmas) + 1)):
            raise ValueError(f'Turmas não consecutivas em horarios.csv: {codigo}')
        if arquivo_turmas and max(turmas) != disciplinas[codigo]['turmas']:
            raise ValueError(f'Quantidade de turmas diverge do arquivo informado: {codigo}')
        if not arquivo_turmas:
            disciplinas[codigo]['turmas'] = max(turmas)
    return horarios


def metodo_grade(pasta):
    nome = ler_instancia(pasta).get('metodo', pasta.parent.parent.name)
    metodos = {'heuristic_h1': 'H1', 'heuristic_h2': 'H2', 'local_search': 'local_search'}
    if pasta.parent.name != 'runs' or nome not in metodos:
        raise ValueError(f'Informe uma pasta de execução H1, H2 ou de busca local: {pasta}')
    return metodos[nome]


def ler_resultados_h1(pasta, disciplinas):
    """Lê a métrica consolidada e os pares exportados pela heurística."""
    metodo = metodo_grade(pasta)
    caminho = pasta.parent.parent / 'metrics.csv'
    metricas = (ler_metricas_busca(caminho, METRIC_COLUMNS) if metodo == 'local_search'
                else ler_consolidado(caminho, metodo))
    metricas = [linha for linha in metricas if linha['id_execucao'] == pasta.name]
    if len(metricas) != 1 or metricas[0]['status_validacao'] != 'valida':
        raise ValueError('metrics.csv não registra uma grade completa e válida para esta execução.')
    metrica = metricas[0]
    if metodo == 'local_search':
        configuracao = {chave: metrica[chave] for chave in ('selecao', 'n', 'k')}
    elif metodo == 'H2':
        selecoes = {'H2 - com diversidade': 'diversidade',
                    'H2 - sem diversidade': 'custo'}
        if metrica['metodo'] not in selecoes:
            raise ValueError(f'Seleção H2 desconhecida: {metrica["metodo"]}')
        configuracao = {'selecao': selecoes[metrica['metodo']],
                        'n': metrica['candidatos'], 'k': metrica['k']}
    else:
        configuracao = {'selecao': '', 'n': '', 'k': ''}
    try:
        if metodo == 'local_search':
            objetivo = float(metrica['objetivo_final'])
            quantidade = None
            agendadas, pendentes = len(disciplinas), 0
        else:
            objetivo = float(metrica['objetivo'])
            quantidade = int(metrica['pares_penalizados'])
            agendadas = int(metrica['disciplinas_agendadas'])
            pendentes = int(metrica['disciplinas_nao_agendadas'])
    except ValueError as erro:
        raise ValueError('Valores inválidos em metrics.csv.') from erro
    if not math.isfinite(objetivo) or agendadas != len(disciplinas) or pendentes != 0:
        raise ValueError('Métricas de uma grade incompleta ou com objetivo inválido.')
    linhas = ler_csv(pasta, 'conflitos.csv',
                     ['disciplina_i', 'disciplina_j', 'penalizado_z',
                      'conflito_efetivo', 'peso'])
    pesos = {}
    penalizados = set()
    efetivos = set()
    for linha in linhas:
        i, j = linha['disciplina_i'], linha['disciplina_j']
        if i not in disciplinas or j not in disciplinas or i >= j:
            raise ValueError(f'Par inválido em conflitos.csv: {i}, {j}')
        if disciplinas[i]['periodo'] == disciplinas[j]['periodo'] or (i, j) in pesos:
            raise ValueError(f'Par duplicado ou do mesmo período: {i}, {j}')
        try:
            penalizado = int(linha['penalizado_z'])
            efetivo = int(linha['conflito_efetivo'])
            peso = float(linha['peso'])
        except ValueError as erro:
            raise ValueError(f'Valor inválido em conflitos.csv: {i}, {j}') from erro
        if penalizado not in (0, 1) or efetivo not in (0, 1) or not math.isfinite(peso):
            raise ValueError(f'Penalização ou peso inválido: {i}, {j}')
        pesos[i, j] = peso
        if penalizado:
            penalizados.add((i, j))
        if efetivo:
            efetivos.add((i, j))
    esperados = {(i, j) for i, j in combinations(sorted(disciplinas), 2)
                 if disciplinas[i]['periodo'] != disciplinas[j]['periodo']}
    if set(pesos) != esperados or (quantidade is not None and quantidade != len(penalizados)):
        raise ValueError('Pares de conflitos.csv incompletos ou métricas divergentes.')
    return objetivo, penalizados, efetivos, pesos, configuracao


def pares_inevitaveis(horarios, disciplinas):
    """Identifica pares que colidem em todas as combinações de turmas."""
    por_turma = {}
    for codigo, turma, dia, hora in horarios:
        por_turma.setdefault((codigo, turma), []).append((dia, hora))
    inevitaveis = set()
    for i, j in combinations(sorted(disciplinas), 2):
        if disciplinas[i]['periodo'] == disciplinas[j]['periodo']:
            continue
        todas_colidem = True
        for turma_i in range(1, disciplinas[i]['turmas'] + 1):
            for turma_j in range(1, disciplinas[j]['turmas'] + 1):
                choque = False
                for dia_i, hora_i in por_turma.get((i, turma_i), []):
                    for dia_j, hora_j in por_turma.get((j, turma_j), []):
                        if dia_i == dia_j and abs(hora_i - hora_j) <= 1:
                            choque = True
                if not choque:
                    todas_colidem = False
        if todas_colidem:
            inevitaveis.add((i, j))
    return inevitaveis


def resolver_horarios_fixos(disciplinas, horarios, *, dias=DIAS, horas=HORAS):
    """Fixa todas as variáveis a em 0 ou 1 e otimiza somente q e z com CBC."""
    from pulp import LpAffineExpression, LpStatus, PULP_CBC_CMD, value
    from modeling.formulation_2.optimization import construir_modelo

    modelo, (a, q, z), _, _ = construir_modelo(disciplinas, dias, horas)
    # A expressão do PuLP associa cada variável z ao seu coeficiente no objetivo.
    objetivo_modelo = modelo.objective
    if not isinstance(objetivo_modelo, LpAffineExpression):
        raise RuntimeError('Modelo sem função objetivo válida.')
    pesos_modelo = {(i, j): float(objetivo_modelo.get(variavel, 0))
                    for (i, j), variavel in z.items()}
    for chave, variavel in a.items():
        valor_fixo = int(chave in horarios)
        # Fixar ambos os limites também fixa todos os zeros; q e z permanecem livres.
        variavel.bounds(valor_fixo, valor_fixo)
    solver = PULP_CBC_CMD(msg=False)
    if not solver.available():
        raise RuntimeError('CBC não está disponível nesta instalação do PuLP.')
    status = LpStatus[modelo.solve(solver)]
    if status != 'Optimal':
        return status, None, None, pesos_modelo
    valores_z = {(i, j): variavel.value() for (i, j), variavel in z.items()}
    if any(valor is None for valor in valores_z.values()):
        raise RuntimeError('CBC não atribuiu valor a todas as variáveis z.')
    pares = {(i, j) for (i, j), valor_z in valores_z.items()
             if valor_z is not None and valor_z > 0.5}
    objetivo = value(objetivo_modelo)
    return status, float(objetivo) if objetivo is not None else 0.0, pares, pesos_modelo


def validar_execucao(pasta, periodos=None, arquivo_turmas=None, *, dias=DIAS, horas=HORAS,
                     arquivo_encontros=None, arquivo_pesos=None, dados=None, excluir=()):
    """Compara a grade heurística com o modelo de horários fixos."""
    pasta = Path(pasta)
    periodos = identificar_periodos(pasta, periodos)
    disciplinas = carregar_disciplinas(periodos, arquivo_turmas, dias=dias, horas=horas,
                                         arquivo_encontros=arquivo_encontros, arquivo_pesos=arquivo_pesos,
                                         dados=dados, excluir=excluir)
    horarios = ler_horarios(pasta, disciplinas, arquivo_turmas, dias=dias, horas=horas)
    conferir_instancia(pasta, disciplinas, dias, horas, dados=dados, periodos=periodos)
    objetivo_h1, pares_h1, efetivos_h1, pesos_h1, configuracao = ler_resultados_h1(
        pasta, disciplinas)
    obrigatorios = pares_inevitaveis(horarios, disciplinas)
    try:
        status_solver, objetivo_solver, pares_solver, pesos_modelo = resolver_horarios_fixos(
            disciplinas, horarios, dias=dias, horas=horas)
    except ImportError as erro:
        raise RuntimeError('PuLP não disponível; instale as dependências do projeto.') from erro
    divergencias = []
    for par, peso_h1 in pesos_h1.items():
        i, j = par
        peso_modelo = pesos_modelo[par]
        if (not math.isclose(peso_h1, peso_modelo, rel_tol=1e-9) or
                (pares_solver is not None and
                 (par in pares_h1) != (par in pares_solver)) or
                (par in pares_h1) != (par in obrigatorios) or
                (par in efetivos_h1) != (par in obrigatorios) or
                (pares_solver is not None and
                 (par in pares_solver) != (par in obrigatorios))):
            divergencias.append((i, j, peso_h1, peso_modelo,
                                 int(par in pares_h1),
                                 int(par in pares_solver) if pares_solver is not None else '',
                                 int(par in efetivos_h1),
                                 int(par in obrigatorios)))
    objetivo_igual = (objetivo_solver is not None and
                      math.isclose(objetivo_h1, objetivo_solver,
                                   rel_tol=1e-9, abs_tol=1e-6))
    aprovado = status_solver == 'Optimal' and objetivo_igual and not divergencias
    return {'pasta': pasta, 'periodos': periodos, 'disciplinas': len(disciplinas),
            'id_instancia': ler_instancia(pasta).get('id_instancia', ''),
            **configuracao,
            'status_solver': status_solver, 'objetivo_h1': objetivo_h1,
            'objetivo_solver': objetivo_solver, 'pares_h1': pares_h1,
            'efetivos_h1': efetivos_h1,
            'pares_solver': pares_solver, 'obrigatorios': obrigatorios,
            'divergencias': divergencias, 'aprovado': aprovado}


def exportar_relatorio(saida, resultado):
    """Consolida o resultado e guarda pares apenas de validações reprovadas."""
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    objetivo_solver = resultado['objetivo_solver']
    valores = [resultado['pasta'].name, resultado['selecao'],
               resultado['n'], resultado['k'],
               ' '.join(map(str, resultado['periodos'])),
               resultado['disciplinas'], resultado['status_solver'],
               resultado['objetivo_h1'],
               objetivo_solver if objetivo_solver is not None else '',
               len(resultado['pares_h1']),
               len(resultado['pares_solver']) if resultado['pares_solver'] is not None else '',
               len(resultado['obrigatorios']),
               abs(resultado['objetivo_h1'] - objetivo_solver)
               if objetivo_solver is not None else '',
               len(resultado['divergencias']),
               'APROVADA' if resultado['aprovado'] else 'REPROVADA']
    registro = dict(zip(COLUNAS_RESULTADO, map(str, valores)))
    colunas = COLUNAS_RESULTADO
    if resultado.get('id_instancia'):
        colunas = [*colunas, 'id_instancia']
        registro['id_instancia'] = resultado['id_instancia']
    chave = (registro['instancia'], registro.get('id_instancia', ''))
    caminho = saida / 'resultado.csv'
    anteriores = []
    if caminho.exists():
        with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
            leitor = csv.DictReader(arquivo)
            if leitor.fieldnames != colunas:
                raise ValueError(f'Cabeçalho incompatível: {caminho}')
            anteriores = list(leitor)
        if any(None in linha or None in linha.values() for linha in anteriores):
            raise ValueError(f'Linha inválida: {caminho}')
        ids = [(linha['instancia'], linha.get('id_instancia', '')) for linha in anteriores]
        if len(ids) != len(set(ids)):
            raise ValueError(f'Execuções duplicadas: {caminho}')
    atualizados = [registro if (linha['instancia'], linha.get('id_instancia', '')) == chave else linha
                  for linha in anteriores]
    if not any((linha['instancia'], linha.get('id_instancia', '')) == chave for linha in anteriores):
        atualizados.append(registro)
    nome_falha = f'{chave[0]}_{chave[1][:12]}' if chave[1] else chave[0]
    pasta_falha = saida / nome_falha
    if not resultado['aprovado']:
        pasta_falha.mkdir(exist_ok=True)
        with (pasta_falha / 'pares_divergentes.csv').open('w', encoding='utf-8', newline='') as arquivo:
            escritor = csv.writer(arquivo)
            escritor.writerow(COLUNAS_PARES)
            escritor.writerows(resultado['divergencias'])
    temporario = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='',
                                         dir=saida, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            escritor = csv.DictWriter(arquivo, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerows(atualizados)
        os.replace(temporario, caminho)
    finally:
        if temporario is not None and temporario.exists():
            temporario.unlink()
    if resultado['aprovado'] and pasta_falha.is_dir():
        (pasta_falha / 'pares_divergentes.csv').unlink(missing_ok=True)
        pasta_falha.rmdir()


def exibir_relatorio(resultado, saida, heuristica='H1'):
    """Mostra o resumo e as divergências encontradas no terminal."""
    print(f'Validação cruzada {heuristica} × Formulação 2\n')
    print(f'Instância: períodos {"–".join(map(str, resultado["periodos"]))}')
    print(f'Disciplinas: {resultado["disciplinas"]}\n')
    print(f'Objetivo {heuristica}: {resultado["objetivo_h1"]:.6f}')
    if resultado['objetivo_solver'] is None:
        print('Objetivo com horários fixos: indisponível')
    else:
        print(f'Objetivo com horários fixos: {resultado["objetivo_solver"]:.6f}')
    print(f'Pares penalizados {heuristica}: {len(resultado["pares_h1"])}')
    if resultado['pares_solver'] is None:
        print('Pares penalizados no modelo: indisponível')
    else:
        print(f'Pares penalizados no modelo: {len(resultado["pares_solver"])}')
    print(f'Pares obrigatórios pelos horários: {len(resultado["obrigatorios"])}')
    print(f'Restrições obrigatórias: {"OK" if resultado["status_solver"] == "Optimal" else resultado["status_solver"]}')
    if resultado['objetivo_solver'] is not None:
        diferenca = abs(resultado['objetivo_h1'] - resultado['objetivo_solver'])
        print(f'Diferença entre objetivos: {diferenca:.6f}')
    for i, j, peso_h1, peso_modelo, h1, modelo, efetivo_h1, obrigatorio in resultado['divergencias']:
        print(f'Divergência {i}–{j}: peso H1={peso_h1:.6f}, '
              f'peso modelo={peso_modelo:.6f}, H1={h1}, modelo={modelo}, '
              f'efetivo H1={efetivo_h1}, obrigatório={obrigatorio}')
    print(f'\nRESULTADO: VALIDAÇÃO {"APROVADA" if resultado["aprovado"] else "REPROVADA"}')
    print(f'Resultados: {saida / "resultado.csv"}')
    if not resultado['aprovado']:
        print(f'Pares divergentes: {saida / resultado["pasta"].name / "pares_divergentes.csv"}')


def main():
    """Executa a validação cruzada de uma grade heurística exportada."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('execucao', type=Path, help='Pasta da execução H1, H2 ou busca local')
    parser.add_argument('--periodos', nargs='+',
                        help='Períodos; inferidos do nome da pasta quando omitidos')
    adicionar_argumentos_instancia(parser)
    parser.add_argument('--heuristica', choices=('H1', 'H2', 'local_search'),
                        help='Heurística validada; inferida da pasta da execução')
    parser.add_argument('--saida', type=Path)
    args = parser.parse_args()
    try:
        heuristica = metodo_grade(args.execucao)
        if args.heuristica and args.heuristica != heuristica:
            raise ValueError('--heuristica diverge do método registrado na execução.')
        fase = args.fase or ler_instancia(args.execucao).get('fase')
        saida = args.saida or raiz_experimento(args.dados, fase) / 'validation' / heuristica.lower()
        resultado = validar_execucao(args.execucao, ler_periodos(args.periodos), args.turmas,
                                    **parametros_instancia(args))
    except (ValueError, RuntimeError, OSError) as erro:
        parser.exit(1, f'Validação não executada: {erro}\n')
    exportar_relatorio(saida, resultado)
    exibir_relatorio(resultado, saida, heuristica)
    if not resultado['aprovado']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
