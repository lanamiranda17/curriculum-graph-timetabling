from fractions import Fraction
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.load_courses import carregar_disciplinas
from heuristics.constructive_order import OrdenacaoDinamica
from heuristics.greedy import validar_grade
from heuristics.lookahead import (construir_grade_h2, diversidade,
                                  selecionar_candidatas,
                                  selecionar_candidatas_por_custo, simular_futuro)


def disciplina(periodo, turmas=1, creditos=2):
    return {'periodo': periodo, 'turmas': turmas, 'creditos': creditos,
            'criticidade': 0}


class TesteLookahead(unittest.TestCase):
    def test_diversidade_inclui_identidade_da_turma(self):
        primeira = (((0, 7),), ((0, 9),))
        trocada = (((0, 9),), ((0, 7),))
        self.assertEqual(diversidade(primeira, primeira), 0)
        self.assertEqual(diversidade(primeira, trocada), 4)

    def test_grupos_qualidade_diversidade_limite_e_duplicatas(self):
        a = (((0, 7), (1, 7)),)
        b = (((0, 7), (1, 8)),)
        c = (((2, 9), (3, 9)),)
        d = (((0, 7), (1, 9)),)
        avaliadas = [(a, 0), (b, 0), (c, 10), (d, 0), (a, 0)]
        escolhidas = selecionar_candidatas(avaliadas, 3)
        self.assertEqual([alternativa for alternativa, _ in escolhidas], [a, b, c])
        self.assertEqual(len(selecionar_candidatas(avaliadas, 2)), 2)
        self.assertEqual(len(selecionar_candidatas(avaliadas, 10)), 4)
        self.assertEqual(len({alternativa for alternativa, _ in escolhidas}), 3)

    def test_selecao_por_custo_empate_limite_e_duplicatas(self):
        a, b, c = ((((0, 7),),), (((0, 8),),), (((0, 9),),))
        avaliadas = [(c, 2), (b, 1), (a, 1), (a, 1), (c, 2)]
        self.assertEqual(selecionar_candidatas_por_custo(avaliadas, 2),
                         [(a, 1), (b, 1)])
        self.assertEqual(selecionar_candidatas_por_custo(avaliadas, 10),
                         [(a, 1), (b, 1), (c, 2)])

    def test_selecao_padrao_usa_diversidade_e_ambas_validam(self):
        dados = {'A': disciplina(1), 'B': disciplina(2)}
        padrao = construir_grade_h2(dados, k=1, candidatos=2,
                                    dias=(0,), horas=(7, 9))
        explicita = construir_grade_h2(dados, k=1, candidatos=2,
                                       dias=(0,), horas=(7, 9),
                                       selecao='diversidade')
        for chave in ('agenda', 'ordem', 'objetivo', 'contagens'):
            self.assertEqual(padrao[chave], explicita[chave])
        por_custo = construir_grade_h2(dados, k=1, candidatos=2,
                                       dias=(0,), horas=(7, 9), selecao='custo')
        for resultado in (padrao, por_custo):
            self.assertEqual(validar_grade(resultado, dados, dias=(0,),
                                          horas=(7, 9)), [])

    def test_simulacao_nao_muda_grade_principal_e_soma_objetivo(self):
        dados = {'A': disciplina(1), 'B': disciplina(2), 'C': disciplina(3)}
        agenda = {('A', 1): ((0, 7),)}
        original = agenda.copy()
        pesos = OrdenacaoDinamica(dados)
        custo, falha = simular_futuro(
            agenda, 'B', (((0, 9),),), Fraction(2), ['C'], dados, pesos,
            dias=(0,), horas=(7, 9), objetivo_parcial=Fraction(5))
        self.assertIsNone(falha)
        self.assertEqual(custo, Fraction(15, 2))
        self.assertEqual(agenda, original)

    def test_simulacao_inviavel_preserva_grade_principal(self):
        dados = {'A': disciplina(1), 'B': disciplina(1)}
        agenda = {}
        custo, falha = simular_futuro(
            agenda, 'A', (((0, 7),),), 0, ['B'], dados,
            OrdenacaoDinamica(dados), dias=(0,), horas=(7,))
        self.assertIsNone(custo)
        self.assertEqual(falha, 'B')
        self.assertEqual(agenda, {})

    def test_exatamente_k_futuras_e_parte_final(self):
        dados = {codigo: disciplina(periodo)
                 for periodo, codigo in enumerate('ABCD', 1)}
        from heuristics import lookahead
        original = lookahead.simular_futuro
        futuras_chamadas = []

        def registrar(agenda, codigo, alternativa, custo, futuras,
                      disciplinas, pesos, dias, horas, objetivo):
            futuras_chamadas.append((codigo, tuple(futuras)))
            return original(agenda, codigo, alternativa, custo, futuras,
                            disciplinas, pesos, dias, horas, objetivo)

        with patch('heuristics.lookahead.simular_futuro', side_effect=registrar):
            resultado = construir_grade_h2(dados, k=2, candidatos=1,
                                           dias=(0,), horas=(7, 9))
        self.assertIsNone(resultado['nao_alocada'])
        self.assertEqual([len(futuras) for _, futuras in futuras_chamadas],
                         [2, 2, 1, 0])

    def test_menor_custo_simulado_vence_custo_imediato(self):
        dados = {'A': disciplina(1), 'B': disciplina(2)}

        def pontuar(agenda, codigo, alternativa, custo, futuras,
                    disciplinas, pesos, dias, horas, objetivo):
            if codigo == 'A':
                return (10 if alternativa[0][0][1] == 7 else 1), None
            return custo + objetivo, None

        with patch('heuristics.lookahead.simular_futuro', side_effect=pontuar):
            resultado = construir_grade_h2(dados, k=1, candidatos=2,
                                           dias=(0,), horas=(7, 9))
        self.assertEqual(resultado['agenda']['A', 1], ((0, 9),))

    def test_empate_deterministico_e_simulacoes_falhas(self):
        dados = {'A': disciplina(1)}
        resultado = construir_grade_h2(dados, k=2, candidatos=2,
                                       dias=(0,), horas=(7, 9))
        self.assertEqual(resultado['agenda']['A', 1], ((0, 7),))
        with patch('heuristics.lookahead.simular_futuro',
                   return_value=(None, 'B')):
            falha = construir_grade_h2({'A': disciplina(1), 'B': disciplina(2)},
                                       k=1, candidatos=2,
                                       dias=(0,), horas=(7, 9))
        self.assertEqual(falha['nao_alocada'], 'A')
        self.assertEqual(falha['falha_simulacao'], 'B')
        self.assertEqual(falha['contagens']['simulacoes_malsucedidas'], 2)
        self.assertFalse(falha['agenda'])

    def test_multiplas_turmas_e_grade_final(self):
        dados = {'A': disciplina(1, turmas=2), 'B': disciplina(2)}
        resultado = construir_grade_h2(dados, k=1, candidatos=3,
                                       dias=(0,), horas=(7, 9))
        self.assertEqual(set(resultado['agenda']), {('A', 1), ('A', 2), ('B', 1)})
        self.assertEqual(validar_grade(resultado, dados, dias=(0,),
                                      horas=(7, 9)), [])

    def test_instancia_real_pequena(self):
        dados = carregar_disciplinas((1, 2, 3))
        resultado = construir_grade_h2(dados, k=2, candidatos=10)
        conflitos = validar_grade(resultado, dados)
        self.assertEqual(len({codigo for codigo, _ in resultado['agenda']}), len(dados))
        self.assertEqual(resultado['objetivo'], 13)
        self.assertEqual(len(conflitos), 6)


if __name__ == '__main__':
    unittest.main()
