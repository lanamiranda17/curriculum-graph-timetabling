# Timetable Optimization Considering Curriculum Criticality

Project developed for the GCC118 - Mathematical Programming course, using the curriculum structure of the Computer Science program at UFLA.

In this stage, data from the required courses are extracted from the curriculum document, organized into CSV files, and used to build and analyze the prerequisite graph.

## Main files

- `extract_curriculum.py`: extracts and organizes the curriculum data.
- `create_graph.py`: loads the data and builds the prerequisite graph.
- `stats.py`: computes dataset statistics and the structural criticality of the courses.
- `plots.py`: generates the plots used in the analysis.
- `validate_data.py`: checks the consistency of the extracted data.

## How to run

Create and activate a virtual environment:

```bash
python3 -m venv .pm-venv
source .pm-venv/bin/activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Run the scripts in the following order:

```bash
python extract_curriculum.py
python create_graph.py
python stats.py
python plots.py
python validate_data.py
```

The generated CSV files, statistics, and figures are saved in the project directory.
