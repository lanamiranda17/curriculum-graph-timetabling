import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pulp import PULP_CBC_CMD, value
from modeling.formulation_2.optimization import (capacidade_sem_conflitos,
                                                  consolidar_metricas, construir_modelo,
                                                  inicializar_solucao, validar_e_exportar)
from modeling.formulation_1.optimization import (carregar_disciplinas,
                                                  construir_modelo as construir_original)


def disciplina(periodo, turmas=1, creditos=2):
    return dict(periodo=periodo, turmas=turmas, creditos=creditos, criticidade=1)


class TesteAlternativa(unittest.TestCase):
    def test_metricas_consolidadas_incluem_historico_sem_duplicatas(self):
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp)
            (raiz / 'runs').mkdir()
            for nome, conteudo in (
                ('execucao_1', 'periodos,objetivo\n1 2,0\n'),
                ('execucao_2', 'periodos,objetivo,warm_start\n1 2 3,21,True\n'),
            ):
                pasta = raiz / 'runs' / nome
                pasta.mkdir()
                (pasta / 'metricas.csv').write_text(conteudo, encoding='utf-8')
            self.assertEqual(consolidar_metricas(raiz, ['periodos', 'objetivo', 'warm_start']), 2)
            self.assertEqual(consolidar_metricas(raiz, ['periodos', 'objetivo', 'warm_start']), 2)
            with (raiz / 'metrics.csv').open(newline='') as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual(len(linhas), 2)
            self.assertEqual([r['objetivo'] for r in linhas], ['0', '21'])
            self.assertEqual([r['warm_start'] for r in linhas], ['', 'True'])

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


if __name__ == '__main__':
    unittest.main()
