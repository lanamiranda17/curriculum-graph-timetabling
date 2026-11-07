# Formulação 1 — Modelo por pares de conflitos

Implementação: [`optimization.py`](optimization.py). Esta formulação usa variáveis de escolha da turma representativa e de uma combinação de turmas por par de disciplinas. A implementação agrupa horários conflitantes em cliques, conforme descrito na seção R6.

## 1. Problema e objetivo

Determinar os horários semanais dos encontros das turmas de disciplinas obrigatórias, assegurando a existência de **ao menos uma grade de referência sem conflitos para cada período curricular** e **minimizando conflitos inevitáveis entre disciplinas de períodos diferentes**.

Um conflito entre duas disciplinas de períodos diferentes é considerado **inevitável** quando **não existe nenhuma combinação de uma turma da primeira disciplina com uma turma da segunda que seja livre de sobreposições em toda a semana**. Se existir ao menos uma combinação de turmas compatível, o par de disciplinas não recebe penalização.

Os conflitos entre períodos diferentes são ponderados pela criticidade estrutural das disciplinas e pela distância entre seus períodos recomendados.


## 2. Modelo

$$
\begin{aligned}
\min\quad & \sum_{\substack{i,j\in I\\ i<j,\;p_i\neq p_j}}\frac{1+C_i+C_j}{|p_i-p_j|}\,z_{ij}\\[3pt]
\text{sujeito a}\quad
& \sum_{s\in S}\sum_{h\in H}a_{ihst}=\frac{c_i}{2}, && \forall i\in I,\ t\in T_i,\\[3pt]
& \sum_{h\in H}a_{ihst}\leq1, && \forall i\in I,\ t\in T_i,\ s\in S,\\[3pt]
& \sum_{t\in T_i}y_{it}=1, && \forall i\in I,\\[3pt]
& a_{ihst}+a_{jksu}+y_{it}+y_{ju}\leq3,
&& \substack{\forall i<j:\ p_i=p_j,\ t\in T_i,\ u\in T_j,\\ s\in S,\ h,k\in H:\ |h-k|\leq1},\\[3pt]
& \sum_{t\in T_i}\sum_{u\in T_j}q_{ijtu}=1,
&& \forall i<j:\ p_i\neq p_j,\\[3pt]
& a_{ihst}+a_{jksu}+q_{ijtu}\leq2+z_{ij},
&& \substack{\forall i<j:\ p_i\neq p_j,\ t\in T_i,\ u\in T_j,\\ s\in S,\ h,k\in H:\ |h-k|\leq1},\\[3pt]
& a_{ihst},y_{it},q_{ijtu},z_{ij}\in\{0,1\}, && \text{nos respectivos domínios.}
\end{aligned}
$$

**Classificação:** modelo de **programação inteira binária** (e, em sentido amplo, um caso particular de programação linear inteira mista), com função objetivo linear e restrições lineares.

## 2. Conjuntos e índices

Os **conjuntos** definem os elementos considerados no problema (disciplinas, turmas, dias e horários). Os **índices** identificam elementos desses conjuntos e são utilizados para escrever as variáveis e as restrições. Não são dados numéricos nem decisões do solver.

| Conjunto | Descrição | Índice(s) associado(s) |
|---|---|---|
| $I$ | Disciplinas obrigatórias com encontros regulares a agendar, excluindo TCC I e TCC II. | $i,j$: disciplinas |
| $P=\{1,\ldots,8\}$ | Períodos curriculares recomendados. Pode haver períodos sem disciplinas em $I$. | $p$: período, quando necessário |
| $S$ | Dias úteis de segunda a sexta-feira. | $s$: dia |
| $H=\{7,8,9,10,13,14,15,16,17\}$ | Horários admissíveis de início dos encontros, expressos pela hora inicial. | $h,k$: horários |
| $T_i=\{1,\ldots,t_i\}$ | Turmas disponíveis da disciplina $i$. Cada disciplina possui seu próprio conjunto de turmas. | $t$: turma de $i$; $u$: turma de $j$ |

