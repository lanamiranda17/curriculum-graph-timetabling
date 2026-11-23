import csv
from itertools import product
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pulp import PULP_CBC_CMD, value
from modeling.formulation_2.optimization import (capacidade_sem_conflitos,
                                                  construir_modelo, registrar_metricas,
                                                  inicializar_solucao, validar_e_exportar)
from modeling.formulation_1.optimization import (carregar_disciplinas,
                                                  construir_modelo as construir_original)


def disciplina(periodo, turmas=1, creditos=2):
    return dict(periodo=periodo, turmas=turmas, creditos=creditos, criticidade=1)


class TesteAlternativa(unittest.TestCase):
    def test_metricas_consolidadas_incluem_historico_sem_duplicatas(self):
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp)
            primeira = {'periodos': '1 2', 'objetivo': 0, 'log': 'runs/execucao_1/cbc.log'}
            segunda = {'periodos': '1 2 3', 'objetivo': 21, 'warm_start': True,
                       'log': 'runs/execucao_2/cbc.log'}
            self.assertTrue(registrar_metricas(raiz, primeira))
            self.assertFalse(registrar_metricas(raiz, primeira))
            self.assertTrue(registrar_metricas(raiz, segunda))
            with (raiz / 'metrics.csv').open(newline='') as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual(len(linhas), 2)
            self.assertEqual([r['objetivo'] for r in linhas], ['0', '21'])
            self.assertEqual([r['warm_start'] for r in linhas], ['', 'True'])
            with self.assertRaisesRegex(ValueError, 'divergentes'):
                registrar_metricas(raiz, {**primeira, 'objetivo': 2})
            self.assertEqual(list(raiz.glob('runs/*/metricas.csv')), [])

    def test_conflito_e_exportacao(self):
        ds = {'A': disciplina(1), 'B': disciplina(2)}
        modelo, (a, q, z), _, _ = construir_modelo(ds, dias=(0,), horas=(7, 8, 9))
        modelo += a['A', 1, 0, 7] == 1
        modelo += a['B', 1, 0, 8] == 1
        self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False)), 1)
        self.assertEqual(len(q), 0)
        self.assertEqual(value(modelo.objective), 3)
        self.assertEqual(z['A', 'B'].value(), 1)
        with tempfile.TemporaryDirectory() as temp:
            pasta = Path(temp)
            self.assertEqual(validar_e_exportar(pasta, ds, (a, q, z), 3), (1, 1))
            with (pasta / 'horarios.csv').open(newline='') as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual(len(linhas), 2)
            self.assertTrue(all(r['referencia'] == '1' for r in linhas))

    def test_turma_representante_e_combinacao_independente(self):
        ds = {'A': disciplina(1, 2), 'C': disciplina(1), 'B': disciplina(2)}
        modelo, (a, q, z), _, _ = construir_modelo(ds, dias=(0,), horas=(7, 8, 9))
        for chave in (('A', 1, 0, 7), ('A', 2, 0, 9), ('C', 1, 0, 9), ('B', 1, 0, 7)):
            modelo += a[chave] == 1
        self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False)), 1)
        self.assertEqual(q['A', 'B', 2, 1].value(), 1)
        self.assertEqual(z['A', 'B'].value(), 0)
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(validar_e_exportar(Path(temp), ds, (a, q, z), 0), (0, 0))

    def test_corte_de_capacidade_gera_limite_positivo(self):
        self.assertEqual(capacidade_sem_conflitos(range(5), (7, 8, 9, 10, 13, 14, 15, 16, 17)), 25)
        ds = {f'A{i}': disciplina(1, creditos=4) for i in range(2)}
        ds.update({f'B{i}': disciplina(2, creditos=4) for i in range(2)})
        modelo, (_, _, z), contagens, _ = construir_modelo(ds, dias=(0, 1), horas=(7, 8, 9))
        # Dois dias comportam quatro encontros sem sobreposição; oito exigem conflito.
        self.assertEqual(contagens['capacidade'], 1)
        self.assertTrue(z)
        self.assertEqual(len(modelo.constraints), sum(contagens.values()))
        antigo, _, _, _ = construir_original(ds, dias=(0, 1), horas=(7, 8, 9))
        self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False)), 1)
        self.assertEqual(antigo.solve(PULP_CBC_CMD(msg=False)), 1)
        self.assertEqual(value(modelo.objective), value(antigo.objective))

    def test_grade_inicial_sete_periodos_satisfaz_todas_restricoes(self):
        ds = carregar_disciplinas(range(1, 8))
        modelo, variaveis, _, _ = construir_modelo(ds)
        self.assertTrue(inicializar_solucao(ds, variaveis))
        for restricao in modelo.constraints.values():
            violacao = restricao.value()
            if restricao.sense == -1:
                self.assertLessEqual(violacao, 1e-8)
            elif restricao.sense == 1:
                self.assertGreaterEqual(violacao, -1e-8)
            else:
                self.assertAlmostEqual(violacao, 0)

    def test_corte_por_colisoes_fortalece_relaxacao_sem_mudar_otimo(self):
        # Cada período ocupa as quatro posições disponíveis. Juntos, os oito
        # encontros exigem pelo menos quatro colisões entre encontros.
        ds = {i: disciplina(p, creditos=4)
              for i, p in (('A', 1), ('B', 1), ('C', 2), ('D', 2))}
        resultados = {}
        for forte in (False, True):
            modelo, (_, _, z), contagens, _ = construir_modelo(
                ds, dias=(0, 1), horas=(7, 9), fortalecer_capacidade=forte)
            self.assertEqual(contagens['capacidade_arestas'], int(forte))
            self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False, threads=1)), 1)
            resultados[forte] = value(modelo.objective)
            self.assertEqual(sum(round(v.value()) for v in z.values()), 2)
        self.assertEqual(resultados, {False: 6, True: 6})

        limites = {}
        for forte in (False, True):
            modelo, _, _, _ = construir_modelo(
                ds, dias=(0, 1), horas=(7, 9), fortalecer_capacidade=forte)
            for variavel in modelo.variables():
                variavel.cat = 'Continuous'
            self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False, threads=1)), 1)
            limites[forte] = value(modelo.objective)
        self.assertEqual(limites, {False: 3, True: 6})

    def test_corte_por_colisoes_preserva_escolha_de_turma(self):
        ds = {'A': disciplina(1, turmas=2), 'C': disciplina(1),
              'B': disciplina(2)}
        modelo, (a, q, z), contagens, _ = construir_modelo(
            ds, dias=(0,), horas=(7, 8, 9), fortalecer_capacidade=True)
        for chave in (('A', 1, 0, 7), ('A', 2, 0, 9),
                      ('C', 1, 0, 9), ('B', 1, 0, 7)):
            modelo += a[chave] == 1
        self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False, threads=1)), 1)
        self.assertEqual(contagens['capacidade_arestas'], 0)
        self.assertEqual(q['A', 'B', 2, 1].value(), 1)
        self.assertEqual(z['A', 'B'].value(), 0)

    def test_subconjuntos_quatro_configuracoes_mantem_otimo(self):
        ds = {i: disciplina(p, creditos=4)
              for i, p in (('A', 1), ('B', 1), ('C', 2), ('D', 2))}
        objetivos = {}
        for capacidade, subconjuntos in product((False, True), repeat=2):
            modelo, _, contagens, _ = construir_modelo(
                ds, dias=(0, 1), horas=(7, 9),
                fortalecer_capacidade=capacidade,
                fortalecer_subconjuntos=subconjuntos, max_cortes_subconjuntos=2)
            self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False, threads=1)), 1)
            objetivos[capacidade, subconjuntos] = value(modelo.objective)
            self.assertEqual(len(modelo.constraints), sum(contagens.values()))
        self.assertEqual(set(objetivos.values()), {6})

    def test_desigualdade_subconjunto_vale_para_horarios_enumerados(self):
        # Quatro disciplinas com dois encontros cada, em dois dias e duas
        # posições. As turmas 1 do mesmo período ocupam horários diferentes.
        encontros = {'A': 2, 'B': 2, 'C': 2, 'D': 2}
        pares = (('A', 'C'), ('A', 'D'), ('B', 'C'), ('B', 'D'))
        avaliados = 0
        for escolhas in product((7, 9), repeat=4):
            oposto = lambda h: 9 if h == 7 else 7
            agenda = {'A': (escolhas[0], escolhas[2]),
                      'B': (oposto(escolhas[0]), oposto(escolhas[2])),
                      'C': (escolhas[1], escolhas[3]),
                      'D': (oposto(escolhas[1]), oposto(escolhas[3]))}
            penalizados = sum(any(agenda[i][s] == agenda[j][s] for s in (0, 1))
                              for i, j in pares)
            self.assertGreaterEqual(2 * penalizados, sum(encontros.values()) - 4)
            avaliados += 1
        self.assertEqual(avaliados, 16)

    def test_subconjuntos_nao_usa_turma_multipla_como_referencia(self):
        ds = {'A': disciplina(1, turmas=2), 'C': disciplina(1),
              'B': disciplina(2)}
        modelo, (a, q, z), contagens, _ = construir_modelo(
            ds, dias=(0,), horas=(7, 8, 9), fortalecer_subconjuntos=True)
        for chave in (('A', 1, 0, 7), ('A', 2, 0, 9),
                      ('C', 1, 0, 9), ('B', 1, 0, 7)):
            modelo += a[chave] == 1
        self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False, threads=1)), 1)
        self.assertEqual(contagens['subconjuntos'], 0)
        self.assertEqual(q['A', 'B', 2, 1].value(), 1)
        self.assertEqual(z['A', 'B'].value(), 0)


if __name__ == '__main__':
    unittest.main()
