"""Heurística construtiva H2 com look-ahead limitado."""

import argparse
from datetime import datetime
from heapq import nsmallest
from itertools import product
from pathlib import Path
import sys
import time

RAIZ = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(RAIZ))

from data.load_courses import (DIAS, HORAS, adicionar_argumentos_instancia,
                               carregar_disciplinas, ler_periodos, parametros_instancia,
                               quantidade_encontros, raiz_experimento, registrar_instancia)
from experiments.heuristic_metrics import registrar_metrica
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import (custo_incremental, exportar_resultado,
                               gerar_horarios_semanais,
                               horarios_viaveis_referencia, validar_grade)


def encontros_da_alternativa(alternativa):
    """Identifica cada encontro por turma, dia e hora para medir diversidade."""
    encontros = set()
    for turma, horarios in enumerate(alternativa, 1):
        for dia, hora in horarios:
            encontros.add((turma, dia, hora))
    return encontros


def diversidade(alternativa_a, alternativa_b):
    """Conta encontros presentes em apenas uma das duas alternativas."""
    # A diferença simétrica reúne elementos presentes em apenas um conjunto.
    return len(encontros_da_alternativa(alternativa_a) ^
               encontros_da_alternativa(alternativa_b))


def distancia_minima(alternativa, selecionadas):
    """Calcula a menor distância da alternativa ao conjunto selecionado."""
    if not selecionadas:
        return 0
    menor = None
    for escolhida, _ in selecionadas:
        distancia = diversidade(alternativa, escolhida)
        if menor is None or distancia < menor:
            menor = distancia
    return menor


def selecionar_candidatas(avaliadas, limite):
    """Escolhe metade por qualidade e metade por diversidade, sem repetição."""
    if limite < 1:
        raise ValueError('A quantidade de candidatas deve ser positiva.')
    restantes = []
    vistas = set()
    for alternativa, custo in avaliadas:
        if alternativa not in vistas:
            restantes.append((alternativa, custo))
            vistas.add(alternativa)
    escolhidas = []
    quantidade = min(limite, len(restantes))
    qualidade = (quantidade + 1) // 2
    for _ in range(qualidade):
        # Menor custo primeiro; entre empates, maior distância mínima.
        indice = min(range(len(restantes)), key=lambda n: (
            restantes[n][1], -distancia_minima(restantes[n][0], escolhidas),
            restantes[n][0]))
        escolhidas.append(restantes.pop(indice))
    while len(escolhidas) < quantidade:
        # O grupo diverso considera também alternativas de custo imediato maior.
        indice = min(range(len(restantes)), key=lambda n: (
            -distancia_minima(restantes[n][0], escolhidas),
            restantes[n][1], restantes[n][0]))
        escolhidas.append(restantes.pop(indice))
    return escolhidas


def selecionar_candidatas_por_custo(avaliadas, limite, *, sem_duplicatas=False):
    """Seleciona até N alternativas únicas por custo e ordem dos horários."""
    if limite < 1:
        raise ValueError('A quantidade de candidatas deve ser positiva.')
    if not sem_duplicatas:
        unicas = {}
        for alternativa, custo in avaliadas:
            if alternativa not in unicas or custo < unicas[alternativa]:
                unicas[alternativa] = custo
        avaliadas = unicas.items()
    return nsmallest(limite, avaliadas, key=lambda item: (item[1], item[0]))


def iterar_alternativas(codigo, agenda, disciplinas, pesos, dias=DIAS, horas=HORAS):
    """Produz as alternativas semanais viáveis e seus custos sob demanda."""
    dados = disciplinas[codigo]
    horarios = gerar_horarios_semanais(quantidade_encontros(dados), dias, horas)
    referencias = horarios_viaveis_referencia(
        horarios, dados['periodo'], agenda, disciplinas)
    for referencia in referencias:
        for outras in product(horarios, repeat=dados['turmas'] - 1):
            alternativa = (referencia,) + outras
            custo = custo_incremental(codigo, alternativa, agenda,
                                      disciplinas, pesos)
            yield alternativa, custo


def avaliar_alternativas(codigo, agenda, disciplinas, pesos, dias=DIAS, horas=HORAS):
    """Avalia todas as alternativas semanais viáveis da disciplina atual."""
    return list(iterar_alternativas(codigo, agenda, disciplinas, pesos, dias, horas))


def selecionar_custo_contando(avaliadas, limite, sem_duplicatas):
    quantidade = 0

    def contar():
        nonlocal quantidade
        for quantidade, avaliada in enumerate(avaliadas, 1):
            yield avaliada

    escolhidas = selecionar_candidatas_por_custo(contar(), limite, sem_duplicatas=sem_duplicatas)
    return escolhidas, quantidade


