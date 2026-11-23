"""Busca local determinística para grades completas da H1 e da H2."""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime
from itertools import combinations
import math
from pathlib import Path
import time

from data.load_courses import DIAS, HORAS, carregar_disciplinas
from experiments.heuristic_metrics import ler_consolidado
from experiments.local_search_results import (
    COMPOUND_COLUMNS, ILS_COLUMNS, METRIC_COLUMNS, RESULT_COLUMNS, SUMMARY_COLUMNS,
    acrescentar_csv, data_do_identificador, escrever_csv, instancia_curta,
    ler_csv, resumir_resultados,
)
from experiments.validate_fixed_schedule import ler_horarios
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, colidem, exportar_resultado, validar_grade


RAIZ = Path(__file__).resolve().parents[1]
ESTRATEGIAS_SIMPLES = ('swap', 'relocate', 'combinada')
ESTRATEGIAS = (*ESTRATEGIAS_SIMPLES, 'relocate_swap', 'ils')
POLITICAS_ACEITACAO = ('melhor_parcial', 'varredura_completa')


@dataclass(frozen=True)
class Movimento:
    tipo: str
    primeira: tuple[str, int]
    origem: tuple[int, int]
    destino: tuple[int, int]
    segunda: tuple[str, int] | None = None


def aplicar_movimento(agenda, movimento):
    """Retorna cópia da agenda após troca ou realocação de um encontro."""
    if movimento.origem not in agenda[movimento.primeira]:
        raise ValueError('Encontro de origem ausente.')
    if movimento.tipo == 'swap':
        if (movimento.segunda is None or
                movimento.primeira[0] == movimento.segunda[0] or
                movimento.destino not in agenda[movimento.segunda]):
            raise ValueError('Swap inválido.')
    elif movimento.tipo != 'relocate' or movimento.segunda is not None:
        raise ValueError('Movimento inválido.')
    nova = agenda.copy()
    nova[movimento.primeira] = tuple(sorted(
        movimento.destino if encontro == movimento.origem else encontro
        for encontro in agenda[movimento.primeira]))
    if movimento.segunda is not None:
        nova[movimento.segunda] = tuple(sorted(
            movimento.origem if encontro == movimento.destino else encontro
            for encontro in agenda[movimento.segunda]))
    return nova


def inverter_movimento(movimento):
    return Movimento(movimento.tipo, movimento.primeira, movimento.destino,
                     movimento.origem, movimento.segunda)


def gerar_movimentos(agenda, estrategia, dias=DIAS, horas=HORAS):
    """Ordem fixa: Relocate, depois Swap; empates usam o primeiro gerado."""
    if estrategia not in ESTRATEGIAS_SIMPLES:
        raise ValueError(f'Estratégia desconhecida: {estrategia}')
    chaves = sorted(agenda)
    if estrategia in ('relocate', 'combinada'):
        for chave in chaves:
            for origem in sorted(agenda[chave]):
                for dia in sorted(dias):
                    for hora in sorted(horas):
                        destino = (dia, hora)
                        if destino != origem:
                            yield Movimento('relocate', chave, origem, destino)
    if estrategia in ('swap', 'combinada'):
        for primeira, segunda in combinations(chaves, 2):
            if primeira[0] == segunda[0]:
                continue
            for origem in sorted(agenda[primeira]):
                for destino in sorted(agenda[segunda]):
                    if origem != destino:
                        yield Movimento('swap', primeira, origem, destino, segunda)


def movimento_viavel(agenda, movimento, disciplinas, dias=DIAS, horas=HORAS):
    """Verifica todas as restrições que podem ser afetadas por um movimento."""
    afetadas = (movimento.primeira,) if movimento.segunda is None else (
        movimento.primeira, movimento.segunda)
    for codigo, turma in afetadas:
        encontros = agenda[codigo, turma]
        if len(encontros) != disciplinas[codigo]['creditos'] // 2:
            return False
        if len({dia for dia, _ in encontros}) != len(encontros):
            return False
        if any(dia not in dias or hora not in horas for dia, hora in encontros):
            return False
        if turma == 1:
            for (outro, turma_outra), demais in agenda.items():
                if (outro != codigo and turma_outra == 1 and
                        disciplinas[outro]['periodo'] == disciplinas[codigo]['periodo'] and
                        colidem(encontros, demais)):
                    return False
    return True