Usa-se duas letras ($i,j$ ou $h,k$) quando precisamos comparar dois elementos do mesmo tipo. Por exemplo, $i$ e $j$ representam duas disciplinas, enquanto $h$ e $k$ representam os horários de início de dois encontros.

**Convenção de sobreposição:** cada encontro corresponde a dois tempos de aula consecutivos de 50 minutos, totalizando 100 minutos. Dois encontros no mesmo dia se sobrepõem se, e somente se, seus horários de início satisfazem $|h-k|\leq1$. Como $H$ não contém 11h e 12h, a condição não cria falsos conflitos entre os blocos da manhã e da tarde.

## 3. Parâmetros

Os **parâmetros** são informações conhecidas ou previamente calculadas para uma instância do problema. Diferentemente das variáveis de decisão, **o solver não escolhe seus valores**. Alguns parâmetros são obtidos diretamente da matriz curricular; outros são calculados a partir dos dados.

| Parâmetro | Descrição | Origem ou definição |
|---|---|---|
| $p_i$ | Período recomendado da disciplina $i$. | Matriz curricular; valor fixo correspondente a um dos períodos de $P$. |
| $c_i$ | Quantidade de créditos da disciplina $i$, utilizada para determinar seus encontros semanais. | Matriz curricular. Para as disciplinas regulares incluídas, adota-se $c_i$ par. |
| $t_i$ | Quantidade de turmas disponíveis para a disciplina $i$. | Dado da instância, ainda a levantar ou estabelecer. Define o conjunto $T_i$. |
| $C_i$ | Criticidade estrutural da disciplina $i$. | Calculada previamente a partir do grafo de pré-requisitos. |
| $w_{ij}$ | Peso da penalização por conflito inevitável entre as disciplinas $i$ e $j$ de períodos diferentes. | Calculado a partir das criticidades e dos períodos recomendados. |

A criticidade foi definida na etapa de análise curricular como:

$$
C_i=|\operatorname{descendants}(i)|,
$$

em que os descendentes são as disciplinas alcançáveis a partir de $i$ no grafo direcionado de pré-requisitos, incluindo dependências indiretas. **$C_i$ é um parâmetro calculado antes da otimização, não uma variável de decisão.**

A definição inicial acordada para os pesos é:

$$
\boxed{w_{ij}=\frac{1+C_i+C_j}{|p_i-p_j|}},
\qquad i<j,\quad p_i\neq p_j.
$$

O denominador nunca é zero nos pares incluídos. Todos os pesos são estritamente positivos; o termo $1$ dá penalidade também a pares cujas disciplinas têm criticidade zero. Os pesos podem ser fracionários.

## 4. Variáveis de decisão

### 4.1 Agendamento das turmas

$$
a_{ihst}=\begin{cases}
1, & \text{se a turma }t\text{ de }i\text{ começa um encontro no dia }s\text{ à hora }h,\\
0, & \text{caso contrário.}
\end{cases}
$$

### 4.2 Escolha das turmas para as grades de referência

$$
y_{it}=\begin{cases}
1, & \text{se a turma }t\text{ de }i\text{ integra a grade de referência de seu período},\\
0, & \text{caso contrário.}
\end{cases}
$$

A seleção $y$ **não** representa a matrícula efetiva de estudantes. Ela serve para certificar que existe uma combinação completa, sem sobreposição, de uma turma por disciplina dentro de cada período.

### 4.3 Escolha de uma combinação de turmas para cada par de disciplinas

$$
q_{ijtu}=\begin{cases}
1, & \text{se a combinação das turmas }t\in T_i\text{ e }u\in T_j\\
   & \text{é escolhida para testar a compatibilidade do par }(i,j),\\
0, & \text{caso contrário.}
\end{cases}
$$

Definida apenas para $i<j$ e $p_i\neq p_j$. Essa escolha é **independente para cada par**: a disciplina $i$ pode usar uma turma ao ser comparada com $j$ e outra ao ser comparada com uma terceira disciplina.

### 4.4 Indicador de conflito inevitável

