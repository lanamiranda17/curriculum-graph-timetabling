# Análise de sensibilidade

## 1. Delineamento experimental

A análise investiga a influência da criticidade estrutural, da quantidade de turmas e da disponibilidade de horários sobre a qualidade das grades e o desempenho computacional dos métodos. Utilizou-se a matriz de Ciência da Computação (G010, base 2023/01), considerando os períodos 1 a 7 e 33 disciplinas agendáveis. A instância original possui uma turma por disciplina, 66 encontros semanais e 25 posições de horário disjuntas, distribuídas em cinco dias.

O peso original de conflito entre disciplinas de períodos distintos é dado por

$$
w_{ij}=\frac{1+C_i+C_j}{|p_i-p_j|},
$$

em que $C_i$ representa o número de descendentes diretos e indiretos da disciplina no grafo de pré-requisitos e $p_i$ seu período recomendado. Cada cenário modifica apenas um dos fatores investigados, mantendo os demais parâmetros da instância original.

| Cenário | Alteração em relação ao original |
|---|---|
| Original | Pesos, turmas e horários padrão |
| Criticidade uniforme | $w_{ij}=1/\lvert p_i-p_j\rvert$ |
| Criticidade intensificada | $w_{ij}=(1+C_i+C_j)^2/\lvert p_i-p_j\rvert$ |
| Demanda inicial | Segunda turma em GAC124, GMM104 e GMM102; 74 encontros |
| Demanda crítica | Segunda turma em GAC124, GCC260 e GCC261; 72 encontros |
| Horários reduzidos | 20 posições disjuntas semanais; inícios às 7, 8, 9, 10, 13, 14 e 15 h |
| Horários ampliados | 35 posições disjuntas semanais; acréscimo de inícios às 19, 20 e 21 h ao calendário padrão |

Empregou-se a F2 agregada com horários reduzidos e cortes A9–A12 (até dez cortes A10), Gurobi, uma thread, semente 1 e limite de resolução de 300 s. A heurística H2 utilizou seleção por custo, $k=15$ e $N=10$, seguida de busca local combinada (BL), com política melhor parcial e limites de 30 s, 30 iterações e 20.000 avaliações.

Foram obtidos 21 resultados para sete cenários (três resultados do cenário original reutilizados da calibração e 18 novos). Todas as 14 grades heurísticas foram aprovadas na validação cruzada, e as sete soluções da F2 foram consideradas válidas. Os resultados apresentados foram extraídos do CSV consolidado da análise de sensibilidade; os valores nas tabelas foram arredondados para duas casas decimais.

## 2. Resultados gerais

| Cenário | Limite inferior F2 | Melhor solução F2 | H2 | H2 + BL | Desvio da H2 + BL ao limite inferior (%) | Encontros preexistentes alterados F2, nº (%) | Encontros preexistentes alterados H2 + BL, nº (%) | Encontros adicionais em cada método |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 36,27 | **52,67** | 55,80 | 55,80 | 53,86 | 0 (0,00%) | 0 (0,00%) | 0 |
| Criticidade uniforme | 12,62 | **13,62** | 15,62 | 15,62 | 23,78 | 57 (86,36%) | 58 (87,88%) | 0 |
| Criticidade intensificada | 102,88 | 190,95 | 189,77 | **189,77** | 84,45 | 48 (72,73%) | 44 (66,67%) | 0 |
| Demanda inicial | 20,65 | **27,83** | 37,98 | 34,42 | 66,67 | 45 (68,18%) | 47 (71,21%) | 8 |
| Demanda crítica | 23,12 | **32,28** | 40,38 | 36,88 | 59,55 | 50 (75,76%) | 42 (63,64%) | 6 |
| Horários reduzidos | 56,23 | 98,08 | 92,37 | **92,37** | 64,26 | 57 (86,36%) | 54 (81,82%) | 0 |
| Horários ampliados | 15,75 | **19,05** | 21,33 | 21,33 | 35,45 | 58 (87,88%) | 54 (81,82%) | 0 |

