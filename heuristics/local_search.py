"""Busca local determinística para grades completas da H1 e da H2."""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime
from itertools import combinations
import math
from pathlib import Path
import time

from data.load_courses import (DIAS, HORAS, adicionar_argumentos_instancia,
                               carregar_disciplinas, conferir_instancia, configuracao_instancia,
                               identificador_instancia, instancia_personalizada, ler_instancia,
                               parametros_instancia, quantidade_encontros, raiz_experimento,
                               registrar_instancia)
from experiments.heuristic_metrics import ler_consolidado
from experiments.local_search_results import (
    COMPOUND_COLUMNS, METRIC_COLUMNS, RESULT_COLUMNS, SUMMARY_COLUMNS,
    acrescentar_csv, data_do_identificador, escrever_csv, instancia_curta,
    ler_csv, resumir_resultados,
)
from experiments.validate_fixed_schedule import ler_horarios, metodo_grade
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, colidem, exportar_resultado, validar_grade


ESTRATEGIAS_SIMPLES = ('swap', 'relocate', 'combinada')
ESTRATEGIAS = (*ESTRATEGIAS_SIMPLES, 'relocate_swap')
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
        if len(encontros) != quantidade_encontros(disciplinas[codigo]):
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
           politica_aceitacao='melhor_parcial', dias=DIAS, horas=HORAS):
    """Best improvement; por padrão aproveita a melhor melhoria parcial."""
    if tempo <= 0 or iteracoes < 1 or avaliacoes < 1 or sequencias < 1:
        raise ValueError('Limites devem ser positivos.')
    if estrategia not in ESTRATEGIAS:
        raise ValueError(f'Estratégia desconhecida: {estrategia}')
    if politica_aceitacao not in POLITICAS_ACEITACAO:
        raise ValueError(f'Política de aceitação desconhecida: {politica_aceitacao}')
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


def carregar_solucao(pasta, arquivo_turmas=None, *, dias=DIAS, horas=HORAS,
                     arquivo_encontros=None, arquivo_pesos=None, dados=None, excluir=()):
    """Reconstrói uma grade H1/H2 salva e confere sua métrica original."""
    pasta = Path(pasta)
    raiz = pasta.parent.parent
    heuristica = metodo_grade(pasta)
    if heuristica not in ('H1', 'H2'):
        raise ValueError('Informe uma pasta runs/ da H1 ou H2.')
    registros = [linha for linha in ler_consolidado(raiz / 'metrics.csv', heuristica)
                 if linha['id_execucao'] == pasta.name]
    if len(registros) != 1 or registros[0]['status_validacao'] != 'valida':
        raise ValueError('Execução sem grade completa e válida no metrics.csv.')
    metrica = registros[0]
    if metrica['pasta_resultados'] != f'runs/{pasta.name}':
        raise ValueError('Pasta da execução diverge do histórico.')
    periodos = [int(valor) for valor in metrica['periodos'].split()]
    disciplinas = carregar_disciplinas(periodos, arquivo_turmas, dias=dias, horas=horas,
                                         arquivo_encontros=arquivo_encontros, arquivo_pesos=arquivo_pesos,
                                         dados=dados, excluir=excluir)
    horarios = ler_horarios(pasta, disciplinas, arquivo_turmas, dias=dias, horas=horas)
    conferir_instancia(pasta, disciplinas, dias, horas, dados=dados, periodos=periodos)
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
                   'objetivo': objetivo, 'pesos': pesos}, disciplinas, dias, horas)
    if not math.isclose(float(objetivo), float(metrica['objetivo']), abs_tol=1e-6):
        raise ValueError('Objetivo da grade difere da métrica original.')
    if int(metrica['disciplinas_nao_agendadas']) != 0:
        raise ValueError('Grade original incompleta.')
    return agenda, disciplinas, metrica, heuristica


