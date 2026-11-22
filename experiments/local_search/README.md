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

As primeiras colunas de `metrics.csv` e `comparisons/results.csv` mostram heurística, instância curta, estratégia, parâmetros H2, objetivos, melhoria, tempo de busca e parada. As colunas extensas de identificação e caminhos ficam no final. `id_execucao` liga uma linha ao `runs/<id_execucao>/`; `id_solucao_inicial` identifica a execução H1/H2 original. `id_experimento` separa as rodadas comparativas. `sem_busca` é a referência construtiva: aparece em `results.csv`, mas não gera run nem linha em `metrics.csv`. Uma busca sem melhoria ainda exporta sua grade final e registra uma linha no histórico.

Para comparar estratégias, filtre `results.csv` por `id_experimento`, `heuristica` e `instancia`. O resumo é agrupado por **rodada + heurística + estratégia**, para não misturar limites ou configurações experimentais diferentes. Logo após `instancias`, a coluna `qtde_periodos` lista, separadas por vírgula, as quantidades de períodos das instâncias incluídas no grupo (por exemplo, `3,7`). A referência exata (`objetivo_exato`, `limite_inferior`, `status_exato`, `solver_exato`) veio dos históricos das formulações; `viavel_sem_otimalidade_comprovada` não significa ótimo global. Para comparar a busca composta à combinada simples, filtre as duas estratégias na mesma rodada e no mesmo `id_solucao_inicial`.

## Estratégias e limites

- `swap`: troca um encontro entre disciplinas diferentes.
- `relocate`: realoca um encontro para outro início permitido.
- `combinada`: escolhe o melhor movimento de Swap ou Relocate em cada varredura.
- `relocate_swap`: testa Relocate **viável e neutro** seguido de Swap **viável**. Aceita os dois como uma única transição apenas se a grade final reduzir estritamente o objetivo.

Cada estratégia usa *best improvement* com ordem determinística; empates mantêm o primeiro movimento ou sequência gerada. A busca composta calcula a igualdade de objetivos com `Fraction`, sem arredondamento. A grade intermediária é uma cópia e não vira solução definitiva. As soluções aceitas e a solução final passam pela validação completa.

`--tempo` limita segundos de busca, `--iteracoes` limita varreduras completas e `--avaliacoes` limita movimentos candidatos processados. Na composta, `--sequencias` limita grades finais distintas avaliadas; grades finais duplicadas usam cache por iteração. `swaps_apos_relocate` inclui candidatos inviáveis; `sequencias_viaveis` inclui repetidas; `sequencias_avaliadas` conta as distintas; `sequencias_melhorias` conta sequências melhores encontradas, inclusive se a varredura for interrompida; `sequencias_aceitas` conta transições incorporadas. Uma varredura interrompida é descartada para preservar *best improvement* completo. `otimo_local` significa que a vizinhança escolhida foi esgotada sem melhoria; não garante ótimo global.

## Rodadas existentes

| `id_experimento` | Conteúdo de `comparisons/results.csv` | Limites |
|---|---|---|
| `20261121_201207_235969` | H1 e H2 em 3 e 7 períodos: baseline, Swap, Relocate e combinada | 20 s, 10 iterações, 20.000 movimentos |
| `20261122_092942_360854` | As mesmas quatro grades iniciais, incluindo `relocate_swap` | 40 s, 5 iterações, 100.000 movimentos e 30.000 sequências distintas |

Na primeira rodada, a H1 passou de 18,5 para 14,5 em 3 períodos com Relocate e de 67,55 para 61,333333 em 7 períodos com Swap. As duas grades H2 escolhidas ficaram em ótimo local para os movimentos simples: 13,5 em 3 períodos e 56,0 em 7. Isso vale para **essas grades**, não para toda configuração H2.

Na segunda rodada, `relocate_swap` melhorou a H2 de 7 períodos de **56,0 para 55,75**. A combinada simples ficou em 56,0. A composta levou cerca de **22,52 s** e avaliou **20.651 grades finais distintas**, contra **1,90 s** da combinada simples. A grade exportada em 55,75 foi conferida uma vez pela Formulação 2 com horários fixados: objetivo 55,75. Essa conferência ocorreu após a busca. Nas outras três grades, a composta não superou a combinada simples. Na H1 de 7 períodos, a composta alcançou 61,333333, mas terminou por `limite_sequencias`; esse resultado não certifica ótimo local composto. Quatro grades iniciais são insuficientes para concluir superioridade geral da estratégia.

