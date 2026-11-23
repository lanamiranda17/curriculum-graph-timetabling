# Experimentos de busca local

Esta pasta reúne a melhoria de grades completas produzidas pelas heurísticas H1 e H2. As grades originais permanecem em `experiments/heuristic_h1/runs/` e `experiments/heuristic_h2/runs/`. A busca local usa a mesma função objetivo (`heuristics.greedy.avaliar_solucao`) e valida as soluções aceitas com `validar_grade`; não usa o modelo exato para construir ou avaliar vizinhos.

## Onde encontrar cada resultado

```text
local_search/
├── metrics.csv                 uma linha por busca local executada
├── runs/                       horarios.csv e conflitos.csv da grade final de cada busca
├── comparisons/
│   ├── results.csv             baseline e estratégias, com id_experimento por rodada
│   └── summary.csv             agregação recalculada a partir de results.csv
└── diagnostics/
    ├── diagnostics.csv         totais de cada auditoria, solução inicial e estratégia
    └── iterations.csv          detalhes por iteração e tipo de movimento
```

As primeiras colunas de `metrics.csv` e `comparisons/results.csv` mostram heurística, instância curta, estratégia, busca interna da ILS, política de aceitação, parâmetros H2, objetivos, melhoria, tempo de busca e parada. As colunas extensas de identificação e caminhos ficam no final. `id_execucao` liga uma linha ao `runs/<id_execucao>/`; `id_solucao_inicial` identifica a execução H1/H2 original. `id_experimento` separa as rodadas comparativas. `sem_busca` é a referência construtiva: aparece em `results.csv`, com política vazia, mas não gera run nem linha em `metrics.csv`. Uma busca sem melhoria ainda exporta sua grade final e registra uma linha no histórico.

Para comparar estratégias, filtre `results.csv` por `id_experimento`, `heuristica` e `instancia`. O resumo é agrupado por **rodada + heurística + estratégia + busca interna + política de aceitação**, para não misturar configurações da ILS. Logo após `instancias`, a coluna `qtde_periodos` lista, separadas por vírgula, as quantidades de períodos das instâncias incluídas no grupo (por exemplo, `3,7`). A referência exata (`objetivo_exato`, `limite_inferior`, `status_exato`, `solver_exato`) veio dos históricos das formulações; `viavel_sem_otimalidade_comprovada` não significa ótimo global. Para comparar políticas, filtre a mesma rodada, estratégia e solução inicial.

## Estratégias e limites

- `swap`: troca um encontro entre disciplinas diferentes.
- `relocate`: realoca um encontro para outro início permitido.
- `combinada`: escolhe o melhor movimento de Swap ou Relocate em cada varredura.
- `relocate_swap`: testa Relocate **viável e neutro** seguido de Swap **viável**. Aceita os dois como uma única transição apenas se a grade final reduzir estritamente o objetivo.
- `ils`: executa a busca local interna, perturba a melhor grade com Relocates ou Swaps viáveis e intensifica novamente. A melhor grade global é preservada mesmo quando uma perturbação piora o objetivo.

Na ILS, `--estrategia-interna` escolhe `combinada` (padrão), `swap`, `relocate` ou `relocate_swap`. `--perturbacoes` define quantos movimentos viáveis formam cada perturbação; `--iteracoes-ils` limita os ciclos externos; `--seed` torna a seleção pseudoaleatória reproduzível; `--tentativas-perturbacao` limita as tentativas por ciclo. Se a perturbação não puder ser completada, a incumbente permanece válida e a falha aparece em `ils_perturbacoes_incompletas` e no critério de parada. O movimento inverso imediato é evitado.

O limite `--tempo` cobre a ILS inteira. `--avaliacoes` inclui os candidatos das buscas internas **e as tentativas de perturbação**; `--iteracoes` limita as varreduras completas acumuladas. Com `relocate_swap` interna, `--sequencias` limita as grades finais distintas acumuladas entre as buscas; a perturbação usa movimentos isolados e não consome esse limite. `ils_avaliacoes_busca_local` e `ils_avaliacoes_perturbacao` mostram a divisão do orçamento. Os registros históricos mantêm seus valores; a nova coluna `busca_interna` identifica as ILS anteriores como `combinada`. Nas ILS antigas, `candidatos_avaliados` contava apenas as buscas internas, sem as tentativas de perturbação; considere essa diferença ao comparar o esforço computacional.

