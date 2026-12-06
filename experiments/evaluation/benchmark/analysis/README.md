# Avaliação computacional dos métodos

## 1. Delineamento experimental

A avaliação compara a formulação exata F2 e a heurística H2 seguida de busca local (H2 + BL) em cinco matrizes curriculares da UFLA. Para cada curso, consideraram-se os três primeiros períodos, os cinco primeiros períodos e todos os períodos contendo disciplinas agendáveis. Os recortes de três e cinco períodos permitem observar o efeito da dimensão da instância em condições semelhantes; o recorte completo representa o problema de cada matriz, respeitando suas particularidades.

| Curso | Matriz | Períodos avaliados | Participou da calibração |
|---|---|---|---|
| Ciência da Computação (G010) | 2023/01 | 3, 5, 7 | Sim |
| Sistemas de Informação (G014) | 2023/01 | 3, 5, 8 | Sim |
| Física (G018) | 2024/01 | 3, 5, 8 | Não |
| Administração Pública (G026) | 2023/01 | 3, 5, 8 | Sim |
| Direito (G027) | 2022/01 | 3, 5, 10 | Não |

As instâncias utilizam os pesos originais de conflito, uma turma por disciplina, o número de encontros definido pelos créditos e o calendário padrão de segunda a sexta-feira. A F2 agregada utiliza horários reduzidos e cortes A9–A12 (até dez cortes A10), Gurobi, uma thread, semente 1 e limite de resolução de 300 s. A H2 utiliza seleção por custo, $k=15$ e $N=10$, seguida de busca local combinada, política melhor parcial e limites de 30 s, 30 iterações e 20.000 avaliações. Não houve ajuste dos parâmetros entre cursos.

Das 15 instâncias, quatro tiveram os resultados reaproveitados da calibração (G010 com três e sete períodos, G014 e G026 com três períodos), totalizando 33 novas execuções computacionais e 12 resultados reutilizados. As 15 soluções da F2 foram consideradas válidas e todas as 30 grades heurísticas (H2 e busca local) foram aprovadas na validação cruzada.

## 2. Resultados gerais

A tabela apresenta os resultados do arquivo [evaluation_summary.csv](./evaluation_summary.csv). O melhor objetivo observado por instância está destacado; empates são destacados em ambos os métodos. O tempo da F2 inclui construção e resolução, enquanto o tempo heurístico inclui construção da grade e busca local.

