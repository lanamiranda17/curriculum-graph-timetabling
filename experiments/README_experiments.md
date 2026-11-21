# Experimentos computacionais

Este diretório reúne as execuções das formulações matemáticas, das heurísticas e da validação cruzada. Para cada formulação ou heurística, `runs/` guarda os arquivos de cada execução e `metrics.csv` reúne seus resultados em um único histórico.

Para reprodução, execute os comandos abaixo na raiz do projeto, com o ambiente Python e as dependências indicadas no [README principal](../README.md#ambiente-e-dados).

> Apenas os resultados completos dos experimentos mais relevantes foram versionados no repositório. Entretanto, o histórico de todas as execuções realizadas está preservado nos arquivos `metrics.csv` de cada método.

## Formulações matemáticas exatas

A [Formulação 1](../modeling/formulation_1/model.md) representa os conflitos entre pares de disciplinas. A [Formulação 2](../modeling/formulation_2/model.md) usa uma representação agregada da grade e restrições adicionais. Ambas constroem um modelo matemático e o resolvem com um solver, como CBC ou Gurobi. Uma solução viável só é considerada ótima quando o solver comprova a otimalidade.

Os resultados ficam em `formulation_1/` e `formulation_2/`. Nas duas formulações, cada execução guarda o log e, quando há solução viável, `horarios.csv`; as métricas são registradas diretamente no respectivo `metrics.csv` consolidado. A Formulação 1 também guarda `instancia.lp`, e a Formulação 2 exporta `conflitos.csv` quando há solução viável.

Na raiz do projeto, execute uma formulação de cada vez (exemplos):

```bash
python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
python modeling/formulation_2/optimization.py --periodos 1 2 3 4 5 6 7 --tempo 360 --solver gurobi
```

### Hardware dos experimentos

Nas métricas das formulações, `hardware_usado` registra o processador e os núcleos disponíveis. Nos registros históricos, essa informação foi preenchida manualmente com base na origem das execuções, confirmada pela autora:

| Ambiente | Processador | Núcleos físicos | Processadores lógicos | Sistema |
|---|---|---:|---:|---|
| PC-01 | Intel Core i3-8130U | 2 | 4 | Ubuntu Linux |
| PC-02 | Intel Core i7-13620H | 10 | 16 | Windows 10 / Ubuntu WSL |

Nas novas execuções, o hardware é identificado automaticamente quando possível. Um registro histórico da Formulação 1 (`id=20261106_183111_207476`) continua como `não identificado`. A quantidade de processadores lógicos disponíveis não indica quantas threads o solver utilizou; essa informação deve ser conferida no log.

## Heurísticas construtivas

A H1 constrói a grade escolhendo uma alternativa por vez pelo custo imediato. A H2 avalia candidatas por custo e simula as próximas `k` disciplinas antes de escolher; `--selecao diversidade` é o padrão, e `--selecao custo` usa apenas as alternativas de menor custo imediato. As heurísticas não usam solver para construir a grade.

Os resultados ficam em `heuristic_h1/` e `heuristic_h2/`. Cada execução válida guarda `horarios.csv` e `conflitos.csv` em `runs/`; suas métricas são acrescentadas automaticamente ao `metrics.csv` da heurística. Na H2, a coluna `metodo` distingue `H2 - com diversidade` de `H2 - sem diversidade`.

O módulo `heuristic_metrics.py` registra essas métricas para as duas heurísticas.

Execute a H1 ou uma das estratégias da H2:

```bash
python -m heuristics.greedy --periodos 1 2 3
python -m heuristics.lookahead --periodos 1 2 3 --k 2 --candidatos 10 --selecao diversidade
python -m heuristics.lookahead --periodos 1 2 3 --k 2 --candidatos 10 --selecao custo
```

## Validação cruzada

A validação lê uma grade gerada pela H1 ou H2, fixa seus horários na Formulação 2 e usa o solver para conferir as restrições, o objetivo, os pares penalizados e seus pesos. Ela verifica a consistência da solução e dos arquivos exportados; não demonstra que a grade heurística é a melhor possível.

Os resultados ficam consolidados em `validation/h1/resultado.csv` e `validation/h2/resultado.csv`. Para a H2, as colunas `selecao`, `n` e `k` identificam a estratégia e seus parâmetros; na H1, ficam vazias. Somente validações reprovadas criam uma pasta com o nome da execução dentro de `validation/h1/` ou `validation/h2/`, contendo `pares_divergentes.csv`.

Para validar uma execução já gerada, substitua `NOME_DA_EXECUCAO` pelo nome da pasta em `runs/`:

```bash
python -m experiments.validate_fixed_schedule experiments/heuristic_h1/runs/NOME_DA_EXECUCAO
python -m experiments.validate_fixed_schedule experiments/heuristic_h2/runs/NOME_DA_EXECUCAO
```

## Análise dos resultados

A pasta `analysis/` contém os scripts que geram as tabelas em `analysis/tables/` e as figuras em `analysis/figures/` a partir dos resultados já salvos. Execute primeiro a consolidação, pois a figura da melhor grade usa uma de suas tabelas:

```bash
python experiments/analysis/generate_report_figures.py
python experiments/analysis/generate_best_schedule_figure.py
```