Cada estratégia usa *best improvement* com ordem determinística; empates mantêm o primeiro movimento ou sequência gerada. A busca composta calcula a igualdade de objetivos com `Fraction`, sem arredondamento. A grade intermediária é uma cópia e não vira solução definitiva. As soluções aceitas e a solução final passam pela validação completa.

`--tempo` limita segundos de busca, `--iteracoes` limita varreduras completas e `--avaliacoes` limita movimentos candidatos processados. Na composta, `--sequencias` limita grades finais distintas avaliadas; grades finais duplicadas usam cache por iteração. `swaps_apos_relocate` inclui candidatos inviáveis; `sequencias_viaveis` inclui repetidas; `sequencias_avaliadas` conta as distintas; `sequencias_melhorias` conta sequências melhores encontradas, inclusive se a varredura for interrompida; `sequencias_aceitas` conta transições incorporadas.

`--politica-aceitacao melhor_parcial` é o padrão atual: se tempo, avaliações ou sequências interromperem uma varredura, aceita a melhor grade viável **já encontrada** se ela melhorar estritamente o objetivo e encerra. Na composta, somente uma sequência completa Relocate + Swap pode ser aceita; o Relocate neutro sozinho nunca é incorporado. `--politica-aceitacao varredura_completa` reproduz a regra histórica, que descarta a melhoria de uma varredura interrompida. As duas políticas fazem a mesma escolha quando a varredura termina normalmente. `varredura_interrompida=1` marca parada no meio da vizinhança; `melhoria_parcial_aceita=1` marca aceitação nesse ponto. `iteracoes` conta **somente varreduras completas**, enquanto `melhorias_aceitas` inclui também eventual melhoria parcial. O `criterio_parada` continua sendo o limite atingido, mesmo quando uma melhoria parcial é aceita. `otimo_local` só significa que a vizinhança escolhida foi esgotada sem melhoria; não garante ótimo global.

## Rodadas existentes

| `id_experimento` | Conteúdo de `comparisons/results.csv` | Limites |
|---|---|---|
| `20261121_201207_235969` | H1 e H2 em 3 e 7 períodos: baseline, Swap, Relocate e combinada | 20 s, 10 iterações, 20.000 movimentos |
| `20261122_092942_360854` | As mesmas quatro grades iniciais, incluindo `relocate_swap` | 40 s, 5 iterações, 100.000 movimentos e 30.000 sequências distintas |

Essas duas rodadas e as 28 buscas individuais anteriores estão identificadas como `varredura_completa`. Foram preservadas sem reexecução.

Na primeira rodada, a H1 passou de 18,5 para 14,5 em 3 períodos com Relocate e de 67,55 para 61,333333 em 7 períodos com Swap. As duas grades H2 escolhidas ficaram em ótimo local para os movimentos simples: 13,5 em 3 períodos e 56,0 em 7. Isso vale para **essas grades**, não para toda configuração H2.

Na segunda rodada, `relocate_swap` melhorou a H2 de 7 períodos de **56,0 para 55,75**. A combinada simples ficou em 56,0. A composta levou cerca de **22,52 s** e avaliou **20.651 grades finais distintas**, contra **1,90 s** da combinada simples. A grade exportada em 55,75 foi conferida uma vez pela Formulação 2 com horários fixados: objetivo 55,75. Essa conferência ocorreu após a busca. Nas outras três grades, a composta não superou a combinada simples. Na H1 de 7 períodos, a composta alcançou 61,333333, mas terminou por `limite_sequencias`; esse resultado não certifica ótimo local composto. Quatro grades iniciais são insuficientes para concluir superioridade geral da estratégia.

## Experimento: aceitação de melhorias em varreduras interrompidas

A versão inicial só aceitava o melhor movimento após uma varredura completa. A implementação passou a oferecer também a política `melhor_parcial`, que, ao atingir um limite computacional, aproveita a melhor solução viável já encontrada, desde que melhore estritamente o objetivo. A política histórica `varredura_completa` foi mantida para comparação.

