# Execução longa do modelo original (7 períodos)

Gurobi 13.0.3, Formulação 2 sem cortes, 8 threads, solução inicial gulosa
(70,5), limite de tempo de 86.400 s. A execução foi **interrompida
manualmente** aos 41.480,31 s ("Solve interrupted"), com 3.939.943 nós.

- Melhor objetivo: **51,4833**, a melhor solução conhecida para 7 períodos.
- Best bound: 3,0333 (gap de 94,11%).

A grade dessa solução **não foi salva**: a execução foi interrompida antes da
exportação, e o log do Gurobi não registra os valores das variáveis. Por isso
não há `horarios.csv` nem `conflitos.csv`, e a solução não passou pela
validação da exportação. A linha correspondente em `metrics.csv` foi
preenchida a partir deste log. `tempo_construcao_s`, `conflitos_efetivos` e
`conflitos_penalizados` ficaram vazios, porque o log não os informa.

A melhor grade salva e validada vale 51,7833 (A9+A10, 1 h), em
`experiments/development/formulation_2/resultados/a10_1h/P7_A9_A10/horarios.csv`.
