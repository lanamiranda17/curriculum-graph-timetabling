# Formulação 1 — Modelo por pares de conflitos

**Implementação:** [`optimization.py`](optimization.py). O modelo é de **programação inteira binária** e organiza encontros semanais das turmas de disciplinas obrigatórias regulares. Há dois objetivos complementares: (i) garantir, para cada período recomendado, uma **grade de referência** com uma turma por disciplina e sem choques; (ii) minimizar conflitos inevitáveis entre disciplinas de **períodos diferentes**, ponderados pela criticidade e pela distância curricular.

Uma **grade de referência** é uma combinação possível de turmas que permite cursar todas as disciplinas regulares daquele período sem sobreposição. Ela **não** representa matrícula de estudantes, nem exige que todas as turmas ofertadas sejam compatíveis entre si. Entre períodos diferentes, um par de disciplinas só tem conflito inevitável se **toda** combinação de uma turma de cada disciplina apresentar alguma sobreposição ao longo da semana.

## 1. Conjuntos e parâmetros

| Símbolo | Significado |
|---|---|
| $I$ | Disciplinas obrigatórias regulares incluídas, excluídos TCC I e II. $i,j\in I$. |
| $P=\{1,\ldots,8\}$ | Períodos curriculares recomendados; $p_i\in P$ é o período fixo de $i$. |
| $S$ | Dias de segunda a sexta-feira; $s\in S$. |
| $H=\{7,8,9,10,13,14,15,16,17\}$ | Horários admissíveis de **início** de encontro; $h,k\in H$. |
| $T_i=\{1,\ldots,t_i\}$ | Turmas disponíveis da disciplina $i$; $t\in T_i$, $u\in T_j$. |
| $c_i$ | Créditos semanais de $i$, assumidos pares para as disciplinas incluídas. |
| $C_i$ | Criticidade estrutural de $i$: número de disciplinas que dependem direta ou indiretamente dela no grafo de pré-requisitos. |
| $w_{ij}$ | Peso de conflito para disciplinas de períodos distintos: $\displaystyle w_{ij}=\frac{1+C_i+C_j}{|p_i-p_j|}>0$. |

**Unidade de tempo.** Cada encontro ocupa **dois tempos consecutivos de 50 minutos**. Assim, a quantidade de encontros semanais por turma é $c_i/2$: uma disciplina de 2 créditos exige um encontro; uma de 4 créditos, dois. Dois encontros no mesmo dia se sobrepõem quando $|h-k|\leq 1$. Por exemplo, inícios às 7h e às 8h conflitam; às 7h e às 9h, não. A ausência de 11h e 12h em $H$ separa manhã e tarde.

## 2. Variáveis de decisão

Todas são binárias:

- $a_{ihst}=1$ se a **turma $t$ da disciplina $i$** inicia um encontro no dia $s$, às $h$ horas; vale 0 caso contrário.
- $y_{it}=1$ se a turma $t$ de $i$ foi escolhida para compor a **grade de referência** de seu período; vale 0 caso contrário.
- $q_{ijtu}=1$ se, para comparar as disciplinas $i$ e $j$ de **períodos distintos**, foi escolhida a combinação das turmas $t$ e $u$; vale 0 caso contrário.
- $z_{ij}=1$ se o par $(i,j)$ recebe penalização por conflito; $z_{ij}=0$ exige uma combinação de turmas sem choques. A equivalência com **conflito inevitável** é assegurada em uma **solução ótima** pelos pesos positivos da função objetivo.

As variáveis $q_{ijtu}$ e $z_{ij}$ são definidas apenas quando $i<j$ e $p_i\ne p_j$. As escolhas $q$ **não dependem** das escolhas $y$: a turma representativa do período pode ser diferente da melhor turma para compatibilizar disciplinas de períodos distintos.

## 3. Função objetivo

$$
\boxed{\min\sum_{\substack{i,j\in I\\i<j,\;p_i\ne p_j}} w_{ij}z_{ij}}
\qquad\text{com}\qquad
w_{ij}=\frac{1+C_i+C_j}{|p_i-p_j|}.
$$

Cada par conflitante de períodos distintos contribui com seu peso. A criticidade aumenta o custo dos conflitos envolvendo disciplinas importantes para a progressão curricular; a divisão pela distância $|p_i-p_j|$ atribui menor peso a pares de períodos mais distantes. O termo 1 mantém todos os pesos positivos e, portanto, incentiva $z_{ij}=0$ sempre que isso for possível.