def buscar(agenda_inicial, disciplinas, estrategia, *, tempo=30.0,
           iteracoes=30, avaliacoes=10000, sequencias=10000,
           politica_aceitacao='melhor_parcial', dias=DIAS, horas=HORAS,
           iteracoes_ils=10, perturbacoes=2, seed=0,
           estrategia_interna='combinada', tentativas_perturbacao=100):
    """Best improvement; por padrão aproveita a melhor melhoria parcial."""
    if tempo <= 0 or iteracoes < 1 or avaliacoes < 1 or sequencias < 1:
        raise ValueError('Limites devem ser positivos.')
    if estrategia not in ESTRATEGIAS:
        raise ValueError(f'Estratégia desconhecida: {estrategia}')
    if politica_aceitacao not in POLITICAS_ACEITACAO:
        raise ValueError(f'Política de aceitação desconhecida: {politica_aceitacao}')
    if estrategia == 'ils':
        from heuristics.iterated_local_search import buscar_ils
        return buscar_ils(agenda_inicial, disciplinas, tempo=tempo,
                         iteracoes=iteracoes, avaliacoes=avaliacoes,
                         sequencias=sequencias, politica_aceitacao=politica_aceitacao,
                         iteracoes_ils=iteracoes_ils, perturbacoes=perturbacoes,
                         seed=seed, estrategia_interna=estrategia_interna,
                         tentativas_perturbacao=tentativas_perturbacao,
                         dias=dias, horas=horas)
    if estrategia == 'relocate_swap':
        return buscar_composta(agenda_inicial, disciplinas, tempo=tempo,
                              iteracoes=iteracoes, avaliacoes=avaliacoes,
                              sequencias=sequencias,
                              politica_aceitacao=politica_aceitacao,
                              dias=dias, horas=horas)
    pesos = OrdenacaoDinamica(disciplinas)
    agenda = {chave: tuple(sorted(encontros)) for chave, encontros in agenda_inicial.items()}
    objetivo, conflitos = avaliar_solucao(agenda, disciplinas, pesos)
    validar_grade({'agenda': agenda, 'nao_alocada': None,
                   'objetivo': objetivo, 'pesos': pesos}, disciplinas, dias, horas)
    inicial = objetivo
    inicio = time.perf_counter()
    completas = candidatos = viaveis = aceitas = 0
    historico = [objetivo]
    parada = None
    varredura_interrompida = melhoria_parcial_aceita = False
    while parada is None:
        if completas >= iteracoes:
            parada = 'limite_iteracoes'
            break
        melhor = None
        melhor_objetivo = objetivo
        for movimento in gerar_movimentos(agenda, estrategia, dias, horas):
            if time.perf_counter() - inicio >= tempo:
                parada = 'limite_tempo'
                break
            if candidatos >= avaliacoes:
                parada = 'limite_avaliacoes'
                break
            candidatos += 1
            vizinha = aplicar_movimento(agenda, movimento)
            if not movimento_viavel(vizinha, movimento, disciplinas, dias, horas):
                continue
            viaveis += 1
            valor, pares = avaliar_solucao(vizinha, disciplinas, pesos)
            if valor < melhor_objetivo:
                melhor = (vizinha, pares)
                melhor_objetivo = valor
        if parada is not None:
            varredura_interrompida = True
            if politica_aceitacao == 'varredura_completa' or melhor is None:
                break
        else:
            completas += 1
        if melhor is None:
            parada = 'otimo_local'
            break
        vizinha, pares = melhor
        validar_grade({'agenda': vizinha, 'nao_alocada': None,
                       'objetivo': melhor_objetivo, 'pesos': pesos},
                      disciplinas, dias, horas)
        agenda, objetivo, conflitos = vizinha, melhor_objetivo, pares
        aceitas += 1
        historico.append(objetivo)
        if varredura_interrompida:
            melhoria_parcial_aceita = True
            break
    duracao = time.perf_counter() - inicio
    validar_grade({'agenda': agenda, 'nao_alocada': None,
                   'objetivo': objetivo, 'pesos': pesos}, disciplinas, dias, horas)
    return {'agenda': agenda, 'pesos': pesos, 'objetivo_inicial': inicial,
            'objetivo': objetivo, 'conflitos': conflitos, 'iteracoes': completas,
            'candidatos_avaliados': candidatos, 'viaveis_avaliados': viaveis,
            'melhorias_aceitas': aceitas, 'criterio_parada': parada,
            'politica_aceitacao': politica_aceitacao,
            'varredura_interrompida': int(varredura_interrompida),
            'melhoria_parcial_aceita': int(melhoria_parcial_aceita),
            'tempo_busca_segundos': duracao, 'nao_alocada': None,
            'historico_objetivos': historico}


