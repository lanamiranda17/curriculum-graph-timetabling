from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.local_search_results import (METRIC_COLUMNS, RESULT_COLUMNS,
                                              SUMMARY_COLUMNS, ler_csv)
from heuristics.greedy import avaliar_solucao, validar_grade
from heuristics.local_search import (Movimento, buscar, carregar_solucao,
                                     comparar)


RAIZ = Path(__file__).resolve().parents[1] / 'experiments/development'
H1_3 = RAIZ / 'heuristic_h1/runs/P1-2-3_h1_20261121_010150_940310'
H1_7 = RAIZ / 'heuristic_h1/runs/P1-2-3-4-5-6-7_h1_20261121_010154_314492'
H2_7 = (RAIZ / 'heuristic_h2/runs/'
        'P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087')


class TesteAceitacaoParcial(unittest.TestCase):
    def test_varredura_completa_preserva_comportamento_nas_quatro_estrategias(self):
        disciplinas = {'A': {'periodo': 1, 'creditos': 2, 'turmas': 1, 'criticidade': 1},
                       'B': {'periodo': 1, 'creditos': 2, 'turmas': 1, 'criticidade': 1},
                       'C': {'periodo': 2, 'creditos': 2, 'turmas': 1, 'criticidade': 1}}
        agenda = {('A', 1): ((0, 7),), ('B', 1): ((0, 9),), ('C', 1): ((0, 7),)}
        for estrategia in ('swap', 'relocate', 'combinada', 'relocate_swap'):
            with self.subTest(estrategia=estrategia):
                parametros = dict(tempo=5, iteracoes=10, avaliacoes=1000,
                                  sequencias=1000, dias=range(2), horas=(7, 9))
                antiga = buscar(agenda, disciplinas, estrategia,
                                politica_aceitacao='varredura_completa', **parametros)
                nova = buscar(agenda, disciplinas, estrategia,
                              politica_aceitacao='melhor_parcial', **parametros)
                self.assertEqual((nova['agenda'], nova['objetivo'], nova['criterio_parada']),
                                 (antiga['agenda'], antiga['objetivo'], antiga['criterio_parada']))
                self.assertEqual(nova['varredura_interrompida'], 0)
                self.assertEqual(nova['melhoria_parcial_aceita'], 0)
                self.assertEqual(agenda['A', 1], ((0, 7),))

    def test_interrupcao_simples_aceita_melhor_encontrada(self):
        casos = ((H1_3, 'relocate', 660, 17.5),
                 (H1_3, 'combinada', 660, 17.5),
                 (H1_7, 'swap', 578, 63.8))
        for pasta, estrategia, limite, esperado in casos:
            with self.subTest(estrategia=estrategia):
                agenda, disciplinas, _, _ = carregar_solucao(pasta)
                antiga = buscar(agenda, disciplinas, estrategia, tempo=5,
                                iteracoes=5, avaliacoes=limite,
                                politica_aceitacao='varredura_completa')
                nova = buscar(agenda, disciplinas, estrategia, tempo=5,
                              iteracoes=5, avaliacoes=limite)
                self.assertEqual(antiga['objetivo'], antiga['objetivo_inicial'])
                self.assertAlmostEqual(float(nova['objetivo']), esperado)
                self.assertEqual(nova['criterio_parada'], 'limite_avaliacoes')
                self.assertEqual(nova['iteracoes'], 0)
                self.assertEqual(nova['melhorias_aceitas'], 1)
                self.assertEqual(nova['varredura_interrompida'], 1)
                self.assertEqual(nova['melhoria_parcial_aceita'], 1)
                self.assertLess(nova['objetivo'], nova['objetivo_inicial'])
                validar_grade(nova, disciplinas)
                self.assertEqual(avaliar_solucao(nova['agenda'], disciplinas,
                                                 nova['pesos'])[0], nova['objetivo'])

    def test_interrupcao_sem_melhoria_mantem_grade(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        resultado = buscar(agenda, disciplinas, 'combinada', tempo=5,
                          iteracoes=5, avaliacoes=1)
        self.assertEqual(resultado['agenda'], agenda)
        self.assertEqual(resultado['objetivo'], resultado['objetivo_inicial'])
        self.assertEqual(resultado['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(resultado['varredura_interrompida'], 1)
        self.assertEqual(resultado['melhoria_parcial_aceita'], 0)

    def test_limite_de_tempo_aceita_melhoria_parcial(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        melhoria = Movimento('relocate', ('GCC241', 1), (3, 15), (4, 17))

        def movimentos(_agenda, _estrategia, _dias, _horas):
            return iter((melhoria, melhoria))

        with patch('heuristics.local_search.gerar_movimentos', side_effect=movimentos), \
                patch('heuristics.local_search.time.perf_counter',
                      side_effect=(0, 0, 2, 2)):
            resultado = buscar(agenda, disciplinas, 'relocate', tempo=1,
                              iteracoes=5, avaliacoes=100)
        self.assertEqual(resultado['criterio_parada'], 'limite_tempo')
        self.assertEqual(float(resultado['objetivo']), 17.5)
        self.assertEqual(resultado['melhoria_parcial_aceita'], 1)
        validar_grade(resultado, disciplinas)

    def test_composta_aceita_so_sequencia_completa(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_7)
        relocate = Movimento('relocate', ('GCC123', 1), (2, 13), (2, 15))
        swap_bom = Movimento('swap', ('GAC108', 1), (4, 7), (4, 15),
                            ('GCC241', 1))
        swap_extra = Movimento('swap', ('GAC104', 1), (0, 13), (3, 13),
                              ('GAC105', 1))

        def movimentos(_agenda, estrategia, _dias, _horas):
            return iter((relocate,)) if estrategia == 'relocate' else iter((swap_bom, swap_extra))

        with patch('heuristics.local_search.gerar_movimentos', side_effect=movimentos):
            antiga = buscar(agenda, disciplinas, 'relocate_swap', tempo=5,
                            iteracoes=5, avaliacoes=2,
                            politica_aceitacao='varredura_completa')
            nova = buscar(agenda, disciplinas, 'relocate_swap', tempo=5,
                          iteracoes=5, avaliacoes=2)
            incompleta = buscar(agenda, disciplinas, 'relocate_swap', tempo=5,
                                iteracoes=5, avaliacoes=1)
            por_sequencias = buscar(agenda, disciplinas, 'relocate_swap', tempo=5,
                                   iteracoes=5, avaliacoes=10, sequencias=1)
        self.assertEqual(float(antiga['objetivo']), 56.0)
        self.assertEqual(float(nova['objetivo']), 55.75)
        self.assertEqual(nova['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(nova['sequencias_aceitas'], 1)
        self.assertEqual(nova['melhoria_parcial_aceita'], 1)
        self.assertEqual(incompleta['objetivo'], incompleta['objetivo_inicial'])
        self.assertEqual(incompleta['sequencias_aceitas'], 0)
        self.assertEqual(por_sequencias['criterio_parada'], 'limite_sequencias')
        self.assertEqual(float(por_sequencias['objetivo']), 55.75)
        validar_grade(nova, disciplinas)
        self.assertEqual(agenda['GCC123', 1], ((2, 13), (4, 15)))

    def test_comparacao_registra_ambas_politicas_sem_misturar_resumos(self):
        with tempfile.TemporaryDirectory() as pasta_temp:
            raiz = Path(pasta_temp)
            destino, linhas, _ = comparar([H1_3], raiz, 5, 5, 660,
                                          comparar_politicas=True,
                                          estrategias=('swap', 'relocate',
                                                       'combinada', 'relocate_swap'))
            self.assertEqual(len(linhas), 9)
            metricas = ler_csv(raiz / 'metrics.csv', METRIC_COLUMNS)
            resultados = ler_csv(destino / 'results.csv', RESULT_COLUMNS)
            resumo = ler_csv(destino / 'summary.csv', SUMMARY_COLUMNS)
            self.assertEqual((len(metricas), len(resultados), len(resumo)), (8, 9, 9))
            self.assertEqual({r['politica_aceitacao'] for r in metricas},
                             {'melhor_parcial', 'varredura_completa'})
            chaves = {(r['estrategia'], r['politica_aceitacao']) for r in resumo}
            self.assertIn(('relocate', 'melhor_parcial'), chaves)
            self.assertIn(('relocate', 'varredura_completa'), chaves)
            self.assertEqual(sum(r['melhoria_parcial_aceita'] == '1' for r in metricas),
                             sum(r['melhoria_parcial_aceita'] == 1 for r in linhas))


if __name__ == '__main__':
    unittest.main()
