import csv
from fractions import Fraction
from importlib.util import find_spec
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.load_courses import carregar_disciplinas, peso_par, registrar_instancia
from experiments.heuristic_metrics import ler_consolidado, registrar_metrica
from experiments.validate_fixed_schedule import exportar_relatorio, validar_execucao
from heuristics.greedy import construir_grade, exportar_metricas, exportar_resultado, validar_grade
from heuristics.local_search import buscar, carregar_solucao
from heuristics.lookahead import construir_grade_h2


def alterar_csv(caminho, alterar):
    """Altera uma cópia de CSV preservando suas colunas."""
    with caminho.open(encoding='utf-8', newline='') as arquivo:
        leitor = csv.DictReader(arquivo)
        colunas = leitor.fieldnames
        linhas = list(leitor)
    alterar(linhas)
    with caminho.open('w', encoding='utf-8', newline='') as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=colunas)
        escritor.writeheader()
        escritor.writerows(linhas)


@unittest.skipUnless(find_spec('pulp'), 'PuLP é necessário para executar o CBC.')
class TesteValidacaoCruzada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Produz uma execução H1 pequena para testar horários fixados."""
        cls.base = tempfile.TemporaryDirectory()
        cls.pasta = Path(cls.base.name) / 'heuristic_h1/runs/P1-2_h1_teste'
        dados = carregar_disciplinas((1, 2))
        resultado = construir_grade(dados)
        conflitos = validar_grade(resultado, dados)
        exportar_resultado(cls.pasta, resultado, dados, conflitos)
        exportar_metricas(cls.pasta, resultado, dados, conflitos, 0.0, 'valida')

    @classmethod
    def tearDownClass(cls):
        cls.base.cleanup()

    def setUp(self):
        """Mantém o caso original intacto durante cada alteração proposital."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.execucao = Path(self.temp.name) / 'heuristic_h1/runs' / self.pasta.name
        self.execucao.parent.mkdir(parents=True)
        shutil.copytree(self.pasta, self.execucao)
        shutil.copy2(self.pasta.parent.parent / 'metrics.csv',
                     self.execucao.parent.parent / 'metrics.csv')

    def test_solucao_valida_uma_turma(self):
        relatorio = validar_execucao(self.execucao)
        self.assertTrue(relatorio['aprovado'])
        self.assertEqual(relatorio['objetivo_h1'], relatorio['objetivo_solver'])
        self.assertEqual(relatorio['pares_h1'], relatorio['pares_solver'])
        saida = Path(self.temp.name) / 'validacao'
        exportar_relatorio(saida, relatorio)
        with (saida / 'resultado.csv').open(newline='') as arquivo:
            linha = next(csv.DictReader(arquivo))
        self.assertEqual(linha['resultado'], 'APROVADA')
        self.assertEqual((linha['selecao'], linha['n'], linha['k']), ('', '', ''))
        self.assertFalse((saida / self.execucao.name).exists())
        exportar_relatorio(saida, relatorio)
        with (saida / 'resultado.csv').open(newline='') as arquivo:
            self.assertEqual(len(list(csv.DictReader(arquivo))), 1)

    def test_mesmo_validador_le_consolidado_h2(self):
        original = ler_consolidado(self.execucao.parent.parent / 'metrics.csv', 'H1')[0]
        metrica = {coluna: original[coluna] for coluna in (
            'status_validacao', 'disciplinas_agendadas', 'disciplinas_nao_agendadas',
            'disciplina_nao_alocada', 'objetivo', 'pares_penalizados', 'tempo_segundos')}
        metrica.update({'k': 2, 'candidatos': 10, 'alternativas_viaveis': 0,
                        'avaliacoes_imediatas': 0, 'candidatas_simuladas': 0,
                        'simulacoes': 0, 'simulacoes_malsucedidas': 0,
                        'falha_simulacao': ''})
        for selecao, identificacao in (('diversidade', 'H2 - com diversidade'),
                                       ('custo', 'H2 - sem diversidade')):
            with self.subTest(selecao=selecao):
                outra = (Path(self.temp.name) / 'heuristic_h2/runs' /
                         f'P1-2_h2_k2_n10_{selecao}_teste')
                outra.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(self.execucao, outra)
                registrar_metrica(outra, 'H2', metrica,
                                 identificacao=identificacao)
                relatorio = validar_execucao(outra)
                self.assertTrue(relatorio['aprovado'])
                saida = Path(self.temp.name) / 'validation/h2'
                exportar_relatorio(saida, relatorio)
                with (saida / 'resultado.csv').open(newline='') as arquivo:
                    linhas = list(csv.DictReader(arquivo))
                self.assertEqual((linhas[-1]['selecao'], linhas[-1]['n'], linhas[-1]['k']),
                                 (selecao, '10', '2'))
                self.assertFalse((saida / outra.name).exists())

    def test_quantidade_incorreta_de_encontros(self):
        alterar_csv(self.execucao / 'horarios.csv', lambda linhas: linhas.pop())
        relatorio = validar_execucao(self.execucao)
        self.assertEqual(relatorio['status_solver'], 'Infeasible')
        self.assertFalse(relatorio['aprovado'])

    def test_sobreposicao_proibida_no_mesmo_periodo(self):
        def sobrepor(linhas):
            primeiro = next(r for r in linhas if r['codigo_disciplina'] == 'GCC241')
            segundo = next(r for r in linhas if r['codigo_disciplina'] == 'GFI105')
            segundo['dia'], segundo['hora'] = primeiro['dia'], primeiro['hora']
        alterar_csv(self.execucao / 'horarios.csv', sobrepor)
        relatorio = validar_execucao(self.execucao)
        self.assertEqual(relatorio['status_solver'], 'Infeasible')

    def test_objetivo_divergente(self):
        def mudar(linhas):
            linhas[0]['objetivo'] = str(float(linhas[0]['objetivo']) + 1)
        alterar_csv(self.execucao.parent.parent / 'metrics.csv', mudar)
        relatorio = validar_execucao(self.execucao)
        self.assertEqual(relatorio['status_solver'], 'Optimal')
        self.assertFalse(relatorio['aprovado'])
        self.assertEqual(relatorio['pares_h1'], relatorio['pares_solver'])
        saida = Path(self.temp.name) / 'validation/h1'
        exportar_relatorio(saida, relatorio)
        with (saida / self.execucao.name / 'pares_divergentes.csv').open(newline='') as arquivo:
            self.assertEqual(list(csv.DictReader(arquivo)), [])

    def test_pares_penalizados_divergentes(self):
        def mudar(linhas):
            atual = int(linhas[0]['penalizado_z'])
            linhas[0]['penalizado_z'] = str(1 - atual)
            self.par_alterado = (linhas[0]['disciplina_i'], linhas[0]['disciplina_j'])
            self.ajuste = 1 if atual == 0 else -1
        alterar_csv(self.execucao / 'conflitos.csv', mudar)
        alterar_csv(self.execucao.parent.parent / 'metrics.csv',
                    lambda linhas: linhas[0].update(
                        pares_penalizados=str(int(linhas[0]['pares_penalizados']) + self.ajuste)))
        relatorio = validar_execucao(self.execucao)
        self.assertFalse(relatorio['aprovado'])
        self.assertIn(self.par_alterado,
                      {(i, j) for i, j, *_ in relatorio['divergencias']})

    def test_peso_divergente(self):
        alterar_csv(self.execucao / 'conflitos.csv',
                    lambda linhas: linhas[0].update(peso=str(float(linhas[0]['peso']) + 1)))
        relatorio = validar_execucao(self.execucao)
        self.assertFalse(relatorio['aprovado'])
        self.assertNotEqual(relatorio['divergencias'][0][2],
                            relatorio['divergencias'][0][3])
        saida = Path(self.temp.name) / 'validation/h1'
        exportar_relatorio(saida, relatorio)
        with (saida / 'resultado.csv').open(newline='') as arquivo:
            self.assertEqual(next(csv.DictReader(arquivo))['resultado'], 'REPROVADA')
        with (saida / self.execucao.name / 'pares_divergentes.csv').open(newline='') as arquivo:
            self.assertTrue(list(csv.DictReader(arquivo)))
        exportar_relatorio(saida, validar_execucao(self.pasta))
        self.assertFalse((saida / self.execucao.name).exists())
        with (saida / 'resultado.csv').open(newline='') as arquivo:
            linhas = list(csv.DictReader(arquivo))
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0]['resultado'], 'APROVADA')

    def test_conflito_efetivo_divergente(self):
        def mudar(linhas):
            linhas[0]['conflito_efetivo'] = str(1 - int(linhas[0]['conflito_efetivo']))
        alterar_csv(self.execucao / 'conflitos.csv', mudar)
        relatorio = validar_execucao(self.execucao)
        self.assertFalse(relatorio['aprovado'])
        self.assertTrue(relatorio['divergencias'])

    def test_multiplas_turmas(self):
        dados = carregar_disciplinas((1, 2))
        dados['GAC124']['turmas'] = 2
        resultado = construir_grade(dados)
        conflitos = validar_grade(resultado, dados)
        exportar_resultado(self.execucao, resultado, dados, conflitos)
        (self.execucao.parent.parent / 'metrics.csv').unlink()
        exportar_metricas(self.execucao, resultado, dados, conflitos, 0.0, 'valida')
        arquivo_turmas = Path(self.temp.name) / 'turmas.csv'
        arquivo_turmas.write_text('codigo_disciplina,quantidade_turmas\nGAC124,2\n')
        relatorio = validar_execucao(self.execucao, arquivo_turmas=arquivo_turmas)
        self.assertTrue(relatorio['aprovado'])
        self.assertTrue(validar_execucao(self.execucao)['aprovado'])

    def test_instancia_personalizada_da_construcao_ate_a_validacao(self):
        base = Path(self.temp.name)
        turmas = base / 'turmas.csv'
        turmas.write_text('codigo_disciplina,quantidade_turmas\nGAC124,2\n')
        encontros = base / 'encontros.csv'
        encontros.write_text('codigo_disciplina,quantidade_encontros\nGAC124,1\n')
        pesos = base / 'pesos.csv'
        pesos.write_text('disciplina_i,disciplina_j,peso\nGCC261,GAC124,7.25\n')
        dias, horas = (0, 1, 2, 3, 5), (7, 9, 14, 18)
        opcoes = dict(dias=dias, horas=horas, arquivo_encontros=encontros, arquivo_pesos=pesos)
        dados = carregar_disciplinas((1, 2), turmas, **opcoes)
        self.assertEqual(peso_par(dados, 'GAC124', 'GCC261'), Fraction(29, 4))
        self.assertEqual(dados['GAC124']['creditos'], 6)
        resultado = construir_grade(dados, dias, horas)
        self.assertEqual(len(resultado['agenda']['GAC124', 2]), 1)
        h2 = construir_grade_h2(dados, k=1, candidatos=1, dias=dias, horas=horas)
        self.assertEqual(len(h2['agenda']['GAC124', 2]), 1)
        self.assertEqual(h2['pesos'].peso('GCC261', 'GAC124'), Fraction(29, 4))
        validar_grade(h2, dados, dias, horas)
        conflitos = validar_grade(resultado, dados, dias, horas)
        exportar_resultado(self.execucao, resultado, dados, conflitos)
        (self.execucao.parent.parent / 'metrics.csv').unlink()
        exportar_metricas(self.execucao, resultado, dados, conflitos, 0.0, 'valida')
        registrar_instancia(self.execucao, dados, dias, horas)
        self.assertTrue(validar_execucao(self.execucao, arquivo_turmas=turmas, **opcoes)['aprovado'])
        agenda, carregadas, _, _ = carregar_solucao(self.execucao, turmas, **opcoes)
        busca = buscar(agenda, carregadas, 'combinada', iteracoes=1, dias=dias, horas=horas)
        self.assertLessEqual(busca['objetivo'], busca['objetivo_inicial'])
        with self.assertRaisesRegex(ValueError, 'Parâmetros diferentes'):
            carregar_solucao(self.execucao, turmas, **{**opcoes, 'arquivo_pesos': None})

    def test_entradas_invalidas_da_instancia(self):
        with self.assertRaisesRegex(ValueError, 'parâmetros padrão'):
            carregar_solucao(self.execucao, dias=range(6))
        base = Path(self.temp.name)
        encontros = base / 'encontros.csv'
        encontros.write_text('codigo_disciplina,quantidade_encontros\nGAC124,6\n')
        with self.assertRaisesRegex(ValueError, 'excedem os dias'):
            carregar_disciplinas((1, 2), arquivo_encontros=encontros)
        pesos = base / 'pesos.csv'
        for linhas, erro in [('GAC124,GCC261,0\n', 'positivo'),
                             ('GAC124,GFI105,1\n', 'períodos diferentes'),
                             ('GAC124,GCC261,1\nGCC261,GAC124,2\n', 'duplicado')]:
            with self.subTest(linhas=linhas):
                pesos.write_text('disciplina_i,disciplina_j,peso\n' + linhas)
                with self.assertRaisesRegex(ValueError, erro):
                    carregar_disciplinas((1, 2), arquivo_pesos=pesos)

    def test_arquivo_ausente_ou_incompleto(self):
        (self.execucao / 'conflitos.csv').unlink()
        with self.assertRaisesRegex(ValueError, 'obrigatório ausente'):
            validar_execucao(self.execucao)
        (self.execucao / 'horarios.csv').write_text('codigo_disciplina\n')
        with self.assertRaisesRegex(ValueError, 'Colunas obrigatórias'):
            validar_execucao(self.execucao)


if __name__ == '__main__':
    unittest.main()