$$
z_{ij}=\begin{cases}
1, & \text{se não existe combinação de turmas de }i\text{ e }j\text{ sem conflito},\\
0, & \text{se existe pelo menos uma combinação sem conflito.}
\end{cases}
$$

Definida para $i<j$ e $p_i\neq p_j$. A interpretação de $z_{ij}$ é garantida **na solução ótima**, conjuntamente pelas restrições e pelos pesos positivos da função objetivo.

## 5. Função objetivo

$$
\boxed{
\min \sum_{\substack{i,j\in I\\i<j,\;p_i\neq p_j}} w_{ij}z_{ij}
}
$$

Equivalentemente, substituindo a definição do peso:

$$
\min \sum_{\substack{i,j\in I\\i<j,\;p_i\neq p_j}}
\frac{1+C_i+C_j}{|p_i-p_j|}\,z_{ij}.
$$

O modelo considera todos os pares de disciplinas de períodos diferentes, mas dá menor peso a pares mais distantes, mantendo o efeito da criticidade. Não se impõe prioridade absoluta para períodos consecutivos.

## 6. Restrições

### R1. Quantidade semanal de encontros por turma

$$
\boxed{
\sum_{s\in S}\sum_{h\in H}a_{ihst}=\frac{c_i}{2}
}
\qquad \forall i\in I,\;\forall t\in T_i.
$$

Cada encontro representa dois créditos/tempos semanais de aula; por isso, uma disciplina com $c_i$ créditos tem $c_i/2$ encontros semanais **em cada turma**.

### R2. No máximo um encontro da mesma turma por dia

$$
\boxed{
\sum_{h\in H}a_{ihst}\leq1
}
\qquad \forall i\in I,\;\forall t\in T_i,\;\forall s\in S.
$$

Essa é uma hipótese do estudo: os encontros semanais de uma mesma turma ocorrem em dias distintos.

### R3. Uma turma representativa por disciplina em sua grade de referência

$$
\boxed{
\sum_{t\in T_i}y_{it}=1
}
\qquad \forall i\in I.
$$

Como $p_i$ já é fixo, a turma selecionada pertence automaticamente à grade de referência do período $p_i$.

### R4. Ausência de sobreposições entre turmas selecionadas do mesmo período

$$
\boxed{
a_{ihst}+a_{jksu}+y_{it}+y_{ju}\leq3
}
$$

$$
\forall\;i,j\in I:\; i<j,\;p_i=p_j;\quad
\forall\;t\in T_i,\;u\in T_j;\quad
\forall\;s\in S;\quad
\forall\;h,k\in H:\;|h-k|\leq1.
$$

Se $y_{it}=y_{ju}=1$, a desigualdade se reduz a $a_{ihst}+a_{jksu}\leq1$, impedindo o agendamento de encontros sobrepostos nas turmas escolhidas. Se alguma turma não foi selecionada, não há essa proibição. Com R3, garante-se **uma seleção conjunta completa e viável** para as disciplinas de cada período, e não apenas compatibilidade par a par isolada.

### R5. Exatamente uma combinação de turmas escolhida para cada par entre períodos diferentes

$$
\boxed{
\sum_{t\in T_i}\sum_{u\in T_j}q_{ijtu}=1
}
\qquad\forall\;i,j\in I:\;i<j,\;p_i\neq p_j.
$$

Basta selecionar uma combinação, pois o objetivo é identificar **se existe pelo menos uma** combinação viável, não contar quantas existem. A escolha é realizada pelo próprio solver; não é fixada previamente.

### R6. Identificação de conflitos inevitáveis entre períodos diferentes

$$
\boxed{
a_{ihst}+a_{jksu}+q_{ijtu}\leq2+z_{ij}
}
$$

$$
\forall\;i,j\in I:\;i<j,\;p_i\neq p_j;\quad
\forall\;t\in T_i,\;u\in T_j;\quad
\forall\;s\in S;\quad
\forall\;h,k\in H:\;|h-k|\leq1.
$$

