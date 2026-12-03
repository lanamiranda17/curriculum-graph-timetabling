import argparse
import pandas as pd
from pathlib import Path
import networkx as nx
import matplotlib.pyplot as plt

if __package__:
    from .load_courses import DADOS_PADRAO, metadados_matriz
else:
    from load_courses import DADOS_PADRAO, metadados_matriz


def adicionar_argumento_dados(parser):
    parser.add_argument('--dados', type=Path, default=DADOS_PADRAO,
                        help='Diretório processado da matriz')


def load_data(dados=DADOS_PADRAO):
    dados = Path(dados)
    metadados_matriz(dados)
    return pd.read_csv(dados / 'courses.csv'), pd.read_csv(dados / 'curriculum_relations.csv')


def validar_grafo(courses, relations):
    campos = {'course_code', 'course_name', 'recommended_semester', 'credits'}
    if not campos <= set(courses.columns) or courses.empty:
        raise ValueError('courses.csv está vazio ou sem as colunas curriculares obrigatórias.')
    if courses[['course_code', 'course_name']].isna().any().any() or courses['course_code'].duplicated().any():
        raise ValueError('Cada componente deve ter nome e código único em courses.csv.')
    if not {'course_code', 'requirement_code', 'relation_type'} <= set(relations.columns):
        raise ValueError('Cabeçalho inválido em curriculum_relations.csv.')
    tipos = {'strong_prerequisite', 'minimum_prerequisite', 'corequisite'}
    if not set(relations['relation_type']) <= tipos:
        raise ValueError('Tipo de relação curricular desconhecido.')
    codigos = set(courses['course_code'])
    externos = (set(relations['course_code']) | set(relations['requirement_code'])) - codigos
    if externos:
        raise ValueError(f'Relações referenciam componentes ausentes: {sorted(map(str, externos))}')
    graph = build_graph(courses, relations)
    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError(f'O grafo de pré-requisitos tem um ciclo: {nx.find_cycle(graph)}')
    return graph

def build_graph(courses, relations):
    graph = nx.DiGraph()

    for i in range(len(courses)):
        graph.add_node(courses.iloc[i]["course_code"])

    for i in range(len(relations)):
        if relations.iloc[i]["relation_type"] != "corequisite":
            graph.add_edge(relations.iloc[i]["requirement_code"],relations.iloc[i]["course_code"] )

    return graph

def display(graph, courses, dados=DADOS_PADRAO):
    # Organizing the display to match the semesters
    pos = {}
    semesters = sorted(courses["recommended_semester"].dropna().unique())
    for semester in semesters:
        semester_courses = courses[
            courses["recommended_semester"] == semester
        ]["course_code"].tolist()

        n = len(semester_courses)

        for i, course_code in enumerate(semester_courses):
            y = (n - 1) / 2 - i
            pos[course_code] = (semester, y)
    labels = [f'{int(semester)}º' for semester in semesters]
    sem_periodo = sorted(set(graph) - pos.keys())
    if sem_periodo:
        coluna = max(semesters, default=0) + 1
        semesters.append(coluna)
        labels.append('Sem período')
        for i, codigo in enumerate(sem_periodo):
            pos[codigo] = (coluna, (len(sem_periodo) - 1) / 2 - i)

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
    ax.set_xticklabels(labels)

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
        dados / 'prerequisite_graph.png',
        dpi=300,
        bbox_inches="tight"
    )

    plt.show()

def main():
    parser = argparse.ArgumentParser(description='Desenha o grafo de pré-requisitos da matriz.')
    adicionar_argumento_dados(parser)
    args = parser.parse_args()
    try:
        courses, relations = load_data(args.dados)
        graph = validar_grafo(courses, relations)
    except (OSError, ValueError) as erro:
        parser.error(str(erro))
    display(graph, courses, args.dados)

if __name__ == "__main__":
    main()