A F2 não comprovou a otimalidade em nenhum cenário. A coluna de desvio corresponde a $100(Z_{H2+BL}-LB_{F2})/LB_{F2}$ e representa um limite superior para a distância percentual ao ótimo, não o erro efetivo. Os melhores objetivos observados em cada cenário estão destacados entre F2 e H2 + BL.

A heurística superou a melhor solução encontrada pelo Gurobi nos cenários de criticidade intensificada e horários reduzidos. Isso não implica superioridade sobre o ótimo, mas demonstra sua capacidade de encontrar boas soluções mesmo quando a resolução exata permanece inconclusiva.

Para medir as alterações na grade, cada solução perturbada da F2 e da H2 + BL foi comparada com a solução original do próprio método, reutilizada da calibração. Para cada disciplina, considerou-se preservado cada encontro com o mesmo par de dia e horário de início. Os demais encontros da turma original foram contados como alterados. A ordem das linhas dos CSVs é irrelevante para a comparação.

Nas disciplinas com aumento de oferta, a turma original foi associada à turma inteira que preservou mais pares de dia e horário de início, independentemente do identificador. Os encontros das demais turmas foram contados como adicionais. O percentual de alteração usa os 66 encontros originais como denominador em todos os cenários. As três colunas correspondentes do consolidado ficam em branco para a H2 sem busca local.

As grades de cada cenário foram construídas independentemente, e a metodologia de construção não busca minimizar remanejamentos em relação à grade original. Os valores representam as diferenças observadas entre as soluções obtidas. A quantidade mínima de alterações necessária para acomodar cada perturbação permanece indeterminada.

Para reproduzir a comparação usando o consolidado e os CSVs de horários salvos, execute `python -m experiments.run_sensitivity --somente-analise` na raiz do repositório. Esse modo atualiza somente as três colunas de remanejamento no consolidado.

## 3. Influência da criticidade estrutural

Para comparar os cenários de criticidade, não se utilizam diretamente os objetivos da tabela anterior, pois as funções de ponderação são diferentes. As grades foram reavaliadas com os pesos originais e contabilizaram-se os pares em conflito envolvendo pelo menos uma disciplina com criticidade estrutural maior ou igual a 5.

| Cenário | Pares penalizados F2 | Pares penalizados H2 + BL | Custo original F2 | Custo original H2 + BL | Conflitos críticos F2 | Conflitos críticos H2 + BL |
|---|---:|---:|---:|---:|---:|---:|
| Uniforme | 33 | 30 | 79,32 | 72,40 | 13 | 9 |
| Original | 38 | 40 | 52,67 | 55,80 | 4 | 4 |
| Intensificada | 47 | 50 | 58,78 | 60,77 | 1 | 1 |

![Conflitos envolvendo disciplinas críticas](./figures/criticidade.png)

*Figura 1 — Número de pares penalizados envolvendo pelo menos uma disciplina crítica.*

Ao desconsiderar a criticidade, ambos os métodos produzem menos pares penalizados, mas concentram mais conflitos em disciplinas importantes para a progressão curricular. Na heurística, a ponderação original reduz os conflitos críticos de nove para quatro (55,6%) em relação à uniforme; na F2, de treze para quatro (69,2%).

Com a intensificação da criticidade, ambos os métodos reduzem esses conflitos de quatro para um (75%), ao custo de aumentar o número total de pares penalizados. A ponderação original, por sua vez, proporciona o menor custo entre as soluções de cada método quando todas são avaliadas pelos mesmos pesos originais.

Esse resultado evidencia a capacidade da ponderação proposta de direcionar a construção da grade para proteger disciplinas estruturalmente relevantes, em vez de buscar apenas a redução da quantidade total de conflitos. A intensificação permite aumentar essa proteção, mas implica uma escolha de compromisso com os conflitos das demais disciplinas. Não se pode inferir diretamente uma redução de atrasos na graduação, pois não foram utilizados dados individuais de matrícula ou reprovação.