Quando $q_{ijtu}=1$ e $z_{ij}=0$, a restrição torna-se $a_{ihst}+a_{jksu}\leq1$ para **todos** os horários potencialmente sobrepostos da semana. Portanto, a combinação escolhida precisa ser totalmente livre de conflitos. Quando $z_{ij}=1$, a sobreposição é permitida mediante penalização. Quando $q_{ijtu}=0$, a combinação não selecionada não é restringida por R6.

**Por que não exigir $a_{ihst}+a_{jksu}=2$ quando $z_{ij}=1$?** Um conflito exige apenas **uma** sobreposição em qualquer encontro semanal, não sobreposição em todos os horários. Além disso, como $w_{ij}>0$ e a função objetivo minimiza $z_{ij}$, uma solução ótima só atribui $z_{ij}=1$ quando nenhuma combinação de turmas permite $z_{ij}=0$. Não é necessário impor a equivalência lógica nas duas direções por restrições adicionais.

**Implementação equivalente de R4 e R6.** O código agrupa os horários de início
em cliques máximas de sobreposição: cada par de horários da clique satisfaz
`|h-k| <= 1`. Para cada clique `K`, dia e par de turmas, R4 é implementada como
`sum(h em K)(a_ihst + a_jhsu) + y_it + y_ju <= 3`; R6 usa a mesma soma mais
`q_ijtu <= 2 + z_ij`. Quando as duas turmas são selecionadas em R4, ou quando
`q=1` e `z=0` em R6, a soma deve ser no máximo 1. Nos demais casos, R2 já
limita a soma a 2. Logo, para soluções binárias, essas restrições têm exatamente
o mesmo efeito das desigualdades originais por par de horários. Elas também
podem cortar soluções fracionárias que satisfazem as desigualdades por par.

### R7. Domínio binário

$$
\boxed{a_{ihst},\;y_{it}\in\{0,1\}}
\qquad \forall i\in I,\; t\in T_i,\;h\in H,\;s\in S.
$$

$$
\boxed{q_{ijtu}\in\{0,1\}}
\qquad \forall i<j:\;p_i\neq p_j,\;t\in T_i,\;u\in T_j.
$$

$$
\boxed{z_{ij}\in\{0,1\}}
\qquad \forall i<j:\;p_i\neq p_j.
$$

## 7. Decisões de modelagem e justificativas

Esta seção reúne explicitamente as escolhas feitas durante o desenvolvimento da formulação.

