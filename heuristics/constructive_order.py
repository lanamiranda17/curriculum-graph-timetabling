"""Ordenação dinâmica das disciplinas pelo grau ponderado de conflito."""

from fractions import Fraction
from itertools import combinations


def preprocessar_pesos(disciplinas):
    """Calcula uma vez os pesos dos pares de períodos diferentes.

    Frações representam exatamente a divisão da função objetivo e evitam que
    arredondamentos alterem empates ao atualizar os graus incrementalmente.
    """
    pesos = {codigo: {} for codigo in disciplinas}
    for i, j in combinations(sorted(disciplinas), 2):
        periodo_i = disciplinas[i]['periodo']
        periodo_j = disciplinas[j]['periodo']
        if periodo_i == periodo_j:
            continue
        peso = Fraction(1 + disciplinas[i]['criticidade'] +
                        disciplinas[j]['criticidade'], abs(periodo_i - periodo_j))
        pesos[i][j] = peso
        pesos[j][i] = peso
    return pesos


def inicializar_graus(pesos):
    """Soma os pesos incidentes a cada disciplina ainda pendente."""
    return {codigo: sum(vizinhos.values(), Fraction(0))
            for codigo, vizinhos in pesos.items()}


class OrdenacaoDinamica:
    """Estado da ordenação; cada chamada a `proxima` consome uma disciplina."""

    def __init__(self, disciplinas):
        self._pesos = preprocessar_pesos(disciplinas)
        self._graus = inicializar_graus(self._pesos)
        self._pendentes = set(disciplinas)

    @property
    def pendentes(self):
        return frozenset(self._pendentes) # Frozenset pra deixar o conjunto imodificavel

    @property
    def graus(self):
        return self._graus.copy() # dic independente, copia modificavel

    def peso(self, i, j):
        """Retorna zero para pares do mesmo período ou para a própria disciplina."""
        return self._pesos[i].get(j, Fraction(0))

    def consultar_proxima(self):
        """Consulta o maior grau atual, com desempate pelo código alfabético."""
        if not self._pendentes: # Coleção vazia = false
            raise StopIteration('Todas as disciplinas foram selecionadas.') # raise lança exceção StopInteration
        codigo = min(self._pendentes, key=lambda i: (-self._graus[i], i)) # desempate por ordem alfabetica ja que i é uma string
        return codigo, self._graus[codigo]

    def remover(self, codigo):
        """Remove uma disciplina e subtrai seus pesos dos graus restantes."""
        if codigo not in self._pendentes:
            raise ValueError(f'Disciplina não pendente: {codigo}')
        self._pendentes.remove(codigo)
        del self._graus[codigo] # del remove uma entrada do dicionário
        for vizinho, peso in self._pesos[codigo].items():
            if vizinho in self._pendentes:
                self._graus[vizinho] -= peso

    def proxima(self):
        """Seleciona a próxima disciplina e devolve (código, grau na seleção)."""
        codigo, grau = self.consultar_proxima()
        self.remover(codigo)
        return codigo, grau

    def copiar(self):
        """Copia o estado mutável para simulações independentes da ordenação."""
        copia = object.__new__(type(self))
        copia._pesos = self._pesos  # Os pesos são pré-processados e nunca alterados.
        copia._graus = self._graus.copy()
        copia._pendentes = self._pendentes.copy()
        return copia


def gerar_ordenacao(disciplinas):
    estado = OrdenacaoDinamica(disciplinas)
    ordem = []

    while estado.pendentes:
        ordem.append(estado.proxima())

    return ordem