# Terceira etapa: horários reduzidos, cortes A11 e formulação por dia

As definições e provas estão em `modeling/formulation_2/model.md`: A11, A12
e seção 9. Sem as novas opções, o modelo gerado é idêntico ao da segunda
etapa.

## Diagnóstico

- As instâncias padrão têm uma turma por disciplina: `q` e A5 não atuam. Em
  7 períodos há 66 encontros para $B=25$ posições.
- Em 1 hora com Gurobi, A9+A10 passou de 30,25 (300 s) para 30,27 (3.600 s).
  O limite inferior vem quase só da relaxação e dos cortes iniciais; o
  branch-and-bound pouco o move.
- A9/A10 contam colisões por par. O PL deixa uma disciplina "barata" colidir
  fracionariamente com muitas outras e ignora que $k$ disciplinas numa
  posição geram $\binom{k}{2}$ conflitos.
- Há muita simetria: permutação de dias e, após a redução de horários,
  permutação de posições dentro do dia.

## Alternativas implementadas

| Opção | Conteúdo | Efeito sobre as soluções |
|---|---|---|
| `--horarios-reduzidos` | Só horários representantes {7, 9, 13, 15, 17} | Remove soluções, mas preserva uma ótima (dominância provada, seção 9.1) |
| `--cortes-lider` (A11) | Variáveis contínuas $g$ líder/seguidor nas duas orientações | Desigualdades válidas; exige horários disjuntos |
| `--quebrar-simetria` (A12) | Fixa os dias (e a posição) da disciplina âncora | Remove soluções simétricas e preserva o valor ótimo |
| `--formulacao dia` (F2-D) | Variáveis $x_{is}$, $y_{ijs}$, transitividade e contagem de líderes | Exata para turma única; não tem simetria de posições |

## Testes

`tests/test_formulacao_terceira_etapa.py` cobre:

- ótimo igual ao do modelo original em 6 instâncias aleatórias pequenas, para
  5 variantes;
- turma múltipla com horários reduzidos;
- validade de A11 em 40 grades inteiras aleatórias fixadas;
- recusa de A11 com horários sobrepostos;
- exportação validada da F2-D;
- viabilidade das soluções iniciais permutadas em 7 períodos.

Os testes antigos continuam passando.

## Relaxação linear, 7 períodos (HiGHS)

| Configuração | Variáveis | Restrições | PL | Construção (s) |
|---|---:|---:|---:|---:|
| Agregada A9 | 1.940 | 16.484 | 17,63 | 0,5 |
| Agregada A9+A10 (linha de base) | 1.940 | 16.494 | 29,51 | 5,9 |
| Reduzida A9+A11 | 2.190 | 12.903 | 31,26 | 0,3 |
| Reduzida A9+A10+A11 | 2.190 | 12.913 | 34,91 | 14,2 |
| Dia, sem cortes | 3.060 | 58.669 | 6,87 | 0,6 |
| Dia A9 | 3.060 | 58.759 | 19,61 | 0,7 |
| Dia A9+A11 | 3.970 | 59.798 | 31,39 | 0,9 |
| Dia A9+A10+A11 | 3.970 | 59.808 | **36,89** | 63,9 |

A11 sozinho, que não precisa de separação, já supera A9+A10. A F2-D sem
cortes é mais forte que a agregada sem cortes (6,87 contra 3,03). A
combinação F2-D+A9+A10+A11 dá o maior limite (+25% sobre a linha de base).

## MIP curto (HiGHS 1.16, 1 thread, 300 s, 4 execuções simultâneas em 4 CPUs)

Nesta máquina, o Gurobi disponível via pip tem licença limitada. Por isso
os números são do HiGHS e servem só como indicação; a comparação definitiva
deve usar `benchmark_third_stage.py` com Gurobi.

| Períodos | Configuração | Incumbente | Best bound | Nós | Tempo (s) |
|---|---|---:|---:|---:|---:|
| 3 | Agregada A9+A10 | 12,50 | 12,50 | 128 | 3,0 |
| 3 | Reduzida A9+A11+A12 | 12,50 | 12,50 | 1 | 0,6 |
| 3 | Reduzida A9+A10+A11+A12 | 12,50 | 12,50 | 1 | 0,6 |
| 3 | Dia A9+A11+A12 | 12,50 | 12,50 | 1 | 0,3 |
| 3 | Dia A9+A10+A11+A12 | 12,50 | 12,50 | 1 | 0,3 |
| 7 | Agregada A9+A10 | 62,50 | 30,25 | 5.687 | 300 |
| 7 | Reduzida A9+A11+A12 | 67,55 | 32,20 | 3.030 | 300 |
| 7 | Dia A9+A11+A12 | 86,95 | 32,98 | 305 | 300 |
| 7 | Dia A9+A10+A11+A12 | 111,87 | **38,17** | 154 | 300 |

### Leitura

