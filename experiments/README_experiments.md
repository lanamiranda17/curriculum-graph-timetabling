# Experimentos computacionais

| Pasta | Conteúdo |
|---|---|
| `formulation_1/runs/` | Execuções da **Formulação 1 — Modelo por pares de conflitos**, com instância LP, logs e horários disponíveis. |
| `formulation_1/metrics.csv` | Métricas consolidadas da Formulação 1. |
| `formulation_2/README.md` | Guia da **Formulação 2 — Modelo agregado com fortalecimento**: melhorias implementadas, scripts, pastas de resultados e conclusões. |
| `formulation_2/resultados/execucoes_avulsas/` | Execuções avulsas da Formulação 2 (`runs/`) e métricas consolidadas (`metrics.csv`). |
| `analysis/figures/` e `analysis/tables/` | Figuras e tabelas da análise experimental. |

## Colunas dos arquivos de métricas

Cada linha de `metrics.csv` corresponde a uma execução do modelo. A tabela abaixo descreve as colunas presentes no CSV da **Formulação 1**. A Formulação 2 pode utilizar nomes e grupos de restrições diferentes, conforme sua própria modelagem.

| Coluna | Descrição |
|---|---|
| `id` | Identificador único da execução. |
| `periodos` | Períodos curriculares considerados na instância. |
| `turmas` | Disciplinas da instância e quantidade de turmas de cada uma (`código:quantidade`). |
| `limite_tempo_s` | Tempo máximo configurado para a resolução, em segundos. |
| `tempo_construcao_s` | Tempo gasto para construir o modelo matemático, em segundos. |
| `tempo_resolucao_s` | Tempo gasto na etapa de resolução pelo solver, em segundos. |
| `disciplinas` | Número de disciplinas consideradas. |
| `variaveis_a` | Quantidade de variáveis binárias de alocação de encontros a dias e horários. |
| `variaveis_y` | Quantidade de variáveis de escolha da turma representativa de cada disciplina. |
| `variaveis_q` | Quantidade de variáveis de escolha de pares de turmas entre disciplinas de períodos distintos. |
| `variaveis_z` | Quantidade de variáveis que indicam conflitos penalizados entre disciplinas. |
| `variaveis_total` | Número total de variáveis do modelo. |
| `restricoes_R1` | Número de restrições que exigem a quantidade semanal de encontros de cada turma. |
| `restricoes_R2` | Número de restrições que limitam a um encontro por dia para cada turma. |
| `restricoes_R3` | Número de restrições de escolha da turma representativa. |
| `restricoes_R4` | Número de restrições que evitam conflitos entre turmas representativas do mesmo período. |
| `restricoes_R5` | Número de restrições de escolha do par de turmas para disciplinas de períodos distintos. |
| `restricoes_R6` | Número de restrições que relacionam sobreposição de horários, escolha de turmas e penalização de conflitos entre períodos. |
| `restricoes_total` | Número total de restrições do modelo. |
| `status` | Situação reportada ao término da execução (por exemplo, `otimo_comprovado` ou `viavel_sem_otimalidade_comprovada`). |
| `objetivo` | Valor da função objetivo da melhor solução viável registrada; menor é melhor. |
| `melhor_limite` | Melhor limite inferior informado pelo solver para o valor ótimo. |
| `gap_percentual` | Distância relativa entre a melhor solução viável e o melhor limite, expressa em porcentagem. |
| `log` | Referência ao arquivo de log da execução. |
| `hardware_usado` | Processador e quantidades de núcleos físicos e processadores lógicos do computador utilizado. |
| `solver` | Solver empregado na execução, como `cbc` ou `gurobi`. |

**Observações:** os campos `objetivo`, `melhor_limite` e `gap_percentual` devem ser interpretados em conjunto com o `status`. Encontrar uma solução viável não significa comprovar sua otimalidade. As contagens `R1`–`R6` correspondem às famílias de restrições da Formulação 1; para a Formulação 2, consulte `formulation_2/model.md`.

## Hardware dos experimentos

A coluna `hardware_usado` registra o processador e a quantidade de núcleos físicos e processadores lógicos. Nos experimentos históricos, ela foi **preenchida manualmente**, com base na origem conhecida das execuções, confirmada pela autora. Os antigos caminhos locais, anteriormente armazenados em `pasta_execucao`, foram utilizados apenas nessa migração e removidos dos CSVs.

| Ambiente | Processador | Núcleos físicos | Processadores lógicos | Sistema |
|---|---|---:|---:|---|
| PC-01 | Intel Core i3-8130U | 2 | 4 | Ubuntu Linux |
| PC-02 | Intel Core i7-13620H | 10 | 16 | Windows 10 / Ubuntu WSL |

Nas novas execuções, as informações de hardware são obtidas do ambiente quando disponíveis; campos não identificáveis com segurança devem ser indicados como `não identificado`. **Processadores lógicos disponíveis não equivalem necessariamente às threads utilizadas pelo solver**, que dependem da configuração e podem ser consultadas no log.

Um registro histórico da Formulação 1 (`id=20261106_183111_207476`) permaneceu com hardware `não identificado`, pois sua origem não pôde ser determinada com segurança.
