# Otimização de horários com criticidade curricular

Projeto acadêmico da disciplina **GCC118 — Programação Matemática**, baseado na matriz curricular de Ciência da Computação da UFLA. Os scripts extraem disciplinas e relações de pré-requisitos, calculam a criticidade estrutural e constroem duas formulações em PuLP para comparar horários e solvers.

## Organização

| Caminho | Conteúdo |
|---|---|
| [`data/`](data/) | PDF da matriz, scripts de preparação e CSVs curriculares gerados. |
| [`modeling/formulation_1/`](modeling/formulation_1/) | **Formulação 1 — Modelo por pares de conflitos**: código e documentação matemática. |
| [`modeling/formulation_2/`](modeling/formulation_2/) | **Formulação 2 — Modelo agregado com fortalecimento**: código e documentação matemática. |
| [`heuristics/`](heuristics/) | Ordenação dinâmica de disciplinas para as heurísticas construtivas. |
| [`modeling/decisions.md`](modeling/decisions.md) | Histórico das decisões metodológicas. |
| [`experiments/`](experiments/) | Execuções, métricas e espaço para análise comparativa. Consulte o [guia dos experimentos](experiments/README.md) para localizar registros históricos. |
| [`docs/`](docs/) | Enunciado, proposta, entregas anteriores e espaço para o relatório experimental. |
| [`articles/`](articles/) | Artigos de apoio. |
| [`tests/`](tests/) | Testes das formulações e dos formatos de saída. |

## Ambiente e dados

Ative um ambiente virtual Python existente, se houver, ou crie um local (a pasta `.venv/` é ignorada pelo Git):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Para usar Gurobi, instale também `gurobipy==13.0.3` no ambiente e configure uma licença válida fora do repositório:

```bash
python -m pip install gurobipy==13.0.3
```

Os CSVs necessários às formulações já estão em `data/output_files/`. Para **refazer** a preparação a partir da matriz curricular, execute os scripts abaixo **dentro de `data/`**, pois eles usam caminhos relativos a essa pasta:

```bash
cd data
python extract_curriculum.py
python create_graph.py
python stats.py
python plots.py
python validate_data.py
cd ..
```

Os scripts de validação e compatibilidade curricular também estão em `data/`. As formulações leem `data/output_files/courses.csv` e `data/output_files/stats/criticality_courses.csv`; TCC I e II são excluídos dos encontros regulares. A criticidade é calculada a partir do grafo de pré-requisitos, sem recalcular esse grafo durante a otimização.

## Formulações

| | Formulação 1 — Modelo por pares de conflitos | Formulação 2 — Modelo agregado com fortalecimento |
|---|---|---|
| Código | [`optimization.py`](modeling/formulation_1/optimization.py) | [`optimization.py`](modeling/formulation_2/optimization.py) |
| Modelo matemático | [`model.md`](modeling/formulation_1/model.md) | [`model.md`](modeling/formulation_2/model.md) |
| Grade de referência | Escolhe uma turma por disciplina com variáveis `y` e impõe compatibilidade entre pares. | Fixa a turma 1 como representante por simetria e usa restrições agregadas por período. |
| Conflitos entre períodos | Usa `q` para escolher uma combinação de turmas para cada par. | Dispensa `q` quando ambas as disciplinas têm turma única e acrescenta cortes de capacidade válidos. |

As duas formulações mantêm o mesmo objetivo: penalizar conflitos inevitáveis entre disciplinas de períodos diferentes, com pesos pela criticidade estrutural e pela distância entre períodos. Seus **valores ótimos** podem ser comparados na mesma instância. Soluções interrompidas pelo tempo são incumbentes; objetivo menor, por si só, não comprova superioridade nem otimalidade.

## Executar os modelos

A partir da raiz do repositório, com o ambiente ativado:

```bash
python -m unittest discover -s tests -v

python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver gurobi

python modeling/formulation_2/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
python modeling/formulation_2/optimization.py --periodos 1 2 3 4 5 6 7 --tempo 300 --solver gurobi
```

Para inspecionar a ordenação dinâmica sem resolver o modelo, execute `python -m heuristics.show_order --periodos 1 2 3`. O comando lê os mesmos CSVs preparados para as formulações e exibe o grau ponderado no momento em que cada disciplina é escolhida. Sem `--periodos`, usa todos os períodos. O módulo `heuristics.constructive_order` também permite consultar, avançar e copiar o estado da ordenação durante uma construção futura.