def configuracao_exata_de_referencia(registro):
    opcoes = registro.get('parametros', {})
    return (registro.get('metodo') == 'formulation_2' and opcoes.get('formulacao') == 'agregada' and
            opcoes.get('max_cortes_subconjuntos', 0) > 0 and
            all(opcoes.get(chave) for chave in ('horarios_reduzidos', 'fortalecer_capacidade',
                                               'fortalecer_subconjuntos', 'cortes_lider',
                                               'quebrar_simetria')))


def referencia_exata(periodos, disciplinas, dias=DIAS, horas=HORAS, *, dados=None, fase=None):
    """Lê incumbente e limite inferior já registrados, sem chamar solver."""
    personalizada = instancia_personalizada(disciplinas, dias, horas)
    periodos_lista = [int(p) for p in periodos.split()]
    configuracao = configuracao_instancia(disciplinas, dias, horas, dados=dados, periodos=periodos_lista)
    identificador = identificador_instancia(configuracao)
    raiz = raiz_experimento(dados, fase)
    candidatos = []
    formulacoes = ('formulation_2',) if dados is not None else ('formulation_1', 'formulation_2')
    for formulacao in formulacoes:
        caminho = raiz / formulacao / 'metrics.csv'
        if not caminho.is_file():
            continue
        with caminho.open(encoding='utf-8-sig', newline='') as arquivo:
            for linha in csv.DictReader(arquivo):
                pasta_execucao = (caminho.parent / linha['log']).parent
                registro = ler_instancia(pasta_execucao)
                if dados is not None:
                    if (registro.get('id_instancia') == identificador and
                            registro.get('instancia') == configuracao and
                            configuracao_exata_de_referencia(registro) and
                            registro.get('fase') == (fase or 'evaluation') and
                            linha['status'] != 'inviavel'):
                        if not (pasta_execucao / 'horarios.csv').is_file():
                            linha['objetivo'] = ''
                        candidatos.append(linha)
                    continue
                if (linha['periodos'].split() != periodos.split() or
                        int(linha['disciplinas']) != len(disciplinas) or
                        not linha['objetivo'] or
                        linha['status'] not in ('otimo_comprovado',
                                                'viavel_sem_otimalidade_comprovada')):
                    continue
                if registro:
                    if registro != configuracao:
                        continue
                elif personalizada:
                    continue
                elif formulacao == 'formulation_1':
                    turmas = linha['turmas'].replace(';', ' ').split()
                    if any(not item.endswith(':1') for item in turmas):
                        continue
                candidatos.append(linha)
    return resumir_referencia_exata(candidatos)


def resumir_referencia_exata(candidatos):
    viaveis = [linha for linha in candidatos
               if linha['objetivo'] and math.isfinite(float(linha['objetivo']))]
    melhor = min(viaveis, key=lambda linha: float(linha['objetivo'])) if viaveis else None
    limites = [float(linha['melhor_limite']) for linha in candidatos
               if linha['melhor_limite'] and math.isfinite(float(linha['melhor_limite']))]
    return {'objetivo_exato': float(melhor['objetivo']) if melhor else '',
            'status_exato': melhor['status'] if melhor else '',
            'limite_inferior': max(limites) if limites else '',
            'solver_exato': melhor['solver'] if melhor else ''}


