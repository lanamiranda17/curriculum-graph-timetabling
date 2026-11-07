"""Analyze compatibility between required courses from different semesters.

The analysis uses the prerequisite graph already defined in ``create_graph``.
An edge in that graph points from a requirement to the course that depends on
it. Therefore, a descendant relation means that the first course precedes the
second one in the curriculum graph; it does not, by itself, mean that the two
courses cannot be taken in the same semester.
"""

from itertools import combinations
from pathlib import Path

import networkx as nx
import pandas as pd

from create_graph import build_graph


DATA_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = DATA_DIR / "output_files"
COURSES_PATH = OUTPUT_DIR / "courses.csv"
RELATIONS_PATH = OUTPUT_DIR / "curriculum_relations.csv"
COMPATIBILITY_OUTPUT = OUTPUT_DIR / "curriculum_compatibility.csv"

EXCLUDED_COURSES = {
    "TCC1070",  # Trabalho de Conclusão de Curso I
    "TCC1071",  # Trabalho de Conclusão de Curso II
}


def load_data():
    """Load the extracted course and curriculum-relation data."""
    courses = pd.read_csv(COURSES_PATH)
    relations = pd.read_csv(RELATIONS_PATH)
    return courses, relations


def normalize(value):
    """Return an empty string for missing CSV values."""
    return "" if pd.isna(value) else str(value).strip()


def relation_types_between(course_a, course_b, relations):
    """Return relation types for the direct edge from A to B, if any."""
    matches = relations[
        (relations["requirement_code"] == course_a)
        & (relations["course_code"] == course_b)
    ]
    return set(matches["relation_type"])


def path_relation_types(graph, source, target, relations):
    """Collect strong/minimum types found on paths from source to target.

    For an indirect dependency, the result describes the relation types found
    along the graph paths. It is deliberately phrased as available evidence,
    rather than as a claim that the full path has one single prerequisite type.
    """
    types = set()
    for path in nx.all_simple_paths(graph, source, target):
        for requirement, course in zip(path, path[1:]):
            types.update(
                relation_types_between(requirement, course, relations)
                - {"corequisite"}
            )
    return types


def describe_precedence_type(types):
    """Make the strong/minimum distinction explicit in the output."""
    if not types:
        return "none"
    if types == {"strong_prerequisite"}:
        return "strong"
    if types == {"minimum_prerequisite"}:
        return "minimum"
    return "strong_and_minimum"


def build_compatibility_table(courses, relations):
    """Build one row for every pair of required courses in different semesters."""
    required = courses[
        ~courses["course_code"].isin(EXCLUDED_COURSES)
        & courses["recommended_semester"].notna()
    ].copy()
    required["recommended_semester"] = required["recommended_semester"].astype(int)

    graph = build_graph(courses, relations)
    corequisite_codes = set(
        relations.loc[
            relations["relation_type"] == "corequisite", "course_code"
        ]
    ) | set(
        relations.loc[
            relations["relation_type"] == "corequisite", "requirement_code"
        ]
    )
    percentage_codes = set(
        courses.loc[courses["minimum_percentage"].notna(), "course_code"]
    )

    records = []
    for course_a, course_b in combinations(
        required.to_dict("records"), 2
    ):
        semester_a = course_a["recommended_semester"]
        semester_b = course_b["recommended_semester"]
        if semester_a == semester_b:
            continue

        # Keep pairs ordered by recommended semester for easier reading.
        if (semester_a, course_a["course_code"]) > (
            semester_b,
            course_b["course_code"],
        ):
            course_a, course_b = course_b, course_a
            semester_a, semester_b = semester_b, semester_a

        code_a = course_a["course_code"]
        code_b = course_b["course_code"]
        a_precedes_b = code_b in nx.descendants(graph, code_a)
        b_precedes_a = code_a in nx.descendants(graph, code_b)

        if a_precedes_b and b_precedes_a:
            direction = "both"
        elif a_precedes_b:
            direction = "course_a_to_course_b"
        elif b_precedes_a:
            direction = "course_b_to_course_a"
        else:
            direction = "none"

        path_types = set()
        if a_precedes_b:
            path_types.update(path_relation_types(graph, code_a, code_b, relations))
        if b_precedes_a:
            path_types.update(path_relation_types(graph, code_b, code_a, relations))

        records.append(
            {
                "course_a_code": code_a,
                "course_a_name": course_a["course_name"],
                "course_a_semester": semester_a,
                "course_b_code": code_b,
                "course_b_name": course_b["course_name"],
                "course_b_semester": semester_b,
                "semester_distance": abs(semester_b - semester_a),
                "has_precedence": a_precedes_b or b_precedes_a,
                "dependency_direction": direction,
                "precedence_type": describe_precedence_type(path_types),
                "corequisite_limitation": (
                    "yes" if code_a in corequisite_codes or code_b in corequisite_codes else "no"
                ),
                "percentage_requirement_limitation": (
                    "yes"
                    if code_a in percentage_codes or code_b in percentage_codes
                    else "no"
                ),
            }
        )

    return pd.DataFrame(records)


def main():
    courses, relations = load_data()
    compatibility = build_compatibility_table(courses, relations)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    compatibility.to_csv(COMPATIBILITY_OUTPUT, index=False, encoding="utf-8-sig")

    with_precedence = int(compatibility["has_precedence"].sum())
    total_pairs = len(compatibility)
    print(f"Total de pares analisados: {total_pairs}")
    print(f"Pares com precedência: {with_precedence}")
    print(f"Pares sem precedência: {total_pairs - with_precedence}")
    print(f"Arquivo gerado: {COMPATIBILITY_OUTPUT}")
    print(
        "Observação: precedência no grafo não implica impossibilidade de matrícula simultânea; "
        "correquisitos e requisitos percentuais estão sinalizados no CSV."
    )


if __name__ == "__main__":
    main()