| Curso | Períodos | Disciplinas | Encontros | Limite inferior F2 | Objetivo F2 | H2 + BL | Desvio (%) | Tempo F2 (s) | Tempo H2 + BL (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G010 | 3 | 17 | 34 | 12,50 | **12,50** | 13,50 | 8,00 | 0,51 | 18,34 |
| G014 | 3 | 16 | 31 | 4,00 | **4,00** | 5,50 | 37,50 | 0,42 | 30,68 |
| G018 | 3 | 15 | 31 | 5,50 | **5,50** | 9,50 | 72,73 | 0,26 | 11,57 |
| G026 | 3 | 17 | 30 | 1,50 | **1,50** | **1,50** | 0,00 | 0,24 | 9,48 |
| G027 | 3 | 17 | 30 | 1,50 | **1,50** | **1,50** | 0,00 | 0,25 | 7,61 |
| G010 | 5 | 29 | 58 | 35,17 | 46,00 | **45,83** | 30,33 | 308,27 | 44,99 |
| G014 | 5 | 26 | 51 | 20,17 | **23,50** | 25,00 | 23,97 | 304,11 | 28,00 |
| G018 | 5 | 26 | 55 | 62,08 | 71,83 | **70,67** | 13,83 | 303,55 | 124,40 |
| G026 | 5 | 28 | 50 | 15,25 | **15,67** | 16,83 | 10,38 | 303,66 | 27,97 |
| G027 | 5 | 27 | 49 | 18,67 | **21,58** | 24,58 | 31,70 | 303,07 | 32,01 |
| G010 | 7 | 33 | 66 | 36,27 | **52,67** | 55,80 | 53,86 | 314,39 | 61,28 |
| G014 | 8 | 36 | 70 | 25,21 | **37,58** | 40,08 | 58,99 | 316,26 | 79,36 |
| G018 | 8 | 38 | 80 | 89,47 | 160,28 | **143,81** | 60,73 | 320,95 | 225,23 |
| G026 | 8 | 43 | 80 | 30,58 | **46,09** | 47,34 | 54,82 | 326,22 | 114,36 |
| G027 | 10 | 50 | 92 | 37,09 | 101,73 | **76,06** | 105,10 | 354,11 | 138,96 |

O desvio percentual da heurística em relação ao limite inferior da F2 é definido por:

$$
D=100\frac{Z_{H2+BL}-LB_{F2}}{LB_{F2}}.
$$

Quando a F2 comprova o ótimo, essa medida corresponde à distância percentual efetiva ao ótimo. Caso contrário, constitui apenas um limite superior para essa distância. O objetivo incumbente da F2 não deve ser confundido com o ótimo.

## 3. Qualidade das soluções

![Comparação dos objetivos](./figures/objetivos.png)

*Figura 1 — Comparação dos objetivos da F2 e da H2 + BL em cada instância. Menores valores são preferíveis dentro da mesma instância.*

A F2 obteve melhores objetivos em nove instâncias, empatou em duas e foi superada pela heurística em quatro. Todos os ótimos comprovados ocorreram nos recortes de três períodos. A heurística atingiu o ótimo em Administração Pública e Direito nesses recortes.

Nas instâncias de cinco períodos, a heurística superou o incumbente da F2 em Ciência da Computação e Física. Nos recortes completos, isto ocorreu em Física e Direito, com reduções de aproximadamente 10,27% e 25,23%, respectivamente, em relação aos incumbentes do Gurobi. Esses resultados evidenciam a competitividade da heurística sob o orçamento computacional adotado, sem demonstrar otimalidade.

O custo absoluto depende do número de disciplinas, dos encontros e dos pesos de conflito próprios de cada matriz. Por isso, não se deve interpretar um objetivo maior em determinado curso como evidência isolada de pior desempenho do algoritmo.

![Desvios em relação ao limite inferior](./figures/desvios.png)

*Figura 2 — Desvio percentual do objetivo heurístico ao limite inferior obtido pela F2.*

| Recorte | Desvio médio (%) | Ótimos comprovados pela F2 |
|---|---:|---:|
| 3 períodos | 23,65 | 5 de 5 |
| 5 períodos | 22,04 | 0 de 5 |
| Matriz completa | 66,70 | 0 de 5 |
| Geral | 37,46 | 5 de 15 |

O desvio médio aumenta nos recortes completos. Esse comportamento reflete tanto a qualidade da solução heurística quanto a capacidade da F2 de produzir limites inferiores apertados dentro de 300 s. Em Direito, por exemplo, a heurística supera o incumbente por 25,23%, mas apresenta desvio de 105,10% ao limite inferior, evidenciando a distância entre os limites disponíveis. Já em Física, com três períodos, o desvio de 72,73% é efetivo, pois o ótimo foi comprovado (5,50 contra 9,50). Apesar de ambas as grades penalizarem quatro pares, seus pesos de conflito são diferentes.

Assim, a comparação com incumbentes e limites inferiores é complementar: a primeira indica a qualidade relativa das soluções disponíveis, enquanto a segunda informa o que é possível certificar em relação ao ótimo.

## 4. Desempenho computacional e escalabilidade

![Tempos de execução](./figures/tempos.png)

*Figura 3 — Tempos totais em escala logarítmica, permitindo visualizar conjuntamente as instâncias resolvidas rapidamente e aquelas que atingiram o limite de resolução.*

| Recorte | Tempo médio F2 (s) | Tempo médio H2 + BL (s) | Método mais rápido |
|---|---:|---:|---|
| 3 períodos | 0,34 | 15,54 | F2 (5/5) |
| 5 períodos | 304,53 | 51,47 | H2 + BL (5/5) |
| Matriz completa | 326,38 | 123,84 | H2 + BL (5/5) |
| Geral | 210,42 | 63,62 | H2 + BL (10/15) |

Nos recortes de três períodos, a F2 comprovou o ótimo em menos de um segundo em todos os cursos, sendo claramente preferível à heurística nas condições testadas. Em contraste, nas dez instâncias de cinco períodos ou mais, o Gurobi atingiu o limite de resolução sem comprovar otimalidade, enquanto a heurística produziu soluções válidas em menor tempo total.

Nos recortes de cinco períodos, a razão entre o tempo da F2 e o tempo heurístico variou de 2,44 a 10,86; nas matrizes completas, de 1,42 a 5,13. O tempo médio da heurística aumentou de 15,54 s para 123,84 s entre os recortes de três períodos e as matrizes completas. A maior execução heurística foi a de Física completa (225,23 s), com 38 disciplinas e 80 encontros, enquanto Direito, com 50 disciplinas e 92 encontros, demandou 138,96 s. A dimensão da instância não é, portanto, o único fator associado ao esforço computacional: a carga semanal e a estrutura das alternativas também influenciam a busca.

O limite de 300 s da F2 refere-se à resolução, de modo que seu tempo total pode exceder esse valor. Os tempos são observações de execuções individuais, incluindo resultados compatíveis reutilizados da calibração; não constituem estimativas estatísticas de desempenho. Também se deve considerar que a implementação da enumeração da H2 foi otimizada para reduzir o consumo de memória ao longo do desenvolvimento experimental.

## 5. Contribuição da busca local

A busca local melhorou a solução inicial da H2 em quatro das 15 instâncias, mantendo-a nas demais.

| Curso | Períodos | H2 | H2 + BL | Redução (%) |
|---|---:|---:|---:|---:|
| G010 | 3 | 14,00 | 13,50 | 3,57 |
| G027 | 5 | 25,42 | 24,58 | 3,28 |
| G014 | 8 | 41,27 | 40,08 | 2,87 |
| G026 | 8 | 48,00 | 47,34 | 1,37 |

As melhorias foram modestas, mas consistentes com a finalidade da busca local de refinar uma grade já viável. Nos demais casos, não houve melhoria observada com a vizinhança e os limites adotados. A inclusão dessa etapa permite explorar soluções adicionais sem comprometer a qualidade da grade inicial.

## 6. Generalização e síntese

Física e Direito, que não participaram da calibração, receberam a mesma configuração heurística dos outros cursos. Em ambos, todas as grades foram válidas e os recortes completos apresentaram objetivos melhores que os incumbentes da F2. Em Direito, também se atingiu o ótimo no recorte de três períodos. Por outro lado, o desvio efetivo de Física no recorte pequeno evidencia que a configuração escolhida não garante soluções próximas do ótimo para toda matriz.

A avaliação fornece evidência de aplicabilidade da proposta a diferentes estruturas curriculares, mas não constitui validação independente para os três cursos usados na calibração. Os resultados devem ser interpretados considerando as cinco matrizes selecionadas, o calendário uniforme e a hipótese de uma turma por disciplina.

Em síntese, a F2 é especialmente adequada às instâncias pequenas, para as quais consegue certificar a otimalidade rapidamente. A H2 + BL apresenta vantagem de tempo nos recortes maiores e, em quatro casos, também de qualidade frente à solução disponível do solver. Os métodos são complementares: a formulação exata fornece referências e limites de qualidade, enquanto a abordagem heurística oferece soluções válidas em tempos menores nas instâncias de maior dimensão testadas.
