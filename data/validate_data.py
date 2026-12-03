import argparse
import pandas as pd
import networkx as nx

if __package__:
    from .create_graph import adicionar_argumento_dados, load_data, validar_grafo
    from .load_courses import componentes_excluidos
else:
    from create_graph import adicionar_argumento_dados, load_data, validar_grafo
    from load_courses import componentes_excluidos


def main():
    parser = argparse.ArgumentParser(description='Valida os dados processados de uma matriz.')
    adicionar_argumento_dados(parser)
    parser.add_argument('--excluir', nargs='+', default=())
    args = parser.parse_args()
    try:
        courses, relations = load_data(args.dados)
        graph = validar_grafo(courses, relations)
        excluidos = componentes_excluidos(args.dados, courses['course_code'], args.excluir)
    except (OSError, ValueError) as erro:
        parser.error(str(erro))
    agendados = courses.loc[~courses['course_code'].isin(excluidos)]

    print("=== VALIDAÇÃO DOS DADOS ===")

    # 1. Duplicate course codes
    duplicated_courses = courses[
        courses["course_code"].duplicated()
    ]

    print(
        f"\nCódigos de disciplinas duplicados: "
        f"{len(duplicated_courses)}"
    )

    if not duplicated_courses.empty:
        print(duplicated_courses["course_code"].tolist())

    # 2. Missing values in essential fields
    required_fields = [
        "course_code",
        "course_name",
        "recommended_semester",
        "credits",
        "theoretical_hours",
        "practical_hours"
    ]

    print("\nValores ausentes em campos essenciais:")

    for column in required_fields:
        missing_count = courses[column].isna().sum()
        print(f"{column}: {missing_count}")

    # 3. Requirement codes that do not exist in courses.csv
    course_codes = set(courses["course_code"])
    requirement_codes = set(relations["requirement_code"])

    unknown_requirements = (
        requirement_codes - course_codes
    )

    print("\nPré-requisitos não encontrados na base de disciplinas:")

    if unknown_requirements:
        for code in sorted(unknown_requirements):
            print(code)
    else:
        print("Nenhum")

    # 4. Duplicate curriculum relations
    duplicated_relations = relations[
        relations.duplicated()
    ]

    print(
        f"\nRelações curriculares duplicadas: "
        f"{len(duplicated_relations)}"
    )

    # 5. Relation types
    print("\nQuantidade de relações por tipo:")

    relation_counts = (
        relations["relation_type"]
        .value_counts()
    )

    for relation_type, count in relation_counts.items():
        print(f"{relation_type}: {count}")

    # 6. Graph node count vs. number of courses
    print("\nConsistência entre disciplinas e nós do grafo:")

    print(
        f"Disciplinas na base: {len(courses)}"
    )

    print(
        f"Nós no grafo: {graph.number_of_nodes()}"
    )

    if len(courses) == graph.number_of_nodes():
        print("Resultado: consistente")
    else:
        print("Resultado: inconsistente")

    # 7. Check whether graph is a DAG
    is_dag = nx.is_directed_acyclic_graph(graph)

    print(
        f"\nGrafo de pré-requisitos acíclico: "
        f"{'Sim' if is_dag else 'Não'}"
    )

    if not is_dag:
        print("Ciclos encontrados:")
        for cycle in nx.simple_cycles(graph):
            print(cycle)

    # 8. Self-loops
    self_loops = list(nx.selfloop_edges(graph))

    print(
        f"\nArestas de uma disciplina para ela mesma: "
        f"{len(self_loops)}"
    )

    if self_loops:
        for edge in self_loops:
            print(edge)

    # 9. Check semesters
    periodos = pd.to_numeric(agendados['recommended_semester'], errors='coerce')
    invalid_semesters = agendados.loc[periodos.isna() | (periodos < 1) | (periodos % 1 != 0)]

    print(
        f"\nDisciplinas com período recomendado inválido: "
        f"{len(invalid_semesters)}"
    )

    if not invalid_semesters.empty:
        print(
            invalid_semesters[
                ["course_code", "recommended_semester"]
            ]
        )

    # 10. Check total hours
    invalid_hours = courses[
        courses["total_hours"]
        != (
            courses["theoretical_hours"]
            + courses["practical_hours"]
        )
    ]

    print(
        f"\nDisciplinas com carga horária total inconsistente: "
        f"{len(invalid_hours)}"
    )

    creditos = pd.to_numeric(agendados['credits'], errors='coerce')
    invalidos = agendados.loc[creditos.isna() | (creditos <= 0) | (creditos % 2 != 0), 'course_code']
    print(f'\nComponentes fora do agendamento: {", ".join(sorted(excluidos)) or "nenhum"}')
    if not invalidos.empty:
        parser.error(f'Créditos devem ser positivos e pares nos componentes agendados: {", ".join(invalidos)}')
    if not invalid_semesters.empty:
        parser.error('Corrija os períodos dos componentes agendados ou informe as exclusões.')
    if agendados.empty:
        parser.error('A matriz não tem componentes para agendar.')
    print("\n=== FIM DA VALIDAÇÃO ===")


if __name__ == "__main__":
    main()