def executar(pasta_origem, estrategia, raiz, tempo, iteracoes, avaliacoes,
             arquivo_turmas=None, sequencias=10000, id_experimento=None,
             politica_aceitacao='melhor_parcial', *, dias=DIAS, horas=HORAS,
             arquivo_encontros=None, arquivo_pesos=None, dados=None, excluir=(), fase=None):
    agenda, disciplinas, metrica, heuristica = carregar_solucao(
        pasta_origem, arquivo_turmas, dias=dias, horas=horas,
        arquivo_encontros=arquivo_encontros, arquivo_pesos=arquivo_pesos, dados=dados, excluir=excluir)
    resultado = buscar(agenda, disciplinas, estrategia, tempo=tempo,
                       iteracoes=iteracoes, avaliacoes=avaliacoes,
                       sequencias=sequencias,
                       politica_aceitacao=politica_aceitacao, dias=dias, horas=horas)
    identificador = (f'{Path(pasta_origem).name}_{estrategia}_'
                     f'{datetime.now():%Y%m%d_%H%M%S_%f}')
    destino = Path(raiz) / 'runs' / identificador
    destino.mkdir(parents=True)
    exportar_resultado(destino, resultado, disciplinas, resultado['conflitos'])
    registrar_instancia(
        destino, disciplinas, dias, horas, dados=dados, fase=fase, metodo='local_search',
        periodos=[int(p) for p in metrica['periodos'].split()],
        parametros=dict(estrategia=estrategia, politica_aceitacao=politica_aceitacao,
                        tempo=tempo, iteracoes=iteracoes, avaliacoes=avaliacoes, sequencias=sequencias,
                        id_solucao_inicial=metrica['id_execucao'], heuristica=heuristica,
                        configuracao_inicial=ler_instancia(pasta_origem).get('parametros', {})),
    )
    inicial, final = resultado['objetivo_inicial'], resultado['objetivo']
    construcao = float(metrica['tempo_segundos'])
    selecao = ('diversidade' if metrica['metodo'] == 'H2 - com diversidade'
               else 'custo' if heuristica == 'H2' else '')
    registro = {
        'heuristica': heuristica, 'instancia': instancia_curta(metrica['periodos']),
        'estrategia': estrategia, 'busca_interna': '',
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
        'limite_sequencias': sequencias if estrategia == 'relocate_swap' else '',
        'status_validacao': 'valida',
        'id_experimento': id_experimento or identificador,
        'id_execucao': identificador,
        'id_solucao_inicial': metrica['id_execucao'],
        'pasta_resultados': f'runs/{identificador}',
        'data_hora': data_do_identificador(identificador),
    }
    registro.update({chave: resultado.get(chave, '') for chave in COMPOUND_COLUMNS})
    acrescentar_csv(Path(raiz) / 'metrics.csv', [registro], METRIC_COLUMNS,
                    ('id_execucao',))
    return registro


