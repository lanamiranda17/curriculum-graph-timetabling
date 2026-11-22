# Segunda etapa: cortes para subconjuntos de disciplinas

## Diagnóstico

No log de 12 horas com A9, sete períodos, Gurobi e duas threads, o melhor
incumbente é 52,15, o best bound é 19,65 e o gap é 62,32%. O incumbente foi
encontrado cedo; a prova de limite inferior avança lentamente. As instâncias
padrão têm uma turma por disciplina, então a escolha fracionária de `q` não é
a causa direta nesse conjunto de dados. A9 usa apenas uniões completas de
períodos; isso deixa de fora subconjuntos de disciplinas capazes de gerar
cortes mais fortes.

## Desigualdades investigadas

Foi avaliada uma desigualdade de clique para três disciplinas de períodos
distintos e turma única. Em um dia `s` e clique de horários `K`, a soma das
três variáveis de ocupação é no máximo um mais a soma dos três `z` entre
elas. A desigualdade é válida: se três encontros estiverem simultaneamente
na clique, os três pares colidem; se dois estiverem, o par correspondente
colide. Ela pode eliminar valores fracionários admitidos pelas restrições
por pares. Porém, adicionar até 100 trios selecionados (3.500 linhas) não
melhorou a relaxação linear com A9: permaneceu em 7,0 para três períodos e
17,6333 para sete. Essa família não foi incorporada.

A10, implementada nesta etapa, aplica a desigualdade de contagem de colisões
a subconjuntos arbitrários de disciplinas de turma única. A prova formal e a
hipótese de validade estão em `modeling/formulation_2/model.md`. A busca por
subconjuntos é uma separação gulosa sobre a relaxação CBC corrente, iniciada
em cada disciplina. Cada desigualdade adicionada é válida, ainda que a busca
não garanta encontrar todas as violações. Limitam-se as adições a dez cortes
por padrão. A10 é independente de A9.

## Validação

Os horários inteiros de uma instância pequena foram enumerados para testar
diretamente a desigualdade. Os quatro modos (original, A9, A10, A9+A10)
tiveram o mesmo ótimo inteiro no teste pequeno. Um teste com múltiplas turmas
confirmou que A10 exclui essas disciplinas da contagem e preserva a escolha
de uma combinação alternativa sem penalização. A solução inicial de sete
períodos satisfaz todos os cortes gerados.

## Relaxação linear, CBC, uma thread

| Períodos | Configuração | Valor do PL | Variáveis | Restrições | A10 | Construção (s) |
|---|---|---:|---:|---:|---:|---:|
| 3 | Original | 0,5000 | 861 | 3.568 | 0 | 0,32 |
| 3 | A9 | 7,0000 | 861 | 3.569 | 0 | 0,16 |
| 3 | A10 | 11,0909 | 861 | 3.578 | 10 | 1,46 |
| 3 | A9+A10 | 11,5000 | 861 | 3.579 | 10 | 0,98 |
| 7 | Original | 3,0333 | 1.940 | 16.394 | 0 | 0,50 |
| 7 | A9 | 17,6333 | 1.940 | 16.484 | 0 | 0,61 |
| 7 | A10 | 21,9750 | 1.940 | 16.404 | 10 | 5,47 |
| 7 | A9+A10 | 29,5119 | 1.940 | 16.494 | 10 | 7,02 |

As medições foram feitas no mesmo processo, com os mesmos dados e dez
rodadas máximas de separação. O tempo de construção varia entre execuções;
o custo de A10 inclui várias resoluções auxiliares de PL. O arquivo
`second_stage/second_stage_20261122_092708_5558d2a0/relaxacoes.csv` contém
os tempos de resolução de cada PL final.

## Gurobi, 300 segundos, uma thread, seed 1