A mudança apenas dos pesos foi acompanhada por alterações em pelo menos dois terços dos encontros originais. A criticidade uniforme apresentou mais alterações que a intensificada nos dois métodos, com 57 ante 48 encontros na F2 e 58 ante 44 na H2 + BL.

## 4. Influência da quantidade de turmas

Foram considerados dois cenários de ampliação seletiva da oferta de turmas, representando diferentes estratégias institucionais de atendimento à demanda acadêmica:

- **Aumento da demanda inicial:** simula uma situação de maior procura por disciplinas do primeiro período, associada ao ingresso de novos estudantes e à possível demanda acumulada de estudantes retidos. Para representar esse cenário, acrescentou-se uma segunda turma às disciplinas GAC124, GMM104 e GMM102.

- **Aumento da demanda crítica:** simula uma estratégia de ampliação da oferta de disciplinas estruturalmente críticas, visando facilitar o acesso a componentes curriculares que condicionam a progressão acadêmica. Acrescentou-se uma segunda turma às disciplinas GAC124, GCC260 e GCC261, que apresentam as três maiores criticidades da matriz analisada.

Como o modelo não contempla explicitamente o número de estudantes matriculados nem a capacidade das turmas, o aumento da demanda é representado indiretamente pela ampliação da oferta. Os cenários são hipotéticos e não pressupõem a existência de demanda reprimida nas disciplinas selecionadas.

| Cenário | Turmas | Encontros | Pares penalizados F2 | Pares penalizados H2 + BL | Variação do custo H2 + BL |
|---|---:|---:|---:|---:|---:|
| Original | 33 | 66 | 38 | 40 | — |
| Demanda inicial | 36 | 74 | 25 | 28 | −38,32% |
| Demanda crítica | 36 | 72 | 26 | 29 | −33,90% |

![Influência da oferta de turmas](./figures/demanda.png)

*Figura 2 — Objetivo obtido com diferentes quantidades de turmas, mantendo os pesos originais.*

Apesar do aumento do número de encontros, a oferta de turmas adicionais reduziu o custo e a quantidade de pares penalizados em ambos os métodos. Isso é coerente com a definição de conflito do modelo: um par de disciplinas de períodos distintos é penalizado quando nenhuma combinação de suas turmas permite cursá-las simultaneamente sem sobreposição.

Entre as duas configurações testadas, a ampliação da oferta inicial proporcionou o menor custo observado. Não se pode concluir que essa política seja universalmente superior, pois os grupos modificados e o número de encontros são diferentes, além de não haver comprovação de otimalidade.

A busca local foi particularmente útil nesses cenários: reduziu o objetivo da H2 de 37,98 para 34,42 (9,39%) na demanda inicial e de 40,38 para 36,88 (8,67%) na demanda crítica. Nos demais cenários, manteve a solução inicial.

A perturbação representa uma resposta à demanda mediante aumento da oferta de turmas, e não uma alteração direta no número de estudantes ou nas vagas disponíveis.

A demanda inicial acrescentou oito encontros e a crítica acrescentou seis em cada método. Entre os encontros preexistentes, a F2 preservou mais horários na demanda inicial, com 45 alterações ante 50 na demanda crítica. A H2 + BL preservou mais na demanda crítica, com 42 alterações ante 47 na demanda inicial.

## 5. Influência da disponibilidade de horários

Considerando que o curso de Ciência da Computação possui turno integral, foram definidos dois cenários de alteração da disponibilidade de horários, representando possíveis condições institucionais de oferta:

- **Horários reduzidos:** simula uma situação de restrição da disponibilidade de horários, decorrente, por exemplo, da limitação de recursos físicos ou humanos, ou da intenção de concentrar as aulas dos alunos do período integral num intervalo de tempo menor no dia. Para isso, foram removidos os horários de início das 16 h e 17 h do calendário original, reduzindo de 25 para 20 as posições disjuntas semanais.