As duas políticas foram testadas manualmente sobre a mesma grade H2 de 7 períodos (`N=15`, `K=15`, seleção por custo), com a estratégia `relocate_swap`. Com o limite de **20.000 avaliações**, ambas interromperam a varredura por `limite_avaliacoes`: `varredura_completa` permaneceu em **56,00**, enquanto `melhor_parcial` aceitou **55,75** em **6,09 s**. Com orçamento suficiente para concluir a busca, a política original também alcançou **55,75**, em **66.978 avaliações** e **18,52 s** (execução comparativa posterior).

Nesse caso, a nova política atingiu a **mesma qualidade** com cerca de **70% menos avaliações** e **67% menos tempo de busca local**, graças ao orçamento menor e à aceitação da melhoria parcial; isso **não significa que o processamento por avaliação tenha ficado mais rápido**. A execução interrompida não certifica ótimo local por si só. Os resultados mostram uma vantagem no aproveitamento de orçamentos limitados, sem demonstrar superioridade geral da política em todas as instâncias.

## Experimento histórico: ampliação da vizinhança composta

Foi testada a variante experimental `relocate_swap_amplo`, que permitia Relocates intermediários neutros, melhoradores ou de piora, exigindo apenas que a sequência viável Relocate + Swap melhorasse o objetivo inicial. Em um primeiro teste com 20.000 avaliações, a variante não melhorou o objetivo 56,00, enquanto a estratégia original chegou a 55,75. Por isso, a exploração foi reorganizada para priorizar Relocates neutros, seguidos dos melhoradores e dos de piora.

Com essa ordenação, ambas alcançaram 55,75 no teste de 20.000 avaliações. Com 200.000 avaliações, a estratégia original terminou em ótimo local após 66.978 movimentos e 19,96 s, enquanto a ampla manteve 55,75 após 200.000 movimentos e 57,27 s, interrompida pelo limite de avaliações. A variante ampla não chegou a explorar Relocates melhoradores ou de piora nessas execuções.

Assim, a ampliação **não apresentou ganho adicional nas condições testadas** e teve maior custo computacional. Isso não demonstra inferioridade geral da vizinhança ampla, que não foi esgotada. A variante foi retirada da implementação principal; seu código permanece recuperável no histórico Git, e os registros experimentais foram preservados nos CSVs.

## Auditorias existentes

Filtre `diagnostics/diagnostics.csv` e `diagnostics/iterations.csv` por `id_auditoria`:

| `id_auditoria` | Escopo |
|---|---|
| `20261122_091320_880166` | Quatro grades originais; auditoria completa das três estratégias simples. |
| `20261122_091341_118962` | Grades de 7 períodos com limite de 1.000 movimentos. |
| `20261122_091359_734456` | Outra grade H2 de 7 períodos: diversidade, k=2, N=10, objetivo inicial 67,033333. |
| `20261122_091610_697863` | Essa outra grade H2 com limite de 0,1 segundo. |

Na auditoria completa, a H2 de 3 períodos teve **913** vizinhos viáveis na combinada e nenhum melhor; a H2 de 7 períodos com objetivo 56,0 teve **1.948** viáveis e nenhum melhor. Em ambas, o limite de 20.000 avaliações não interrompeu a varredura. Rejeições ocorreram principalmente por repetição de dia na turma ou choque na grade de referência. A auditoria reproduziu os objetivos, contagens e critérios de parada das 12 buscas simples anteriores. No teste histórico de 1.000 avaliações, a H1 de 7 períodos encontrou um candidato melhor em Swap, mas a política `varredura_completa` não o aceitou; a parada foi `limite_avaliacoes`.

A outra grade H2 de 7 períodos **pôde** ser melhorada por movimentos simples: Swap reduziu 67,033333 para 60,916667; Relocate, para 61,866667. A combinada alcançou 60,583333, mas parou após 20.000 avaliações, sem certificado de ótimo local. Isso mostra que a ausência de melhoria depende da grade inicial.

