import csv
from fractions import Fraction
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.load_courses import carregar_disciplinas
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import (avaliar_solucao, colidem, construir_grade,
                               custo_incremental, exportar_metricas,
                               exportar_resultado,
                               gerar_horarios_semanais, validar_grade)


def disciplina(periodo, turmas=1, creditos=2, criticidade=0):
    return {'periodo': periodo, 'turmas': turmas, 'creditos': creditos,
            'criticidade': criticidade}


class TesteGulosa(unittest.TestCase):
    def test_horarios_semanais_e_colisao(self):
        horarios = gerar_horarios_semanais(2, dias=(0, 1, 2), horas=(7, 9))
        self.assertEqual(len(horarios), 12)
        self.assertEqual(horarios[0], ((0, 7), (1, 7)))
        self.assertEqual(horarios[-1], ((1, 9), (2, 9)))
        self.assertTrue(all(len({dia for dia, _ in h}) == 2 for h in horarios))
        self.assertTrue(colidem(((0, 7),), ((0, 8),)))
        self.assertFalse(colidem(((0, 7),), ((0, 9),)))
        self.assertFalse(colidem(((0, 7),), ((1, 7),)))

    def test_custo_de_par_uma_vez_e_combinacoes_de_turmas(self):
        dados = {'A': disciplina(1, turmas=2, criticidade=2),
                 'B': disciplina(2, criticidade=1)}
        pesos = OrdenacaoDinamica(dados)
        agenda = {('A', 1): ((0, 7),), ('A', 2): ((0, 9),)}
        self.assertEqual(custo_incremental('B', (((0, 7),),), agenda,
                                           dados, pesos), 0)
        self.assertEqual(custo_incremental('B', (((0, 8),),), agenda,
                                           dados, pesos), 4)
        agenda['B', 1] = ((0, 8),)
        self.assertEqual(avaliar_solucao(agenda, dados, pesos),
                         (Fraction(4), [('A', 'B', Fraction(4))]))

    def test_escolha_menor_custo_e_desempate(self):
        dados = {'A': disciplina(1), 'B': disciplina(2)}
        resultado = construir_grade(dados, dias=(0,), horas=(7, 8, 9))
        self.assertEqual(resultado['agenda']['A', 1], ((0, 7),))
        self.assertEqual(resultado['agenda']['B', 1], ((0, 9),))
        self.assertEqual(resultado['objetivo'], 0)
        self.assertEqual(validar_grade(resultado, dados, dias=(0,),
                                      horas=(7, 8, 9)), [])

    def test_grade_referencia_e_falha_clara(self):
        dados = {'A': disciplina(1), 'B': disciplina(1)}
        resultado = construir_grade(dados, dias=(0,), horas=(7,))
        self.assertEqual(resultado['nao_alocada'], 'B')
        self.assertEqual(set(resultado['agenda']), {('A', 1)})
        with self.assertRaisesRegex(ValueError, 'não alocada: B'):
            validar_grade(resultado, dados, dias=(0,), horas=(7,))

    def test_validacao_independente_rejeita_choque_e_objetivo_errado(self):
        dados = {'A': disciplina(1), 'B': disciplina(1)}
        resultado = construir_grade(dados, dias=(0,), horas=(7, 9))
        resultado['agenda']['B', 1] = ((0, 8),)
        with self.assertRaisesRegex(ValueError, 'Choque na grade'):
            validar_grade(resultado, dados, dias=(0,), horas=(7, 8, 9))
        resultado = construir_grade({'A': disciplina(1), 'B': disciplina(2)},
                                    dias=(0,), horas=(7, 9))
        resultado['objetivo'] = 1
        with self.assertRaisesRegex(ValueError, 'Objetivo incremental'):
            validar_grade(resultado, {'A': disciplina(1), 'B': disciplina(2)},
                          dias=(0,), horas=(7, 9))

    def test_multiplas_turmas_e_exportacao(self):
        dados = {'A': disciplina(1, turmas=2), 'B': disciplina(2)}
        resultado = construir_grade(dados, dias=(0,), horas=(7, 9))
        conflitos = validar_grade(resultado, dados, dias=(0,), horas=(7, 9))
        self.assertEqual(set(resultado['agenda']), {('A', 1), ('A', 2), ('B', 1)})
        with tempfile.TemporaryDirectory() as pasta:
            execucao = Path(pasta) / 'heuristic_h1/runs/P1-2_h1_teste'
            exportar_resultado(execucao, resultado, dados, conflitos)
            exportar_metricas(execucao, resultado, dados, conflitos, 0.5,
                              'valida')
            with (execucao / 'horarios.csv').open(newline='') as arquivo:
                horarios = list(csv.DictReader(arquivo))
            with (execucao / 'conflitos.csv').open(newline='') as arquivo:
                pares = list(csv.DictReader(arquivo))
            with (execucao.parent.parent / 'metrics.csv').open(newline='') as arquivo:
                metricas = list(csv.DictReader(arquivo))
        self.assertEqual(len(horarios), 3)
        self.assertEqual(len(pares), 1)
        self.assertEqual(pares[0]['penalizado_z'], pares[0]['conflito_efetivo'])
        self.assertEqual(metricas[0]['status_validacao'], 'valida')

    def test_instancias_reais(self):
        for periodos in ((1, 2, 3), tuple(range(1, 8))):
            with self.subTest(periodos=periodos):
                dados = carregar_disciplinas(periodos)
                resultado = construir_grade(dados)
                conflitos = validar_grade(resultado, dados)
                self.assertEqual(len({i for i, _ in resultado['agenda']}), len(dados))
                self.assertEqual(resultado['nao_alocada'], None)
                self.assertEqual(len(conflitos),
                                 len({(i, j) for i, j, _ in conflitos}))


if __name__ == '__main__':
    unittest.main()