def buscar_composta(agenda_inicial, disciplinas, *, tempo=30.0,
                   iteracoes=30, avaliacoes=10000, sequencias=10000,
                   politica_aceitacao='melhor_parcial', dias=DIAS, horas=HORAS):
    """Busca Relocate neutro seguido de Swap melhorador, como uma transição."""
    pesos = OrdenacaoDinamica(disciplinas)
    agenda = {chave: tuple(sorted(encontros)) for chave, encontros in agenda_inicial.items()}
    objetivo, conflitos = avaliar_solucao(agenda, disciplinas, pesos)
    validar_grade({'agenda': agenda, 'nao_alocada': None,
                   'objetivo': objetivo, 'pesos': pesos}, disciplinas, dias, horas)
    inicial = objetivo
    inicio = time.perf_counter()
    completas = movimentos = viaveis = neutros = swaps = 0
    completas_viaveis = avaliadas = repetidas = melhorias = aceitas = 0
    historico = [objetivo]
    parada = None
    varredura_interrompida = melhoria_parcial_aceita = False
    while parada is None:
        if completas >= iteracoes:
            parada = 'limite_iteracoes'
            break
        melhor = None
        melhor_objetivo = objetivo
        valores_finais = {}
        for relocate in gerar_movimentos(agenda, 'relocate', dias, horas):
            if time.perf_counter() - inicio >= tempo:
                parada = 'limite_tempo'
                break
            if movimentos >= avaliacoes:
                parada = 'limite_avaliacoes'
                break
            movimentos += 1
            intermediaria = aplicar_movimento(agenda, relocate)
            if not movimento_viavel(intermediaria, relocate, disciplinas, dias, horas):
                continue
            viaveis += 1
            valor_intermediario, _ = avaliar_solucao(intermediaria, disciplinas, pesos)
            if valor_intermediario != objetivo:  # Fraction: igualdade matemática exata.
                continue
            neutros += 1
            for swap in gerar_movimentos(intermediaria, 'swap', dias, horas):
                if time.perf_counter() - inicio >= tempo:
                    parada = 'limite_tempo'
                    break
                if movimentos >= avaliacoes:
                    parada = 'limite_avaliacoes'
                    break
                movimentos += 1
                swaps += 1
                final = aplicar_movimento(intermediaria, swap)
                if not movimento_viavel(final, swap, disciplinas, dias, horas):
                    continue
                viaveis += 1
                completas_viaveis += 1
                assinatura = tuple((chave, final[chave]) for chave in sorted(final))
                if assinatura in valores_finais:
                    repetidas += 1
                    valor, pares = valores_finais[assinatura]
                else:
                    if avaliadas >= sequencias:
                        parada = 'limite_sequencias'
                        break
                    valor, pares = avaliar_solucao(final, disciplinas, pesos)
                    valores_finais[assinatura] = (valor, pares)
                    avaliadas += 1
                if valor < objetivo:
                    melhorias += 1
                if valor < melhor_objetivo:
                    melhor = (final, pares)
                    melhor_objetivo = valor
            if parada is not None:
                break
        if parada is not None:
            varredura_interrompida = True
            if politica_aceitacao == 'varredura_completa' or melhor is None:
                break
        else:
            completas += 1
        if melhor is None:
            parada = 'otimo_local'
            break
        final, pares = melhor
        validar_grade({'agenda': final, 'nao_alocada': None,
                       'objetivo': melhor_objetivo, 'pesos': pesos},
                      disciplinas, dias, horas)
        agenda, objetivo, conflitos = final, melhor_objetivo, pares
        aceitas += 1
        historico.append(objetivo)
        if varredura_interrompida:
            melhoria_parcial_aceita = True
            break
    duracao = time.perf_counter() - inicio
    validar_grade({'agenda': agenda, 'nao_alocada': None,
                   'objetivo': objetivo, 'pesos': pesos}, disciplinas, dias, horas)
    return {'agenda': agenda, 'pesos': pesos, 'objetivo_inicial': inicial,
            'objetivo': objetivo, 'conflitos': conflitos, 'iteracoes': completas,
            'candidatos_avaliados': movimentos, 'viaveis_avaliados': viaveis,
            'melhorias_aceitas': aceitas, 'criterio_parada': parada,
            'politica_aceitacao': politica_aceitacao,
            'varredura_interrompida': int(varredura_interrompida),
            'melhoria_parcial_aceita': int(melhoria_parcial_aceita),
            'tempo_busca_segundos': duracao, 'nao_alocada': None,
            'historico_objetivos': historico,
            'relocates_neutros_avaliados': neutros, 'swaps_apos_relocate': swaps,
            'sequencias_viaveis': completas_viaveis,
            'sequencias_avaliadas': avaliadas,
            'sequencias_repetidas': repetidas,
            'sequencias_melhorias': melhorias,
            'sequencias_aceitas': aceitas,
            'limite_sequencias': sequencias}