## Auditorias existentes

Filtre `diagnostics/diagnostics.csv` e `diagnostics/iterations.csv` por `id_auditoria`:

| `id_auditoria` | Escopo |
|---|---|
| `20261122_091320_880166` | Quatro grades originais; auditoria completa das três estratégias simples. |
| `20261122_091341_118962` | Grades de 7 períodos com limite de 1.000 movimentos. |
| `20261122_091359_734456` | Outra grade H2 de 7 períodos: diversidade, k=2, N=10, objetivo inicial 67,033333. |
| `20261122_091610_697863` | Essa outra grade H2 com limite de 0,1 segundo. |

Na auditoria completa, a H2 de 3 períodos teve **913** vizinhos viáveis na combinada e nenhum melhor; a H2 de 7 períodos com objetivo 56,0 teve **1.948** viáveis e nenhum melhor. Em ambas, o limite de 20.000 avaliações não interrompeu a varredura. Rejeições ocorreram principalmente por repetição de dia na turma ou choque na grade de referência. A auditoria reproduziu os objetivos, contagens e critérios de parada das 12 buscas simples anteriores. No teste de 1.000 avaliações, a H1 de 7 períodos encontrou um candidato melhor em Swap, mas a varredura incompleta impediu sua aceitação; a parada foi `limite_avaliacoes`.

A outra grade H2 de 7 períodos **pôde** ser melhorada por movimentos simples: Swap reduziu 67,033333 para 60,916667; Relocate, para 61,866667. A combinada alcançou 60,583333, mas parou após 20.000 avaliações, sem certificado de ótimo local. Isso mostra que a ausência de melhoria depende da grade inicial.

Na grade H2 que parte de 56,0, há um exemplo concreto de barreira de um movimento: realocar `GCC123`, turma 1, da quarta-feira às 13h para 15h mantém o objetivo em **56,0**; depois, trocar os encontros de `GAC108` (sexta às 7h) e `GCC241` (sexta às 15h) produz **55,75**. O mesmo Swap diretamente na grade inicial produz **57,75**. Ambas as etapas da sequência são viáveis. A busca simples não aceita o primeiro passo neutro; a composta consegue atravessá-lo. A estratégia composta custa mais e deve ser avaliada em mais grades antes de ser preferida de forma geral.

O diagnóstico também encontrou uma limitação da função auxiliar de inversão: um Swap **inviável** que cria encontros duplicados pode não ser reversível por substituição de valores. A busca não usa essa inversão para explorar candidatos e rejeita a grade inviável. Se a inversão passar a ser usada para candidatos rejeitados, a correção recomendada é guardar o estado anterior ou desfazer por posição do encontro.

## Comandos

Na raiz do repositório, execute uma estratégia sobre uma grade H1 ou H2 já salva:

```bash
.pm-venv/bin/python -m heuristics.local_search --estrategia relocate_swap --tempo 40 --iteracoes 5 --avaliacoes 100000 --sequencias 30000 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087
```

O mesmo comando aceita `--estrategia swap`, `relocate` ou `combinada`. Para gerar automaticamente uma nova rodada comparativa, use `--comparar` com as pastas de entrada desejadas:

```bash
.pm-venv/bin/python -m heuristics.local_search --comparar --tempo 40 --iteracoes 5 --avaliacoes 100000 --sequencias 30000 experiments/heuristic_h1/runs/P1-2-3_h1_20261121_010150_940310 experiments/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070 experiments/heuristic_h1/runs/P1-2-3-4-5-6-7_h1_20261121_010154_314492 experiments/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087
```

Para acrescentar uma auditoria, sem gerar novas grades:

```bash
.pm-venv/bin/python -m experiments.diagnose_local_search --tempo 30 --iteracoes 10 --avaliacoes 20000 experiments/heuristic_h2/runs/P1-2-3_h2_k1_n10_20261121_092801_089070
```

Reexecutar esses comandos cria novas linhas com novos identificadores; as rodadas históricas permanecem acessíveis pelos filtros de identificação.