| Decisão | Justificativa e consequência |
|---|---|
| **Agendar turmas, não disciplinas agregadas.** | Uma disciplina pode possuir várias turmas, inclusive com horários iguais. A variável $a_{ihst}$ registra cada turma separadamente. |
| **O período $p_i$ é fixo.** | O estudo não decide em qual semestre oferecer uma disciplina; decide apenas os horários semanais de disciplinas com período recomendado conhecido. |
| **Considerar disciplinas obrigatórias regulares.** | O foco é a grade obrigatória. TCC I e II são mantidos nos dados curriculares, mas excluídos de $I$ porque têm organização/carga não compatível com os encontros regulares de 100 minutos. Eletivas ficam fora do modelo. |
| **Usar segunda a sexta-feira, em horários diurnos predefinidos.** | Limita o universo de horários ao escopo estudado. Não há agendamento noturno ou no fim de semana. |
| **Encontros de dois tempos de 50 minutos e no máximo um por dia/turma.** | Traduz os créditos semanais em $c_i/2$ encontros e impõe distribuição semanal em dias distintos. É uma hipótese simplificadora a validar com instâncias. |
| **Garantir uma grade de referência completa por período.** | A combinação selecionada por $y$ torna possível cursar todas as disciplinas obrigatórias do mesmo período sem colisões entre as turmas escolhidas. Não se exige que todas as turmas sejam mutuamente compatíveis. |
| **Não confundir grade de referência com matrícula efetiva.** | $y$ certifica a existência de uma combinação, mas não aloca estudantes nem estima demanda por turma. |
| **Permitir sobreposição de turmas não selecionadas e de períodos diferentes.** | Não existe proibição geral de dois encontros no mesmo horário: os conflitos entre períodos distintos são tratados por penalização, não por inviabilidade. Não se modelam salas ou docentes. |
| **Definir conflito entre disciplinas de períodos diferentes como inevitável somente se todas as combinações de turmas tiverem sobreposição.** | Evita penalizar pares que um estudante poderia conciliar escolhendo turmas alternativas. A verificação é feita sobre a semana inteira. |
| **Usar $q_{ijtu}$ separado de $y_{it}$.** | A turma escolhida para a grade de referência não precisa ser a melhor para cada comparação entre períodos. Cada par $(i,j)$ pode selecionar sua própria combinação; reutilizar $y$ faria surgir penalizações evitáveis. |
| **Selecionar exatamente uma combinação em R5.** | Para provar que *existe* alguma combinação viável, uma basta; selecionar várias não acrescenta informação ao indicador de conflito inevitável. |
| **Usar implicação em R6 e pesos positivos.** | A minimização força $z_{ij}=0$ quando possível, dispensando restrições que obriguem $z_{ij}=1$ a corresponder a uma sobreposição em um horário específico. |
| **Priorizar conflitos com criticidade estrutural.** | $C_i$ mede a quantidade de descendentes na rede de pré-requisitos; é uma aproximação da importância da disciplina para a progressão, não uma estimativa direta do número de estudantes afetados. |
| **Incluir a distância curricular no peso.** | $w_{ij}=(1+C_i+C_j)/\lvert p_i-p_j\rvert$ reduz a prioridade de conflitos entre períodos distantes, evitando depender apenas da soma de criticidades. É uma hipótese inicial a avaliar experimentalmente. |
| **Considerar inicialmente todos os pares de períodos diferentes.** | Não foi realizada ainda uma análise suficiente das regras de matrícula para excluir pares por impossibilidade de cursá-los simultaneamente. Assim, não se adota por ora corte de distância $d$ nem filtro de compatibilidade acadêmica. |
| **Usar o grafo existente para a criticidade, sem incorporar correquisitos como arestas de precedência.** | O grafo de pré-requisitos distingue relações fortes e mínimas na base; correquisito não é automaticamente uma relação de anterioridade. Sua interpretação institucional detalhada fica para trabalhos posteriores. |
| **Priorizar formulação linear binária.** | As expressões apresentadas são lineares e podem ser implementadas em um modelo de programação inteira binária, sem produtos entre variáveis. |

## 8. Verificações e limitações

1. **Quantidade de turmas:** obter ou estabelecer $t_i$ para cada disciplina e construir instâncias realistas. O modelo admite múltiplas turmas, mas ainda não usa capacidades nem número de estudantes.
2. **Regras acadêmicas completas:** fazer análises para comprovar para cada par que estudantes podem cursar ambas as disciplinas simultaneamente. Pré-requisitos fortes/mínimos, correquisitos, percentuais de integralização e demais regras merecem verificação posterior. O critério de conflito entre períodos é, nesta versão, **horário**, não viabilidade institucional de matrícula.
3. **Peso por distância:** explorar outras definições de penalizações com dados históricos de matrícula/reprovação posteriormente.
4. **Atribuições institucionais não incluídas:** horários de docentes, disponibilidade de salas, capacidade, preferências, choques com eletivas e outros cursos não integram o modelo atual. Ele é uma proposta acadêmica de otimização de horários, não um sistema operacional completo de oferta.

## 9. Execução e resultados

Execute a partir da raiz do repositório, após instalar as dependências descritas no [README](../../README.md):

```bash
python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver gurobi
```

`--turmas` recebe um CSV com `codigo_disciplina,quantidade_turmas`; `--saida` altera a pasta de experimentos. Por padrão, cada execução é gravada em `experiments/formulation_1/runs/`, com sua instância LP, log e, quando há solução viável, `horarios.csv`. O consolidado fica em `experiments/formulation_1/metrics.csv`. O limite de tempo padrão é 300 segundos.
