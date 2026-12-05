# Calibração das heurísticas construtivas

A bateria experimental compreendeu **66 execuções em seis instâncias**, considerando uma turma por disciplina e o calendário padrão. Para cada instância, executou-se uma vez a F2 agregada com horários reduzidos e cortes A9–A12 (até 10 cortes A10, Gurobi, uma thread, semente 1 e limite de resolução de 300 s), uma vez a H1 e nove vezes a H2 com seleção por custo (`k ∈ {3, 7, 15}` e `N ∈ {5, 10, 15}`). As 60 grades heurísticas foram aprovadas na validação cruzada. Os resultados individuais das execuções estão disponíveis em [`consolidated_metrics.csv`](analysis/consolidated_metrics.csv).

## Instâncias

As três matrizes utilizadas pertencem à base curricular 2023/01. A F2 comprovou a otimalidade nos recortes de três períodos. Nas instâncias de sete períodos, foram obtidas soluções viáveis e limites inferiores, sem comprovação de otimalidade.

A tabela a seguir sintetiza a dimensão das instâncias, os resultados do método exato e os valores obtidos pela configuração selecionada da H2, conforme os dados de [`consolidated_metrics.csv`](analysis/consolidated_metrics.csv).

| Curso | Períodos | Disciplinas | Encontros | Limite inferior F2 | Melhor objetivo F2 | Objetivo H2 (15, 10) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Ciência da Computação (G010) | 1–3 | 17 | 34 | 12,50 | 12,50 | 14,00 |
| Sistemas de Informação (G014) | 1–3 | 16 | 31 | 4,00 | 4,00 | 5,50 |
| Administração Pública (G026) | 1–3 | 17 | 30 | 1,50 | 1,50 | 1,50 |
| Ciência da Computação (G010) | 1–7 | 33 | 66 | 36,27 | 52,67 | 55,80 |
| Sistemas de Informação (G014) | 1–7 | 35 | 68 | 25,27 | 36,40 | 40,83 |
| Administração Pública (G026) | 1–7 | 40 | 75 | 28,95 | 43,02 | 42,88 |

## Análise e escolha da H2

A análise das configurações foi realizada pelo script [`analyze_calibration.py`](../analyze_calibration.py), que associa cada execução concluída e validada da H2 ao limite inferior da F2 correspondente à mesma instância. Confirmada a cobertura das seis instâncias por todas as configurações, calculou-se a média dos desvios percentuais individuais, definidos por `100 × (objetivo H2 − limite inferior F2) / limite inferior F2`.

Quando a otimalidade é comprovada, essa medida representa a distância percentual ao ótimo. Nos demais casos, representa um limite superior para essa distância. A análise também considera os tempos médio e máximo de execução e a quantidade de instâncias em que cada configuração obteve o menor objetivo entre as alternativas da H2, incluindo empates.

Os resultados consolidados em [`h2_calibration_summary.csv`](analysis/h2_calibration_summary.csv) fundamentaram a seleção de **`k = 15` e `N = 10`**, configuração que apresentou o menor desvio médio (**35,52%**), com tempo médio de **49,57 s** e máximo de **116,77 s**. Essa configuração também atingiu o menor objetivo entre as alternativas da H2 em três das seis instâncias, considerando empates. A seleção priorizou a qualidade das soluções, utilizando o tempo médio como critério de desempate.

## Comparação entre H1 e H2

A H2 apresentou resultados superiores aos da H1 em 45 das 54 execuções e equivalentes nas nove restantes, sem registrar soluções de qualidade inferior. A configuração selecionada proporcionou uma redução média de 14,93% na função objetivo em relação à H1. A exceção ocorreu na instância de Administração Pública com três períodos, na qual ambas atingiram o ótimo de 1,50, mas a H1 apresentou menor tempo computacional. Os resultados evidenciam o benefício da antecipação de decisões da H2, embora seu esforço computacional adicional nem sempre resulte em ganhos de qualidade.

Diante desses resultados, a H2 foi selecionada como heurística construtiva para a etapa de calibração da busca local, mantendo-se a H1 como referência na avaliação experimental final.

## Calibração da busca local

A bateria comparou as estratégias `combinada` e `relocate_swap` em **12 execuções**, duas para cada uma das seis grades iniciais da H2 produzidas com `k = 15`, `N = 10` e seleção por custo. Ambas partiram da mesma grade em cada instância e usaram a política `melhor_parcial`, com limites de 30 segundos, 30 iterações e 20.000 avaliações. A estratégia composta teve ainda um limite de 10.000 sequências finais distintas avaliadas. As 12 grades finais foram aprovadas na validação cruzada. [Resultados por execução](analysis/local_search_calibration.csv)

A seleção seguiu o critério da calibração da H2. Priorizou-se o menor desvio percentual médio em relação ao limite inferior da F2, com desempate pelo tempo médio da busca local. A análise verificou a identidade das instâncias e das grades iniciais antes de calcular as médias. O tempo total inclui a construção da grade inicial pela H2 e a busca local. [Script de análise](../analyze_local_search_calibration.py) · [Síntese da busca local](analysis/local_search_calibration_summary.csv)

| Indicador | Combinada | Relocate + Swap |
| :--- | ---: | ---: |
| Desvio médio em relação ao limite inferior da F2 | 33,87% | 34,52% |
| Melhoria percentual média sobre H2 | 1,21% | 0,62% |
| Tempo médio da busca local | 2,95 s | 4,85 s |
| Tempo máximo da busca local | 9,64 s | 11,98 s |
| Instâncias com melhoria | 3/6 | 3/6 |
| Instâncias com o menor objetivo final, incluindo empates | 5/6 | 4/6 |
| Tempo médio total | 52,52 s | 54,42 s |

A estratégia **combinada** apresentou menor desvio médio e menor tempo computacional, e encerrou as seis execuções por atingir um ótimo local em sua vizinhança. A estratégia composta atingiu o limite de avaliações nas três instâncias de sete períodos. Em Ciência da Computação com sete períodos, a composta obteve objetivo final de **55,72**, ante **55,80** da combinada. A vantagem nessa instância foi insuficiente para alterar a escolha pelo critério médio. Com base nesses resultados, selecionou-se a estratégia **`combinada` com a política `melhor_parcial`** para a avaliação experimental final. [Objetivos finais e critérios de parada](analysis/local_search_calibration.csv)

### Configuração definitiva da abordagem heurística

- H2 com `k = 15`, `N = 10` e seleção por custo.
- Busca local com a estratégia `combinada` e a política `melhor_parcial`.
- Limites de 30 segundos, 30 iterações e 20.000 avaliações.
