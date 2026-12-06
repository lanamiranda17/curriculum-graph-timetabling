# Comparação com a grade adaptada da UFLA

## Fonte e recorte

A referência vem da página 1 do PDF local `Grade2026_01.pdf`, cujo cabeçalho indica **Ciência da Computação 2026/2**. Foram incluídos apenas os códigos dessa página que correspondem a disciplinas obrigatórias agendáveis da matriz `g010_202301`. Os períodos, créditos e criticidades vêm da matriz 2023/01. A criticidade calculada sobre a matriz completa e os pesos originais de conflito foram preservados.

As exclusões curriculares `TCC1070` e `TCC1071` continuam valendo. Para este recorte, foram excluídas também `GES101`, `GFI105`, `GMM102`, `GMM104`, `GMM106`, `GMM111` e `GMM135`, ausentes da página. Os códigos exibidos na página e alheios à matriz ficaram fora da instância.

## Agrupamento e calendário

| Disciplina | Grupos adotados |
| --- | --- |
| GAC124 | Duas turmas, ambas com encontros terça e quinta às 8h. |
| GAC108 | Duas turmas com um encontro cada, quarta às 14h e às 16h, respectivamente. |
| GCC260 | Duas turmas com um encontro cada, terça às 13h e às 17h, respectivamente. |
| GCC261 | Uma turma, segunda e terça às 10h. |
| GAC107 | Uma turma, quarta e quinta às 17h. |
| GAC106 | Uma turma, terça às 9h e quinta às 10h. |

Nas demais disciplinas, uma turma mantém os encontros observados. Como o PDF não identifica oficialmente as turmas, os agrupamentos são hipóteses de adaptação, apoiadas nos horários e nos registros disponíveis. As ocorrências ambíguas ou excedentes não selecionadas foram descartadas. A carga semanal corresponde aos encontros selecionados, sem completar horários ausentes nem presumir atividades assíncronas. Os inícios admitidos de segunda a sexta são 8h, 9h, 10h, 13h, 14h, 15h, 16h, 17h e 19h. Cada encontro segue a duração de 100 minutos do modelo.

## Arquivos e validação

- [turmas.csv](inputs/turmas.csv) informa as três disciplinas com duas turmas. As demais usam o padrão de uma turma.
- [encontros.csv](inputs/encontros.csv) sobrescreve a carga por turma onde a grade observada difere de créditos divididos por dois.
- [horarios.csv](inputs/horarios.csv) usa o formato do leitor do validador. Os dias são numerados de 1 a 5, e `referencia=1` identifica a turma 1.
- [instancia.json](inputs/instancia.json) registra a identidade da configuração adaptada.

A conferência confirmou **26 disciplinas, 29 turmas e 46 encontros semanais**. Todas as turmas atendem à carga registrada, têm no máximo um encontro por dia e usam o calendário definido. As turmas de referência de um mesmo período estão livres de sobreposições. A grade tem 35 pares de disciplinas de períodos diferentes com conflito inevitável, tratados na função objetivo do modelo.

A checagem usou o leitor de horários do validador, a conferência de identidade e a função de validação da grade, sem solver. A CLI de validação cruzada é voltada a execuções de H1, H2 e busca local. A referência observada é identificada como `grade_real` e mantém os inícios originais do recorte.

Os argumentos comuns para carregar esta instância a partir da raiz do repositório são

```bash
inputs=experiments/evaluation/real_schedule/inputs
instancia=(
  --dados data/output_files/g010_202301
  --fase evaluation
  --excluir GES101 GFI105 GMM102 GMM104 GMM106 GMM111 GMM135
  --turmas "$inputs/turmas.csv"
  --encontros "$inputs/encontros.csv"
  --dias 1 2 3 4 5
  --horas 8 9 10 13 14 15 16 17 19
)
```

Nos métodos que aceitam `--periodos`, o recorte é `--periodos 1-2-3-4-5-6-7`. As execuções desta comparação devem definir `--saida` dentro de `experiments/evaluation/real_schedule/` para separar seus artefatos do benchmark.


## Configuração experimental

A grade adaptada foi avaliada diretamente com os pesos originais, sem otimização. A F2 agregada utilizou horários reduzidos e cortes A9–A12 (até dez cortes A10), Gurobi, uma thread, semente 1 e limite de resolução de 300 s. A H2 utilizou seleção por custo, $k=15$ e $N=10$, seguida da busca local combinada com política melhor parcial e limites de 30 s, 30 iterações e 20.000 avaliações. Todos os métodos foram aplicados à mesma instância.

## Resultados e análise

Os resultados estão disponíveis em [comparison_summary.csv](analysis/comparison_summary.csv). A grade de referência foi considerada viável pela conferência sem solver; a solução da F2 passou pela validação interna, e as duas soluções heurísticas foram aprovadas na validação cruzada.

