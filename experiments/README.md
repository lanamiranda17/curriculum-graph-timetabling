# Experimentos computacionais

| Pasta | Conteúdo |
|---|---|
| `formulation_1/runs/` | Execuções da **Formulação 1 — Modelo por pares de conflitos**. Cada subpasta conserva seu nome, instância LP, log e horários disponíveis. |
| `formulation_1/metrics.csv` | Consolidado das execuções que estavam em `resultados/metricas.csv`. |
| `formulation_1/legacy/` | Conteúdo integral de `resultados_antigos/`: métricas, logs, instâncias LP e horários de execuções anteriores da Formulação 1. Suas métricas não foram misturadas ao consolidado posterior. |
| `formulation_2/runs/` | Execuções da **Formulação 2 — Modelo agregado com fortalecimento**, com logs, horários, conflitos e métricas individuais. |
| `formulation_2/metrics.csv` | Consolidado que estava em `resultados_alternativa/metricas.csv`. |
| `analysis/figures/` e `analysis/tables/` | Espaço reservado para figuras e tabelas da análise experimental. |

## Localização dos registros históricos

Os arquivos de resultados foram **movidos sem recalcular métricas ou alterar seu conteúdo**. Por isso, caminhos gravados anteriormente nos CSVs podem apontar para o diretório antigo ou para uma máquina diferente:

- Em `formulation_1/metrics.csv`, uma linha cujo `log` seja `P1-P2_60s_.../cbc.log` corresponde agora a `formulation_1/runs/P1-P2_60s_.../cbc.log`. O mesmo nome de subpasta identifica `instancia.lp` e `horarios.csv`. O campo `pasta_execucao` histórico pode conter um caminho absoluto iniciado em `/home/lana/`; use o **nome da última pasta** desse campo dentro de `formulation_1/runs/`.
- Em `formulation_2/metrics.csv`, caminhos históricos iniciados em `resultados_alternativa/` correspondem agora a `formulation_2/runs/`, mantendo o nome da subpasta de execução. Para os caminhos absolutos antigos, use novamente o nome da última pasta. Novas linhas são gravadas com o caminho da nova estrutura.
- Em `formulation_1/legacy/metrics.csv`, a coluna `log` contém nomes como `cbc_20261106_...log`; esses arquivos estão no próprio diretório `legacy/`. Instâncias e horários com o mesmo identificador também permanecem ali. Nem todos os arquivos antigos têm uma linha de métricas correspondente; eles foram preservados como recebidos.

Os CSVs históricos mantêm seus cabeçalhos e valores originais. Compare instância, solver, limite de tempo, status, objetivo e melhor limite antes de interpretar diferenças de desempenho. Um incumbente melhor não comprova otimalidade.
