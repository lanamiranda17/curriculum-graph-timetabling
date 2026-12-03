from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from heuristics.greedy import validar_grade
from heuristics.local_search import (Movimento, buscar, carregar_solucao)


RAIZ = Path(__file__).resolve().parents[1] / 'experiments/development'
H2_3 = RAIZ / 'heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070'
H2_7 = (RAIZ / 'heuristic_h2/runs/'
        'P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087')


class TesteBuscaComposta(unittest.TestCase):
    def test_limites_e_preservacao_sem_sequencia_completa(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_3)
        original = agenda.copy()
        por_movimentos = buscar(agenda, disciplinas, 'relocate_swap',
                               tempo=5, iteracoes=5, avaliacoes=1, sequencias=100)
        self.assertEqual(por_movimentos['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(por_movimentos['objetivo'], por_movimentos['objetivo_inicial'])
        por_sequencias = buscar(agenda, disciplinas, 'relocate_swap',
                               tempo=5, iteracoes=5, avaliacoes=10000, sequencias=1)
        self.assertEqual(por_sequencias['criterio_parada'], 'limite_sequencias')
        self.assertEqual(por_sequencias['sequencias_avaliadas'], 1)
        self.assertEqual(por_sequencias['sequencias_aceitas'], 0)
        por_tempo = buscar(agenda, disciplinas, 'relocate_swap',
                          tempo=1e-9, iteracoes=5, avaliacoes=10000,
                          sequencias=10000)
        self.assertEqual(por_tempo['criterio_parada'], 'limite_tempo')
        self.assertEqual(agenda, original)

    def test_rejeita_relocate_inviavel_e_que_piora(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_7)
        movimentos = (
            Movimento('relocate', ('GAC104', 1), (0, 13), (0, 14)),
            Movimento('relocate', ('GAC104', 1), (0, 13), (0, 7)),
        )

        def somente_relocates(_agenda, estrategia, _dias, _horas):
            self.assertEqual(estrategia, 'relocate')
            return iter(movimentos)

        with patch('heuristics.local_search.gerar_movimentos', side_effect=somente_relocates):
            resultado = buscar(agenda, disciplinas, 'relocate_swap',
                              tempo=5, iteracoes=5, avaliacoes=100,
                              sequencias=100)
        self.assertEqual(resultado['criterio_parada'], 'otimo_local')
        self.assertEqual(resultado['swaps_apos_relocate'], 0)
        self.assertEqual(resultado['relocates_neutros_avaliados'], 0)
        self.assertEqual(resultado['agenda'], agenda)

    def test_rejeita_sequencia_final_sem_melhoria(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_7)
        relocate = Movimento('relocate', ('GCC123', 1), (2, 13), (2, 15))
        swap = Movimento('swap', ('GAC104', 1), (0, 13), (3, 13),
                         ('GAC105', 1))

        def somente_sequencia(_agenda, estrategia, _dias, _horas):
            return iter((relocate,)) if estrategia == 'relocate' else iter((swap,))

        with patch('heuristics.local_search.gerar_movimentos', side_effect=somente_sequencia):
            resultado = buscar(agenda, disciplinas, 'relocate_swap',
                              tempo=5, iteracoes=5, avaliacoes=100,
                              sequencias=100)
        self.assertEqual(resultado['relocates_neutros_avaliados'], 1)
        self.assertEqual(resultado['swaps_apos_relocate'], 1)
        self.assertEqual(resultado['sequencias_viaveis'], 1)
        self.assertEqual(resultado['sequencias_melhorias'], 0)
        self.assertEqual(resultado['sequencias_aceitas'], 0)
        self.assertEqual(resultado['agenda'], agenda)

    def test_h2_tres_periodos_otimo_local_composto(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_3)
        primeiro = buscar(agenda, disciplinas, 'relocate_swap',
                         tempo=10, iteracoes=5, avaliacoes=20000,
                         sequencias=10000)
        segundo = buscar(agenda, disciplinas, 'relocate_swap',
                        tempo=10, iteracoes=5, avaliacoes=20000,
                        sequencias=10000)
        self.assertEqual(primeiro['criterio_parada'], 'otimo_local')
        self.assertEqual(primeiro['agenda'], segundo['agenda'])
        self.assertEqual(primeiro['candidatos_avaliados'],
                         segundo['candidatos_avaliados'])
        self.assertEqual(float(primeiro['objetivo']), 13.5)
        validar_grade(primeiro, disciplinas)

    def test_regressao_real_h2_sete_periodos(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_7)
        original = agenda.copy()
        resultado = buscar(agenda, disciplinas, 'relocate_swap',
                          tempo=30, iteracoes=1, avaliacoes=30000,
                          sequencias=10000)
        self.assertLessEqual(float(resultado['objetivo']), 55.75)
        self.assertEqual(resultado['sequencias_aceitas'], 1)
        self.assertEqual(resultado['historico_objetivos'][0], 56)
        self.assertEqual(len(resultado['historico_objetivos']), 2)
        self.assertGreater(resultado['historico_objetivos'][0],
                           resultado['historico_objetivos'][1])
        self.assertEqual(agenda, original)
        validar_grade(resultado, disciplinas)


if __name__ == '__main__':
    unittest.main()
