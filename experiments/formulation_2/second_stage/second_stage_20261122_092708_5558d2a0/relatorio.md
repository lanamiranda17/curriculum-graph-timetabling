# Segunda etapa de fortalecimento da Formulação 2

Gurobi, 1 thread(s), seed 1, limite 300.0 s por configuração. A seleção de A10 usa uma relaxação CBC de uma thread durante a construção. Máximo de 10 cortes A10. O valor de relaxação listado abaixo é do modelo final, após a seleção desses cortes.

| Períodos | Configuração | LP | Construção (s) | LP (s) | Variáveis | Restrições | A9 | A10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 3 | original | 0.5000 | 0.32 | 0.26 | 861 | 3568 | 0 | 0 |
| 3 | capacidade | 7.0000 | 0.16 | 0.08 | 861 | 3569 | 1 | 0 |
| 3 | subconjuntos | 11.0909 | 1.46 | 0.08 | 861 | 3578 | 0 | 10 |
| 3 | ambos | 11.5000 | 0.98 | 0.07 | 861 | 3579 | 1 | 10 |
| 7 | original | 3.0333 | 0.50 | 0.34 | 1940 | 16394 | 0 | 0 |
| 7 | capacidade | 17.6333 | 0.61 | 0.40 | 1940 | 16484 | 90 | 0 |
| 7 | subconjuntos | 21.9750 | 5.47 | 0.38 | 1940 | 16404 | 0 | 10 |
| 7 | ambos | 29.5119 | 7.02 | 0.49 | 1940 | 16494 | 90 | 10 |

## Resolução inteira

| Períodos | Configuração | Status | Incumbente | Best bound | Gap (%) | Nós | Otimização (s) | Construção (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 3 | original | TIME_LIMIT | 12.5000 | 0.5000 | 96.0000 | 59071 | 300.0022 | 0.1834 |
| 3 | capacidade | TIME_LIMIT | 12.5000 | 7.0000 | 44.0000 | 81709 | 300.0021 | 0.1507 |
| 3 | subconjuntos | OPTIMAL | 12.5000 | 12.5000 | 0.0000 | 2229 | 9.5191 | 0.9853 |
| 3 | ambos | OPTIMAL | 12.5000 | 12.5000 | 0.0000 | 647 | 1.4140 | 0.9799 |
| 7 | original | TIME_LIMIT | 54.5833 | 3.0333 | 94.4427 | 6676 | 300.0028 | 0.5095 |
| 7 | capacidade | TIME_LIMIT | 52.1667 | 18.0167 | 65.4633 | 5341 | 300.0033 | 0.5896 |
| 7 | subconjuntos | TIME_LIMIT | 53.3333 | 22.1833 | 58.4062 | 8153 | 300.0078 | 5.5898 |
| 7 | ambos | TIME_LIMIT | 54.1333 | 30.2500 | 44.1195 | 8981 | 300.0034 | 6.9020 |

### 3 períodos: A9 versus A9 + A10

LP: 7.0000 → 11.5000 (+4.5000).
Incumbente: 12.5000 → 12.5000; best bound: 7.0000 → 12.5000; gap: 44.00% → 0.00%. Essas diferenças são observações de uma única seed.

### 7 períodos: A9 versus A9 + A10

LP: 17.6333 → 29.5119 (+11.8786).
Incumbente: 52.1667 → 54.1333; best bound: 18.0167 → 30.2500; gap: 65.46% → 44.12%. Essas diferenças são observações de uma única seed.

## Interpretação

O best bound é limite inferior global do Branch-and-Bound, não uma solução viável. O LP é o valor da relaxação do modelo construído. O custo total deve somar construção e otimização; A10 resolve LPs auxiliares durante a construção. Mais cortes ou um LP mais forte não garantem resolução inteira mais rápida. Uma única seed e tempos de execução curtos não demonstram superioridade geral.
