from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.diagnose_local_search import auditar
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, validar_grade
from heuristics.local_search import (Movimento, aplicar_movimento,
                                     carregar_solucao, movimento_viavel)


RAIZ = Path(__file__).resolve().parents[1] / 'experiments/development'
H2_3 = RAIZ / 'heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070'
H1_7 = RAIZ / 'heuristic_h1/runs/P1-2-3-4-5-6-7_h1_20261121_010154_314492'
H2_7 = (RAIZ / 'heuristic_h2/runs/'
        'P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087')


class TesteDiagnosticoBuscaLocal(unittest.TestCase):
    def test_h2_tres_periodos_varredura_completa(self):
        linhas, resumo = auditar(H2_3, 'combinada', tempo=5,
                                iteracoes=10, avaliacoes=20000)
        self.assertEqual(resumo['processados'], 2028)
        self.assertEqual(resumo['viaveis'], 913)
        self.assertEqual(resumo['melhores'], 0)
        self.assertEqual(resumo['criterio_parada'], 'otimo_local')
        self.assertEqual(resumo['varreduras_parciais'], 0)
        self.assertEqual(sum(linha['processados'] for linha in linhas), 2028)

    def test_limite_nao_certifica_otimo_local_nem_aceita_varredura_parcial(self):
        _, resumo = auditar(H1_7, 'swap', tempo=5,
                           iteracoes=10, avaliacoes=1000,
                           politica_aceitacao='varredura_completa')
        self.assertEqual(resumo['melhores'], 1)
        self.assertEqual(resumo['melhorias_aceitas'], 0)
        self.assertEqual(resumo['iteracoes_completas'], 0)
        self.assertEqual(resumo['criterio_parada'], 'limite_avaliacoes')

    def test_dois_passos_na_h2_sete_periodos(self):
        agenda, disciplinas, _, _ = carregar_solucao(H2_7)
        pesos = OrdenacaoDinamica(disciplinas)
        primeiro = Movimento('relocate', ('GCC123', 1), (2, 13), (2, 15))
        segundo = Movimento('swap', ('GAC108', 1), (4, 7), (4, 15),
                            ('GCC241', 1))
        intermediaria = aplicar_movimento(agenda, primeiro)
        self.assertTrue(movimento_viavel(intermediaria, primeiro, disciplinas))
        self.assertEqual(float(avaliar_solucao(intermediaria, disciplinas, pesos)[0]), 56.0)
        final = aplicar_movimento(intermediaria, segundo)
        self.assertTrue(movimento_viavel(final, segundo, disciplinas))
        objetivo, _ = avaliar_solucao(final, disciplinas, pesos)
        self.assertEqual(float(objetivo), 55.75)
        validar_grade({'agenda': final, 'nao_alocada': None,
                       'objetivo': objetivo, 'pesos': pesos}, disciplinas)


if __name__ == '__main__':
    unittest.main()
