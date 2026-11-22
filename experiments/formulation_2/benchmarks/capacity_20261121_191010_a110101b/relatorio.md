# Benchmark dos cortes de capacidade

Cada par usa os mesmos dados, solução inicial, parâmetros e limite de tempo. O limite inferior não é um horário viável. Uma seed por versão fornece evidência preliminar.

| Períodos | Versão | Status Gurobi | Incumbente | Best bound | Gap (%) | Nós | Tempo (s) | s/nó |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 3 | original | TIME_LIMIT | 12.5000 | 0.5000 | 96.0000 | 65271 | 300.0031 | 0.0046 |
| 3 | fortalecida | TIME_LIMIT | 12.5000 | 7.0000 | 44.0000 | 81657 | 300.0022 | 0.0037 |
| 7 | original | TIME_LIMIT | 54.5833 | 3.0333 | 94.4427 | 6036 | 300.0011 | 0.0497 |
| 7 | fortalecida | TIME_LIMIT | 52.1667 | 18.0167 | 65.4633 | 4839 | 300.0064 | 0.0620 |

## Comparações

### 3 períodos

Variação do best bound: 1300.0000%. Diferença no incumbent (fortalecida − original): 0.0000. Diferença no gap: -52.0000 pontos percentuais. Diferença de nós: 16386.

| Tempo (s) | Bound original | Bound fortalecido | Gap original (%) | Gap fortalecido (%) |
|---:|---:|---:|---:|---:|
| 0 | — | — | — | — |
| 10 | 0.5 | 7.0 | 96.29629629629629 | 46.15384615384615 |
| 30 | 0.5 | 7.0 | 96.29629629629629 | 46.15384615384615 |
| 60 | 0.5 | 7.0 | 96.15384615384616 | 44.0 |
| 120 | 0.5 | 7.0 | 96.15384615384616 | 44.0 |
| 180 | 0.5 | 7.0 | 96.0 | 44.0 |
| 240 | 0.5 | 7.0 | 96.0 | 44.0 |
| 300 | 0.5 | 7.0 | 96.0 | 44.0 |

Os pontos vazios indicam ausência de informação conhecida ou término anterior ao instante. Os eventos completos estão nos arquivos `temporal.csv`.
Tempo até o melhor incumbente: 179.4913 s (original) e 36.3247 s (fortalecida). Tempo aproximado de processamento da raiz: 0.4695 s e 0.3654 s. Segundos por nó: 0.0046 e 0.0037, respectivamente. Iterações simplex por nó: 21.8515 e 28.8441. Unidades de trabalho reportadas pelo Gurobi: 208.1800 e 202.9400.

### 7 períodos

Variação do best bound: 493.9560%. Diferença no incumbent (fortalecida − original): -2.4167. Diferença no gap: -28.9795 pontos percentuais. Diferença de nós: -1197.

| Tempo (s) | Bound original | Bound fortalecido | Gap original (%) | Gap fortalecido (%) |
|---:|---:|---:|---:|---:|
| 0 | — | — | — | — |
| 10 | 3.0333333333333337 | 18.016666666666666 | 95.4052007068922 | 67.87518573551263 |
| 30 | 3.0333333333333337 | 18.016666666666666 | 94.91762077631947 | 66.89127105666157 |
| 60 | 3.0333333333333337 | 18.016666666666666 | 94.91762077631947 | 65.4632587859425 |
| 120 | 3.0333333333333337 | 18.016666666666666 | 94.91762077631947 | 65.4632587859425 |
| 180 | 3.0333333333333337 | 18.016666666666666 | 94.71698113207546 | 65.4632587859425 |
| 240 | 3.0333333333333337 | 18.016666666666666 | 94.44274809160306 | 65.4632587859425 |
| 300 | 3.0333333333333337 | 18.016666666666666 | 94.44274809160306 | 65.4632587859425 |

Os pontos vazios indicam ausência de informação conhecida ou término anterior ao instante. Os eventos completos estão nos arquivos `temporal.csv`.
Tempo até o melhor incumbente: 230.3815 s (original) e 31.2810 s (fortalecida). Tempo aproximado de processamento da raiz: 3.0795 s e 3.5567 s. Segundos por nó: 0.0497 e 0.0620, respectivamente. Iterações simplex por nó: 108.4037 e 147.0316. Unidades de trabalho reportadas pelo Gurobi: 216.2900 e 236.4700.

## Limitações

Segundos por nó é uma média simples que inclui processamento da raiz e overhead; não mede isoladamente o custo de cada nó. Os callbacks não alteram a busca, mas podem acrescentar pequeno overhead. Comparações de uma única seed e execução não sustentam superioridade geral. `relaxacao_inicial` é o valor da linha `Root relaxation` do log, já após o presolve; não é o PL bruto. `bound_raiz` é o último bound observado antes do primeiro nó de ramificação. Ambos são distintos do best bound global final.
