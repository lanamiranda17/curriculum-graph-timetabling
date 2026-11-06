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

Activate the existing virtual environment in `Trabalho PM` from the repository:

```bash
source ../.venv/bin/activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Para usar Gurobi, instale também `gurobipy==13.0.3` nesse ambiente, se ainda não
estiver instalado, e configure uma licença válida. A instalação e a licença
permanecem fora do repositório:

```bash
python -m pip install gurobipy==13.0.3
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

## Otimização da grade horária

A implementação em `modeling/otimizacao.py` usa os CSVs já gerados em
`data/output_files/` e `data/output_files/stats/`; não é necessário repetir a
extração. Instale as dependências com os comandos de ambiente virtual acima e
execute os testes pequenos antes de resolver uma instância:

```bash
python -m unittest discover -s tests -v
TESTAR_GUROBI=1 python -m unittest discover -s tests -v
python modeling/otimizacao.py --periodos 1 2 --tempo 30
python modeling/otimizacao.py --solver gurobi --periodos 1 2 --tempo 30
```

Para a instância completa (períodos 1 a 8, uma turma por disciplina e limite de
300 segundos de resolução do CBC; substitua `--solver cbc` por `--solver gurobi`
para usar o Gurobi):

```bash
python modeling/otimizacao.py --solver cbc --periodos 1 2 3 4 5 6 7 8 --tempo 300
```

O limite vale para o solver, não para a construção do modelo. Os períodos e os
créditos vêm da matriz curricular, e TCC I e II são excluídos. O padrão é uma
turma por disciplina; para alterar quantidades, forneça `--turmas turmas.csv`.
Durante a resolução, o terminal mostra o tempo utilizado em relação ao limite;
essa barra não indica quanto da otimização foi concluído. Informações adicionais
aparecem quando o CBC as disponibiliza no log. O Gurobi usa o mesmo modelo
PuLP e registra seus resultados por meio da API `gurobipy`.
O CSV deve ter as colunas abaixo; disciplinas omitidas continuam com uma turma:

```csv
codigo_disciplina,quantidade_turmas
GAC124,2
GCC241,3
```

Cada execução acrescenta uma linha a `resultados/metricas.csv` com o caminho da
subpasta do experimento, por exemplo `resultados/P1-P2_60s_20261106_160911/`.
Nela ficam `instancia.lp` e o log completo `cbc.log` ou `gurobi.log`. A coluna
`solver` identifica o método; linhas antigas são identificadas como CBC. Quando há incumbente
viável, também é gravado `horarios.csv`;
os dias são numerados de 1 (segunda) a 5 (sexta). `--saida` altera o diretório.
As linhas de métricas antigas são preservadas com a coluna de pasta vazia e os
arquivos de experimentos anteriores permanecem onde estavam.
As contagens por variável são das famílias binárias matemáticas; PuLP pode
introduzir uma variável auxiliar interna quando o objetivo é constante. O gap
relativo é expresso em porcentagem como `100 * |UB - LB| / |UB|`, com UB igual
ao objetivo da solução viável e LB ao melhor limite inferior. Quando UB e LB
são zero, o gap é zero; se apenas UB for zero, ou se faltar UB ou LB, o gap fica
indisponível. Para ótimo comprovado, o gap é zero. Dados antigos são convertidos
ao atualizar o CSV; se algum gap antigo não puder ser recalculado, uma cópia do
CSV anterior é preservada. O tempo de resolução inclui a comunicação com o CBC.

A formulação de `modeling/model.md` garante que `z` representa exatamente um
conflito inevitável apenas no ótimo. Uma solução viável interrompida pode ter
`z=1` mesmo quando há combinação compatível; seu objetivo é o valor do modelo,
não necessariamente a soma dos conflitos inevitáveis efetivos. A interrupção
por tempo não é classificada como ótimo. O Gurobi pode encerrar com `OPTIMAL`
ao satisfazer sua tolerância de gap: se os limites ainda forem diferentes, o
resultado é registrado como `otimo_dentro_tolerancia`, com o gap calculado.

Há uma diferença entre os documentos existentes: `modeling/decisions.md`
descreve genericamente a ausência de conflitos entre disciplinas do mesmo
período, enquanto `modeling/model.md` exige apenas uma grade de referência sem
conflitos, permitindo sobreposição entre turmas não selecionadas. A implementação
segue a formulação explícita R3–R4 de `model.md`. Para proibir conflitos entre
*todas* as turmas do período, seria necessário alterar R4 e a decisão de
modelagem; isso não foi presumido aqui.
