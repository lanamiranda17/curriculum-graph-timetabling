"""Iterated Local Search sobre grades completas da H1 e H2."""

import random
import time

from data.load_courses import DIAS, HORAS
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, validar_grade
from heuristics.local_search import (aplicar_movimento, buscar, gerar_movimentos,
                                     movimento_viavel)


def perturbar(agenda, disciplinas, pesos, rng, quantidade, tentativas_maximas,
             prazo, dias=DIAS, horas=HORAS, avaliacoes_restantes=None):
    """Aplica movimentos viáveis; evita voltar imediatamente à grade anterior."""
    atual = agenda
    anterior = None
    tentativas = 0
    for _ in range(quantidade):
        movimentos = []
        for movimento in gerar_movimentos(atual, 'combinada', dias, horas):
            if time.perf_counter() >= prazo:
                return None, tentativas, 'limite_tempo'
            movimentos.append(movimento)
        rng.shuffle(movimentos)
        proxima = None
        for movimento in movimentos:
            if time.perf_counter() >= prazo:
                return None, tentativas, 'limite_tempo'
            if avaliacoes_restantes is not None and tentativas >= avaliacoes_restantes:
                return None, tentativas, 'limite_avaliacoes'
            if tentativas >= tentativas_maximas:
                break
            tentativas += 1
            candidata = aplicar_movimento(atual, movimento)
            if candidata == anterior or not movimento_viavel(
                    candidata, movimento, disciplinas, dias, horas):
                continue
            valor, _ = avaliar_solucao(candidata, disciplinas, pesos)
            validar_grade({'agenda': candidata, 'nao_alocada': None,
                           'objetivo': valor, 'pesos': pesos}, disciplinas, dias, horas)
            proxima = candidata
            break
        if proxima is None:
            motivo = ('limite_tentativas_perturbacao' if tentativas >= tentativas_maximas
                      else 'sem_movimento_viavel')
            return None, tentativas, motivo
        anterior, atual = atual, proxima
    return atual, tentativas, None