- **Horários ampliados:** simula uma flexibilização da oferta de disciplinas mediante a utilização do turno noturno, além dos horários diurnos originalmente considerados. Foram acrescentados os horários de início das 19 h, 20 h e 21 h, ampliando de 25 para 35 as posições disjuntas semanais.

Esses cenários permitem avaliar em que medida a disponibilidade de horários influencia a ocorrência de conflitos curriculares e o desempenho computacional dos métodos. As alterações são hipotéticas e não representam restrições efetivamente identificadas na instituição.

| Cenário | Posições disjuntas semanais | Pares penalizados F2 | Pares penalizados H2 + BL | Variação do custo H2 + BL |
|---|---:|---:|---:|---:|
| Reduzido | 20 | 56 | 52 | +65,53% |
| Original | 25 | 38 | 40 | — |
| Ampliado | 35 | 21 | 21 | −61,77% |

![Influência da disponibilidade de horários](./figures/horarios.png)

*Figura 3 — Variação do objetivo em função das posições disjuntas disponíveis por semana.*

A redução do calendário de 25 para 20 posições disjuntas aumentou o custo heurístico em 65,53%, enquanto a ampliação para 35 posições reduziu esse custo em 61,77%. O número de pares penalizados passou de 40, no cenário original, para 52 no reduzido e 21 no ampliado. A F2 apresentou a mesma tendência.

A maior disponibilidade favorece a distribuição dos encontros e a prevenção de conflitos. Contudo, ela também amplia o espaço de busca da H2. A oferta noturna é uma hipótese experimental, não uma recomendação operacional, pois o modelo não contempla disponibilidade individual de professores, salas ou preferências de turno.

As duas mudanças no calendário alteraram mais de 80% dos encontros originais em ambos os métodos. A ampliação manteve todos os horários disponíveis na instância original e apresentou 58 alterações na F2, ante 57 na redução. Na H2 + BL, foram observadas 54 alterações em cada cenário.

## 6. Desempenho computacional

![Tempo total dos métodos](./figures/tempos.png)

*Figura 4 — Tempo total da F2 (construção e resolução) e da heurística (H2 e busca local).*

A heurística foi mais rápida em cinco dos sete cenários, com tempos entre 32,00 e 129,46 s nesses cinco casos. Nos cenários de horários reduzidos e criticidade intensificada, além de ser mais rápida, obteve um objetivo inferior ao incumbente da F2.

A presença de múltiplas turmas alterou esse comportamento: a heurística demandou 668,91 s na demanda inicial e 317,54 s na demanda crítica, contra 310,36 s e 311,42 s da F2, respectivamente. A enumeração de combinações de horários semanais de várias turmas amplia consideravelmente o esforço da H2. O aumento da disponibilidade também elevou seu tempo total, de 32,00 s no calendário reduzido para 114,47 s no ampliado.

Durante a execução dos experimentos, o fluxo de seleção por custo da H2 foi ajustado para reduzir o consumo de memória, sem alterar os parâmetros de seleção. Como as execuções ocorreram antes e depois dessa alteração, a comparação dos tempos deve ser interpretada com cautela. O limite de 300 s da F2 aplica-se à resolução, não ao tempo de construção do modelo. Os tempos reportados são os observados nas execuções realizadas, não médias de repetições.

## 7. Síntese

A análise de sensibilidade indica que o modelo responde de forma coerente às três dimensões investigadas:

- A criticidade estrutural direciona a redução de conflitos para disciplinas relevantes à progressão curricular.
- A disponibilização de turmas adicionais reduz conflitos inevitáveis, mas pode aumentar substancialmente o esforço da heurística.
- A ampliação do calendário reduz os conflitos observados, ao mesmo tempo que aumenta o espaço de busca.

Os resultados sustentam a utilidade da ponderação proposta e evidenciam que o aumento do número de turmas constitui um desafio para a escalabilidade da heurística, devido ao crescimento combinatório das alternativas de agendamento. As conclusões são específicas da matriz e dos cenários analisados; a generalização para outros cursos depende da avaliação complementar.
