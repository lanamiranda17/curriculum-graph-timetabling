import pandas as pd
from pathlib import Path
import networkx as nx
import matplotlib.pyplot as plt

RELATIONS_PATH = "output_files/curriculum_relations.csv"
COURSES_PATH = "output_files/courses.csv"

def load_data():
    courses = pd.read_csv(COURSES_PATH)
    relations = pd.read_csv(RELATIONS_PATH)

    return courses, relations

def build_graph(courses, relations):
    graph = nx.DiGraph()

    for i in range(len(courses)):
        graph.add_node(courses.iloc[i]["course_code"])

    for i in range(len(relations)):
        if relations.iloc[i]["relation_type"] != "corequisite":
            graph.add_edge(relations.iloc[i]["requirement_code"],relations.iloc[i]["course_code"] )

    return graph

def display(graph):
    courses = pd.read_csv(COURSES_PATH)

    # Organizing the display to match the semesters
    pos = {}
    semesters = sorted( # = [1, 2, 3, 4, 5, 6, 7, 8]
        courses["recommended_semester"].dropna().unique() 
    )
    for semester in semesters:
        semester_courses = courses[
            courses["recommended_semester"] == semester
        ]["course_code"].tolist()

        n = len(semester_courses)

        for i, course_code in enumerate(semester_courses):
            y = (n - 1) / 2 - i
            pos[course_code] = (semester, y)

    # Display
    fig, ax = plt.subplots(figsize=(20, 10))

    nx.draw(
        graph,
        pos=pos,
        with_labels=True,
        node_size=1500,
        font_size=8,
        arrows=True,
        ax=ax
    )

    ax.set_axis_on()
    ax.set_xticks(semesters)
    ax.set_xticklabels(
        [f"{int(semester)}º" for semester in semesters]
    )

    # Show semester labels at the top
    ax.tick_params(
        axis="x",
        top=True,
        labeltop=True,
        bottom=False,
        labelbottom=False,
        length=0
    )

    # Hide y-axis ticks
    ax.tick_params(
        axis="y",
        left=False,
        labelleft=False
    )

    # Remove the border around the plot
    for spine in ax.spines.values():
        spine.set_visible(False)

    ax.set_title("Grafo de pré-requisitos por semestre recomendado")

    plt.savefig(
        "output_files/prerequisite_graph.png",
        dpi=300,
        bbox_inches="tight"
    )

    plt.show()

def main():
    courses, relations = load_data()
    display(build_graph(courses, relations))

if __name__ == "__main__":
    main()