def carregar_solucao(pasta, arquivo_turmas=None):
    """Reconstrói uma grade H1/H2 salva e confere sua métrica original."""
    pasta = Path(pasta)
    raiz = pasta.parent.parent
    if pasta.parent.name != 'runs' or raiz.name not in ('heuristic_h1', 'heuristic_h2'):
        raise ValueError('Informe uma pasta runs/ da H1 ou H2.')
    heuristica = raiz.name.replace('heuristic_', '').upper()
    registros = [linha for linha in ler_consolidado(raiz / 'metrics.csv', heuristica)
                 if linha['id_execucao'] == pasta.name]
    if len(registros) != 1 or registros[0]['status_validacao'] != 'valida':
        raise ValueError('Execução sem grade completa e válida no metrics.csv.')
    metrica = registros[0]
    if metrica['pasta_resultados'] != f'runs/{pasta.name}':
        raise ValueError('Pasta da execução diverge do histórico.')
    periodos = [int(valor) for valor in metrica['periodos'].split()]
    disciplinas = carregar_disciplinas(periodos, arquivo_turmas)
    horarios = ler_horarios(pasta, disciplinas, arquivo_turmas)
    agenda = {}
    for codigo, turma, dia, hora in horarios:
        agenda.setdefault((codigo, turma), []).append((dia, hora))
    agenda = {chave: tuple(sorted(encontros)) for chave, encontros in agenda.items()}
    turmas_registradas = {
        codigo: int(quantidade) for codigo, quantidade in
        (item.split(':') for item in metrica['turmas'].replace(' ', ';').split(';') if item)
    }
    if (turmas_registradas != {codigo: dados['turmas']
                               for codigo, dados in disciplinas.items()} or
            int(metrica['disciplinas_agendadas']) != len(disciplinas)):
        raise ValueError('Disciplinas ou turmas divergem do histórico.')
    pesos = OrdenacaoDinamica(disciplinas)
    objetivo, _ = avaliar_solucao(agenda, disciplinas, pesos)
    validar_grade({'agenda': agenda, 'nao_alocada': None,
                   'objetivo': objetivo, 'pesos': pesos}, disciplinas)
    if not math.isclose(float(objetivo), float(metrica['objetivo']), abs_tol=1e-6):
        raise ValueError('Objetivo da grade difere da métrica original.')
    if int(metrica['disciplinas_nao_agendadas']) != 0:
        raise ValueError('Grade original incompleta.')
    return agenda, disciplinas, metrica, heuristica


