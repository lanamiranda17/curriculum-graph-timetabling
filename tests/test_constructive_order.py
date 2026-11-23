import copy
from fractions import Fraction
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from heuristics.constructive_order import (OrdenacaoDinamica, gerar_ordenacao,
                                           inicializar_graus, preprocessar_pesos)
from data.load_courses import carregar_disciplinas
from heuristics.show_order import carregar_disciplinas as carregar_para_exibicao


def disciplina(periodo, criticidade):
    return {'periodo': periodo, 'criticidade': criticidade, 'creditos': 4,
            'turmas': 1, 'nome': 'Exemplo'}


class TesteOrdenacaoDinamica(unittest.TestCase):
    def test_pesos_objetivo_e_exclusao_do_mesmo_periodo(self):
        dados = {'A': disciplina(1, 2), 'B': disciplina(1, 5),
                 'C': disciplina(3, 3), 'D': disciplina(4, 0)}
        pesos = preprocessar_pesos(dados)
        self.assertEqual(pesos['A']['C'], Fraction(6, 2))
        self.assertEqual(pesos['C']['A'], Fraction(6, 2))
        self.assertEqual(pesos['B']['D'], Fraction(6, 3))
        self.assertNotIn('B', pesos['A'])
        self.assertNotIn('A', pesos['A'])
        self.assertEqual(inicializar_graus(pesos)['A'], Fraction(4))

    def test_selecao_e_atualizacao_incremental(self):
        dados = {'A': disciplina(1, 2), 'B': disciplina(2, 0),
                 'C': disciplina(3, 1), 'D': disciplina(3, 0)}
        estado = OrdenacaoDinamica(dados)
        inicial = estado.graus
        self.assertEqual(estado.consultar_proxima(), ('A', Fraction(13, 2)))
        self.assertEqual(estado.proxima(), ('A', Fraction(13, 2)))
        self.assertEqual(estado.graus, {
            i: inicial[i] - estado.peso(i, 'A') for i in estado.pendentes})
        self.assertEqual(estado.consultar_proxima(), ('B', Fraction(3)))
        self.assertEqual(estado.proxima(), ('B', Fraction(3)))
        self.assertEqual(estado.consultar_proxima(), ('C', Fraction(0)))
        self.assertEqual([estado.proxima(), estado.proxima()],
                         [('C', Fraction(0)), ('D', Fraction(0))])
        self.assertFalse(estado.pendentes)
        with self.assertRaises(StopIteration):
            estado.proxima()
        with self.assertRaises(ValueError):
            estado.remover('A')

    def test_graus_correspondem_a_soma_dos_pendentes_em_cada_passo(self):
        dados = {str(i): disciplina(i % 3 + 1, i * 2) for i in range(7)}
        estado = OrdenacaoDinamica(dados)
        escolhidas = []
        while estado.pendentes:
            for i in estado.pendentes:
                self.assertEqual(estado.graus[i], sum(
                    (estado.peso(i, j) for j in estado.pendentes if j != i),
                    Fraction(0)))
            esperado = min(estado.pendentes, key=lambda i: (-estado.graus[i], i))
            codigo, grau = estado.proxima()
            self.assertEqual(codigo, esperado)
            self.assertGreaterEqual(grau, 0)
            escolhidas.append(codigo)
        self.assertEqual(set(escolhidas), set(dados))
        self.assertEqual(len(escolhidas), len(dados))

    def test_copia_e_dados_originais(self):
        dados = {'B': disciplina(2, 1), 'A': disciplina(1, 2),
                 'C': disciplina(3, 0)}
        original = copy.deepcopy(dados)
        estado = OrdenacaoDinamica(dados)
        copia = estado.copiar()
        copia.remover('A')
        self.assertIn('A', estado.pendentes)
        self.assertNotEqual(copia.graus, estado.graus)
        estado.proxima()
        self.assertEqual(dados, original)

    def test_um_periodo_e_instancia_pequena(self):
        dados = {'C': disciplina(1, 2), 'A': disciplina(1, 0),
                 'B': disciplina(1, 5)}
        self.assertEqual(gerar_ordenacao(dados),
                         [('A', 0), ('B', 0), ('C', 0)])
        self.assertEqual(gerar_ordenacao({'X': disciplina(4, 1)}), [('X', 0)])
        self.assertEqual(gerar_ordenacao({}), [])

    def test_instancia_real_seleciona_cada_disciplina_uma_vez(self):
        self.assertIs(carregar_para_exibicao, carregar_disciplinas)
        dados = carregar_disciplinas({1, 2, 3})
        self.assertEqual(set(dados['GAC124']),
                         {'nome', 'periodo', 'creditos', 'criticidade', 'turmas'})
        ordem = gerar_ordenacao(dados)
        self.assertEqual(len(ordem), len(dados))
        self.assertEqual({codigo for codigo, _ in ordem}, set(dados))
        self.assertEqual(ordem[0], ('GAC124', Fraction(367, 2)))
        self.assertEqual(set(carregar_disciplinas({7, 8})), {'GCC222'})


if __name__ == '__main__':
    unittest.main()
