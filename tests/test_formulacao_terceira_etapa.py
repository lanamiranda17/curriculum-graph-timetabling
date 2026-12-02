"""Testes da terceira etapa da Formulação 2: horários reduzidos, cortes A11,
quebra de simetria e reformulação por dia (F2-D)."""
from itertools import combinations
from fractions import Fraction
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pulp import PULP_CBC_CMD, value
from modeling.formulation_1.optimization import (DIAS, HORAS, carregar_disciplinas,
                                                 construir_modelo as construir_f1)
from modeling.formulation_2.optimization import (adicionar_cortes_lider, construir_modelo,
                                                  construir_modelo_dia, inicializar_solucao,
                                                  inicializar_solucao_dia, reduzir_horarios,
                                                  solucao_dia_para_grade, validar_e_exportar)

DIAS_P, HORAS_P = (0, 1, 2), (7, 8, 9, 10)


def instancia(semente, n=7, periodos=3, turmas_multiplas=False):
    rng = random.Random(semente)
    ds = {}
    for k in range(n):
        ds[f'D{k}'] = dict(periodo=1 + k % periodos, creditos=2 * rng.randint(1, 2),
                           criticidade=rng.choice((0, 1, 3)),
                           turmas=2 if turmas_multiplas and k == 0 else 1)
    return ds


def otimo(modelo):
    assert modelo.solve(PULP_CBC_CMD(msg=False, timeLimit=60)) == 1
    return value(modelo.objective)


class TesteHorariosReduzidos(unittest.TestCase):
    def test_representantes_padrao_e_pre_imagens_sao_cliques(self):
        reps, mapa = reduzir_horarios(HORAS)
        self.assertEqual(reps, (7, 9, 13, 15, 17))
        for h, k in combinations(HORAS, 2):
            if mapa[h] == mapa[k]:
                self.assertLessEqual(abs(h - k), 1)
            else:
                self.assertGreater(abs(mapa[h] - mapa[k]), 1)

    def test_otimo_igual_em_todas_as_variantes(self):
        reps = reduzir_horarios(HORAS_P)[0]
        for semente in range(6):
            ds = instancia(semente)
            base = otimo(construir_modelo(ds, DIAS_P, HORAS_P)[0])
            variantes = [
                construir_modelo(ds, DIAS_P, reps)[0],
                construir_modelo(ds, DIAS_P, reps, fortalecer_capacidade=True,
                                 cortes_lider=True, quebrar_simetria=True)[0],
                construir_modelo(ds, DIAS_P, HORAS_P, quebrar_simetria=True)[0],
                construir_modelo_dia(ds, DIAS_P, HORAS_P)[0],
                construir_modelo_dia(ds, DIAS_P, HORAS_P, fortalecer_capacidade=True,
                                     cortes_lider=True, quebrar_simetria=True,
                                     fortalecer_subconjuntos=True, max_cortes_subconjuntos=3)[0],
            ]
            for numero, modelo in enumerate(variantes):
                with self.subTest(semente=semente, variante=numero):
                    self.assertAlmostEqual(otimo(modelo), base, places=5)

    def test_turma_multipla_preserva_otimo_com_horarios_reduzidos(self):
        reps = reduzir_horarios(HORAS_P)[0]
        for semente in range(3):
            ds = instancia(semente, n=6, turmas_multiplas=True)
            base = otimo(construir_modelo(ds, DIAS_P, HORAS_P)[0])
            reduzido = construir_modelo(ds, DIAS_P, reps, cortes_lider=True,
                                        quebrar_simetria=True)[0]
            self.assertAlmostEqual(otimo(reduzido), base, places=5)


class TesteCortesLider(unittest.TestCase):
    def test_cortes_com_encontros_e_pesos_personalizados(self):
        dados = {i: dict(periodo=p, creditos=2, criticidade=0, turmas=1, encontros=2)
                 for p, i in enumerate(('A', 'B', 'C'), 1)}
        dados['C'].update(turmas=2, encontros=1)
        dados['A']['pesos'] = {'B': Fraction(29, 4)}
        dias, horas = (0, 5), (18,)
        esperado = otimo(construir_f1(dados, dias, horas)[0])
        modelo, _, contagens, _ = construir_modelo(
            dados, dias, horas, fortalecer_capacidade=True, fortalecer_subconjuntos=True,
            cortes_lider=True, quebrar_simetria=True)
        self.assertAlmostEqual(esperado, 8.75)
        self.assertAlmostEqual(otimo(modelo), esperado)
        self.assertGreater(contagens['capacidade_arestas'], 0)
        with self.assertRaisesRegex(ValueError, 'horários reduzidos'):
            construir_modelo(dados, dias, (18, 19), cortes_lider=True)
        with self.assertRaisesRegex(ValueError, 'uma turma por disciplina'):
            construir_modelo_dia(dados, dias, horas)

    def test_exige_horarios_disjuntos(self):
        with self.assertRaises(ValueError):
            construir_modelo(instancia(0), DIAS_P, HORAS_P, cortes_lider=True)

    def test_vale_para_grades_inteiras_aleatorias(self):
        """Fixa grades inteiras arbitrárias (z exato) e verifica que A11 admite g."""
        reps = reduzir_horarios(HORAS_P)[0]
        rng = random.Random(7)
        for tentativa in range(40):
            ds = instancia(tentativa, n=8, periodos=4)
            modelo, (a, q, z), _, _ = construir_modelo(ds, DIAS_P, reps)
            posicao = {}
            for p in {d['periodo'] for d in ds.values()}:
                livres = {s: list(reps) for s in DIAS_P}
                for i in sorted(k for k in ds if ds[k]['periodo'] == p):
                    dias = rng.sample([s for s in DIAS_P if livres[s]], ds[i]['creditos'] // 2) \
                        if sum(1 for s in DIAS_P if livres[s]) >= ds[i]['creditos'] // 2 else None
                    if dias is None:
                        break
                    posicao[i] = {}
                    for s in dias:
                        h = rng.choice(livres[s])
                        livres[s].remove(h)
                        posicao[i][s] = h
            if len(posicao) < len(ds):
                continue
            for (i, t, s, h), var in a.items():
                modelo += var == int(posicao[i].get(s) == h)
            colide = {(i, j): int(any(posicao[j].get(s) == h for s, h in posicao[i].items()))
                      for i, j in z}
            for par, var in z.items():
                modelo += var == colide[par]
            adicionar_cortes_lider(modelo, ds, z, len(DIAS_P) * len(reps))
            with self.subTest(tentativa=tentativa):
                self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False)), 1)