def referencia_exata(periodos, disciplinas):
    """Lê incumbente e limite inferior já registrados, sem chamar solver."""
    if any(dados['turmas'] != 1 for dados in disciplinas.values()):
        return {'objetivo_exato': '', 'status_exato': '', 'limite_inferior': '',
                'solver_exato': ''}
    candidatos = []
    for formulacao in ('formulation_1', 'formulation_2'):
        caminho = RAIZ / 'experiments' / formulacao / 'metrics.csv'
        with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
            for linha in csv.DictReader(arquivo):
                if (linha['periodos'].split() != periodos.split() or
                        int(linha['disciplinas']) != len(disciplinas) or
                        not linha['objetivo'] or
                        linha['status'] not in ('otimo_comprovado',
                                                'viavel_sem_otimalidade_comprovada')):
                    continue
                if formulacao == 'formulation_1':
                    turmas = linha['turmas'].replace(';', ' ').split()
                    if any(not item.endswith(':1') for item in turmas):
                        continue
                candidatos.append(linha)
    if not candidatos:
        return {'objetivo_exato': '', 'status_exato': '', 'limite_inferior': '',
                'solver_exato': ''}
    melhor = min(candidatos, key=lambda linha: float(linha['objetivo']))
    limites = [float(linha['melhor_limite']) for linha in candidatos
               if linha['melhor_limite'] and math.isfinite(float(linha['melhor_limite']))]
    return {'objetivo_exato': float(melhor['objetivo']),
            'status_exato': melhor['status'],
            'limite_inferior': max(limites) if limites else '',
            'solver_exato': melhor['solver']}


def executar(pasta_origem, estrategia, raiz, tempo, iteracoes, avaliacoes,
             arquivo_turmas=None, sequencias=10000, id_experimento=None,
             politica_aceitacao='melhor_parcial', iteracoes_ils=10,
             perturbacoes=2, seed=0, estrategia_interna='combinada',
             tentativas_perturbacao=100):
    agenda, disciplinas, metrica, heuristica = carregar_solucao(
        pasta_origem, arquivo_turmas)
    resultado = buscar(agenda, disciplinas, estrategia, tempo=tempo,
                       iteracoes=iteracoes, avaliacoes=avaliacoes,
                       sequencias=sequencias,
                       politica_aceitacao=politica_aceitacao,
                       iteracoes_ils=iteracoes_ils, perturbacoes=perturbacoes,
                       seed=seed, estrategia_interna=estrategia_interna,
                       tentativas_perturbacao=tentativas_perturbacao)
    nome_estrategia = (f'ils_{estrategia_interna}' if estrategia == 'ils'
                      else estrategia)
    identificador = (f'{Path(pasta_origem).name}_{nome_estrategia}_'
                     f'{datetime.now():%Y%m%d_%H%M%S_%f}')
    destino = Path(raiz) / 'runs' / identificador
    exportar_resultado(destino, resultado, disciplinas, resultado['conflitos'])
    inicial, final = resultado['objetivo_inicial'], resultado['objetivo']
    construcao = float(metrica['tempo_segundos'])
    selecao = ('diversidade' if metrica['metodo'] == 'H2 - com diversidade'
               else 'custo' if heuristica == 'H2' else '')
    registro = {
        'heuristica': heuristica, 'instancia': instancia_curta(metrica['periodos']),
        'estrategia': estrategia,
        'busca_interna': estrategia_interna if estrategia == 'ils' else '',
        'politica_aceitacao': politica_aceitacao,
        'selecao': selecao,
        'n': metrica.get('candidatos', ''), 'k': metrica.get('k', ''),
        'objetivo_inicial': float(inicial), 'objetivo_final': float(final),
        'melhoria_absoluta': float(inicial - final),
        'melhoria_percentual': float((inicial - final) / inicial * 100) if inicial else 0.0,
        'tempo_busca_segundos': resultado['tempo_busca_segundos'],
        'criterio_parada': resultado['criterio_parada'],
        'varredura_interrompida': resultado['varredura_interrompida'],
        'melhoria_parcial_aceita': resultado['melhoria_parcial_aceita'],
        'iteracoes': resultado['iteracoes'],
        'candidatos_avaliados': resultado['candidatos_avaliados'],
        'viaveis_avaliados': resultado['viaveis_avaliados'],
        'melhorias_aceitas': resultado['melhorias_aceitas'],
        'tempo_total_segundos': construcao + resultado['tempo_busca_segundos'],
        'tempo_construcao_segundos': construcao,
        'limite_tempo_s': tempo, 'limite_iteracoes': iteracoes,
        'limite_avaliacoes': avaliacoes,
        'limite_sequencias': sequencias if (estrategia == 'relocate_swap' or
                                         estrategia == 'ils' and
                                         estrategia_interna == 'relocate_swap') else '',
        'status_validacao': 'valida',
        'id_experimento': id_experimento or identificador,
        'id_execucao': identificador,
        'id_solucao_inicial': metrica['id_execucao'],
        'pasta_resultados': f'runs/{identificador}',
        'data_hora': data_do_identificador(identificador),
    }
    registro.update({chave: resultado.get(chave, '') for chave in
                     (*COMPOUND_COLUMNS, *ILS_COLUMNS)})
    acrescentar_csv(Path(raiz) / 'metrics.csv', [registro], METRIC_COLUMNS,
                    ('id_execucao',))
    return registro


