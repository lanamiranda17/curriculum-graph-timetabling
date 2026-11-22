# Segunda etapa de fortalecimento da Formulação 2

Gurobi, 1 thread(s), seed 1, limite 3600.0 s por configuração. A seleção de A10 usa uma relaxação CBC de uma thread durante a construção. Máximo de 10 cortes A10. O valor de relaxação listado abaixo é do modelo final, após a seleção desses cortes.

| Períodos | Configuração | LP | Construção (s) | LP (s) | Variáveis | Restrições | A9 | A10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 7 | capacidade | 17.6333 | 1.02 | 0.45 | 1940 | 16484 | 90 | 0 |
| 7 | ambos | 29.5119 | 6.96 | 0.48 | 1940 | 16494 | 90 | 10 |

## Resolução inteira

| Períodos | Configuração | Status | Incumbente | Best bound | Gap (%) | Nós | Otimização (s) | Construção (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 7 | capacidade | TIME_LIMIT | 52.1667 | 18.4500 | 64.6326 | 30066 | 3600.0354 | 0.5732 |
| 7 | ambos | TIME_LIMIT | 51.7833 | 30.2667 | 41.5513 | 45492 | 3600.0067 | 6.8957 |

### 7 períodos: A9 versus A9 + A10

LP: 17.6333 → 29.5119 (+11.8786).
Incumbente: 52.1667 → 51.7833; best bound: 18.4500 → 30.2667; gap: 64.63% → 41.55%. Essas diferenças são observações de uma única seed.

## Interpretação

O best bound é limite inferior global do Branch-and-Bound, não uma solução viável. O LP é o valor da relaxação do modelo construído. O custo total deve somar construção e otimização; A10 resolve LPs auxiliares durante a construção. Mais cortes ou um LP mais forte não garantem resolução inteira mais rápida. Uma única seed e tempos de execução curtos não demonstram superioridade geral.
