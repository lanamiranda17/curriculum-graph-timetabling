"""Heurística construtiva H1 para a grade curricular.

A grade usa o dicionário (código, turma) -> encontros semanais. Cada encontro
é uma tupla (dia, hora de início), com dias indexados a partir de zero.
"""

import argparse
import csv
from datetime import datetime
from fractions import Fraction
from itertools import combinations, product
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


def colidem(encontros_a, encontros_b):
    """Indica se dois agendamentos têm algum encontro sobreposto."""
    for dia_a, hora_a in encontros_a:
        for dia_b, hora_b in encontros_b:
            if dia_a == dia_b and abs(hora_a - hora_b) <= 1:
                return True
    return False


def gerar_horarios_semanais(quantidade, dias=DIAS, horas=HORAS):
    """Gera todos os horários semanais com um encontro por dia escolhido."""
    dias = tuple(sorted(dias))
    horas = tuple(sorted(horas))
    if quantidade < 1 or quantidade > len(dias) or not horas:
        return []
    horarios = []
    # combinations escolhe os dias sem repeti-los; product atribui um início a cada dia (podendo repetir).
    for dias_escolhidos in combinations(dias, quantidade):
        for horas_escolhidas in product(horas, repeat=quantidade):      # Exemplo: dias_escolhidos = (0, 2) e horas_escolhidas = (7, 8).
            encontros = tuple(zip(dias_escolhidos, horas_escolhidas))   # zip associa cada dia à sua hora: ((0, 7), (2, 8)).
                                                                        # tupla de encontros: segunda às 7h e quarta às 8h.
            horarios.append(encontros)
    return horarios


def horarios_viaveis_referencia(horarios, periodo, agenda, disciplinas):
    """Filtra choques da turma 1 com a grade já fixada do mesmo período - RESTRIÇÃO OBRIGATÓRIA"""
    viaveis = []
    for encontros in horarios:
        conflito = False
        for (codigo, turma), agendados in agenda.items():
            if turma == 1 and disciplinas[codigo]['periodo'] == periodo:
                if colidem(encontros, agendados):
                    conflito = True
                    break
        if not conflito:
            viaveis.append(encontros)
    return viaveis


def combinacao_compativel(i, j, agenda, disciplinas):
    """Encontra uma combinação de turmas sem choque; retorna None se não houver - CONFLITOS A MINIMIZAR NO OBJETIVO"""
    for turma_i in range(1, disciplinas[i]['turmas'] + 1):
        for turma_j in range(1, disciplinas[j]['turmas'] + 1):
            if not colidem(agenda[i, turma_i], agenda[j, turma_j]):
                return turma_i, turma_j
    return None


def custo_incremental(codigo, alternativa, agenda, disciplinas, pesos):
    """Soma o peso dos pares cuja totalidade das combinações de turmas colide."""
    parcial = agenda.copy()
    for turma, encontros in enumerate(alternativa, 1): #enumerate() percorre uma sequência fornecendo a posição do elemento e o próprio elemento
        parcial[codigo, turma] = encontros
    custo = Fraction(0)
    for anterior in disciplinas:            #disciplinas é um dic cujas chaves são os códigos das disciplinas
        
        if (anterior, 1) not in agenda:     # (anterior,1) = chave formada pelo cód da disciplina e pelo número da turma 1
            continue                        # Se a turma 1 dessa disciplina não está na agenda, significa que essa disciplina ainda não foi agendada (já que todas as turmas de uma disciplina são agendadas juntas).
        peso = pesos.peso(codigo, anterior)

        if peso and combinacao_compativel(codigo, anterior, parcial, disciplinas) is None:  # peso = 0 quando as disciplinas são do mesmo período -> nao precisa comparar
            custo += peso
    return custo