def comparar(pastas, raiz, tempo, iteracoes, avaliacoes, arquivo_turmas=None,
            sequencias=10000, politica_aceitacao='melhor_parcial',
            comparar_politicas=False, estrategias=None, iteracoes_ils=10,
            perturbacoes=2, seed=0, estrategia_interna='combinada',
            tentativas_perturbacao=100, comparar_buscas_internas=False):
    """Acrescenta uma rodada ao histórico comum e recalcula o resumo."""
    experimento = f'{datetime.now():%Y%m%d_%H%M%S_%f}'
    linhas = []
    for pasta in pastas:
        agenda, disciplinas, metrica, heuristica = carregar_solucao(pasta, arquivo_turmas)
        inicial, _ = avaliar_solucao(agenda, disciplinas, OrdenacaoDinamica(disciplinas))
        referencia = referencia_exata(metrica['periodos'], disciplinas)
        base = {'instancia': instancia_curta(metrica['periodos']), 'heuristica': heuristica,
                'id_solucao_inicial': metrica['id_execucao'], 'id_experimento': experimento,
                'selecao': ('diversidade' if metrica['metodo'] == 'H2 - com diversidade'
                           else 'custo' if heuristica == 'H2' else ''),
                'n': metrica.get('candidatos', ''), 'k': metrica.get('k', '')}
        construcao = float(metrica['tempo_segundos'])
        linhas.append({**base, **referencia, 'estrategia': 'sem_busca',
                       'busca_interna': '',
                       'politica_aceitacao': '',
                       'objetivo_inicial': float(inicial), 'objetivo_final': float(inicial),
                       'melhoria_absoluta': 0.0, 'melhoria_percentual': 0.0,
                       'tempo_construcao_segundos': construcao,
                       'tempo_busca_segundos': 0.0, 'tempo_total_segundos': construcao,
                       'candidatos_avaliados': 0, 'viaveis_avaliados': 0,
                       'melhorias_aceitas': 0, 'iteracoes': 0,
                       'criterio_parada': 'baseline', 'status_validacao': 'valida',
                       'varredura_interrompida': 0, 'melhoria_parcial_aceita': 0,
                       'id_execucao': '', 'pasta_resultados': '',
                       'data_hora': data_do_identificador(experimento),
                       'limite_tempo_s': tempo, 'limite_iteracoes': iteracoes,
                       'limite_avaliacoes': avaliacoes, 'limite_sequencias': sequencias,
                       **{chave: '' for chave in (*COMPOUND_COLUMNS, *ILS_COLUMNS)}})
        politicas = POLITICAS_ACEITACAO if comparar_politicas else (politica_aceitacao,)
        for estrategia in ESTRATEGIAS if estrategias is None else estrategias:
            internas = (('combinada', 'relocate_swap')
                        if estrategia == 'ils' and comparar_buscas_internas
                        else (estrategia_interna,))
            for interna in internas:
                for politica in politicas:
                    registro = executar(pasta, estrategia, raiz, tempo, iteracoes,
                                        avaliacoes, arquivo_turmas, sequencias,
                                        experimento, politica, iteracoes_ils,
                                        perturbacoes, seed, interna,
                                        tentativas_perturbacao)
                    linhas.append({**registro, **referencia})
    destino = Path(raiz) / 'comparisons'
    acrescentar_csv(destino / 'results.csv', linhas, RESULT_COLUMNS,
                    ('id_experimento', 'id_solucao_inicial', 'estrategia',
                     'busca_interna', 'politica_aceitacao'))
    resumo = resumir_resultados(ler_csv(destino / 'results.csv', RESULT_COLUMNS))
    escrever_csv(destino / 'summary.csv', resumo, SUMMARY_COLUMNS)
    return destino, linhas, [linha for linha in resumo if linha['id_experimento'] == experimento]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('execucoes', nargs='+', type=Path,
                        help='Pastas runs/ de soluções viáveis H1 ou H2')
    parser.add_argument('--estrategia', choices=ESTRATEGIAS, default='combinada')
    parser.add_argument('--comparar', action='store_true')
    parser.add_argument('--estrategias', nargs='+', choices=ESTRATEGIAS,
                        help='Com --comparar, executa apenas as estratégias indicadas')
    parser.add_argument('--comparar-politicas', action='store_true',
                        help='Com --comparar, executa as duas políticas sobre cada grade inicial')
    parser.add_argument('--comparar-buscas-internas', action='store_true',
                        help='Com --comparar, executa ILS com combinada e relocate_swap')
    parser.add_argument('--politica-aceitacao', choices=POLITICAS_ACEITACAO,
                        default='melhor_parcial')
    parser.add_argument('--tempo', type=float, default=30.0)
    parser.add_argument('--iteracoes', type=int, default=30)
    parser.add_argument('--avaliacoes', type=int, default=10000)
    parser.add_argument('--sequencias', type=int, default=10000,
                        help='Máximo de soluções finais distintas avaliadas na busca composta')
    parser.add_argument('--iteracoes-ils', type=int, default=10)
    parser.add_argument('--perturbacoes', type=int, default=2)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--estrategia-interna', choices=(*ESTRATEGIAS_SIMPLES,
                        'relocate_swap'), default='combinada')
    parser.add_argument('--tentativas-perturbacao', type=int, default=100)
    parser.add_argument('--turmas', type=Path)
    parser.add_argument('--saida', type=Path,
                        default=RAIZ / 'experiments/local_search')
    args = parser.parse_args()
    if args.tempo <= 0 or args.iteracoes < 1 or args.avaliacoes < 1 or args.sequencias < 1:
        parser.error('--tempo, --iteracoes, --avaliacoes e --sequencias devem ser positivos')
    if args.comparar_politicas and not args.comparar:
        parser.error('--comparar-politicas requer --comparar')
    if args.estrategias and not args.comparar:
        parser.error('--estrategias requer --comparar')
    if args.comparar_buscas_internas and not args.comparar:
        parser.error('--comparar-buscas-internas requer --comparar')
    if (args.iteracoes_ils < 1 or args.perturbacoes < 1 or
            args.tentativas_perturbacao < 1):
        parser.error('Limites da ILS devem ser positivos')
    if args.comparar:
        destino, linhas, _ = comparar(args.execucoes, args.saida, args.tempo,
                                     args.iteracoes, args.avaliacoes, args.turmas,
                                     args.sequencias, args.politica_aceitacao,
                                     args.comparar_politicas, args.estrategias,
                                     args.iteracoes_ils, args.perturbacoes,
                                     args.seed, args.estrategia_interna,
                                     args.tentativas_perturbacao,
                                     args.comparar_buscas_internas)
        for linha in linhas:
            print(f'{linha["heuristica"]} {linha["instancia"]} {linha["estrategia"]} '
                  f'{linha["busca_interna"]} {linha["politica_aceitacao"]}: '
                  f'{linha["objetivo_inicial"]:.6f} -> '
                  f'{linha["objetivo_final"]:.6f} ({linha["criterio_parada"]})')
        print(f'Tabelas: {destino}')
    else:
        for pasta in args.execucoes:
            registro = executar(pasta, args.estrategia, args.saida, args.tempo,
                                args.iteracoes, args.avaliacoes, args.turmas,
                                args.sequencias,
                                politica_aceitacao=args.politica_aceitacao,
                                iteracoes_ils=args.iteracoes_ils,
                                perturbacoes=args.perturbacoes,
                                seed=args.seed,
                                estrategia_interna=args.estrategia_interna,
                                tentativas_perturbacao=args.tentativas_perturbacao)
            print(f'{registro["heuristica"]} {registro["id_solucao_inicial"]}: '
                  f'{registro["objetivo_inicial"]:.6f} -> '
                  f'{registro["objetivo_final"]:.6f} '
                  f'({registro["criterio_parada"]}) | '
                  f'{Path(args.saida) / registro["pasta_resultados"]}')


if __name__ == '__main__':
    main()
