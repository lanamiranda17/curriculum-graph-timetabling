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