## 4. Restrições e justificativas

### R1. Cumprimento da carga semanal de **cada turma**

$$
\boxed{\sum_{s\in S}\sum_{h\in H}a_{ihst}=\frac{c_i}{2}}
\qquad \forall i\in I,\ t\in T_i.
$$

Um encontro sempre ocupa dois horários de 50 minutos, mas as disciplinas têm cargas semanais diferentes. Por isso, somamos todos os encontros agendados para **cada turma** e igualamos à sua demanda $c_i/2$. Exemplo: com 4 créditos, **cada turma** da disciplina deve receber exatamente dois encontros semanais. Padronizar a duração do encontro, sozinho, não garante essa quantidade.

### R2. Encontros da mesma turma em dias diferentes

$$
\boxed{\sum_{h\in H}a_{ihst}\leq1}
\qquad \forall i\in I,\ t\in T_i,\ s\in S.
$$

Para cada dia, a soma dos horários de início de uma mesma turma não pode ultrapassar 1. Assim, uma turma que exige vários encontros semanais os distribui por dias distintos. Essa restrição reflete a organização usual das aulas observada no curso de Ciência da Computação da UFLA, em que os encontros semanais de uma mesma turma são distribuídos em dias distintos.

### R3. Seleção de uma turma por disciplina para a grade de referência

$$
\boxed{\sum_{t\in T_i}y_{it}=1}
\qquad \forall i\in I.
$$

Queremos garantir que **exista pelo menos uma combinação completa** de turmas que permita cursar as disciplinas de cada período. Por isso, escolhemos exatamente uma turma de cada disciplina para essa combinação; a R4 garantirá que essas escolhas sejam compatíveis. **Não** estamos limitando a disciplina a uma turma ofertada: todas as turmas continuam agendadas por $a$. Como o período $p_i$ é fixo, a turma selecionada integra a referência desse mesmo período.

> **Porque essa restrição foi necessária:** uma disciplina pode oferecer várias turmas, com horários diferentes ou até coincidentes. Exigir que todas as combinações de turmas de disciplinas distintas fossem livres de conflitos seria excessivamente restritivo, podendo tornar o problema inviável mesmo quando existisse uma combinação de horários compatível. Assim, em conjunto com a R4, a R3 garante que exista pelo menos uma combinação de turmas sem conflitos para cada período curricular, sem impor essa condição às demais turmas ofertadas.

### R4. Ausência de conflitos **entre as turmas representativas de disciplinas distintas do mesmo período**

$$
\boxed{a_{ihst}+a_{jksu}+y_{it}+y_{ju}\leq3}
$$

$$
\forall\ i<j:\ p_i=p_j;\quad t\in T_i,\ u\in T_j,\ s\in S,\ h,k\in H:\ |h-k|\leq1.
$$

A condição $i<j$ compara **disciplinas diferentes**, e $p_i=p_j$ restringe a comparação ao mesmo período curricular. Se as duas turmas forem escolhidas pela R3 ($y_{it}=y_{ju}=1$), a desigualdade passa a $a_{ihst}+a_{jksu}\leq1$: seus encontros não podem ocupar horários sobrepostos. Se alguma turma não for representativa, a proibição não se aplica. Assim, R3 e R4 garantem uma grade de referência completa sem choques, **sem proibir que duas turmas da mesma disciplina ocorram no mesmo horário** e sem exigir compatibilidade entre todas as turmas ofertadas.

### R5. Escolha de uma combinação por par de disciplinas de períodos distintos

$$
\boxed{\sum_{t\in T_i}\sum_{u\in T_j}q_{ijtu}=1}
\qquad \forall\ i<j:\ p_i\ne p_j.
$$

A R5 determina que, para cada par de disciplinas de períodos diferentes, o solver selecione exatamente uma combinação entre as turmas disponíveis. **Essa escolha não é definitiva nem realizada antes da otimização:** o solver pode explorar diferentes combinações e ajustar os horários das turmas para minimizar os conflitos. A R6 verifica a compatibilidade da combinação selecionada, enquanto a função objetivo incentiva a escolha de combinações sem sobreposição, evitando a penalização associada a \(z_{ij}=1\). Assim, basta encontrar **uma combinação compatível** para que o par possa ter \(z_{ij}=0\). A seleção é independente para cada par de disciplinas e não precisa coincidir com as turmas escolhidas por \(y\) para compor as grades de referência.

