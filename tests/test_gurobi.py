import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pulp import GUROBI, PULP_CBC_CMD
from modeling.formulation_1.optimization import (atualizar_csv_metricas, construir_modelo,
                                                  interpretar_gurobi)


@unittest.skipUnless(os.environ.get('TESTAR_GUROBI') == '1', 'Defina TESTAR_GUROBI=1 para usar uma licença Gurobi.')
class TesteGurobi(unittest.TestCase):
    def test_status_sem_inventar_otimalidade(self):
        from gurobipy import GRB
        for codigo, solucoes, limite, esperado in [
            (GRB.TIME_LIMIT, 1, 10, 'viavel_sem_otimalidade_comprovada'),
            (GRB.TIME_LIMIT, 0, 10, 'sem_solucao_viavel'),
            (GRB.OPTIMAL, 1, 19.999, 'otimo_dentro_tolerancia'),
            (GRB.OPTIMAL, 1, 20, 'otimo_comprovado'),
            (GRB.INFEASIBLE, 0, GRB.INFINITY, 'inviavel'),
        ]:
            resultado = SimpleNamespace(Status=codigo, SolCount=solucoes, ObjVal=20, ObjBound=limite)
            status, objetivo, _, gap = interpretar_gurobi(SimpleNamespace(solverModel=resultado))
            self.assertEqual(status, esperado)
            if not solucoes:
                self.assertIsNone(objetivo)
                self.assertIsNone(gap)
            elif esperado == 'otimo_dentro_tolerancia':
                self.assertGreater(gap, 0)

    def test_compara_solucoes_cbc_e_gurobi(self):
        disciplinas = {
            'A': dict(periodo=1, turmas=2, creditos=2, criticidade=2),
            'B': dict(periodo=2, turmas=2, creditos=2, criticidade=1),
        }
        # Um cenário tem combinação compatível; no outro todas se sobrepõem.
        for incompativeis in (False, True):
            objetivos = []
            for tipo in ('cbc', 'gurobi'):
                modelo, (a, y, q, z), _, _ = construir_modelo(disciplinas, dias=range(2), horas=(7, 8, 9))
                for t in (1, 2):
                    dia = 0 if incompativeis or t == 1 else 1
                    modelo += a['A', t, dia, 7] == 1
                    modelo += a['B', t, dia, 8] == 1
                if tipo == 'cbc':
                    solver = PULP_CBC_CMD(msg=False)
                else:
                    solver = GUROBI(msg=False, manageEnv=True, envOptions={'LogToConsole': 0})
                try:
                    modelo.solve(solver)
                    esperado = 1 if incompativeis else 0
                    self.assertAlmostEqual(z['A', 'B'].value(), esperado)
                    self.assertEqual(sum(round(v.value()) for v in q.values()), 1)
                    for i in disciplinas:
                        for t in (1, 2):
                            self.assertEqual(sum(round(a[i, t, s, h].value()) for s in range(2) for h in (7, 8, 9)), 1)
                    objetivos.append(z['A', 'B'].value() * 4)
                finally:
                    if tipo == 'gurobi' and solver.model is not None:
                        solver.close()
            self.assertEqual(objetivos[0], objetivos[1])

    def test_execucao_salva_arquivos(self):
        with tempfile.TemporaryDirectory() as pasta:
            subprocess.run([sys.executable, 'modeling/formulation_1/optimization.py', '--solver', 'gurobi',
                            '--periodos', '7', '--tempo', '5', '--saida', pasta],
                           check=True, capture_output=True, text=True)
            with (Path(pasta) / 'metrics.csv').open(newline='') as f:
                linha = next(csv.DictReader(f))
            self.assertEqual(linha['solver'], 'gurobi')
            self.assertEqual(linha['status'], 'otimo_comprovado')
            self.assertEqual(linha['gap_percentual'], '0.0')
            self.assertTrue(linha['hardware_usado'])
            arquivos = {p.name for p in (Path(pasta) / linha['log']).parent.iterdir()}
            self.assertEqual(arquivos, {'instancia.lp', 'gurobi.log', 'horarios.csv'})


class TesteMetricasSolver(unittest.TestCase):
    def test_metricas_anteriores_sao_identificadas_como_cbc(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / 'metricas.csv'
            arquivo.write_text('status,objetivo,melhor_limite,gap\n'
                               'otimo_comprovado,0,0,0\n')
            atualizar_csv_metricas(arquivo, ['status', 'objetivo', 'melhor_limite', 'gap_percentual', 'hardware_usado', 'solver'])
            with arquivo.open(newline='') as f:
                linha = next(csv.DictReader(f))
            self.assertEqual(linha['solver'], 'cbc')
            self.assertEqual(linha['gap_percentual'], '0.0')
            self.assertEqual(linha['hardware_usado'], 'não identificado')


if __name__ == '__main__':
    unittest.main()
