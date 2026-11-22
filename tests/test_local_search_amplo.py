from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from heuristics.greedy import avaliar_solucao, validar_grade
from experiments.local_search_results import METRIC_COLUMNS, RESULT_COLUMNS, ler_csv
from heuristics.local_search import Movimento, buscar, carregar_solucao, comparar


H2_7 = (Path(__file__).resolve().parents[1] / 'experiments/heuristic_h2/runs/'
        'P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087')
H2_3 = (Path(__file__).resolve().parents[1] / 'experiments/heuristic_h2/runs/'
        'P1-2-3_h2_k1_n10_20261121_092801_089070')


class TesteRelocateSwapAmplo(unittest.TestCase):
    def setUp(self):
        self.disciplinas = {
            codigo: {'periodo': periodo, 'creditos': 2, 'turmas': 1, 'criticidade': 1}
            for periodo, codigo in enumerate('ABCD', 1)
        }
        self.agenda = {(codigo, 1): (horario,) for codigo, horario in (
            ('A', (0, 7)), ('B', (0, 9)), ('C', (1, 7)), ('D', (1, 9)))}
        self.relocates = tuple(
            Movimento('relocate', ('A', 1), (0, 7), (2, hora))
            for hora in (7, 9, 11))
        self.swap = Movimento('swap', ('B', 1), (0, 9), (1, 7), ('C', 1))

    def movimentos(self, _agenda, estrategia, _dias, _horas):
        return iter(self.relocates if estrategia == 'relocate' else (self.swap,))

    def avaliar(self, agenda, _disciplinas, _pesos):
        posicao_a = agenda['A', 1][0]
        if posicao_a == (0, 7):
            return 10, []
        if agenda['B', 1] == ((0, 9),):
            return {(2, 7): 10, (2, 9): 4, (2, 11): 12}[posicao_a], []
        return {(2, 7): 9, (2, 9): 7, (2, 11): 6}[posicao_a], []

    def executar(self, estrategia, **limites):
        with patch('heuristics.local_search.gerar_movimentos', side_effect=self.movimentos), \
                patch('heuristics.local_search.avaliar_solucao', side_effect=self.avaliar), \
                patch('heuristics.local_search.validar_grade'):
            return buscar(self.agenda, self.disciplinas, estrategia, tempo=5,
                          iteracoes=1, avaliacoes=100, sequencias=100,
                          dias=range(3), horas=(7, 9, 11), **limites)

    def test_tres_categorias_e_melhoria_da_sequencia_completa(self):
        antigo = self.executar('relocate_swap')
        amplo = self.executar('relocate_swap_amplo')
        self.assertEqual(antigo['objetivo'], 9)
        self.assertEqual(antigo['relocates_neutros_avaliados'], 1)
        self.assertEqual(antigo['relocates_melhoradores_avaliados'], 0)
        self.assertEqual(antigo['relocates_piora_avaliados'], 0)
        self.assertEqual(amplo['objetivo'], 6)
        self.assertEqual(amplo['agenda']['A', 1], ((2, 11),))
        self.assertEqual(amplo['relocates_neutros_avaliados'], 1)
        self.assertEqual(amplo['relocates_melhoradores_avaliados'], 1)
        self.assertEqual(amplo['relocates_piora_avaliados'], 1)
        for categoria in ('neutro', 'melhorador', 'piora'):
            self.assertEqual(amplo[f'sequencias_melhorias_apos_relocate_{categoria}'], 1)
        self.assertEqual(amplo['sequencias_aceitas_apos_relocate_piora'], 1)
        self.assertEqual(amplo['sequencias_avaliadas'], 3)
        self.assertEqual(amplo['sequencias_melhorias'], 3)
        self.assertEqual(self.agenda['A', 1], ((0, 7),))

    def test_ordem_por_categoria_sem_reavaliar_relocates(self):
        self.relocates = tuple(reversed(self.relocates))
        ordem_swaps = []

        def movimentos(agenda, estrategia, dias, horas):
            if estrategia == 'swap':
                ordem_swaps.append(agenda['A', 1][0])
            return self.movimentos(agenda, estrategia, dias, horas)

        with patch('heuristics.local_search.gerar_movimentos', side_effect=movimentos), \
                patch('heuristics.local_search.avaliar_solucao', side_effect=self.avaliar) as avaliar, \
                patch('heuristics.local_search.validar_grade'):
            resultado = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                              tempo=5, iteracoes=1, avaliacoes=100,
                              dias=range(3), horas=(7, 9, 11))
        self.assertEqual(ordem_swaps, [(2, 7), (2, 9), (2, 11)])
        self.assertEqual(resultado['objetivo'], 6)
        self.assertEqual(resultado['candidatos_avaliados'], 6)
        self.assertEqual(avaliar.call_count, 7)  # inicial, 3 Relocates, 3 grades finais

    def test_classificacao_conta_no_limite_de_avaliacoes(self):
        self.relocates = tuple(reversed(self.relocates))
        with patch('heuristics.local_search.gerar_movimentos', side_effect=self.movimentos), \
                patch('heuristics.local_search.avaliar_solucao', side_effect=self.avaliar), \
                patch('heuristics.local_search.validar_grade'):
            resultado = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                              tempo=5, iteracoes=1, avaliacoes=2,
                              dias=range(3), horas=(7, 9, 11))
        self.assertEqual(resultado['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(resultado['candidatos_avaliados'], 2)
        self.assertEqual(resultado['swaps_apos_relocate'], 0)
        self.assertEqual(resultado['sequencias_aceitas'], 0)
        self.assertEqual(resultado['varredura_interrompida'], 1)

    def test_politicas_e_limites_so_aceitam_sequencia_completa(self):
        with patch('heuristics.local_search.gerar_movimentos', side_effect=self.movimentos), \
                patch('heuristics.local_search.avaliar_solucao', side_effect=self.avaliar), \
                patch('heuristics.local_search.validar_grade'):
            parametros = dict(tempo=5, iteracoes=1, dias=range(3), horas=(7, 9, 11))
            novo = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                          avaliacoes=5, sequencias=100, **parametros)
            velho = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                           avaliacoes=5, sequencias=100,
                           politica_aceitacao='varredura_completa', **parametros)
            incompleto = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                                avaliacoes=1, sequencias=100, **parametros)
            por_sequencias = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                                   avaliacoes=100, sequencias=2, **parametros)
        self.assertEqual((novo['objetivo'], velho['objetivo'], incompleto['objetivo']),
                         (7, 10, 10))
        self.assertEqual(novo['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(novo['melhoria_parcial_aceita'], 1)
        self.assertEqual(velho['melhoria_parcial_aceita'], 0)
        self.assertEqual(incompleto['sequencias_aceitas'], 0)
        self.assertEqual(incompleto['relocates_neutros_avaliados'], 1)
        self.assertEqual(por_sequencias['criterio_parada'], 'limite_sequencias')
        self.assertEqual(por_sequencias['objetivo'], 7)

    def test_swap_inviavel_nao_e_aceito(self):
        def viavel(agenda, movimento, _disciplinas, _dias, _horas):
            return movimento.tipo == 'relocate'

        with patch('heuristics.local_search.gerar_movimentos', side_effect=self.movimentos), \
                patch('heuristics.local_search.avaliar_solucao', side_effect=self.avaliar), \
                patch('heuristics.local_search.movimento_viavel', side_effect=viavel), \
                patch('heuristics.local_search.validar_grade'):
            resultado = buscar(self.agenda, self.disciplinas, 'relocate_swap_amplo',
                              tempo=5, iteracoes=1, avaliacoes=100,
                              dias=range(3), horas=(7, 9, 11))
        self.assertEqual(resultado['objetivo'], 10)
        self.assertEqual(resultado['sequencias_viaveis'], 0)
        self.assertEqual(resultado['melhorias_aceitas'], 0)

    def test_grade_real_permanece_valida(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_7)
        resultado = buscar(agenda, disciplinas, 'relocate_swap_amplo',
                          tempo=10, iteracoes=1, avaliacoes=4000,
                          sequencias=1000)
        validar_grade(resultado, disciplinas)
        self.assertGreater(resultado['sequencias_avaliadas'], 0)
        self.assertEqual(avaliar_solucao(resultado['agenda'], disciplinas,
                                        resultado['pesos'])[0], resultado['objetivo'])
        self.assertLessEqual(resultado['objetivo'], resultado['objetivo_inicial'])

    def test_comparacao_controlada_registra_ambas_estrategias(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino, linhas, _ = comparar([H2_3], Path(pasta), tempo=5,
                                          iteracoes=1, avaliacoes=100,
                                          sequencias=100,
                                          estrategias=('relocate_swap',
                                                       'relocate_swap_amplo'))
            metricas = ler_csv(Path(pasta) / 'metrics.csv', METRIC_COLUMNS)
            resultados = ler_csv(destino / 'results.csv', RESULT_COLUMNS)
            self.assertEqual(len(linhas), 3)
            self.assertEqual(len(metricas), 2)
            self.assertEqual(len(resultados), 3)
            self.assertEqual({r['estrategia'] for r in metricas},
                             {'relocate_swap', 'relocate_swap_amplo'})
            self.assertEqual({r['id_solucao_inicial'] for r in resultados},
                             {H2_3.name})
            self.assertEqual({r['limite_avaliacoes'] for r in metricas}, {'100'})
            self.assertTrue(all(r['politica_aceitacao'] == 'melhor_parcial'
                                for r in metricas))


if __name__ == '__main__':
    unittest.main()
