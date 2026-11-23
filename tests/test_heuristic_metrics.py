import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.heuristic_metrics import (colunas_do_metodo,
                                                     identificar_h2_historica,
                                                     ler_consolidado,
                                                     reordenar_consolidado,
                                                     registrar_metrica)
from heuristics.greedy import exportar_metricas


def metrica_h1(objetivo=5.0):
    return {'status_validacao': 'valida', 'disciplinas_agendadas': 2,
            'disciplinas_nao_agendadas': 0, 'disciplina_nao_alocada': '',
            'objetivo': objetivo, 'pares_penalizados': 1, 'tempo_segundos': 0.25}


def metrica_h2():
    return {**metrica_h1(), 'k': 3, 'candidatos': 8,
            'alternativas_viaveis': 70, 'avaliacoes_imediatas': 70,
            'candidatas_simuladas': 16, 'simulacoes': 16,
            'simulacoes_malsucedidas': 0, 'falha_simulacao': ''}


class TesteMetricasHeuristicas(unittest.TestCase):
    def test_colunas_finais_e_reordenacao_preserva_valores(self):
        ordem_h2 = [
            'id_execucao', 'data_hora', 'periodos', 'disciplinas', 'metodo',
            'k', 'candidatos', 'objetivo', 'pares_penalizados', 'tempo_segundos',
            'status_validacao', 'alternativas_viaveis', 'avaliacoes_imediatas',
            'candidatas_simuladas', 'simulacoes', 'simulacoes_malsucedidas',
            'falha_simulacao', 'disciplinas_agendadas',
            'disciplinas_nao_agendadas', 'disciplina_nao_alocada', 'turmas',
            'pasta_resultados',
        ]
        self.assertEqual(colunas_do_metodo('H2'), ordem_h2)
        finais = {
            'H1': ['disciplinas_agendadas', 'disciplinas_nao_agendadas',
                   'disciplina_nao_alocada', 'pasta_resultados'],
            'H2': ['disciplinas_nao_agendadas', 'disciplina_nao_alocada',
                   'turmas', 'pasta_resultados'],
        }
        with tempfile.TemporaryDirectory() as temporario:
            for metodo, metrica in (('H1', metrica_h1()), ('H2', metrica_h2())):
                raiz = Path(temporario) / f'heuristic_{metodo.lower()}'
                pasta = raiz / f'runs/P1-2_{metodo.lower()}_20261121_100000_000001'
                registrar_metrica(pasta, metodo, metrica, {'A': {'turmas': 1}})
                caminho = raiz / 'metrics.csv'
                original = ler_consolidado(caminho, metodo)
                colunas_antigas = list(reversed(colunas_do_metodo(metodo)))
                with caminho.open('w', encoding='utf-8', newline='') as arquivo:
                    escritor = csv.DictWriter(arquivo, fieldnames=colunas_antigas)
                    escritor.writeheader()
                    escritor.writerows(original)
                self.assertTrue(reordenar_consolidado(caminho, metodo))
                self.assertFalse(reordenar_consolidado(caminho, metodo))
                atual = ler_consolidado(caminho, metodo)
                self.assertEqual(atual, original)
                self.assertEqual(list(atual[0])[-4:], finais[metodo])

    def test_criacao_inclusao_historico_e_duplicatas(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario) / 'heuristic_h1'
            primeira = raiz / 'runs/P1-2_h1_20261121_100000_000001'
            segunda = raiz / 'runs/P1-3_h1_20261121_100100_000002'
            dados = {'A': {'turmas': 1}, 'B': {'turmas': 2}}
            self.assertTrue(registrar_metrica(primeira, 'H1', metrica_h1(), dados))
            self.assertTrue((raiz / 'metrics.csv').is_file())
            self.assertTrue(registrar_metrica(segunda, 'H1', metrica_h1(8), dados))
            self.assertFalse(registrar_metrica(primeira, 'H1', metrica_h1(), dados))
            linhas = ler_consolidado(raiz / 'metrics.csv', 'H1')
            self.assertEqual(len(linhas), 2)
            self.assertEqual([linha['objetivo'] for linha in linhas], ['5.0', '8'])
            self.assertEqual(linhas[0]['turmas'], 'A:1;B:2')
            self.assertEqual(linhas[0]['data_hora'], '2026-11-21 10:00:00.000001')
            with self.assertRaisesRegex(ValueError, 'diverge'):
                registrar_metrica(primeira, 'H1', metrica_h1(9), dados)
            self.assertEqual(len(ler_consolidado(raiz / 'metrics.csv', 'H1')), 2)

    def test_h2_preserva_parametros_e_contagens(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario) / 'heuristic_h2'
            pasta = raiz / 'runs/P1-2_h2_k3_n8_20261121_100000_000001'
            registrar_metrica(pasta, 'H2', metrica_h2(), {'A': {'turmas': 1}})
            linha = ler_consolidado(raiz / 'metrics.csv', 'H2')[0]
            self.assertEqual((linha['k'], linha['candidatos']), ('3', '8'))
            self.assertEqual(linha['avaliacoes_imediatas'], '70')
            self.assertEqual(linha['simulacoes'], '16')
            self.assertEqual(linha['metodo'], 'H2 - com diversidade')

    def test_h2_historico_e_nova_selecao_preservam_registros(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario) / 'heuristic_h2'
            primeira = raiz / 'runs/P1_h2_k2_n20_20261121_100000_000001'
            segunda = raiz / 'runs/P1_h2_k2_n20_custo_20261121_100001_000001'
            dados = {'A': {'turmas': 1}}
            registrar_metrica(primeira, 'H2', metrica_h2(), dados)
            caminho = raiz / 'metrics.csv'
            linhas = ler_consolidado(caminho, 'H2')
            linhas[0]['metodo'] = 'H2'
            with caminho.open('w', encoding='utf-8', newline='') as arquivo:
                escritor = csv.DictWriter(arquivo, fieldnames=colunas_do_metodo('H2'))
                escritor.writeheader()
                escritor.writerows(linhas)
            self.assertTrue(identificar_h2_historica(caminho))
            self.assertFalse(identificar_h2_historica(caminho))
            atualizadas = ler_consolidado(caminho, 'H2')
            self.assertEqual(atualizadas[0], {**linhas[0], 'metodo': 'H2 - com diversidade'})
            self.assertTrue(registrar_metrica(segunda, 'H2', metrica_h2(), dados,
                                             identificacao='H2 - sem diversidade'))
            self.assertFalse(registrar_metrica(segunda, 'H2', metrica_h2(), dados,
                                              identificacao='H2 - sem diversidade'))
            self.assertEqual([linha['metodo'] for linha in ler_consolidado(caminho, 'H2')],
                             ['H2 - com diversidade', 'H2 - sem diversidade'])

    def test_execucao_incompleta_nao_recebe_objetivo_valido(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario) / 'heuristic_h1'
            pasta = raiz / 'runs/P1_h1_20261121_100000_000001'
            resultado = {'agenda': {}, 'nao_alocada': 'A', 'objetivo': 0}
            exportar_metricas(pasta, resultado, {'A': {'turmas': 1}}, [],
                              0.1, 'invalida: Disciplina não alocada: A')
            linha = ler_consolidado(raiz / 'metrics.csv', 'H1')[0]
            self.assertTrue(pasta.is_dir())
            self.assertEqual(linha['objetivo'], '')
            self.assertEqual(linha['pares_penalizados'], '')
            self.assertNotEqual(linha['status_validacao'], 'valida')

if __name__ == '__main__':
    unittest.main()
