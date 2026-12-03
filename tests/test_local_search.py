from fractions import Fraction
from pathlib import Path
import csv
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import avaliar_solucao, validar_grade
from heuristics.local_search import (Movimento, aplicar_movimento, buscar,
                                     carregar_solucao, comparar, inverter_movimento,
                                     movimento_viavel)


RAIZ = Path(__file__).resolve().parents[1]
H1 = RAIZ / 'experiments/development/heuristic_h1/runs/P1-2-3_h1_20261121_010150_940310'
H2 = RAIZ / 'experiments/development/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070'


def disciplina(periodo, creditos=4, turmas=1):
    return {'periodo': periodo, 'creditos': creditos, 'turmas': turmas,
            'criticidade': 1}


class TesteBuscaLocal(unittest.TestCase):
    def setUp(self):
        self.disciplinas = {'A': disciplina(1), 'B': disciplina(1),
                            'C': disciplina(2)}
        self.agenda = {('A', 1): ((0, 7), (1, 7)),
                       ('B', 1): ((0, 9), (1, 9)),
                       ('C', 1): ((0, 9), (2, 7))}

    def test_swap_viavel_inviavel_e_reversao(self):
        viavel = Movimento('swap', ('A', 1), (1, 7), (2, 7), ('C', 1))
        vizinha = aplicar_movimento(self.agenda, viavel)
        self.assertTrue(movimento_viavel(vizinha, viavel, self.disciplinas))
        self.assertEqual(aplicar_movimento(vizinha, inverter_movimento(viavel)),
                         self.agenda)
        inviavel = Movimento('swap', ('A', 1), (0, 7), (0, 9), ('C', 1))
        self.assertFalse(movimento_viavel(aplicar_movimento(self.agenda, inviavel),
                                          inviavel, self.disciplinas))

    def test_relocate_viavel_inviavel_e_reversao(self):
        viavel = Movimento('relocate', ('A', 1), (1, 7), (2, 9))
        vizinha = aplicar_movimento(self.agenda, viavel)
        self.assertTrue(movimento_viavel(vizinha, viavel, self.disciplinas))
        self.assertEqual(aplicar_movimento(vizinha, inverter_movimento(viavel)),
                         self.agenda)
        mesmo_dia = Movimento('relocate', ('A', 1), (1, 7), (0, 10))
        self.assertFalse(movimento_viavel(aplicar_movimento(self.agenda, mesmo_dia),
                                          mesmo_dia, self.disciplinas))
        choque = Movimento('relocate', ('A', 1), (1, 7), (2, 9))
        agenda = {**self.agenda, ('B', 1): ((0, 9), (2, 9))}
        self.assertFalse(movimento_viavel(aplicar_movimento(agenda, choque),
                                          choque, self.disciplinas))

    def test_multiplos_encontros_turmas_e_objetivo(self):
        dados = {'A': disciplina(1, turmas=2), 'B': disciplina(2)}
        agenda = {('A', 1): ((0, 7), (1, 7)),
                  ('A', 2): ((0, 9), (2, 9)),
                  ('B', 1): ((1, 9), (3, 7))}
        movimento = Movimento('swap', ('A', 2), (2, 9), (3, 7), ('B', 1))
        vizinha = aplicar_movimento(agenda, movimento)
        self.assertTrue(movimento_viavel(vizinha, movimento, dados))
        self.assertEqual(aplicar_movimento(vizinha, inverter_movimento(movimento)),
                         agenda)
        for chave, encontros in vizinha.items():
            self.assertEqual(len(encontros), dados[chave[0]]['creditos'] // 2)
        pesos = OrdenacaoDinamica(dados)
        valor, _ = avaliar_solucao(vizinha, dados, pesos)
        self.assertIsInstance(valor, Fraction)
        validar_grade({'agenda': vizinha, 'nao_alocada': None,
                       'objetivo': valor, 'pesos': pesos}, dados)

    def test_carrega_h1_h2_sem_modelo_exato(self):
        for pasta, nome in ((H1, 'H1'), (H2, 'H2')):
            agenda, disciplinas, metrica, heuristica = carregar_solucao(pasta)
            self.assertEqual(heuristica, nome)
            self.assertEqual(float(avaliar_solucao(
                agenda, disciplinas, OrdenacaoDinamica(disciplinas))[0]),
                float(metrica['objetivo']))

    def test_busca_deterministica_estrita_e_sem_mutacao(self):
        original = self.agenda.copy()
        for estrategia in ('swap', 'relocate', 'combinada'):
            resultado = buscar(self.agenda, self.disciplinas, estrategia,
                              tempo=5, iteracoes=5, avaliacoes=5000)
            self.assertLessEqual(resultado['objetivo'], resultado['objetivo_inicial'])
            self.assertTrue(all(a > b for a, b in zip(
                resultado['historico_objetivos'], resultado['historico_objetivos'][1:])))
            self.assertEqual(resultado['melhorias_aceitas'],
                             len(resultado['historico_objetivos']) - 1)
            validar_grade(resultado, self.disciplinas)
        outro = buscar(self.agenda, self.disciplinas, 'combinada',
                      tempo=5, iteracoes=5, avaliacoes=5000)
        self.assertEqual(resultado['agenda'], outro['agenda'])
        self.assertEqual(self.agenda, original)

    def test_limites(self):
        por_avaliacoes = buscar(self.agenda, self.disciplinas, 'combinada',
                               tempo=5, iteracoes=5, avaliacoes=1)
        self.assertEqual(por_avaliacoes['criterio_parada'], 'limite_avaliacoes')
        self.assertEqual(por_avaliacoes['candidatos_avaliados'], 1)
        por_tempo = buscar(self.agenda, self.disciplinas, 'combinada',
                          tempo=1e-9, iteracoes=5, avaliacoes=5000)
        self.assertEqual(por_tempo['criterio_parada'], 'limite_tempo')
        por_iteracao = buscar(self.agenda, self.disciplinas, 'relocate',
                             tempo=5, iteracoes=1, avaliacoes=5000)
        self.assertLessEqual(por_iteracao['iteracoes'], 1)

    def test_comparacao_exporta_ambas_heuristicas(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario) / 'local_search'
            pasta, linhas, resumo = comparar(
                [H1, H2], raiz, 5, 5, 10000,
                estrategias=('swap', 'relocate', 'combinada', 'relocate_swap'))
            self.assertEqual(len(linhas), 10)
            self.assertEqual(len(resumo), 10)
            for nome in ('results.csv', 'summary.csv'):
                self.assertTrue((pasta / nome).is_file())
            self.assertFalse(any(item.is_dir() for item in pasta.iterdir()))
            with (pasta / 'results.csv').open(newline='') as arquivo:
                resultados = list(csv.DictReader(arquivo))
            self.assertEqual(len(resultados), 10)
            self.assertEqual(len({linha['id_experimento'] for linha in resultados}), 1)
            self.assertEqual([linha['heuristica'] for linha in resultados[:5]], ['H1'] * 5)
            self.assertEqual([linha['instancia'] for linha in resultados[:5]], ['P1-2-3'] * 5)
            with (raiz / 'metrics.csv').open(newline='') as arquivo:
                self.assertEqual(len(list(csv.DictReader(arquivo))), 8)
            for linha in linhas:
                self.assertEqual(linha['status_validacao'], 'valida')
                self.assertLessEqual(linha['objetivo_final'], linha['objetivo_inicial'])
                if linha['estrategia'] != 'sem_busca':
                    saida = raiz / 'runs' / linha['id_execucao']
                    self.assertTrue((saida / 'horarios.csv').is_file())
                    self.assertTrue((saida / 'conflitos.csv').is_file())
            _, novas, _ = comparar(
                [H1], raiz, 5, 5, 10000,
                estrategias=('swap', 'relocate', 'combinada', 'relocate_swap'))
            with (pasta / 'results.csv').open(newline='') as arquivo:
                acumulados = list(csv.DictReader(arquivo))
            self.assertEqual(len(acumulados), 15)
            self.assertEqual(len({linha['id_experimento'] for linha in acumulados}), 2)
            self.assertEqual(len({linha['id_experimento'] for linha in novas}), 1)
            with (pasta / 'summary.csv').open(newline='') as arquivo:
                self.assertEqual(len(list(csv.DictReader(arquivo))), 15)


if __name__ == '__main__':
    unittest.main()