| Períodos | Configuração | Incumbente | Best bound | Gap | Nós | Status |
|---|---|---:|---:|---:|---:|---|
| 3 | Original | 12,50 | 0,50 | 96,00% | 59.071 | Limite |
| 3 | A9 | 12,50 | 7,00 | 44,00% | 81.709 | Limite |
| 3 | A10 | 12,50 | 12,50 | 0% | 2.229 | Ótimo em 9,5 s |
| 3 | A9+A10 | 12,50 | 12,50 | 0% | 647 | Ótimo em 1,4 s |
| 7 | Original | 54,58 | 3,03 | 94,44% | 6.676 | Limite |
| 7 | A9 | 52,17 | 18,02 | 65,46% | 5.341 | Limite |
| 7 | A10 | 53,33 | 22,18 | 58,41% | 8.153 | Limite |
| 7 | A9+A10 | 54,13 | 30,25 | 44,12% | 8.981 | Limite |

Em três períodos, os novos cortes permitiram provar o ótimo rapidamente.
Em sete, A9+A10 elevou o bound em 12,23 pontos frente a A9 e reduziu o gap
em 21,34 pontos percentuais, mas teve incumbente pior nessa execução.
Portanto o ganho é principalmente na prova de limite inferior. Nenhuma
configuração de sete períodos provou otimalidade em 300 segundos. Os logs,
CSV temporais, gráficos e relatório estão em
`second_stage/second_stage_20261122_092708_5558d2a0/`.

## Limitações

Uma única seed não mede a variabilidade. A ordem fixa de execução pode
introduzir efeitos de carga ou temperatura da máquina. A separação de A10
usa CBC mesmo quando o MIP final usa Gurobi; esse custo está registrado na
construção. Uma relaxação mais forte não garante incumbente melhor nem tempo
total menor, como mostra a instância de sete períodos aos 300 segundos.

## Comparação adicional de uma hora, sete períodos

Como A9+A10 elevou bastante o bound em 300 segundos mas encontrou um
incumbente pior naquele limite, foram comparadas apenas A9 e A9+A10 por
3.600 segundos cada, com uma thread, seed 1 e a mesma solução inicial.

| Configuração | Incumbente | Best bound | Gap | Nós | Construção (s) | Otimização (s) | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| A9 | 52,1667 | 18,4500 | 64,63% | 30.066 | 0,57 | 3.600,04 | Limite |
| A9+A10 | 51,7833 | 30,2667 | 41,55% | 45.492 | 6,90 | 3.600,01 | Limite |

A10 aumentou o best bound em 11,8167 (aproximadamente 64%) e reduziu o gap
em 23,08 pontos percentuais frente a A9. O incumbente da combinação só
superou o de A9 perto do fim da hora; aos 300 segundos era pior. O número
de nós explorados aumentou, enquanto os segundos médios por nó caíram de
aproximadamente 0,120 para 0,079. As iterações simplex por nó foram cerca
de 362 e 345, respectivamente. A9 avançou de bound 18,0167 para 18,45
entre 300 e 3.600 segundos. A9+A10 avançou de 30,25 para 30,2667 no mesmo
intervalo: o maior ganho veio dos cortes e do processamento inicial, não
do tempo adicional de Branch-and-Bound. Nenhuma versão provou ótimo.

Os arquivos completos da rodada longa estão em
`second_stage/second_stage_20261122_095819_44aa6a68/`. Os logs confirmam
`TIME_LIMIT`, uma thread e os objetivos/limites do CSV. O tempo de callback
reportado pelo Gurobi foi aproximadamente 5,2 s em A9 e 5,7 s na combinação
durante a hora, pequeno diante do limite total. Essa é evidência de uma seed
e uma sequência de execução, não uma estimativa estatística de desempenho.

## Próxima etapa recomendada

Repetir A9 e A9+A10 com múltiplas seeds e ordem alternada, mantendo o mesmo
tempo limite e hardware, antes de afirmar superioridade geral. Como o bound
combinado quase estagnou após a raiz, uma terceira etapa matemática poderia
investigar cortes separados diretamente da solução fracionária de Gurobi ou
limites ponderados para subconjuntos, desde que sejam provados válidos para
turmas múltiplas ou explicitamente restritos às turmas únicas. Testar também
se menos de dez cortes preservam a maior parte do ganho com menor custo de
construção. Não há motivo, a partir desta rodada, para simplesmente elevar
o limite de tempo por muitas horas sem antes medir a variabilidade.