def escolher_gulosa(codigo, agenda, disciplinas, pesos, dias=DIAS, horas=HORAS):
    """Aplica a política H1 a uma disciplina em uma solução parcial."""
    dados = disciplinas[codigo]
    horarios = gerar_horarios_semanais(quantidade_encontros(dados), dias, horas)
    referencias = horarios_viaveis_referencia(
        horarios, dados['periodo'], agenda, disciplinas)
    melhor = None
    menor_custo = None
    for referencia in referencias:
        for outras in product(horarios, repeat=dados['turmas'] - 1):
            alternativa = (referencia,) + outras
            custo = custo_incremental(codigo, alternativa, agenda,
                                      disciplinas, pesos)
            if menor_custo is None or custo < menor_custo:
                melhor, menor_custo = alternativa, custo
            if custo == 0:
                return melhor, menor_custo
    return melhor, menor_custo


def fixar_alternativa(agenda, codigo, alternativa):
    """Insere o agendamento de todas as turmas de uma disciplina na grade."""
    for turma, horarios in enumerate(alternativa, 1):
        agenda[codigo, turma] = horarios


def simular_futuro(agenda, codigo, alternativa, custo, futuras,
                   disciplinas, pesos, dias=DIAS, horas=HORAS,
                   objetivo_parcial=0):
    """Testa uma candidata e agenda as próximas disciplinas com a H1 simples."""
    copia = agenda.copy()  # Os horários são tuplas imutáveis; copiar o dicionário basta.
    fixar_alternativa(copia, codigo, alternativa)
    custo_simulado = objetivo_parcial + custo
    for futuro in futuras:
        escolha, custo_futuro = escolher_gulosa(futuro, copia, disciplinas,
                                                pesos, dias, horas)
        if escolha is None:
            return None, futuro
        fixar_alternativa(copia, futuro, escolha)
        custo_simulado += custo_futuro
    return custo_simulado, None


def construir_grade_h2(disciplinas, k=2, candidatos=10,
                       dias=DIAS, horas=HORAS, selecao='diversidade'):
    """Constrói a grade escolhendo cada decisão pelo custo após k passos H1."""
    if k < 1 or candidatos < 1:
        raise ValueError('k e candidatos devem ser positivos.')
    if selecao not in ('diversidade', 'custo'):
        raise ValueError(f'Seleção desconhecida: {selecao}')
    if selecao == 'custo':
        dias, horas = tuple(dias), tuple(horas)
        # A CLI exige dias e horas sem repetição. Chamadas diretas podem repetir valores.
        sem_duplicatas = len(dias) == len(set(dias)) and len(horas) == len(set(horas))
    pesos = OrdenacaoDinamica(disciplinas)
    ordem = []
    while pesos.pendentes:
        ordem.append(pesos.proxima())
    agenda = {}
    objetivo = 0
    contagens = {'alternativas_viaveis': 0, 'avaliacoes_imediatas': 0,
                 'candidatas_simuladas': 0, 'simulacoes': 0,
                 'simulacoes_malsucedidas': 0}
    for posicao, (codigo, _) in enumerate(ordem):
        if selecao == 'diversidade':
            avaliadas = avaliar_alternativas(codigo, agenda, disciplinas, pesos, dias, horas)
            quantidade = len(avaliadas)
            escolhidas = selecionar_candidatas(avaliadas, candidatos)
        else:
            avaliadas = iterar_alternativas(codigo, agenda, disciplinas, pesos, dias, horas)
            escolhidas, quantidade = selecionar_custo_contando(avaliadas, candidatos, sem_duplicatas)
        contagens['alternativas_viaveis'] += quantidade
        contagens['avaliacoes_imediatas'] += quantidade
        if not quantidade:
            return {'agenda': agenda, 'ordem': ordem, 'pesos': pesos,
                    'objetivo': objetivo, 'nao_alocada': codigo,
                    'falha_simulacao': None, 'contagens': contagens}
        futuras = [disciplina for disciplina, _ in ordem[posicao + 1:posicao + 1 + k]]
        melhor = None
        menor_chave = None
        primeira_falha = None
        for alternativa, custo in escolhidas:
            contagens['candidatas_simuladas'] += 1
            contagens['simulacoes'] += 1
            simulado, falha = simular_futuro(
                agenda, codigo, alternativa, custo, futuras,
                disciplinas, pesos, dias, horas, objetivo)
            if falha is not None:
                contagens['simulacoes_malsucedidas'] += 1
                if primeira_falha is None:
                    primeira_falha = falha
                continue
            chave = (simulado, custo, alternativa)
            if menor_chave is None or chave < menor_chave:
                melhor, menor_chave = alternativa, chave
        if melhor is None:
            return {'agenda': agenda, 'ordem': ordem, 'pesos': pesos,
                    'objetivo': objetivo, 'nao_alocada': codigo,
                    'falha_simulacao': primeira_falha, 'contagens': contagens}
        fixar_alternativa(agenda, codigo, melhor)
        objetivo += menor_chave[1]
    return {'agenda': agenda, 'ordem': ordem, 'pesos': pesos,
            'objetivo': objetivo, 'nao_alocada': None,
            'falha_simulacao': None, 'contagens': contagens}


