# Benchmark dos cortes de capacidade

Cada par usa os mesmos dados, solução inicial, parâmetros e limite de tempo. O limite inferior não é um horário viável. Uma seed por versão fornece evidência preliminar.

| Períodos | Versão | Status Gurobi | Incumbente | Best bound | Gap (%) | Nós | Tempo (s) | s/nó |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 3 | original | TIME_LIMIT | 13.5000 | 0.5000 | 96.2963 | 514 | 3.0010 | 0.0058 |
| 3 | fortalecida | TIME_LIMIT | 15.0000 | 7.0000 | 53.3333 | 632 | 3.0018 | 0.0047 |

## Comparações

### 3 períodos

Variação do best bound: 1300.0000%. Diferença no incumbent (fortalecida − original): 1.5000. Diferença no gap: -42.9630 pontos percentuais. Diferença de nós: 118.

Consulte `temporal.csv` para eventos reais e `amostras.csv` para os instantes fixos. Pontos após o término ficam vazios; antes do primeiro incumbente não há valor viável.

## Limitações

Segundos por nó é uma média simples que inclui processamento da raiz e overhead; não mede isoladamente o custo de cada nó. Os callbacks não alteram a busca, mas podem acrescentar pequeno overhead. Comparações de uma única seed e execução não sustentam superioridade geral. A relaxação inicial extraída do log é distinta do bound global final e do bound após a raiz.
