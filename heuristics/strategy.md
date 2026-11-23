
# Estratégia da Heurística Construtiva

## 1. Ordenação das disciplinas

A construção da grade será realizada sequencialmente, sem seguir necessariamente a ordem dos períodos curriculares.

A próxima disciplina será selecionada pelo **maior grau ponderado de conflito dinâmico**:

$$
W_i(S) = \sum_{\substack{j \in U\\j \neq i}} w_{ij}
$$

Onde:
- $U$: conjunto de disciplinas ainda não agendadas.
- $w_{ij}$: peso de conflito entre as disciplinas $i$ e $j$, previamente calculado e armazenado.

A cada alocação, os graus ponderados das disciplinas restantes serão atualizados.

## 2. Escolha do agendamento

Para a disciplina selecionada:

1. Gerar as alternativas de agendamento, considerando todos os encontros semanais.
2. Descartar alternativas que violem restrições obrigatórias.
3. Avaliar o custo das alternativas viáveis.
4. Selecionar a melhor alternativa conforme a estratégia adotada.
5. Fixar o agendamento e atualizar a solução parcial.

O custo incremental imediato é:

$$
\Delta F(i,a \mid S) = \sum_{j \in S} w_{ij} \cdot C(i,a,j)
$$

Onde:
- $S$: conjunto de disciplinas já agendadas.
- $w_{ij}$: peso de conflito entre as disciplinas $i$ e $j$.
- $C(i,a,j)$: penalização de conflito entre a alternativa $a$ da disciplina $i$ e a disciplina $j$ já agendada, conforme a função objetivo original.

## 3. Estratégias de avaliação

Serão implementadas e comparadas três variantes:

| Variante | Estratégia de escolha |
|---|---|
| **H1 — Gulosa** | Seleciona a alternativa com menor custo incremental imediato. |
| **H2 — Look-ahead limitado** | Simula as próximas $k$ disciplinas para cada alternativa candidata e escolhe a de menor custo acumulado. |
| **H3 — Rollout completo** | Simula o agendamento de todas as disciplinas restantes e escolhe a alternativa que produzir a melhor solução completa. |

Nas simulações de H2 e H3, será utilizada a mesma ordenação dinâmica, com escolha gulosa dos agendamentos futuros e posterior *rollback*.

## 4. Diretrizes de implementação

- Manter a mesma função objetivo e as mesmas restrições obrigatórias do modelo exato.
- Reutilizar os pesos $w_{ij}$ previamente calculados.
- Inicialmente, considerar todas as alternativas viáveis, avaliando posteriormente a necessidade de limitar os candidatos.
- Prever tratamento para situações em que a construção não consiga encontrar uma alocação viável.
- Comparar valor da função objetivo, viabilidade e tempo de execução das três variantes.
- Utilizar as soluções construídas como ponto de partida para a etapa posterior de busca local.

## 5. Questões para avaliação posterior

- Definir critérios de desempate entre alternativas de mesmo custo.
- Investigar o impacto da profundidade $k$ no look-ahead.
- Avaliar a minimização de janelas ociosas como critério secundário, sem prejudicar a função objetivo principal.
- Verificar se o rollout completo apresenta ganhos que justifiquem seu custo computacional.