def exportar_metricas_h2(pasta, resultado, disciplinas, conflitos,
                         duracao, status, k, candidatos, selecao='diversidade'):
    """Acrescenta o resumo da execução ao histórico consolidado da H2."""
    pasta.mkdir(parents=True, exist_ok=True)
    agendadas = len({codigo for codigo, _ in resultado['agenda']})
    metrica = {'status_validacao': status,
               'disciplinas_agendadas': agendadas,
               'disciplinas_nao_agendadas': len(disciplinas) - agendadas,
               'disciplina_nao_alocada': resultado['nao_alocada'] or '',
               'objetivo': float(resultado['objetivo']) if status == 'valida' else '',
               'pares_penalizados': len(conflitos) if status == 'valida' else '',
               'tempo_segundos': duracao, 'k': k, 'candidatos': candidatos,
               'falha_simulacao': resultado['falha_simulacao'] or ''}
    metrica.update(resultado['contagens'])
    registrar_metrica(pasta, 'H2', metrica, disciplinas,
                     identificacao=f'H2 - {"com diversidade" if selecao == "diversidade" else "sem diversidade"}')


def main():
    """Executa H2 e exporta a grade, os conflitos e as métricas da execução."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', help='Ex.: 1 2 3 ou 1-2-3. Padrão: todos os períodos agendáveis.')
    adicionar_argumentos_instancia(parser)
    parser.add_argument('--k', type=int, default=2)
    parser.add_argument('--candidatos', '--N', type=int, default=10)
    parser.add_argument('--selecao', choices=('diversidade', 'custo'),
                        default='diversidade')
    parser.add_argument('--saida', type=Path)
    args = parser.parse_args()
    if args.k < 1 or args.candidatos < 1:
        parser.error('--k e --candidatos devem ser positivos')
    try:
        parametros = parametros_instancia(args)
        periodos = ler_periodos(args.periodos)
        raiz_saida = raiz_experimento(args.dados, args.fase)
        args.saida = args.saida or raiz_saida / 'heuristic_h2'
        disciplinas = carregar_disciplinas(periodos, args.turmas, **parametros)
        args.periodos = periodos or sorted({d['periodo'] for d in disciplinas.values()})
    except (ValueError, OSError) as erro:
        parser.error(str(erro))
    dias, horas = parametros['dias'], parametros['horas']
    inicio = time.perf_counter()
    resultado = construir_grade_h2(disciplinas, args.k, args.candidatos,
                                   dias=dias, horas=horas, selecao=args.selecao)
    try:
        conflitos = validar_grade(resultado, disciplinas, dias, horas)
        status = 'valida'
    except ValueError as erro:
        conflitos = []
        status = f'invalida: {erro}'
    duracao = time.perf_counter() - inicio
    pasta = args.saida / 'runs' / (
        f'P{"-".join(map(str, sorted(set(args.periodos))))}_h2_'
        f'k{args.k}_n{args.candidatos}_{args.selecao}_'
        f'{datetime.now():%Y%m%d_%H%M%S_%f}')
    pasta.mkdir(parents=True)
    registrar_instancia(pasta, disciplinas, dias, horas, dados=args.dados,
                        periodos=args.periodos, fase=args.fase, metodo='heuristic_h2',
                        parametros=dict(k=args.k, candidatos=args.candidatos, selecao=args.selecao))
    if status == 'valida':
        exportar_resultado(pasta, resultado, disciplinas, conflitos)
    exportar_metricas_h2(pasta, resultado, disciplinas, conflitos,
                         duracao, status, args.k, args.candidatos, args.selecao)
    print(f'Disciplinas agendadas: {len({i for i, _ in resultado["agenda"]})}')
    print(f'Objetivo: {float(resultado["objetivo"]):.6f}' if status == 'valida'
          else 'Objetivo: indisponível (grade incompleta ou inválida)')
    print(f'Pares penalizados: {len(conflitos)}' if status == 'valida'
          else 'Pares penalizados: indisponível')
    print(f'Tempo: {duracao:.3f}s | Validação: {status}')
    for nome, valor in resultado['contagens'].items():
        print(f'{nome}: {valor}')
    if resultado['falha_simulacao']:
        print(f'Primeira falha de simulação: {resultado["falha_simulacao"]}')
    print(f'Arquivos: {pasta}')
    if status != 'valida':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
