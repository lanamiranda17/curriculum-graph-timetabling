import argparse
import json
import pandas as pd
import networkx as nx

if __package__:
    from .create_graph import adicionar_argumento_dados, load_data, validar_grafo
    from .load_courses import ARQUIVO_MATRIZ, assinatura_dados, metadados_matriz
else:
    from create_graph import adicionar_argumento_dados, load_data, validar_grafo
    from load_courses import ARQUIVO_MATRIZ, assinatura_dados, metadados_matriz


def main():
    parser = argparse.ArgumentParser(description='Calcula estatísticas e criticidade da matriz inteira.')
    adicionar_argumento_dados(parser)
    args = parser.parse_args()
    try:
        courses, relations = load_data(args.dados)
        graph = validar_grafo(courses, relations)
        matriz = metadados_matriz(args.dados)
        assinatura = assinatura_dados(args.dados)
    except (OSError, ValueError) as erro:
        parser.error(str(erro))
    stats = args.dados / 'stats'
    stats.mkdir(exist_ok=True)

    # Courses per semester
    courses_per_semester = (
        courses["recommended_semester"]
        .value_counts()
        .sort_index()
    )

    # Direct dependents
    direct_dependents = sorted(
        [
            (course, degree)
            for course, degree in graph.out_degree()
            if degree > 0
        ],
        key=lambda item: item[1],
        reverse=True
    )

    courses_without_dependents = [
        course
        for course in graph.nodes
        if graph.out_degree(course) == 0
    ]

    # Prerequisites
    prerequisites = sorted(
        [
            (course, degree)
            for course, degree in graph.in_degree()
            if degree > 0
        ],
        key=lambda item: item[1],
        reverse=True
    )

    courses_without_prerequisites = [
        course
        for course in graph.nodes
        if graph.in_degree(course) == 0
    ]

    # Isolated courses
    isolated_courses = list(nx.isolates(graph))

    # Structural criticality
    criticality = {}

    for course in graph.nodes:
        criticality[course] = len(
            nx.descendants(graph, course)
        )

    criticality_ranking = sorted(
        [
            (course, value)
            for course, value in criticality.items()
            if value > 0
        ],
        key=lambda item: item[1],
        reverse=True
    )

    total_credits = courses["credits"].sum()
    total_hours = courses["total_hours"].sum()

    # Save general statistics
    with (stats / 'statistics_dataset.txt').open('w', encoding='utf-8') as file:

        file.write("=== ESTATÍSTICAS DO CONJUNTO DE DADOS ===\n")

        file.write(
            f"Número de disciplinas: {graph.number_of_nodes()}\n"
        )

        file.write(
            f"Número de relações de pré-requisito: "
            f"{graph.number_of_edges()}\n"
        )

        is_dag = nx.is_directed_acyclic_graph(graph)

        file.write(
            f"O grafo de pré-requisitos é acíclico? "
            f"{'Sim' if is_dag else 'Não'}\n"
        )

        file.write("\nDisciplinas por período:\n")
        for semester, count in courses_per_semester.items():
            file.write(
                f"{int(semester)}º período: {count}\n"
            )

        file.write(
            "\nDisciplinas ordenadas por número de "
            "dependentes diretos:\n"
        )
        for course, degree in direct_dependents:
            file.write(f"{course}: {degree}\n")

        file.write(
            "\nDisciplinas sem dependentes diretos:\n"
        )
        for course in courses_without_dependents:
            file.write(f"{course}\n")

        file.write(
            "\nDisciplinas ordenadas por número de "
            "pré-requisitos:\n"
        )
        for course, degree in prerequisites:
            file.write(f"{course}: {degree}\n")

        file.write(
            "\nDisciplinas sem pré-requisitos:\n"
        )
        for course in courses_without_prerequisites:
            file.write(f"{course}\n")

        file.write(
            "\nDisciplinas isoladas no grafo:\n"
        )
        for course in isolated_courses:
            file.write(f"{course}\n")

        file.write(
            f"\nDensidade do grafo: {nx.density(graph):.4f}\n"
        )

        file.write(
            "\nDisciplinas ordenadas por criticidade estrutural:\n"
        )
        for course, value in criticality_ranking:
            file.write(f"{course}: {value}\n")

        file.write(
            f"\nTotal de créditos das disciplinas obrigatórias: "
            f"{total_credits}\n"
        )

        file.write(
            f"\nCarga horária total das disciplinas obrigatórias: "
            f"{total_hours} horas\n"
        )

    # Create criticality table
    criticality_data = []

    for course in graph.nodes:

        course_data = courses[
            courses["course_code"] == course
        ].iloc[0]

        criticality_data.append(
            {
                "course_code": course,
                "course_name": course_data["course_name"],
                "recommended_semester":
                    course_data["recommended_semester"],
                "prerequisites":
                    graph.in_degree(course),
                "direct_dependents":
                    graph.out_degree(course),
                "structural_criticality":
                    criticality[course]
            }
        )

    criticality_df = pd.DataFrame(criticality_data)

    criticality_df = criticality_df.sort_values(
        "structural_criticality",
        ascending=False
    )

    # Rename columns only in the output file
    output_df = criticality_df.rename(
        columns={
            "course_code": "codigo_disciplina",
            "course_name": "nome_disciplina",
            "recommended_semester": "periodo_recomendado",
            "prerequisites": "numero_pre_requisitos",
            "direct_dependents": "dependentes_diretos",
            "structural_criticality": "criticidade_estrutural"
        }
    )

    output_df.to_csv(
        stats / 'criticality_courses.csv',
        index=False,
        encoding="utf-8-sig"
    )
    if assinatura != assinatura_dados(args.dados):
        parser.error('Os CSVs curriculares mudaram durante o cálculo da criticidade.')
    matriz['fonte_criticidade'] = assinatura
    (args.dados / ARQUIVO_MATRIZ).write_text(json.dumps(matriz, indent=2) + '\n', encoding='utf-8')


if __name__ == "__main__":
    main()