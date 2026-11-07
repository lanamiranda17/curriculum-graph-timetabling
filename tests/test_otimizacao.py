import sys
import tempfile
import contextlib
import csv
import io
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pulp import PULP_CBC_CMD, value
from modeling.formulation_1.optimization import (acompanhar_solver, atualizar_csv_metricas,
                                                  calcular_gap_percentual, construir_modelo,
                                                  carregar_disciplinas, interpretar_log)


def disciplina(periodo, turmas=1, creditos=2, criticidade=0):
    return dict(periodo=periodo, turmas=turmas, creditos=creditos, criticidade=criticidade)


class TesteModelo(unittest.TestCase):
    def resolver(self, disciplinas, horarios_fixos=None):
        modelo, variaveis, contagens, _ = construir_modelo(disciplinas, dias=range(2), horas=(7, 8, 9))
        a, y, q, z = variaveis
        for chave, valor in (horarios_fixos or {}).items():
            modelo += a[chave] == valor
        with tempfile.TemporaryDirectory() as pasta:
            log = Path(pasta) / 'cbc.log'
            modelo.solve(PULP_CBC_CMD(msg=False, logPath=str(log)))
            status, objetivo, _, _ = interpretar_log(log.read_text(), modelo)
        self.assertEqual(status, 'otimo_comprovado')
        return variaveis, objetivo, contagens

    def test_encontros_e_grade_referencia(self):
        ds = {'A': disciplina(1, 2, 4), 'B': disciplina(1, 2, 2)}
        (a, y, _, _), _, contagens = self.resolver(ds)
        self.assertEqual(contagens['R1'], 4)
        for i, d in ds.items():
            for t in range(1, d['turmas'] + 1):
                self.assertEqual(sum(round(a[i, t, s, h].value()) for s in range(2) for h in (7, 8, 9)), d['creditos'] // 2)
                for s in range(2):
                    self.assertLessEqual(sum(round(a[i, t, s, h].value()) for h in (7, 8, 9)), 1)
        escolhidas = {i: next(t for t in range(1, d['turmas'] + 1) if y[i, t].value() > .5) for i, d in ds.items()}
        for s in range(2):
            for h in (7, 8, 9):
                for k in (7, 8, 9):
                    if abs(h-k) <= 1:
                        self.assertLessEqual(a['A', escolhidas['A'], s, h].value() + a['B', escolhidas['B'], s, k].value(), 1)

    def test_conflito_inevitavel(self):
        ds = {'A': disciplina(1, criticidade=2), 'B': disciplina(2, criticidade=1)}
        fixos = {('A', 1, 0, 7): 1, ('B', 1, 0, 8): 1}
        (a, _, q, z), objetivo, _ = self.resolver(ds, fixos)
        self.assertEqual(a['A', 1, 0, 7].value(), 1)
        self.assertEqual(a['B', 1, 0, 8].value(), 1)
        self.assertEqual(q['A', 'B', 1, 1].value(), 1)
        self.assertEqual(z['A', 'B'].value(), 1)
        self.assertEqual(objetivo, 4)

    def test_combinacao_compativel_na_semana_inteira(self):
        ds = {'A': disciplina(1, 2), 'B': disciplina(2, 2)}
        fixos = {('A', 1, 0, 7): 1, ('A', 2, 1, 7): 1,
                 ('B', 1, 0, 8): 1, ('B', 2, 1, 8): 1}
        (a, _, q, z), objetivo, _ = self.resolver(ds, fixos)
        self.assertEqual(z['A', 'B'].value(), 0)
        self.assertEqual(objetivo, 0)
        t, u = next((t, u) for t in (1, 2) for u in (1, 2) if q['A', 'B', t, u].value() > .5)
        self.assertTrue(all(a['A', t, s, h].value() + a['B', u, s, k].value() <= 1
                            for s in range(2) for h in (7, 8, 9) for k in (7, 8, 9) if abs(h-k) <= 1))

    def test_todas_combinacoes_conflitantes(self):
        ds = {'A': disciplina(1, 2), 'B': disciplina(2, 2)}
        fixos = {(i, t, 0, h): 1 for i, h in [('A', 7), ('B', 8)] for t in (1, 2)}
        (a, _, _, z), objetivo, _ = self.resolver(ds, fixos)
        for t in (1, 2):
            for u in (1, 2):
                self.assertEqual(a['A', t, 0, 7].value() + a['B', u, 0, 8].value(), 2)
        self.assertEqual(z['A', 'B'].value(), 1)
        self.assertEqual(objetivo, 1)

    def test_cliques_de_horarios_preservam_conflitos_e_reduzem_restricoes(self):
        ds = {'A': disciplina(1), 'B': disciplina(1), 'C': disciplina(2)}
        modelo, _, contagens, _ = construir_modelo(ds, dias=(0,), horas=(7, 8, 9, 13))
        # Cliques máximas: {7,8}, {8,9}, {13}; antes seriam 10
        # desigualdades de pares por disciplina/par/dia.
        self.assertEqual(contagens['R4'], 3)
        self.assertEqual(contagens['R6'], 6)
        self.assertEqual(len(modelo.constraints), sum(contagens.values()))
        for primeiro, segundo, esperado in ((7, 8, False), (9, 13, True)):
            modelo, (a, _, _, _), _, _ = construir_modelo(
                {'A': disciplina(1), 'B': disciplina(1)}, dias=(0,), horas=(7, 8, 9, 13))
            modelo += a['A', 1, 0, primeiro] == 1
            modelo += a['B', 1, 0, segundo] == 1
            status = modelo.solve(PULP_CBC_CMD(msg=False))
            self.assertEqual(status == 1, esperado)

    def test_q_pode_escolher_turma_distinta_da_grade_de_referencia(self):
        ds = {'A': disciplina(1, 2), 'C': disciplina(1), 'B': disciplina(2)}
        fixos = {('A', 1, 0, 7): 1, ('A', 2, 0, 9): 1,
                 ('C', 1, 0, 9): 1, ('B', 1, 0, 7): 1}
        (_, y, q, z), objetivo, _ = self.resolver(ds, fixos)
        self.assertEqual(y['A', 1].value(), 1)
        self.assertEqual(q['A', 'B', 2, 1].value(), 1)
        self.assertEqual(z['A', 'B'].value(), 0)
        self.assertEqual(objetivo, 0)

    def test_dados_reais(self):
        ds = carregar_disciplinas([7, 8])
        self.assertEqual(set(ds), {'GCC222'})
        self.assertEqual(ds['GCC222']['creditos'], 4)
        self.assertEqual(ds['GCC222']['turmas'], 1)

    def test_log_tempo_nao_e_otimo(self):
        modelo, _, _, _ = construir_modelo({'A': disciplina(1)}, dias=(0,), horas=(7,))
        modelo.solve(PULP_CBC_CMD(msg=False))
        status, _, _, _ = interpretar_log('Result - Stopped on time limit\nLower bound: 0\nGap: 1\n', modelo)
        self.assertEqual(status, 'viavel_sem_otimalidade_comprovada')

    def test_acompanhamento_le_valores_do_cbc(self):
        class Parada:
            encerrado = False

            def is_set(self):
                return self.encerrado

            def wait(self, segundos):
                self.encerrado = True

        with tempfile.TemporaryDirectory() as pasta:
            log = Path(pasta) / 'cbc.log'
            log.write_text('Cbc0012I Integer solution of 86.833333 found by feasibility pump\n'
                           'Cbc0010I After 0 nodes, 1 on tree, 86.833333 best solution, best possible 0 (26 seconds)\n')
            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                acompanhar_solver(time.perf_counter(), 300, log, Parada())
            texto = saida.getvalue()
            self.assertIn('solução: 86.833333', texto)
            self.assertIn('limite: 0', texto)
            self.assertIn('gap: 100.00%', texto)
            self.assertIn('não da otimização', texto)

    def test_gap_percentual_e_divisao_por_zero(self):
        self.assertEqual(calcular_gap_percentual(100, 75), 25)
        self.assertEqual(calcular_gap_percentual(0, 0), 0)
        self.assertIsNone(calcular_gap_percentual(0, -1))
        self.assertIsNone(calcular_gap_percentual(None, 0))

    def test_conversao_de_metricas_anteriores(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / 'metricas.csv'
            arquivo.write_text('status,objetivo,melhor_limite,gap\n'
                               'viavel_sem_otimalidade_comprovada,80,60,0.25\n'
                               'otimo_comprovado,0,0,0\n'
                               'sem_solucao_viavel,,0,\n'
                               'viavel_sem_otimalidade_comprovada,0,-1,0.5\n')
            atualizar_csv_metricas(arquivo, ['status', 'objetivo', 'melhor_limite', 'gap_percentual'])
            with arquivo.open(newline='') as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual([r['gap_percentual'] for r in linhas], ['25.0', '0.0', '', ''])
            self.assertEqual(linhas[0]['objetivo'], '80')
            self.assertEqual(len(list(Path(pasta).glob('metricas_anterior_*.csv'))), 1)


if __name__ == '__main__':
    unittest.main()