- **3 períodos:** todas as novas variantes provam o ótimo no nó raiz.
- **7 períodos, limite inferior:** o melhor bound subiu de 30,25 para 38,17
  em 300 s. O incumbente do Gurobi na rodada de 1 hora foi 51,78, então o
  gap mínimo possível com esses números cai de cerca de 41% para cerca de
  26%. Ainda não há prova de otimalidade.
- **Incumbente:** o HiGHS encontrou incumbentes ruins. A solução gulosa vale
  70,5, e o warm start não parece ter sido usado pelo HiGHS via PuLP. Na F2-D,
  o PL tem cerca de 60 mil linhas e cada nó é caro (154 nós em 300 s). Esses
  incumbentes não indicam a qualidade das formulações sob Gurobi.

## Gurobi, 300 s, 1 thread, seed 1 (`benchmark_third_stage.py`)

Execução `third_stage_20261122_170944_d94ef5a8`, na máquina da autora.

| P | Configuração | Construção (s) | PL raiz | Bound raiz | Incumbente | Best bound | Gap | Nós | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 3 | Agregada A9+A10 | 1,59 | 11,50 | 12,00 | 12,50 | 12,50 | 0% | 647 | Ótimo em 1,50 s |
| 3 | Reduzida A9+A10+A11+A12 | 0,21 | 12,00 | — | 12,50 | 12,50 | 0% | 1 | Ótimo em 0,14 s |
| 3 | Dia A9+A11+A12 | 0,08 | 12,00 | — | 12,50 | 12,50 | 0% | 1 | Ótimo em 0,17 s |
| 3 | Dia A9+A10+A11+A12 | 0,24 | 12,00 | — | 12,50 | 12,50 | 0% | 1 | Ótimo em 0,19 s |
| 7 | Agregada A9+A10 | 8,19 | 29,61 | 30,23 | 54,13 | 30,25 | 44,12% | 7.321 | Limite |
| 7 | Reduzida A9+A10+A11+A12 | 18,34 | 34,97 | 36,22 | **52,67** | 36,27 | **31,14%** | 3.999 | Limite |
| 7 | Dia A9+A11+A12 | 0,90 | 31,69 | 33,12 | 65,50 | 33,13 | 49,41% | 46 | Limite |
| 7 | Dia A9+A10+A11+A12 | 92,02 | 36,95 | 38,25 | 60,78 | **38,33** | 36,93% | 24 | Limite |

Em 3 períodos, a separação A10 não encontrou cortes violados após A11
(`cortes_a10 = 0`).

Leitura:

- **3 períodos:** as três variantes novas provam o ótimo no nó raiz, cerca
  de 10 vezes mais rápido que A9+A10.
- **7 períodos:**
  - *Reduzida:* melhor configuração global. Gap de 31,14% contra 44,12%, bound
    +6,0 e o melhor incumbente em 300 s.
  - *F2-D:* maior bound (38,33), mas cada nó custa cerca de 12 s (24 nós),
    e o incumbente é pior.
- **O gargalo permanece:** em todas as configurações o bound final quase não
  sai do bound da raiz (36,22 → 36,27 e 38,25 → 38,33). O ganho vem da
  formulação e dos cortes, não da árvore. Com o melhor incumbente conhecido
  (51,78, 1 h, A9+A10), o gap mínimo possível com o melhor bound é de 26,0%.

## Limitações e próximos passos

1. Rodar `benchmark_third_stage.py` com Gurobi: 300 s, 1 thread, seed 1, as
   4 configurações e as instâncias 3 e 7, como na segunda etapa.
2. F2-D: as restrições de triângulo (cerca de 45 mil) poderiam ser
   preguiçosas (*lazy*) via `gurobipy`, para baratear os nós.
3. Incumbente: usar a solução da agregada reduzida (mais rápida em nós)
   como solução inicial da F2-D.
4. Mesmo com +25% no PL, o gap estrutural continua grande. Provar o ótimo de
   7 períodos provavelmente exige desigualdades sobre as classes de $y$
   (por exemplo, limites para empilhar $k$ disciplinas) ou decomposição.

## Quarta etapa (em andamento): cortes estrela e projeção em z

**Cortes estrela.** Para $i\in I^1$ e qualquer $S$:
$\sum_{j\in S}z_{ij}-\sum_{j<k\in S}z_{jk}\le m_i$. A prova está em
`projecao_z.py`. O corte vale para toda solução ótima, porque nela $z$ é o
indicador exato de colisão, e exige horários disjuntos. A motivação veio do
PL: por exemplo, GES101 (período 2, 2 encontros) aparecia com $z=1$ junto a
5 disciplinas do período 4, o que é impossível na solução inteira.

Separação gulosa no PL (HiGHS), 7 períodos:

| Base | Antes | Depois | Rodadas | Cortes |
|---|---:|---:|---:|---:|
| Reduzida A9+A11 | 31,26 | 32,35 | 8 | 89 |
| Reduzida A9+A10+A11 | 34,91 | 35,50 | 6 | 74 |
| Dia A9+A11 | 31,39 | 32,13 | 3 | 36 |

O ganho no PL é modesto, porque o PL redistribui o $z$ fracionário.