def construir_grade(disciplinas, dias=DIAS, horas=HORAS):
    """Agenda cada disciplina na ordem dinâmica, escolhendo o menor custo imediato."""
    ordenacao = OrdenacaoDinamica(disciplinas)
    ordem = []                  # tuplas (codigo, grau)
    while ordenacao.pendentes:
        ordem.append(ordenacao.proxima())
        
    agenda = {}                 # chave é a tupla (codigo, turma) / valor é a tupla dos encontros semanais (dia, horario_inicio), ...
    objetivo = Fraction(0)      # Inicializa o valor da função objetivo em zero
    
    for codigo, _ in ordem:
        dados = disciplinas[codigo]            # Exemplo: dados = {"periodo": 1, "creditos": 6, "turmas": 1, "criticidade": 16}
                                
        encontros = quantidade_encontros(dados)
        horarios = gerar_horarios_semanais(encontros, dias, horas)
        referencias = horarios_viaveis_referencia(horarios, dados['periodo'], agenda, disciplinas)
        
        if not referencias: # Nenhuma alternativa viavel
            return {'agenda': agenda, 'ordem': ordem, 'pesos': ordenacao,
                    'objetivo': objetivo,
                    'nao_alocada': codigo} # Execucao termina sem conseguir criar grade viável
            
        melhor = None
        melhor_custo = None
                                                                            # A turma 1 usa a grade de referência; outras turmas não têm essa restrição.
        for referencia in referencias:                                      # Escolhe um possível horario para a turma 1
            for outras in product(horarios, repeat=dados['turmas'] - 1):    # Definir horários para as outras turmas sem ser a 1 (referencia)
                alternativa = (referencia,) + outras
                
                custo = custo_incremental(codigo, alternativa, agenda, disciplinas, ordenacao)
                
                if melhor_custo is None or custo < melhor_custo:
                    melhor = alternativa
                    melhor_custo = custo
                    
                if custo == 0:      # Para de testar combinações de horarios das outras turmas, fixada a turma 1
                    break           # Zero é o menor custo possível; a primeira opção vence empates.
            if melhor_custo == 0:   # Para de testar horarios pra turma 1
                break               # Sempre que entra num break, entra no outro
            
        if melhor is None or melhor_custo is None:
            return {'agenda': agenda, 'ordem': ordem, 'pesos': ordenacao,
                    'objetivo': objetivo, 'nao_alocada': codigo}
            
        for turma, agendamento in enumerate(melhor, 1):
            agenda[codigo, turma] = agendamento
        objetivo += melhor_custo
        
    return {'agenda': agenda, 'ordem': ordem, 'pesos': ordenacao,
            'objetivo': objetivo,
            'nao_alocada': None}


def avaliar_solucao(agenda, disciplinas, pesos):
    """Recalcula objetivo e pares penalizados a partir da grade completa."""
    conflitos = []
    objetivo = Fraction(0)
    for i, j in combinations(sorted(disciplinas), 2):
        peso = pesos.peso(i, j)
        if not peso:
            continue
        combinacao = combinacao_compativel(i, j, agenda, disciplinas)
        if combinacao is None:
            conflitos.append((i, j, peso))
            objetivo += peso
    return objetivo, conflitos


def validar_grade(resultado, disciplinas, dias=DIAS, horas=HORAS):
    """Verifica separadamente encontros, dias, grade de referência e objetivo."""
    if resultado['nao_alocada'] is not None:
        raise ValueError(f"Disciplina não alocada: {resultado['nao_alocada']}")
    agenda = resultado['agenda']
    dias, horas = set(dias), set(horas)
    esperadas = {(codigo, turma) for codigo in disciplinas
                 for turma in range(1, disciplinas[codigo]['turmas'] + 1)}
    if set(agenda) != esperadas:
        raise ValueError('Turmas ausentes ou desconhecidas na grade.')
    for (codigo, turma), encontros in agenda.items():
        if len(encontros) != quantidade_encontros(disciplinas[codigo]):
            raise ValueError(f'Quantidade de encontros incorreta: {codigo}, turma {turma}')
        if len({dia for dia, _ in encontros}) != len(encontros):
            raise ValueError(f'Mais de um encontro no mesmo dia: {codigo}, turma {turma}')
        for dia, hora in encontros:
            if dia not in dias or hora not in horas:
                raise ValueError(f'Horário não permitido: {codigo}, turma {turma}')
    for i, j in combinations(sorted(disciplinas), 2):
        if disciplinas[i]['periodo'] == disciplinas[j]['periodo']:
            if colidem(agenda[i, 1], agenda[j, 1]):
                raise ValueError(f'Choque na grade de referência: {i}, {j}')
    objetivo, conflitos = avaliar_solucao(agenda, disciplinas, resultado['pesos'])
    if objetivo != resultado['objetivo']:
        raise ValueError('Objetivo incremental difere do objetivo recalculado.')
    return conflitos