def comparar(pastas, raiz, tempo, iteracoes, avaliacoes, arquivo_turmas=None,
            sequencias=10000, politica_aceitacao='melhor_parcial',
            comparar_politicas=False, estrategias=None, *, dias=DIAS, horas=HORAS,
            arquivo_encontros=None, arquivo_pesos=None, dados=None, excluir=(), fase=None):
    """Acrescenta uma rodada ao histórico comum e recalcula o resumo."""
    experimento = f'{datetime.now():%Y%m%d_%H%M%S_%f}'
    linhas = []
    parametros = dict(dias=dias, horas=horas, arquivo_encontros=arquivo_encontros,
                      arquivo_pesos=arquivo_pesos, dados=dados, excluir=excluir)
    for pasta in pastas:
        agenda, disciplinas, metrica, heuristica = carregar_solucao(pasta, arquivo_turmas, **parametros)
        inicial, _ = avaliar_solucao(agenda, disciplinas, OrdenacaoDinamica(disciplinas))
        referencia = referencia_exata(metrica['periodos'], disciplinas, dias, horas, dados=dados, fase=fase)
        identidade = {'id_instancia': ler_instancia(pasta)['id_instancia']} if dados is not None else {}
        base = {'instancia': instancia_curta(metrica['periodos']), 'heuristica': heuristica,
                'id_solucao_inicial': metrica['id_execucao'], 'id_experimento': experimento,
                'selecao': ('diversidade' if metrica['metodo'] == 'H2 - com diversidade'
                           else 'custo' if heuristica == 'H2' else ''),
                'n': metrica.get('candidatos', ''), 'k': metrica.get('k', '')}
        construcao = float(metrica['tempo_segundos'])
        linhas.append({**base, **referencia, **identidade, 'estrategia': 'sem_busca',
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
                       **{chave: '' for chave in COMPOUND_COLUMNS}})
        politicas = POLITICAS_ACEITACAO if comparar_politicas else (politica_aceitacao,)
        for estrategia in ESTRATEGIAS if estrategias is None else estrategias:
            for politica in politicas:
                registro = executar(pasta, estrategia, raiz, tempo, iteracoes,
                                    avaliacoes, arquivo_turmas, sequencias,
                                    experimento, politica, fase=fase, **parametros)
                linhas.append({**registro, **referencia, **identidade})
    destino = Path(raiz) / 'comparisons'
    adicionais = ('id_instancia',) if dados is not None else ()
    campos = (*RESULT_COLUMNS, *adicionais)
    acrescentar_csv(destino / 'results.csv', linhas, campos,
                    ('id_experimento', 'id_solucao_inicial', 'estrategia',
                     'busca_interna', 'politica_aceitacao'))
    resumo = resumir_resultados(ler_csv(destino / 'results.csv', campos))
    campos_resumo = (*SUMMARY_COLUMNS, *adicionais, 'selecao', 'n', 'k') if adicionais else SUMMARY_COLUMNS
    escrever_csv(destino / 'summary.csv', resumo, campos_resumo)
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
    parser.add_argument('--politica-aceitacao', choices=POLITICAS_ACEITACAO,
                        default='melhor_parcial')
    parser.add_argument('--tempo', type=float, default=30.0)
    parser.add_argument('--iteracoes', type=int, default=30)
    parser.add_argument('--avaliacoes', type=int, default=10000)
    parser.add_argument('--sequencias', type=int, default=10000,
                        help='Máximo de soluções finais distintas avaliadas na busca composta')
    adicionar_argumentos_instancia(parser)
    parser.add_argument('--saida', type=Path)
    args = parser.parse_args()
    if args.tempo <= 0 or args.iteracoes < 1 or args.avaliacoes < 1 or args.sequencias < 1:
        parser.error('--tempo, --iteracoes, --avaliacoes e --sequencias devem ser positivos')
    if args.comparar_politicas and not args.comparar:
        parser.error('--comparar-politicas requer --comparar')
    if args.estrategias and not args.comparar:
        parser.error('--estrategias requer --comparar')
    try:
        parametros = parametros_instancia(args)
        fase = args.fase
        if fase is None:
            fases = {ler_instancia(pasta).get('fase') for pasta in args.execucoes} - {None}
            if len(fases) > 1:
                raise ValueError('Informe --fase para definir a saída de execuções de etapas diferentes.')
            fase = next(iter(fases), None)
        args.saida = args.saida or raiz_experimento(args.dados, fase) / 'local_search'
        if args.comparar:
            destino, linhas, _ = comparar(args.execucoes, args.saida, args.tempo,
                                         args.iteracoes, args.avaliacoes, args.turmas,
                                         args.sequencias, args.politica_aceitacao,
                                         args.comparar_politicas, args.estrategias, fase=fase, **parametros)
            for linha in linhas:
                print(f'{linha["heuristica"]} {linha["instancia"]} {linha["estrategia"]} '
                      f'{linha["politica_aceitacao"]}: '
                      f'{linha["objetivo_inicial"]:.6f} -> '
                      f'{linha["objetivo_final"]:.6f} ({linha["criterio_parada"]})')
            print(f'Tabelas: {destino}')
        else:
            for pasta in args.execucoes:
                registro = executar(pasta, args.estrategia, args.saida, args.tempo,
                                    args.iteracoes, args.avaliacoes, args.turmas,
                                    args.sequencias,
                                    politica_aceitacao=args.politica_aceitacao, fase=fase, **parametros)
                print(f'{registro["heuristica"]} {registro["id_solucao_inicial"]}: '
                      f'{registro["objetivo_inicial"]:.6f} -> '
                      f'{registro["objetivo_final"]:.6f} '
                      f'({registro["criterio_parada"]}) | '
                      f'{Path(args.saida) / registro["pasta_resultados"]}')
    except (ValueError, OSError) as erro:
        parser.error(str(erro))


if __name__ == '__main__':
    main()
