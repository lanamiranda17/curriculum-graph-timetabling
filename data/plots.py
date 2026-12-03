import argparse
import matplotlib.pyplot as plt
import networkx as nx

if __package__:
    from .create_graph import adicionar_argumento_dados, load_data, validar_grafo
else:
    from create_graph import adicionar_argumento_dados, load_data, validar_grafo


def main():
    parser = argparse.ArgumentParser(description='Gera os gráficos curriculares da matriz.')
    adicionar_argumento_dados(parser)
    args = parser.parse_args()
    try:
        courses, relations = load_data(args.dados)
        graph = validar_grafo(courses, relations)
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

    plt.figure(figsize=(8, 5))

    plt.bar(
        courses_per_semester.index,
        courses_per_semester.values
    )

    plt.xlabel("Semestre recomendado")
    plt.ylabel("Número de disciplinas")
    plt.title("Disciplinas obrigatórias por semestre recomendado")

    plt.xticks(courses_per_semester.index)

    plt.savefig(
        stats / 'courses_per_semester.png',
        dpi=300,
        bbox_inches="tight"
    )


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

    course_codes = [
        course
        for course, value in criticality_ranking
    ]

    criticality_values = [
        value
        for course, value in criticality_ranking
    ]

    plt.figure(figsize=(12, 6))

    plt.bar(
        course_codes,
        criticality_values
    )

    plt.xlabel("Disciplina")
    plt.ylabel("Criticidade estrutural")
    plt.title("Criticidade estrutural das disciplinas obrigatórias")

    plt.xticks(
        rotation=45,
        ha="right"
    )

    plt.savefig(
        stats / 'structural_criticality.png',
        dpi=300,
        bbox_inches="tight"
    )

if __name__ == "__main__":
    main()