Na grade H2 que parte de 56,0, há um exemplo concreto de barreira de um movimento: realocar `GCC123`, turma 1, da quarta-feira às 13h para 15h mantém o objetivo em **56,0**; depois, trocar os encontros de `GAC108` (sexta às 7h) e `GCC241` (sexta às 15h) produz **55,75**. O mesmo Swap diretamente na grade inicial produz **57,75**. Ambas as etapas da sequência são viáveis. A busca simples não aceita o primeiro passo neutro; a composta consegue atravessá-lo. A estratégia composta custa mais e deve ser avaliada em mais grades antes de ser preferida de forma geral.

O diagnóstico também encontrou uma limitação da função auxiliar de inversão: um Swap **inviável** que cria encontros duplicados pode não ser reversível por substituição de valores. A busca não usa essa inversão para explorar candidatos e rejeita a grade inviável. Se a inversão passar a ser usada para candidatos rejeitados, a correção recomendada é guardar o estado anterior ou desfazer por posição do encontro.

## Comandos

Na raiz do repositório, execute uma estratégia sobre uma grade H1 ou H2 já salva:

```bash
.pm-venv/bin/python -m heuristics.local_search --estrategia ils --estrategia-interna relocate_swap --politica-aceitacao melhor_parcial --tempo 40 --iteracoes 10 --avaliacoes 30000 --sequencias 30000 --iteracoes-ils 5 --perturbacoes 2 --tentativas-perturbacao 100 --seed 7 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087
```

Para comparar as quatro configurações sobre a mesma grade e com os mesmos limites, selecione as duas estratégias simples e as duas buscas internas da ILS:

```bash
.pm-venv/bin/python -m heuristics.local_search --comparar --estrategias combinada relocate_swap ils --comparar-buscas-internas --politica-aceitacao melhor_parcial --tempo 40 --iteracoes 10 --avaliacoes 30000 --sequencias 30000 --iteracoes-ils 5 --perturbacoes 2 --seed 7 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087
```

A execução individual acrescenta uma linha em `metrics.csv`. A comparação acrescenta linhas também em `comparisons/results.csv` e atualiza `comparisons/summary.csv`. As grades finais ficam em `runs/`.

```bash

.pm-venv/bin/python -m heuristics.local_search --estrategia relocate_swap --tempo 40 --iteracoes 5 --avaliacoes 100000 --sequencias 30000 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087

```

O mesmo comando aceita `--estrategia swap`, `relocate` ou `combinada`. Para gerar automaticamente uma nova rodada comparativa com todas as estratégias, use `--comparar` com as pastas de entrada desejadas:

```bash

.pm-venv/bin/python -m heuristics.local_search --comparar --politica-aceitacao varredura_completa --tempo 40 --iteracoes 5 --avaliacoes 100000 --sequencias 30000 experiments/heuristic_h1/runs/P1-2-3_h1_20261121_010150_940310 experiments/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070 experiments/heuristic_h1/runs/P1-2-3-4-5-6-7_h1_20261121_010154_314492 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087

```

Para acrescentar uma auditoria, sem gerar novas grades:

```bash

.pm-venv/bin/python -m experiments.diagnose_local_search --tempo 30 --iteracoes 10 --avaliacoes 20000 experiments/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070

```

Para comparar **as duas políticas na mesma rodada**, sobre a mesma solução inicial e com limites iguais, use `--comparar-politicas` junto de `--comparar`. Por exemplo, uma rodada limitada por avaliações:

```bash

.pm-venv/bin/python -m heuristics.local_search --comparar --comparar-politicas --tempo 10 --iteracoes 5 --avaliacoes 1000 --sequencias 1000 experiments/heuristic_h1/runs/P1-2-3-4-5-6-7_h1_20261121_010154_314492 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087

```

Para comparar um limite de tempo mais restrito, execute outra rodada com os mesmos arquivos de entrada e, por exemplo, `--tempo 1 --avaliacoes 20000 --sequencias 20000`. O `id_experimento` distingue as rodadas. `--comparar` sem `--comparar-politicas` executa apenas a política escolhida em `--politica-aceitacao` (por padrão, `melhor_parcial`). Os diagnósticos das vizinhanças simples também aceitam `--politica-aceitacao` e registram a política utilizada.

Reexecutar esses comandos cria novas linhas com novos identificadores; as rodadas históricas permanecem acessíveis pelos filtros de identificação.
