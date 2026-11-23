from pathlib import Path
from contextlib import redirect_stdout
import io
import sys
import tempfile
import unittest
from unittest.mock import patch

from experiments.local_search_results import (ILS_COLUMNS, METRIC_COLUMNS,
                                              RESULT_COLUMNS, SUMMARY_COLUMNS, ler_csv)
from heuristics.greedy import avaliar_solucao, validar_grade
from heuristics.iterated_local_search import perturbar
from heuristics.local_search import buscar, carregar_solucao, comparar, executar, main


H1_3 = (Path(__file__).resolve().parents[1] / 'experiments/heuristic_h1/runs/'
        'P1-2-3_h1_20261121_010150_940310')


class TesteILS(unittest.TestCase):
    def test_perturbacao_e_resultado_validos_reprodutiveis(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        argumentos = dict(tempo=10, iteracoes=10, avaliacoes=10000,
                          iteracoes_ils=2, perturbacoes=2, seed=7)
        primeiro = buscar(agenda, disciplinas, 'ils', **argumentos)
        segundo = buscar(agenda, disciplinas, 'ils', **argumentos)
        self.assertEqual(primeiro['agenda'], segundo['agenda'])
        self.assertEqual(primeiro['objetivo'], segundo['objetivo'])
        self.assertEqual(primeiro['candidatos_avaliados'],
                         segundo['candidatos_avaliados'])
        self.assertGreater(primeiro['ils_perturbacoes_bem_sucedidas'], 0)
        self.assertLessEqual(primeiro['objetivo'], primeiro['objetivo_inicial'])
        self.assertLessEqual(primeiro['candidatos_avaliados'], 10000)
        validar_grade(primeiro, disciplinas)
        self.assertEqual(avaliar_solucao(primeiro['agenda'], disciplinas,
                                        primeiro['pesos'])[0], primeiro['objetivo'])
        self.assertEqual(agenda, carregar_solucao(H1_3)[0])

    def test_politica_historica_e_parcial_sao_respeitadas(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        argumentos = dict(tempo=5, iteracoes=5, avaliacoes=660,
                          iteracoes_ils=2, perturbacoes=1, seed=1)
        antiga = buscar(agenda, disciplinas, 'ils',
                        politica_aceitacao='varredura_completa', **argumentos)
        nova = buscar(agenda, disciplinas, 'ils', **argumentos)
        self.assertEqual(antiga['objetivo'], antiga['objetivo_inicial'])
        self.assertLess(nova['objetivo'], antiga['objetivo'])
        self.assertEqual(nova['melhoria_parcial_aceita'], 1)
        self.assertEqual(nova['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(nova['ils_iteracoes'], 0)

    def test_estrategias_internas_existentes(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        for interna in ('swap', 'relocate', 'combinada', 'relocate_swap'):
            with self.subTest(interna=interna):
                resultado = buscar(agenda, disciplinas, 'ils', tempo=5,
                                  iteracoes=2, avaliacoes=100, sequencias=100,
                                  iteracoes_ils=1, perturbacoes=1,
                                  estrategia_interna=interna)
                self.assertEqual(resultado['ils_estrategia_interna'], interna)
                self.assertLessEqual(resultado['objetivo'], resultado['objetivo_inicial'])
                validar_grade(resultado, disciplinas)

    def test_solucao_pior_apos_perturbacao_nao_substitui_melhor_global(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        melhor = buscar(agenda, disciplinas, 'relocate', tempo=5,
                       iteracoes=5, avaliacoes=5000)
        pior = buscar(agenda, disciplinas, 'swap', tempo=5,
                     iteracoes=5, avaliacoes=5000)
        self.assertLess(melhor['objetivo'], pior['objetivo'])
        with patch('heuristics.iterated_local_search.buscar',
                   side_effect=(melhor, pior)), \
                patch('heuristics.iterated_local_search.perturbar',
                      return_value=(agenda, 1, None)):
            resultado = buscar(agenda, disciplinas, 'ils', tempo=10,
                              iteracoes=10, avaliacoes=10000,
                              iteracoes_ils=1, perturbacoes=1)
        self.assertEqual(resultado['agenda'], melhor['agenda'])
        self.assertEqual(resultado['objetivo'], melhor['objetivo'])
        self.assertEqual(resultado['ils_melhorias_globais'], 1)
        self.assertEqual(resultado['candidatos_avaliados'],
                         melhor['candidatos_avaliados'] + pior['candidatos_avaliados'] + 1)
        validar_grade(resultado, disciplinas)

    def test_melhoria_da_perturbacao_tambem_e_preservada(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        sem_melhoria = buscar(agenda, disciplinas, 'swap', tempo=5,
                             iteracoes=5, avaliacoes=5000)
        melhor = buscar(agenda, disciplinas, 'relocate', tempo=5,
                       iteracoes=5, avaliacoes=5000)
        with patch('heuristics.iterated_local_search.buscar',
                   side_effect=(sem_melhoria, sem_melhoria)), \
                patch('heuristics.iterated_local_search.perturbar',
                      return_value=(melhor['agenda'], 1, None)):
            resultado = buscar(agenda, disciplinas, 'ils', tempo=10,
                              iteracoes=10, avaliacoes=10000,
                              iteracoes_ils=1, perturbacoes=1)
        self.assertEqual(resultado['agenda'], melhor['agenda'])
        self.assertEqual(resultado['objetivo'], melhor['objetivo'])
        self.assertEqual(resultado['ils_melhorias_globais'], 1)

    def test_sem_movimentos_viaveis_termina_sem_perder_incumbente(self):
        disciplinas = {'A': {'periodo': 1, 'creditos': 2,
                             'turmas': 1, 'criticidade': 1}}
        agenda = {('A', 1): ((0, 7),)}
        resultado = buscar(agenda, disciplinas, 'ils', tempo=5,
                          iteracoes=5, avaliacoes=50, iteracoes_ils=3,
                          perturbacoes=1, dias=(0,), horas=(7,))
        self.assertEqual(resultado['agenda'], agenda)
        self.assertEqual(resultado['criterio_parada'], 'sem_movimento_viavel')
        self.assertEqual(resultado['ils_perturbacoes_incompletas'], 1)
        self.assertEqual(resultado['ils_perturbacoes_bem_sucedidas'], 0)
        validar_grade(resultado, disciplinas, dias=(0,), horas=(7,))

    def test_limite_global_de_tempo_impede_busca_local(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        with patch('heuristics.iterated_local_search.time.perf_counter',
                   side_effect=(0, 1, 1)):
            resultado = buscar(agenda, disciplinas, 'ils', tempo=0.5,
                              iteracoes=5, avaliacoes=100)
        self.assertEqual(resultado['criterio_parada'], 'limite_tempo')
        self.assertEqual(resultado['candidatos_avaliados'], 0)
        self.assertEqual(resultado['ils_iteracoes'], 0)
        self.assertEqual(resultado['agenda'], agenda)

    def test_perturbacao_incompleta_nao_aceita_grade_parcial(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        pesos = buscar(agenda, disciplinas, 'swap', tempo=1,
                      iteracoes=1, avaliacoes=1)['pesos']
        from random import Random
        perturbada, tentativas, motivo = perturbar(
            agenda, disciplinas, pesos, Random(4), quantidade=2,
            tentativas_maximas=1, prazo=float('inf'))
        self.assertIsNone(perturbada)
        self.assertEqual(motivo, 'limite_tentativas_perturbacao')
        self.assertEqual(tentativas, 1)
        self.assertEqual(agenda, carregar_solucao(H1_3)[0])

    def test_limite_de_avaliacoes_tambem_conta_perturbacao(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        pesos = buscar(agenda, disciplinas, 'swap', tempo=1,
                      iteracoes=1, avaliacoes=1)['pesos']
        from random import Random
        perturbada, tentativas, motivo = perturbar(
            agenda, disciplinas, pesos, Random(4), quantidade=2,
            tentativas_maximas=100, prazo=float('inf'), avaliacoes_restantes=1)
        self.assertIsNone(perturbada)
        self.assertEqual(tentativas, 1)
        self.assertEqual(motivo, 'limite_avaliacoes')

    def test_avaliacoes_e_sequencias_restantes_passam_a_busca_seguinte(self):
        agenda, disciplinas, _, _ = carregar_solucao(H1_3)
        objetivo, conflitos = avaliar_solucao(agenda, disciplinas,
                                              buscar(agenda, disciplinas, 'swap',
                                                     tempo=1, iteracoes=1,
                                                     avaliacoes=1)['pesos'])
        def resultado(candidatos, sequencias):
            return {'agenda': agenda, 'objetivo': objetivo, 'conflitos': conflitos,
                    'iteracoes': 0, 'candidatos_avaliados': candidatos,
                    'viaveis_avaliados': candidatos, 'melhorias_aceitas': 0,
                    'sequencias_avaliadas': sequencias,
                    'varredura_interrompida': 1, 'melhoria_parcial_aceita': 0}
        with patch('heuristics.iterated_local_search.buscar',
                   side_effect=(resultado(2, 2), resultado(1, 1))) as interna, \
                patch('heuristics.iterated_local_search.perturbar',
                      return_value=(agenda, 1, None)):
            final = buscar(agenda, disciplinas, 'ils', tempo=10,
                          iteracoes=5, avaliacoes=4, sequencias=3,
                          iteracoes_ils=1, perturbacoes=1,
                          estrategia_interna='relocate_swap')
        self.assertEqual(interna.call_args_list[1].kwargs['avaliacoes'], 1)
        self.assertEqual(interna.call_args_list[1].kwargs['sequencias'], 1)
        self.assertEqual(final['candidatos_avaliados'], 4)
        self.assertEqual(final['ils_avaliacoes_busca_local'], 3)
        self.assertEqual(final['ils_avaliacoes_perturbacao'], 1)
        self.assertEqual(final['sequencias_avaliadas'], 3)

    def test_exportacao_e_comparacao_usam_csvs_existentes(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            registro = executar(H1_3, 'ils', raiz, 5, 5, 660,
                                iteracoes_ils=2, perturbacoes=1, seed=11)
            self.assertEqual(registro['estrategia'], 'ils')
            self.assertEqual(registro['ils_seed'], 11)
            self.assertTrue((raiz / registro['pasta_resultados'] / 'horarios.csv').is_file())
            self.assertEqual(len(ler_csv(raiz / 'metrics.csv', METRIC_COLUMNS)), 1)
            destino, linhas, _ = comparar([H1_3], raiz, 5, 5, 660,
                                          estrategias=('ils',), seed=11)
            self.assertEqual(len(linhas), 2)
            self.assertEqual(len(ler_csv(destino / 'results.csv', RESULT_COLUMNS)), 2)
            self.assertEqual(len(ler_csv(destino / 'summary.csv', SUMMARY_COLUMNS)), 2)
            self.assertEqual(len(ler_csv(raiz / 'metrics.csv', METRIC_COLUMNS)), 2)
            self.assertTrue(all(coluna in METRIC_COLUMNS for coluna in ILS_COLUMNS))

    def test_comparacao_identifica_as_quatro_configuracoes(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            destino, linhas, _ = comparar(
                [H1_3], raiz, tempo=5, iteracoes=2, avaliacoes=1000,
                sequencias=1000, estrategias=('combinada', 'relocate_swap', 'ils'),
                comparar_buscas_internas=True, iteracoes_ils=1, perturbacoes=1)
            pares = {(r['estrategia'], r['busca_interna']) for r in linhas}
            self.assertEqual(pares, {('sem_busca', ''), ('combinada', ''),
                                     ('relocate_swap', ''), ('ils', 'combinada'),
                                     ('ils', 'relocate_swap')})
            resumo = ler_csv(destino / 'summary.csv', SUMMARY_COLUMNS)
            self.assertEqual(len(resumo), 5)
            self.assertEqual({(r['estrategia'], r['busca_interna']) for r in resumo},
                             pares)
            ids = [r['id_execucao'] for r in linhas if r['estrategia'] == 'ils']
            self.assertTrue(any('_ils_combinada_' in nome for nome in ids))
            self.assertTrue(any('_ils_relocate_swap_' in nome for nome in ids))

    def test_cli_estrategia_interna_relocate_swap(self):
        with tempfile.TemporaryDirectory() as temporario:
            argumentos = ['local_search', '--estrategia', 'ils',
                          '--estrategia-interna', 'relocate_swap', '--tempo', '5',
                          '--iteracoes', '2', '--avaliacoes', '100',
                          '--sequencias', '100', '--saida', temporario, str(H1_3)]
            with patch.object(sys, 'argv', argumentos), redirect_stdout(io.StringIO()):
                main()
            registros = ler_csv(Path(temporario) / 'metrics.csv', METRIC_COLUMNS)
            self.assertEqual(registros[0]['busca_interna'], 'relocate_swap')


if __name__ == '__main__':
    unittest.main()
