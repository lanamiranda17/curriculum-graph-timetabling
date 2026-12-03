from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.diagnose_local_search import main as diagnosticar
from experiments.local_search_results import (
    DIAGNOSTIC_COLUMNS, ITERATION_COLUMNS, METRIC_COLUMNS, RESULT_COLUMNS,
    SUMMARY_COLUMNS, ler_csv, resumir_resultados,
)
from heuristics.local_search import ESTRATEGIAS


RAIZ = Path(__file__).resolve().parents[1]
H2_3 = RAIZ / 'experiments/development/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070'


class TesteHistoricosBuscaLocal(unittest.TestCase):
    def test_historico_ils_continua_legivel_sem_estrategia_executavel(self):
        self.assertNotIn('ils', ESTRATEGIAS)
        raiz = RAIZ / 'experiments/development/local_search'
        metricas = ler_csv(raiz / 'metrics.csv', METRIC_COLUMNS)
        resultados = ler_csv(raiz / 'comparisons/results.csv', RESULT_COLUMNS)
        resumo = ler_csv(raiz / 'comparisons/summary.csv', SUMMARY_COLUMNS)
        antigas = [linha for linha in metricas if linha['estrategia'] == 'ils']
        self.assertEqual(len(antigas), 8)
        self.assertEqual({linha['busca_interna'] for linha in antigas},
                         {'combinada', 'relocate_swap'})
        self.assertEqual(sum(linha['estrategia'] == 'ils' for linha in resultados), 6)
        self.assertEqual(sum(linha['estrategia'] == 'ils' for linha in resumo), 6)
        for linha in antigas:
            pasta = raiz / linha['pasta_resultados']
            self.assertTrue((pasta / 'horarios.csv').is_file())
            self.assertTrue((pasta / 'conflitos.csv').is_file())

    def test_ordem_colunas_e_resumo_separado_por_rodada(self):
        inicio = ('heuristica', 'instancia', 'estrategia', 'busca_interna',
                  'politica_aceitacao',
                  'selecao', 'n', 'k',
                  'objetivo_inicial', 'objetivo_final', 'melhoria_absoluta',
                  'melhoria_percentual', 'tempo_busca_segundos', 'criterio_parada')
        self.assertEqual(METRIC_COLUMNS[:14], inicio)
        self.assertEqual(RESULT_COLUMNS[:14], inicio)
        self.assertEqual(SUMMARY_COLUMNS[:11], (
            'heuristica', 'estrategia', 'busca_interna', 'politica_aceitacao',
            'instancias', 'qtde_periodos',
            'melhoria_media_percentual',
            'melhoria_mediana_percentual', 'melhor_melhoria_percentual',
            'proporcao_melhoradas', 'tempo_medio_busca_segundos'))
        dados = [
            {'id_experimento': rodada, 'heuristica': 'H1', 'estrategia': 'swap',
             'politica_aceitacao': politica,
             'instancia': instancia,
             'melhoria_percentual': melhoria, 'melhoria_absoluta': melhoria,
             'tempo_busca_segundos': '2', 'id_solucao_inicial': rodada}
            for rodada, politica, instancia, melhoria in (
                ('rodada_1', 'varredura_completa', 'P1-2-3', '0'),
                ('rodada_1', 'varredura_completa', 'P1-2-3-4-5-6-7', '20'),
                ('rodada_1', 'melhor_parcial', 'P1-2-3', '20'),
                ('rodada_2', 'melhor_parcial', 'P1-2-3', '20'))
        ]
        resumo = resumir_resultados(dados)
        self.assertEqual(len(resumo), 3)
        self.assertEqual([r['melhoria_media_percentual'] for r in resumo],
                         [10.0, 20.0, 20.0])
        self.assertEqual([r['qtde_periodos'] for r in resumo], ['3,7', '3', '3'])

    def test_novo_diagnostico_acrescenta_sem_criar_pastas(self):
        with tempfile.TemporaryDirectory() as temporario:
            pasta = Path(temporario) / 'diagnostics'
            argumentos = ['diagnose_local_search', '--tempo', '5', '--iteracoes', '2',
                          '--avaliacoes', '5000', '--saida', str(pasta), str(H2_3)]
            with patch.object(sys, 'argv', argumentos), redirect_stdout(io.StringIO()):
                diagnosticar()
            linhas = ler_csv(pasta / 'diagnostics.csv', DIAGNOSTIC_COLUMNS)
            iteracoes = ler_csv(pasta / 'iterations.csv', ITERATION_COLUMNS)
            self.assertEqual(len(linhas), 3)
            self.assertTrue(iteracoes)
            self.assertFalse(any(item.is_dir() for item in pasta.iterdir()))
            with patch.object(sys, 'argv', argumentos), redirect_stdout(io.StringIO()):
                diagnosticar()
            outras = ler_csv(pasta / 'diagnostics.csv', DIAGNOSTIC_COLUMNS)
            self.assertEqual(len(outras), 6)
            self.assertEqual(len({linha['id_auditoria'] for linha in outras}), 2)


if __name__ == '__main__':
    unittest.main()
