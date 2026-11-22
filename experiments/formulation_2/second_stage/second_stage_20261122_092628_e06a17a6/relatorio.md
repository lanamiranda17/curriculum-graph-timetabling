# Segunda etapa de fortalecimento da Formulação 2

Gurobi, 1 thread(s), seed 1, limite 2.0 s por configuração. A seleção de A10 usa uma relaxação CBC de uma thread durante a construção. Máximo de 10 cortes A10. O valor de relaxação listado abaixo é do modelo final, após a seleção desses cortes.

| Períodos | Configuração | LP | Construção (s) | LP (s) | Variáveis | Restrições | A9 | A10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 3 | original | 0.5000 | 0.28 | 0.14 | 861 | 3568 | 0 | 0 |
| 3 | capacidade | 7.0000 | 0.14 | 0.08 | 861 | 3569 | 1 | 0 |
| 3 | subconjuntos | 11.0909 | 1.02 | 0.08 | 861 | 3578 | 0 | 10 |
| 3 | ambos | 11.5000 | 1.36 | 0.08 | 861 | 3579 | 1 | 10 |

## Resolução inteira

| Períodos | Configuração | Status | Incumbente | Best bound | Gap (%) | Nós | Otimização (s) | Construção (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 3 | original | TIME_LIMIT | 14.5000 | 0.5000 | 96.5517 | 298 | 2.0012 | 0.1468 |
| 3 | capacidade | TIME_LIMIT | 15.0000 | 7.0000 | 53.3333 | 451 | 2.0007 | 0.1208 |
| 3 | subconjuntos | TIME_LIMIT | 13.0000 | 12.0000 | 7.6923 | 204 | 2.0007 | 1.1501 |
| 3 | ambos | OPTIMAL | 12.5000 | 12.5000 | 0.0000 | 647 | 1.6698 | 1.3375 |

### 3 períodos: A9 versus A9 + A10

LP: 7.0000 → 11.5000 (+4.5000).
Incumbente: 15.0000 → 12.5000; best bound: 7.0000 → 12.5000; gap: 53.33% → 0.00%. Essas diferenças são observações de uma única seed.

## Interpretação

O best bound é limite inferior global do Branch-and-Bound, não uma solução viável. O LP é o valor da relaxação do modelo construído. O custo total deve somar construção e otimização; A10 resolve LPs auxiliares durante a construção. Mais cortes ou um LP mais forte não garantem resolução inteira mais rápida. Uma única seed e tempos de execução curtos não demonstram superioridade geral.
