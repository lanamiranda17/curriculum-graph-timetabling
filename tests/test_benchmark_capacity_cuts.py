import importlib.util
from pathlib import Path
import unittest


CAMINHO = Path(__file__).resolve().parents[1] / 'experiments/development/formulation_2/scripts/benchmark_a9_capacidade.py'
especificacao = importlib.util.spec_from_file_location('benchmark_capacity_cuts', CAMINHO)
benchmark = importlib.util.module_from_spec(especificacao)
especificacao.loader.exec_module(benchmark)


class TesteAmostragemBenchmark(unittest.TestCase):
    def test_amostras_nao_interpolam_nem_propagam_apos_termino(self):
        eventos = [dict(tempo_s=1, tipo='incumbent', incumbent=20,
                        best_bound=None, nos=0, solucoes=1),
                   dict(tempo_s=8, tipo='progresso', incumbent=20,
                        best_bound=5, nos=10, solucoes=1),
                   dict(tempo_s=12, tipo='final', incumbent=18,
                        best_bound=6, nos=25, solucoes=2)]
        amostras = benchmark.amostrar(eventos, 12, pontos=(0, 5, 10, 15))
        self.assertIsNone(amostras[0].get('incumbent'))
        self.assertEqual(amostras[1]['incumbent'], 20)
        self.assertIsNone(amostras[1]['best_bound'])
        self.assertEqual(amostras[2]['best_bound'], 5)
        self.assertEqual(amostras[2]['nos'], 10)
        self.assertEqual(amostras[3]['tipo'], 'fora_da_execucao')
        self.assertNotIn('incumbent', amostras[3])

    def test_gap_sem_incumbent_e_indefinido(self):
        self.assertIsNone(benchmark.gap(None, 5))
        self.assertEqual(benchmark.gap(20, 5), 75)


if __name__ == '__main__':
    unittest.main()
