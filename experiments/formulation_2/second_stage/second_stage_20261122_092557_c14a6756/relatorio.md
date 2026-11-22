# Segunda etapa de fortalecimento da Formulação 2

Gurobi, 1 thread(s), seed 1, limite 300 s por configuração. A seleção de A10 usa uma relaxação CBC de uma thread durante a construção. Máximo de 10 cortes A10. O valor de relaxação listado abaixo é do modelo final, após a seleção desses cortes.

| Períodos | Configuração | LP | Construção (s) | LP (s) | Variáveis | Restrições | A9 | A10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 3 | original | 0.5000 | 0.17 | 0.12 | 861 | 3568 | 0 | 0 |
| 3 | capacidade | 7.0000 | 0.15 | 0.12 | 861 | 3569 | 1 | 0 |
| 3 | subconjuntos | 11.0909 | 1.11 | 0.08 | 861 | 3578 | 0 | 10 |
| 3 | ambos | 11.5000 | 1.15 | 0.10 | 861 | 3579 | 1 | 10 |
| 7 | original | 3.0333 | 0.65 | 0.38 | 1940 | 16394 | 0 | 0 |
| 7 | capacidade | 17.6333 | 0.62 | 0.44 | 1940 | 16484 | 90 | 0 |
| 7 | subconjuntos | 21.9750 | 6.02 | 0.49 | 1940 | 16404 | 0 | 10 |
| 7 | ambos | 29.5119 | 7.38 | 0.52 | 1940 | 16494 | 90 | 10 |

## Resolução inteira

| Períodos | Configuração | Status | Incumbente | Best bound | Gap (%) | Nós | Otimização (s) | Construção (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|

### 3 períodos: A9 versus A9 + A10

LP: 7.0000 → 11.5000 (+4.5000).

### 7 períodos: A9 versus A9 + A10

LP: 17.6333 → 29.5119 (+11.8786).

## Interpretação

O best bound é limite inferior global do Branch-and-Bound, não uma solução viável. O LP é o valor da relaxação do modelo construído. O custo total deve somar construção e otimização; A10 resolve LPs auxiliares durante a construção. Mais cortes ou um LP mais forte não garantem resolução inteira mais rápida. Uma única seed e tempos de execução curtos não demonstram superioridade geral.