def buscar_ils(agenda_inicial, disciplinas, *, tempo=30.0, iteracoes=30,
               avaliacoes=10000, sequencias=10000, politica_aceitacao='melhor_parcial',
               iteracoes_ils=10, perturbacoes=2, seed=0,
               estrategia_interna='combinada', tentativas_perturbacao=100,
               dias=DIAS, horas=HORAS):
    """Intensifica, perturba a incumbente e preserva a melhor grade global."""
    if iteracoes_ils < 1 or perturbacoes < 1 or tentativas_perturbacao < 1:
        raise ValueError('Limites da ILS devem ser positivos.')
    if estrategia_interna not in ('swap', 'relocate', 'combinada', 'relocate_swap'):
        raise ValueError(f'Estratégia interna desconhecida: {estrategia_interna}')
    inicio = time.perf_counter()
    prazo = inicio + tempo
    rng = random.Random(seed)
    pesos = OrdenacaoDinamica(disciplinas)
    original = {chave: tuple(sorted(encontros)) for chave, encontros in agenda_inicial.items()}
    objetivo_inicial, conflitos = avaliar_solucao(original, disciplinas, pesos)
    validar_grade({'agenda': original, 'nao_alocada': None,
                   'objetivo': objetivo_inicial, 'pesos': pesos}, disciplinas, dias, horas)
    melhor_agenda, melhor_objetivo, melhores_conflitos = original, objetivo_inicial, conflitos
    historico = [objetivo_inicial]
    totais = {'iteracoes': 0, 'candidatos_avaliados': 0,
              'viaveis_avaliados': 0, 'melhorias_aceitas': 0,
              'sequencias_avaliadas': 0, 'varredura_interrompida': 0,
              'melhoria_parcial_aceita': 0}
    externas = perturbacoes_sucesso = melhorias_globais = incompletas = tentativas = 0
    avaliacoes_busca_local = 0
    parada = None

    def limite_restante():
        if time.perf_counter() >= prazo:
            return 'limite_tempo'
        if totais['iteracoes'] >= iteracoes:
            return 'limite_iteracoes'
        if totais['candidatos_avaliados'] >= avaliacoes:
            return 'limite_avaliacoes'
        if (estrategia_interna == 'relocate_swap' and
                totais['sequencias_avaliadas'] >= sequencias):
            return 'limite_sequencias'
        return None

    def intensificar(grade):
        nonlocal melhor_agenda, melhor_objetivo, melhores_conflitos
        nonlocal melhorias_globais, avaliacoes_busca_local
        restante = prazo - time.perf_counter()
        resultado = buscar(grade, disciplinas, estrategia_interna,
                           tempo=max(restante, 1e-9),
                           iteracoes=iteracoes - totais['iteracoes'],
                           avaliacoes=avaliacoes - totais['candidatos_avaliados'],
                           sequencias=sequencias - totais['sequencias_avaliadas'],
                           politica_aceitacao=politica_aceitacao,
                           dias=dias, horas=horas)
        for chave in ('iteracoes', 'candidatos_avaliados', 'viaveis_avaliados',
                      'melhorias_aceitas', 'sequencias_avaliadas'):
            totais[chave] += resultado.get(chave, 0)
        avaliacoes_busca_local += resultado['candidatos_avaliados']
        for chave in ('varredura_interrompida', 'melhoria_parcial_aceita'):
            totais[chave] = max(totais[chave], resultado[chave])
        if resultado['objetivo'] < melhor_objetivo:
            melhor_agenda = resultado['agenda']
            melhor_objetivo = resultado['objetivo']
            melhores_conflitos = resultado['conflitos']
            melhorias_globais += 1
            historico.append(melhor_objetivo)
        return resultado

    if (parada := limite_restante()) is None:
        intensificar(original)
    while parada is None and externas < iteracoes_ils:
        if (parada := limite_restante()) is not None:
            break
        externas += 1
        perturbada, usadas, motivo = perturbar(
            melhor_agenda, disciplinas, pesos, rng, perturbacoes,
            tentativas_perturbacao, prazo, dias, horas,
            avaliacoes_restantes=avaliacoes - totais['candidatos_avaliados'])
        tentativas += usadas
        totais['candidatos_avaliados'] += usadas
        if motivo is not None:
            incompletas += 1
            parada = motivo
            break
        perturbacoes_sucesso += 1
        objetivo_perturbado, conflitos_perturbados = avaliar_solucao(
            perturbada, disciplinas, pesos)
        if objetivo_perturbado < melhor_objetivo:
            melhor_agenda, melhor_objetivo = perturbada, objetivo_perturbado
            melhores_conflitos = conflitos_perturbados
            melhorias_globais += 1
            historico.append(melhor_objetivo)
        if (parada := limite_restante()) is not None:
            break
        intensificar(perturbada)
    if parada is None:
        parada = limite_restante() or 'limite_iteracoes_ils'
    validar_grade({'agenda': melhor_agenda, 'nao_alocada': None,
                   'objetivo': melhor_objetivo, 'pesos': pesos}, disciplinas, dias, horas)
    return {'agenda': melhor_agenda, 'pesos': pesos,
            'objetivo_inicial': objetivo_inicial, 'objetivo': melhor_objetivo,
            'conflitos': melhores_conflitos, 'nao_alocada': None,
            'historico_objetivos': historico,
            'tempo_busca_segundos': time.perf_counter() - inicio,
            'criterio_parada': parada, 'politica_aceitacao': politica_aceitacao,
            **totais, 'ils_seed': seed, 'ils_estrategia_interna': estrategia_interna,
            'ils_perturbacoes': perturbacoes, 'ils_iteracoes': externas,
            'ils_perturbacoes_bem_sucedidas': perturbacoes_sucesso,
            'ils_melhorias_globais': melhorias_globais,
            'ils_perturbacoes_incompletas': incompletas,
            'ils_tentativas': tentativas,
            'ils_avaliacoes_busca_local': avaliacoes_busca_local,
            'ils_avaliacoes_perturbacao': tentativas,
            'ils_limite_iteracoes': iteracoes_ils,
            'ils_limite_tentativas_perturbacao': tentativas_perturbacao}
