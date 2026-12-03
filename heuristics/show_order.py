"""Exibe a ordem dinâmica para disciplinas reais, sem executar um solver."""

import argparse

from data.load_courses import (
    adicionar_argumentos_instancia, carregar_disciplinas, ler_periodos, parametros_instancia,
)
from heuristics.constructive_order import gerar_ordenacao


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--periodos', nargs='+', help='Ex.: 1 2 3 ou 1-2-3.')
    adicionar_argumentos_instancia(parser, com_fase=False)
    args = parser.parse_args()
    try:
        disciplinas = carregar_disciplinas(ler_periodos(args.periodos), args.turmas,
                                           **parametros_instancia(args))
    except (OSError, ValueError) as erro:
        parser.error(str(erro))
    print(f'{"Posição":>7}  {"Código":<10} {"Período":>7}  {"Criticidade":>12}  {"Grau na seleção":>16}')
    for posicao, (codigo, grau) in enumerate(gerar_ordenacao(disciplinas), 1):
        dados = disciplinas[codigo]
        print(f'{posicao:>7}  {codigo:<10} {dados["periodo"]:>7}  '
              f'{dados["criticidade"]:>12}  {float(grau):>16.6f}')


if __name__ == '__main__':
    main()