def exportar_resultado(pasta, resultado, disciplinas, conflitos):
    """Grava horários e conflitos nos formatos utilizados pela Formulação 2."""
    pasta.mkdir(parents=True, exist_ok=True)
    with (pasta / 'horarios.csv').open('w', encoding='utf-8', newline='') as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(['codigo_disciplina', 'periodo', 'turma', 'dia', 'hora', 'referencia'])
        for codigo, turma in sorted(resultado['agenda']):
            for dia, hora in resultado['agenda'][codigo, turma]:
                escritor.writerow([codigo, disciplinas[codigo]['periodo'], turma,
                                   dia + 1, hora, int(turma == 1)])
    with (pasta / 'conflitos.csv').open('w', encoding='utf-8', newline='') as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(['disciplina_i', 'disciplina_j', 'penalizado_z',
                           'conflito_efetivo', 'peso'])
        penalizados = {(i, j) for i, j, _ in conflitos}
        pesos = resultado['pesos']
        for i, j in combinations(sorted(disciplinas), 2):
            peso = pesos.peso(i, j)
            if peso:
                conflito = int((i, j) in penalizados)
                escritor.writerow([i, j, conflito, conflito, float(peso)])


def exportar_metricas(pasta, resultado, disciplinas, conflitos, duracao, status):
    """Acrescenta o resumo da execução ao histórico consolidado da H1."""
    pasta.mkdir(parents=True, exist_ok=True)
    agendadas = len({codigo for codigo, _ in resultado['agenda']})
    metrica = {'status_validacao': status,
               'disciplinas_agendadas': agendadas,
               'disciplinas_nao_agendadas': len(disciplinas) - agendadas,
               'disciplina_nao_alocada': resultado['nao_alocada'] or '',
               'objetivo': float(resultado['objetivo']) if status == 'valida' else '',
               'pares_penalizados': len(conflitos) if status == 'valida' else '',
               'tempo_segundos': duracao}
    registrar_metrica(pasta, 'H1', metrica, disciplinas)


def main():
    """Executa a H1 para os períodos escolhidos e mostra as métricas."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', help='Ex.: 1 2 3 ou 1-2-3. Padrão: todos os períodos agendáveis.')
    adicionar_argumentos_instancia(parser)
    parser.add_argument('--saida', type=Path)
    args = parser.parse_args()
    try:
        parametros = parametros_instancia(args)
        periodos = ler_periodos(args.periodos)
        raiz_saida = raiz_experimento(args.dados, args.fase)
        args.saida = args.saida or raiz_saida / 'heuristic_h1'
        disciplinas = carregar_disciplinas(periodos, args.turmas, **parametros)
        args.periodos = periodos or sorted({d['periodo'] for d in disciplinas.values()})
    except (ValueError, OSError) as erro:
        parser.error(str(erro))
    dias, horas = parametros['dias'], parametros['horas']
    inicio = time.perf_counter()
    resultado = construir_grade(disciplinas, dias, horas)
    try:
        conflitos = validar_grade(resultado, disciplinas, dias, horas)
        status = 'valida'
    except ValueError as erro:
        conflitos = []
        status = f'invalida: {erro}'
    duracao = time.perf_counter() - inicio
    pasta = args.saida / 'runs' / (
        f'P{"-".join(map(str, sorted(set(args.periodos))))}_h1_'
        f'{datetime.now():%Y%m%d_%H%M%S_%f}')
    pasta.mkdir(parents=True)
    registrar_instancia(pasta, disciplinas, dias, horas, dados=args.dados,
                        periodos=args.periodos, fase=args.fase, metodo='heuristic_h1',
                        parametros={})
    if status == 'valida':
        exportar_resultado(pasta, resultado, disciplinas, conflitos)
    exportar_metricas(pasta, resultado, disciplinas, conflitos, duracao, status)
    print(f'Disciplinas agendadas: {len({i for i, _ in resultado["agenda"]})}')
    print(f'Disciplinas não agendadas: {len(disciplinas) - len({i for i, _ in resultado["agenda"]})}')
    if status == 'valida':
        print(f'Objetivo: {float(resultado["objetivo"]):.6f}')
        print(f'Pares penalizados: {len(conflitos)}')
    else:
        print('Objetivo: indisponível (grade incompleta ou inválida)')
        print('Pares penalizados: indisponível')
    print(f'Tempo: {duracao:.3f}s')
    print(f'Validação: {status}')
    print(f'Arquivos: {pasta}')
    if resultado['nao_alocada'] is not None:
        print(f'Disciplina não alocada: {resultado["nao_alocada"]}')
    if status != 'valida':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