| Indicador | UFLA adaptada | F2 | H2 | H2 + BL |
|---|---:|---:|---:|---:|
| Função objetivo | 86,62 | **2,53** | 4,83 | 3,67 |
| Pares penalizados | 35 | 5 | 6 | **4** |
| Conflitos envolvendo disciplinas críticas | 8 | **0** | **0** | **0** |
| Redução do objetivo em relação à referência (%) | — | **97,08** | 94,42 | 95,77 |
| Desvio em relação ao ótimo (%) | 3.319,08 | **0,00** | 90,79 | 44,74 |
| Tempo total (s) | — | **2,23** | 25,08 | 27,66 |

A F2 comprovou o ótimo de 2,53. A redução percentual em relação à referência foi calculada por $100(Z_{ref}-Z)/Z_{ref}$, utilizando os valores não arredondados do CSV. O tempo de elaboração da grade institucional é desconhecido.

![Objetivos e conflitos](./figures/comparacao.png)

*Figura 1 — Custo ponderado e quantidade de pares penalizados na instância adaptada.*

A otimização reduziu substancialmente o custo ponderado em comparação à referência: 97,08% pela F2 e 95,77% pela H2 + busca local. Em termos absolutos, os métodos reduziram de 35 para cinco e quatro os pares penalizados, respectivamente. A solução heurística final apresenta menos pares penalizados do que a F2, mas custo superior, pois a função objetivo pondera a importância dos conflitos, em vez de minimizar exclusivamente sua quantidade.

A busca local reduziu o custo da H2 de 4,83 para 3,67 (24,14%), com acréscimo de aproximadamente 2,57 s, eliminando dois pares penalizados. Ainda assim, o objetivo final ficou 44,74% acima do ótimo comprovado. Esse desvio percentual deve ser interpretado juntamente com a diferença absoluta de apenas 1,13 unidades de custo, dado o pequeno valor ótimo.

![Conflitos críticos](./figures/criticidade.png)

*Figura 2 — Pares penalizados envolvendo pelo menos uma disciplina com criticidade estrutural maior ou igual a 5.*

A referência adaptada apresenta oito conflitos desse tipo, enquanto todas as soluções otimizadas os eliminaram. Esse resultado reforça a capacidade do modelo de proteger disciplinas estruturalmente relevantes e complementa a análise de sensibilidade. A eliminação de conflitos críticos não implica a inexistência de outros conflitos curriculares.

## Desempenho computacional

A instância adaptada é menos restritiva em termos de carga semanal e disponibilidade de horários do que o cenário original de Ciência da Computação com sete períodos.

| Indicador | Instância original | Instância adaptada |
|---|---:|---:|
| Disciplinas | 33 | 26 |
| Turmas | 33 | 29 |
| Encontros semanais | 66 | 46 |
| Posições disjuntas por semana | 25 | 30 |
| Máximo de encontros por turma | 3 | 2 |
| Tempo total F2 (s) | 314,39 | 2,23 |
| Tempo total H2 + BL (s) | 61,28 | 27,66 |

Embora os dois calendários tenham nove inícios diários, o original permite cinco encontros disjuntos por dia (7, 9, 13, 15 e 17 h), enquanto o adaptado permite seis (8, 10, 13, 15, 17 e 19 h), considerando a duração de 100 minutos. São 30,30% menos encontros e 20% mais posições disjuntas. A menor carga máxima por turma também reduz a enumeração de alternativas da H2, apesar da existência de três disciplinas com turmas adicionais.

Essas diferenças ajudam a explicar a resolução rápida da F2, que comprovou o ótimo sem atingir o limite de 300 s, e o menor tempo da heurística. As instâncias não são equivalentes; a comparação dos tempos é descritiva e não isola o efeito de nenhum parâmetro. Os tempos também correspondem a execuções individuais.

## Limitações e conclusão

A comparação utiliza uma representação adaptada da oferta observada, não a reconstrução completa da grade oficial. A ausência de identificadores de turma, as exclusões e a adequação da carga de encontros limitam a fidelidade dos dados. Além disso, a disponibilidade uniforme de horários e a ausência de restrições de professores, salas e compartilhamento de disciplinas entre cursos ampliam a liberdade da otimização em relação à elaboração institucional da grade.

Assim, os percentuais de redução não representam uma estimativa de melhoria operacional da grade real da universidade. Demonstram, nas condições comuns da instância adaptada, que a otimização pode reduzir expressivamente os conflitos curriculares ponderados e eliminar os conflitos envolvendo disciplinas críticas, mantendo a viabilidade segundo o modelo proposto. Neste recorte, a F2 foi simultaneamente mais rápida e apresentou o menor custo, enquanto a H2 + BL também produziu uma solução de baixo custo com menos pares penalizados.
