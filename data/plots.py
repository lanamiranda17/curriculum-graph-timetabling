import matplotlib.pyplot as plt
import networkx as nx

from create_graph import build_graph, load_data


def main():
    courses, relations = load_data()
    graph = build_graph(courses, relations)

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
        "output_files/stats/courses_per_semester.png",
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
        "output_files/stats/structural_criticality.png",
        dpi=300,
        bbox_inches="tight"
    )

if __name__ == "__main__":
    main()