class TesteFormulacaoDia(unittest.TestCase):
    def test_exige_turma_unica(self):
        with self.assertRaises(ValueError):
            construir_modelo_dia(instancia(0, turmas_multiplas=True), DIAS_P, HORAS_P)

    def test_exportacao_da_solucao_por_dia(self):
        ds = instancia(2)
        modelo, variaveis, _, _ = construir_modelo_dia(ds, DIAS_P, HORAS_P, quebrar_simetria=True)
        objetivo = otimo(modelo)
        grade = solucao_dia_para_grade(ds, variaveis, DIAS_P, HORAS_P)
        with tempfile.TemporaryDirectory() as temp:
            efetivos, penalizados = validar_e_exportar(Path(temp), ds, grade, objetivo)
        self.assertEqual(efetivos, penalizados)

    def test_solucoes_iniciais_sete_periodos_sao_viaveis(self):
        ds = carregar_disciplinas(range(1, 8))
        reps = reduzir_horarios(HORAS)[0]
        casos = [
            (construir_modelo(ds, horas=reps, fortalecer_capacidade=True, cortes_lider=True,
                              quebrar_simetria=True),
             lambda v: inicializar_solucao(ds, v, reduzir=True, normalizar=True)),
            (construir_modelo_dia(ds, fortalecer_capacidade=True, cortes_lider=True,
                                  quebrar_simetria=True),
             lambda v: inicializar_solucao_dia(ds, v, normalizar=True)),
        ]
        for (modelo, variaveis, _, _), iniciar in casos:
            self.assertTrue(iniciar(variaveis))
            # Variáveis g (contínuas) não recebem valor inicial: fixam-se as demais
            # e verifica-se que o PL restante é viável com o mesmo objetivo.
            fixadas = [v for v in modelo.variables() if v.varValue is not None]
            objetivo_inicial = sum(c * v.varValue for v, c in modelo.objective.items())
            for v in fixadas:
                v.lowBound = v.upBound = v.varValue
            self.assertEqual(modelo.solve(PULP_CBC_CMD(msg=False)), 1)
            self.assertAlmostEqual(value(modelo.objective), objetivo_inicial, places=6)


try:
    import gurobipy  # noqa: F401
    import ortools  # noqa: F401
    TEM_BENDERS = True
except ImportError:
    TEM_BENDERS = False


@unittest.skipUnless(TEM_BENDERS, 'requer gurobipy e ortools')
class TesteBenders(unittest.TestCase):
    def test_otimo_igual_ao_modelo_original(self):
        from modeling.formulation_2.benders import resolver
        nogoods = 0
        for semente in range(8):
            ds = instancia(semente, n=8, periodos=4)
            base = otimo(construir_modelo(ds, DIAS_P, HORAS_P)[0])
            resultado, z, grade = resolver(ds, DIAS_P, HORAS_P, tempo=60)
            nogoods += resultado['lazy_nogood']
            with self.subTest(semente=semente):
                self.assertEqual(resultado['status'], 2)
                self.assertAlmostEqual(resultado['incumbente'], base, places=5)
                a = {(i, 1, s, h): _V(1) for i, enc in grade.items() for s, h in enc}
                with tempfile.TemporaryDirectory() as temp:
                    validar_e_exportar(Path(temp), ds, (a, {}, z), resultado['incumbente'])
        self.nogoods = nogoods

    def test_nogood_e_nucleo_inviavel(self):
        from modeling.formulation_2.benders import Subproblema
        # Três disciplinas de 3 encontros em períodos distintos, 3 dias x 2 horários.
        ds = {f'D{k}': dict(periodo=k + 1, creditos=6, criticidade=0, turmas=1)
              for k in range(3)}
        ds['E'] = dict(periodo=1, creditos=2, criticidade=0, turmas=1)
        sub = Subproblema(ds, DIAS_P, HORAS_P)
        self.assertFalse(sub.resolver(list(ds), frozenset())[0])
        nucleo = sub.nucleo_inviavel(frozenset())
        self.assertFalse(sub.resolver(nucleo, frozenset())[0])
        for c in nucleo:  # mínimo: remover qualquer disciplina torna viável
            self.assertTrue(sub.resolver([i for i in nucleo if i != c], frozenset())[0])


from modeling.formulation_2.optimization import _Valor as _V  # noqa: E402

if __name__ == '__main__':
    unittest.main()
