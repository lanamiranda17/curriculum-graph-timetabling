import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modeling'))
from pulp import PULP_CBC_CMD, value
from otimizacao import construir_modelo, carregar_disciplinas, interpretar_log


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


if __name__ == '__main__':
    unittest.main()