**Projeção inteira em z.** Como o objetivo depende só de $z$,
`projecao_z.py` resolve um mestre com $z$ binário, A11 e cobertura, e separa
de forma exata A10 e as estrelas para $z$ inteiro. O resultado mede quanto
essas famílias, juntas, conseguem limitar. Se o limite ficar próximo de 51,
o caminho natural é uma **decomposição de Benders baseada em lógica**: o
mestre escolhe $z$ e o subproblema verifica se existe uma grade cujas
colisões estão contidas em $\{z=1\}$. Se não existir, entra o corte
"no-good" $\sum_{z^*_{ij}=0}z_{ij}\ge1$ (restrito a um subconjunto
inviável). Isso provaria o ótimo de forma exata. Em 3 períodos, a projeção
fecha em 12,5 sem nenhum corte separado.

### Resultado da projeção em z (Gurobi, 1 thread, 1.800 s, na máquina da autora)

- O mestre subiu de 32,07 (iteração 0) para **39,57** (iteração 15, mestre
  ótimo). É um limite inferior válido e o melhor obtido até aqui; o anterior
  era 38,33, da F2-D.
- O processo **não convergiu**. Em todas as 17 iterações ainda havia A10
  violado por 11 a 21 unidades, e cada iteração acrescentava um só corte,
  resolvendo o mestre do zero, entre 20 e 300 s.
- **Conclusão:** a família A10 está longe de se esgotar para $z$ inteiro. O
  gargalo está na separação, e não na força das desigualdades.

### F2-B (`modeling/formulation_2/benders.py`)

Branch-and-cut único: A10 e estrelas como restrições preguiçosas e cortes de
raiz, mais o subproblema CP-SAT com cortes no-good mínimos. É um método
exato (model.md, seção 10.2).

- Testado contra o modelo original em 8 instâncias aleatórias, com ótimos
  idênticos, e no núcleo inviável mínimo.
- Em 3 períodos, prova o ótimo 12,5 em 1,5 s.

Instância de 7 períodos, Gurobi com 1 thread, CP-SAT com 4 workers,
1.800 s, na máquina da autora, depois da correção do subproblema:

| Métrica | Valor |
|---|---:|
| Status | Limite de tempo |
| Incumbente | 53,50 |
| **Best bound** | **40,95** |
| Gap | 23,46% |
| Nós | 34.209 |
| Cortes lazy A10 / estrela / no-good | 2.843 / 2.416 / 41 |
| Cortes de raiz A10 / estrela | 500 / 400 |
| Subproblemas (indeterminados, só no filtro) | 1.403 (9) |
| Tempo em subproblemas | 478 s |

O best bound de 40,95 é o melhor limite inferior válido obtido até agora: era
38,33 com a F2-D e 30,27 com A9+A10 em 1 h. Com o melhor incumbente conhecido
(51,78), o gap provado cai para 20,9%. Os 9 subproblemas indeterminados
ocorreram no filtro de remoção, onde são tratados de forma segura (a
disciplina permanece no núcleo).

**Evolução no fim da execução (log do Gurobi).** Entre 1.675 s e 1.795 s, o
best bound passou de 40,933 para 40,942 (+0,01), com 1.900 nós explorados.
Cerca de 25 mil nós continuavam abertos, a maioria com limite entre 41 e 45.
O bound estagnou: mais tempo de execução não fecharia o gap de forma prática.

## Conclusões para o relatório

1. **Diagnóstico.** O gargalo da Formulação 2 é estrutural. Nas instâncias
   padrão não há disciplinas com várias turmas; o problema é empacotar 66
   encontros em 25 posições sem colisões. A relaxação só enxerga capacidade
   agregada e ignora que $k$ disciplinas num mesmo horário geram
   $\binom{k}{2}$ conflitos. Também havia simetria entre dias e horários.
2. **Contribuições, todas com prova de validade e testes de exatidão:**
   - redução exata dos horários (seção 9.1);
   - cortes líder/seguidor A11;
   - quebra de simetria A12;
   - formulação por dia F2-D;
   - cortes estrela e cobertura;
   - Benders baseado em lógica F2-B, com subproblema CP-SAT por dia.
3. **3 períodos.** Ótimo 12,5 provado no nó raiz em menos de 0,4 s (A9+A10
   levava 1,5 s e 647 nós).
4. **7 períodos, limite inferior.** De 30,27 (A9+A10, 1 h) para 40,95 (F2-B,
   30 min), +35%. O gap provado em relação ao melhor incumbente conhecido
   (51,78) caiu de 41,6% para 20,9%.
5. **Limitação.** O ótimo de 7 períodos não foi provado. Nas melhores
   configurações, o bound para de subir depois da fase inicial, então o gap
   restante exige desigualdades mais fortes, e não mais tempo. Caminhos
   promissores: separar A10 de forma exata nos nós da árvore, cortes no-good
   mais fortes (núcleos menores, em vários conjuntos de pares) e
   desigualdades sobre a estrutura de classes do subproblema por dia. A
   opção `--inicial` (grade de 51,78) foi implementada, mas não chegou a ser
   executada.