### R6. Identificação e penalização de conflitos inevitáveis entre períodos distintos

$$
\boxed{a_{ihst}+a_{jksu}+q_{ijtu}\leq2+z_{ij}}
$$

$$
\forall\ i<j:\ p_i\ne p_j;\quad t\in T_i,\ u\in T_j,\ s\in S,\ h,k\in H:\ |h-k|\leq1.
$$

A desigualdade é ativada para a combinação escolhida em R5. Se $q_{ijtu}=1$ e $z_{ij}=0$, resulta $a_{ihst}+a_{jksu}\leq1$ para todo par de horários conflitantes, em todos os dias: as duas turmas escolhidas devem ser compatíveis durante **a semana inteira**. Se $z_{ij}=1$, uma sobreposição é permitida, mas o par é penalizado na função objetivo. Quando $q_{ijtu}=0$, a restrição não impede conflitos naquela combinação não escolhida. Como $w_{ij}>0$, **na solução ótima** o modelo só penaliza o par quando nenhuma combinação sem choque é possível. Não é necessário obrigar uma sobreposição específica quando $z_{ij}=1$.

**Como as cliques são usadas no código (R4 e R6).** Em Teoria dos Grafos, uma **clique** é um conjunto de vértices em que todos os pares são adjacentes. Aqui, construímos um **grafo de horários**: cada vértice é um horário de início e dois vértices são ligados se encontros iniciados neles se sobrepõem. Portanto, uma clique reúne horários de início que conflitam **dois a dois**. Nos horários adotados, as cliques máximas são $\{7,8\}$, $\{8,9\}$, $\{9,10\}$, $\{13,14\}$, $\{14,15\}$, $\{15,16\}$ e $\{16,17\}$. Por exemplo, $\{7,8,9\}$ **não** é clique, pois 7h e 9h não conflitam.

Na implementação, em vez de gerar uma desigualdade para cada par de inícios conflitantes, usamos **uma desigualdade por clique $K$ e dia $s$**, para cada par de turmas pertinente:

$$
\underbrace{\sum_{h\in K}(a_{ihst}+a_{jhsu})+y_{it}+y_{ju}\leq3}_{\text{R4: disciplinas do mesmo período}}
$$

$$
\underbrace{\sum_{h\in K}(a_{ihst}+a_{jhsu})+q_{ijtu}\leq2+z_{ij}}_{\text{R6: disciplinas de períodos distintos}}
$$

Quando ambas as turmas são representativas em R4, ou quando $q_{ijtu}=1$ e $z_{ij}=0$ em R6, a soma dos encontros nos horários da clique deve ser **no máximo 1**. Como toda sobreposição de horários pertence a alguma clique, isso elimina todos os choques pertinentes. Nas demais situações, R2 já limita a dois a soma dos encontros das duas turmas naquela clique. Essa agregação preserva as soluções binárias viáveis e pode fortalecer a relaxação linear.

### R7. Domínio das variáveis

$$
\boxed{a_{ihst},\ y_{it},\ q_{ijtu},\ z_{ij}\in\{0,1\}}
\qquad\text{nos domínios definidos na Seção 2.}
$$

As decisões são do tipo sim/não: agendar encontro, escolher turma, selecionar combinação e penalizar conflito. A função objetivo e as restrições são lineares.

## 5. Hipóteses, limitações e execução

O modelo considera apenas disciplinas obrigatórias regulares e horários diurnos de segunda a sexta-feira; TCC I, TCC II e eletivas não são agendados. O número de turmas é um dado da instância, não uma decisão. Não são modelados professores, salas, capacidades, demanda de estudantes ou todas as regras institucionais de matrícula. Assim, a grade de referência garante **compatibilidade de horários**, não vagas disponíveis ou matrícula efetiva; os conflitos entre períodos distintos medem compatibilidade horária, não elegibilidade acadêmica para cursar o par.

Na raiz do repositório:

```bash
python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
python modeling/formulation_1/optimization.py --periodos 1 2 3 --tempo 120 --solver gurobi
```

A opção `--turmas` recebe um CSV (`codigo_disciplina,quantidade_turmas`); `--saida` permite mudar o diretório. Por padrão, os resultados de cada execução ficam em `experiments/development/formulation_1/runs/`, incluindo modelo LP, log e, quando há solução viável, `horarios.csv`. As métricas consolidadas ficam em `experiments/development/formulation_1/metrics.csv`; o limite de tempo padrão é de 300 segundos.
