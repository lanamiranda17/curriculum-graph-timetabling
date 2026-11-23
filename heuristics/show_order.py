"""Exibe a ordem dinâmica para disciplinas reais, sem executar um solver."""

import argparse

from data.load_courses import carregar_disciplinas
from heuristics.constructive_order import gerar_ordenacao


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', type=int, default=list(range(1, 9)),
                        choices=range(1, 9))
    args = parser.parse_args()
    disciplinas = carregar_disciplinas(args.periodos)
    print(f'{"Posição":>7}  {"Código":<10} {"Período":>7}  {"Criticidade":>12}  {"Grau na seleção":>16}')
    for posicao, (codigo, grau) in enumerate(gerar_ordenacao(disciplinas), 1):
        dados = disciplinas[codigo]
        print(f'{posicao:>7}  {codigo:<10} {dados["periodo"]:>7}  '
              f'{dados["criticidade"]:>12}  {float(grau):>16.6f}')


if __name__ == '__main__':
    main()