Para construir uma grade com a heurística gulosa H1, execute `python -m heuristics.greedy --periodos 1 2 3`. O comando aceita `--turmas` e `--saida`, como as formulações, e não executa solver. Cada execução grava `horarios.csv` e `conflitos.csv` em sua pasta sob `experiments/heuristic_h1/runs/` e acrescenta uma linha a `experiments/heuristic_h1/metrics.csv`. Se a construção não completar a grade, registra o status e a disciplina não alocada no consolidado, sem exportar horários como válidos.

Para executar a H2 com look-ahead limitado, use `python -m heuristics.lookahead --periodos 1 2 3 --k 2 --candidatos 10`. A H2 reutiliza a ordem e as regras da H1; `k` define quantas disciplinas futuras são simuladas e `candidatos` limita as alternativas simuladas em cada decisão. `--selecao diversidade` (padrão) combina custo imediato e diversidade; `--selecao custo` escolhe somente as N alternativas de menor custo imediato. Exemplo sem diversidade: `python -m heuristics.lookahead --periodos 1 2 3 4 5 6 7 --k 2 --candidatos 20 --selecao custo`. Os horários e conflitos são gravados em `experiments/heuristic_h2/runs/`; as métricas são acrescentadas a `experiments/heuristic_h2/metrics.csv`, com `metodo` igual a `H2 - com diversidade` ou `H2 - sem diversidade`.

Para validar uma grade contra a Formulação 2 com CBC e todos os horários fixados, execute `python -m experiments.validate_fixed_schedule experiments/heuristic_h1/runs/NOME_DA_EXECUCAO`. Para a H2, passe sua pasta de execução; a heurística é identificada automaticamente pelo caminho. O validador acrescenta o resultado ao CSV consolidado em `experiments/validation/h1/` ou `experiments/validation/h2/`. Uma validação reprovada também cria uma pasta com `pares_divergentes.csv`; uma aprovada não cria pasta individual. Informe `--turmas caminho/para/turmas.csv` quando houver múltiplas turmas para conferir a configuração original; sem esse arquivo, a quantidade de turmas é inferida de `horarios.csv`. Use `--periodos` se o nome da pasta não contiver os períodos.

Para testar a Formulação 2 com CBC nos sete períodos, troque `--solver gurobi` por `--solver cbc`. O argumento `--periodos` aceita qualquer seleção de períodos de 1 a 8; por padrão, inclui todos. `--tempo` limita o tempo do solver em segundos e vale 300 quando omitido. `--saida` altera a pasta de experimentos de cada formulação. A Formulação 2 também aceita `--threads`; por padrão, usa até quatro threads, conforme as CPUs disponíveis. O Gurobi requer licença ativa.

Por padrão há uma turma por disciplina. Para configurar outras quantidades, use `--turmas caminho/para/turmas.csv` em qualquer formulação. O CSV deve conter:

```csv
codigo_disciplina,quantidade_turmas
GAC124,2
GCC241,3
```

Durante a resolução, a barra do terminal mostra **tempo consumido em relação ao limite**, não progresso de otimização. Se o solver atingir o limite, o programa registra o melhor incumbente viável, quando existir, sem classificá-lo como ótimo comprovado.

## Saídas e documentação

- Formulação 1: [`experiments/formulation_1/metrics.csv`](experiments/formulation_1/metrics.csv) e subpastas em `experiments/formulation_1/runs/`. Cada execução salva `instancia.lp`, log e `horarios.csv` quando há solução viável.
- Formulação 2: [`experiments/formulation_2/metrics.csv`](experiments/formulation_2/metrics.csv) e subpastas em `experiments/formulation_2/runs/`. Cada execução acrescenta suas métricas ao consolidado e salva o log, `horarios.csv` e `conflitos.csv` quando há solução viável.
- O [guia dos experimentos](experiments/README_experiments.md) documenta o hardware dos registros históricos e explica como localizar seus logs.
- Documentos de entrega e relatório futuro: [`docs/README.md`](docs/README.md). O relatório experimental atual **ainda não foi produzido**.

O gap relativo é calculado a partir do objetivo viável e do melhor limite conhecido. Quando uma solução tem `z=1`, ela recebe a penalização registrada no objetivo; em uma execução interrompida, esse indicador pode ainda exceder os conflitos efetivos dos horários exportados. As hipóteses e limitações matemáticas estão nos dois arquivos `model.md`.
