# Formulação 2 — Modelo agregado com fortalecimento

Este documento descreve a implementação de [`optimization.py`](optimization.py). A formulação é experimental e independente da [Formulação 1 — Modelo por pares de conflitos](../formulation_1/model.md), mas conserva o mesmo critério de conflito e os mesmos pesos. A principal mudança é representar a grade de referência de cada período por restrições agregadas, após eliminar a simetria entre turmas da mesma disciplina.

## 1. Problema e objetivo

Agendar todos os encontros semanais de cada turma das disciplinas obrigatórias regulares. Para cada período curricular, deve existir uma grade de referência com uma turma por disciplina e sem encontros sobrepostos. Entre disciplinas de períodos diferentes, minimizar a soma ponderada dos conflitos inevitáveis.

Um par de disciplinas tem **conflito inevitável** quando *todas* as combinações de uma turma de cada disciplina apresentam pelo menos uma sobreposição ao longo da semana. Uma combinação compatível basta para evitar a penalização do par. A combinação examinada entre períodos pode utilizar turmas diferentes das que aparecem nas grades de referência.

O modelo considera um encontro como dois tempos consecutivos de 50 minutos. Dois encontros no mesmo dia colidem quando a diferença entre seus horários de início é no máximo uma hora. Não há proibição geral de sobreposição entre períodos diferentes: ela entra no objetivo.

## 2. Conjuntos e índices

| Símbolo | Significado |
|---|---|
| $I$ | Disciplinas regulares incluídas na instância; $i,j\in I$. |
| $P$ | Períodos curriculares presentes em $I$; $p\in P$. |
| $I_p=\{i\in I:p_i=p\}$ | Disciplinas do período $p$. |
| $T_i=\{1,\ldots,n_i\}$ | Turmas da disciplina $i$; $t\in T_i$ e $u\in T_j$. |
| $S$ | Dias disponíveis; por padrão, os cinco dias úteis, indexados por $s$. |
| $H$ | Horários de início admissíveis, por padrão $\{7,8,9,10,13,14,15,16,17\}$; $h\in H$. |
| $\mathcal K$ | Cliques máximas do grafo de horários em que $h$ e $k$ são adjacentes se $\lvert h-k\rvert\leq1$; $K\in\mathcal K$. |
| $D=\{(i,j):i<j,\ p_i\ne p_j\}$ | Pares de disciplinas de períodos diferentes. |
| $D^+=\{(i,j)\in D:n_i n_j>1\}$ | Pares para os quais há mais de uma combinação de turmas. |
| $D^1=D\setminus D^+$ | Pares com uma turma em cada disciplina. |
| $I_p^1=\{i\in I_p:n_i=1\}$ | Disciplinas de turma única do período $p$. |

Uma clique reúne horários de início que colidem **dois a dois**. Com os horários padrão, $\mathcal K$ tem sete elementos: $\{7,8\}$, $\{8,9\}$, $\{9,10\}$, $\{13,14\}$, $\{14,15\}$, $\{15,16\}$ e $\{16,17\}$. Toda dupla de horários conflitantes pertence a pelo menos uma dessas cliques.

## 3. Parâmetros

| Símbolo | Significado e origem |
|---|---|
| $p_i$ | Período recomendado da disciplina $i$, obtido da matriz curricular. |
| $c_i$ | Créditos da disciplina $i$; os dados aceitos têm $c_i$ positivo e par. |
| $m_i=c_i/2$ | Encontros semanais exigidos **para cada turma** de $i$. |
| $n_i$ | Número de turmas de $i$, informado por CSV ou igual a 1 por padrão. |
| $C_i$ | Criticidade estrutural de $i$, previamente calculada a partir do grafo de pré-requisitos. |
| $w_{ij} = \frac{1+C_i+C_j}{\lvert p_i-p_j\rvert}$ | Penalização positiva do par $(i,j)\in D$. |
| $B$ | Capacidade máxima de encontros mutuamente não sobrepostos em toda a semana: $B=\lvert S\rvert\,\alpha(H)$, onde $\alpha(H)$ é o número máximo de horários de início sem colisão em um dia. |


Para os cinco dias e horários padrão, $\alpha(H)=5$ e $B=25$. Essa capacidade conta posições possíveis em **uma grade sem conflitos**; não representa salas, docentes ou número de estudantes.

## 4. Variáveis de decisão

### 4.1. Encontros das turmas

$$
a_{itsh}=\begin{cases}
1,&\text{se a turma }t\text{ de }i\text{ inicia um encontro no dia }s\text{ à hora }h,\\
0,&\text{caso contrário.}
\end{cases}
$$

A implementação usa a chave `a[i, t, s, h]`. A **turma 1** de cada disciplina representa a grade de referência de seu período. As demais turmas continuam sendo agendadas, mas não precisam caber nessa grade.

### 4.2. Escolha de combinação entre períodos

Para $(i,j)\in D^+$:

$$
q_{ijtu}=\begin{cases}
1,&\text{se as turmas }t\in T_i\text{ e }u\in T_j\text{ são escolhidas para testar o par},\\
0,&\text{caso contrário.}
\end{cases}
$$

Não se cria $q$ para $(i,j)\in D^1$: a única combinação possível é $(1,1)$. As escolhas de $q$ são independentes entre pares e não precisam usar a turma 1.

### 4.3. Indicador de conflito

Para $(i,j)\in D$, $z_{ij}=1$ indica que o par recebe a penalização de conflito; $z_{ij}=0$ exige que exista uma combinação de turmas sem sobreposição durante toda a semana. Como todos os pesos são positivos, uma **solução ótima** usa $z_{ij}=1$ exatamente para os conflitos inevitáveis. Um incumbente interrompido por tempo pode ainda penalizar algum par que teria uma combinação compatível.

Todas as variáveis $a$, $q$ e $z$ são binárias. Não há variável $y$: a identidade da turma representativa é fixada por simetria.

## 5. Função objetivo

$$
\boxed{\min\sum_{(i,j)\in D}w_{ij}z_{ij}}
\qquad\text{com}\qquad
w_{ij}=\frac{1+C_i+C_j}{|p_i-p_j|}.
$$

O objetivo e a definição de conflito são os mesmos do modelo original. Portanto, os **valores ótimos** das duas formulações são comparáveis nas mesmas instâncias. Valores de incumbentes obtidos sob limites de tempo diferentes não devem ser interpretados como valores ótimos.

## 6. Restrições

### A1. Quantidade semanal de encontros por turma

$$
\boxed{\sum_{s\in S}\sum_{h\in H}a_{itsh}=m_i}
\qquad \forall i\in I,\ t\in T_i.
$$

Cada turma de uma disciplina com $c_i$ créditos recebe exatamente $c_i/2$ encontros semanais.

### A2. No máximo um encontro da mesma turma por dia

$$
\boxed{\sum_{h\in H}a_{itsh}\leq1}
\qquad \forall i\in I,\ t\in T_i,\ s\in S.
$$

Assim, os encontros semanais de cada turma ocorrem em dias distintos. A1 e A2 correspondem às mesmas exigências do modelo original.

### A3. Grade de referência agregada por período

$$
\boxed{\sum_{i\in I_p}\sum_{h\in K}a_{i1sh}\leq1}
\qquad \forall p\in P,\ s\in S,\ K\in\mathcal K.
$$

Em cada dia e clique de horários, no máximo uma disciplina do período ocupa a grade de referência. Isso impede toda sobreposição entre as turmas 1 do mesmo período. A restrição substitui as escolhas $y$ e as restrições por pares de disciplinas da grade original. É mais forte na relaxação linear que impor apenas desigualdades por pares dentro do mesmo período.

### A4. Uma combinação por par com múltiplas turmas

$$
\boxed{\sum_{t\in T_i}\sum_{u\in T_j}q_{ijtu}=1}
\qquad \forall(i,j)\in D^+.
$$

A escolha certifica a existência de uma combinação compatível quando $z_{ij}=0$. Para $(i,j)\in D^1$, essa condição é automática.

### A5. Compatibilidade da combinação escolhida

$$
\boxed{\sum_{h\in K}(a_{itsh}+a_{jush})+q_{ijtu}\leq2+z_{ij}}
$$

$$
\forall(i,j)\in D^+,\quad t\in T_i,\ u\in T_j,\ s\in S,\ K\in\mathcal K.
$$

Se $q_{ijtu}=1$ e $z_{ij}=0$, a soma das duas turmas em cada clique deve ser no máximo 1; logo, a combinação escolhida não colide em nenhum dia. Se $q_{ijtu}=0$ ou $z_{ij}=1$, A2 já limita essa soma a 2 e a restrição não proíbe a sobreposição.

### A6. Compatibilidade para o par de turmas únicas

$$
\boxed{\sum_{h\in K}(a_{i1sh}+a_{j1sh})\leq1+z_{ij}}
\qquad \forall(i,j)\in D^1,\ s\in S,\ K\in\mathcal K.
$$

Essa é A5 com a combinação $(1,1)$ fixada, sem criar $q_{ij11}$.

### A7. Cortes de capacidade entre períodos

Considere $Q\subseteq P$, com $|Q|\geq2$, e apenas suas disciplinas de turma única:

$$
I^1(Q)=\bigcup_{p\in Q}I_p^1,
\qquad
M(Q)=\sum_{i\in I^1(Q)}m_i.
$$

Se $M(Q)>B$, a implementação acrescenta:

$$
\boxed{\sum_{\substack{i,j\in I^1(Q)\\i<j,\ p_i\ne p_j}}z_{ij}\geq1.}
$$

**Validade.** Se todos os $z_{ij}$ dessa soma fossem zero, A6 impediria choques entre disciplinas de períodos diferentes e A3 impediria choques dentro de cada período. Os $M(Q)$ encontros teriam de ocupar posições mutuamente disjuntas, mas só existem $B$ posições desse tipo. Isso contradiz $M(Q)>B$.

O código gera apenas grupos $Q$ *minimamente excedentes*: nenhum subconjunto obtido removendo um período ainda excede $B$. Um corte de um grupo maior que contenha outro grupo excedente seria dominado pelo corte deste último. **Disciplinas com várias turmas ficam fora desses cortes**, pois cada comparação entre períodos pode escolher turmas diferentes da turma representativa; incluí-las invalidaria o argumento acima.

### A8. Domínio

$$
a_{itsh}\in\{0,1\},\qquad
q_{ijtu}\in\{0,1\}\ \ ((i,j)\in D^+),\qquad
z_{ij}\in\{0,1\}\ \ ((i,j)\in D).
$$

### A9. Corte opcional por número de colisões

Com `--fortalecer-capacidade`, para cada grupo de períodos $Q$ com
$M(Q)>B$, acrescenta-se:

$$
\boxed{\sum_{\substack{i,j\in I^1(Q)\\i<j,\ p_i\ne p_j}}
\min(m_i,m_j)z_{ij}\geq M(Q)-B.}
$$

**Validade.** Forme o grafo cujos vértices são os $M(Q)$ encontros das
disciplinas de turma única e cujas arestas ligam encontros sobrepostos. Toda
seleção de encontros sem arestas tem no máximo $B$ vértices. Um grafo com $M$
vértices e $E$ arestas possui uma seleção sem arestas de pelo menos $M-E$
vértices: remova uma extremidade de cada aresta. Logo, existem pelo menos
$M(Q)-B$ arestas. A3 elimina arestas dentro do mesmo período. A2 garante que
um par de disciplinas $(i,j)$ pode produzir no máximo $\min(m_i,m_j)$ arestas,
pois cada turma tem no máximo um encontro por dia. Se houver uma aresta entre
elas, A6 exige $z_{ij}=1$. Portanto, o lado esquerdo limita superiormente o
número de arestas e a desigualdade é válida para toda solução inteira.

O corte usa somente disciplinas de turma única. Para disciplinas com várias
turmas, $z_{ij}$ pode ser zero graças a uma combinação diferente das turmas 1,
então aplicar a desigualdade à grade de referência seria incorreto. Todos os
grupos excedentes são considerados: ao contrário de A7, um grupo maior pode
produzir um limite mais forte porque o excesso $M(Q)-B$ também aumenta.
Esta é uma melhoria da relaxação linear, sem retirar soluções inteiras do
modelo. A execução sem a opção mantém a formulação anterior.

### A10. Corte opcional para subconjuntos de disciplinas

Para qualquer subconjunto $U\subseteq I^1$ de disciplinas de turma única,
defina $M(U)=\sum_{i\in U}m_i$ e
$D(U)=\{(i,j)\in D:i,j\in U\}$. Se $M(U)>B$, vale:

$$
\boxed{\sum_{(i,j)\in D(U)}\min(m_i,m_j)z_{ij}\geq M(U)-B.}
$$

**Prova.** Considere o grafo de sobreposições dos $M(U)$ encontros das
turmas 1. Uma seleção de encontros sem sobreposição tem no máximo $B$
vértices. Removendo uma extremidade de cada aresta, obtém-se uma seleção sem
arestas; portanto o grafo tem pelo menos $M(U)-B$ arestas. A3 proíbe arestas
dentro do mesmo período. A2 limita as arestas entre as disciplinas $i,j$ a
$\min(m_i,m_j)$, e A6 obriga $z_{ij}=1$ se existir alguma. Logo, a soma à
esquerda limita superiormente o número de arestas e a desigualdade é válida
para toda solução inteira. A10 não altera a região inteira nem a função
objetivo. Não se incluem disciplinas com várias turmas, pois a combinação
que determina $z$ pode diferir das turmas 1.

A10 amplia A9: A9 considera apenas uniões completas de períodos; A10 pode
selecionar algumas disciplinas de cada período. Essa escolha pode retirar
variáveis $z$ fracionárias do lado esquerdo e fortalecer a relaxação. Gerar
todos os $2^{|I^1|}$ subconjuntos seria inviável. Com
`--fortalecer-subconjuntos`, o código resolve uma cópia contínua do modelo
com CBC e, em cada rodada, procura um subconjunto violado por uma busca
gulosa iniciada em cada disciplina. Adiciona no máximo
`--max-cortes-subconjuntos` cortes (padrão: 10), reotimizando o PL após cada
corte. A busca não garante encontrar todos os cortes violados; todo corte
encontrado continua matematicamente válido. O tempo dessas resoluções faz
parte da construção do modelo e deve ser incluído na comparação de desempenho.
Esta opção é independente de `--fortalecer-capacidade`.

### A11. Cortes opcionais líder/seguidor (`--cortes-lider`)

**Pré-condição:** horários disjuntos, isto é, nenhum par de horários de
início distintos colide (toda clique de $\mathcal K$ tem um único
elemento). Isso vale com `--horarios-reduzidos` (seção 9.1) e na
formulação por dia (seção 9.3). Com os horários completos o código recusa
A11, pois o argumento abaixo deixa de valer.

Considere apenas disciplinas de turma única, $I^1$. Com horários
disjuntos, cada **posição** $(s,h)$ ocupada por turmas 1 de $I^1$ contém no
máximo uma disciplina por período (A3). Fixe uma orientação $\sigma\in\{+1,-1\}$
e chame de **líder** da posição a disciplina com maior $\sigma p_i$; as demais
são **seguidoras**. Para $\sigma p_i<\sigma p_j$, a variável contínua
$g^\sigma_{ij}\ge0$ representa o número de encontros de $i$ que seguem a
líder $j$. As desigualdades são:

$$
\boxed{\begin{aligned}
&g^\sigma_{ij}\le\min(m_i,m_j)\,z_{ij}, &&\sigma p_i<\sigma p_j,\\
&\textstyle\sum_j g^\sigma_{ij}\le m_i, &&i\in I^1,\\
&\textstyle\sum_i g^\sigma_{ij}\le b^\sigma_j\Big(m_j-\sum_k g^\sigma_{jk}\Big), &&j\in I^1,\\
&\textstyle\sum_{i\in U_t,\,j} g^\sigma_{ij}\ge M(U_t)-B, &&U_t=\{i\in I^1:\sigma p_i\ge\sigma t\},\ M(U_t)>B,
\end{aligned}}
$$

em que $b^\sigma_j$ é o número de períodos de $I^1$ com $\sigma p<\sigma p_j$.

**Prova.** Dada uma solução inteira, defina $g^\sigma_{ij}$ como o número de
posições em que $i$ segue a líder $j$. (i) $i$ e $j$ compartilham no máximo
$\min(m_i,m_j)$ posições (A2), e qualquer posição compartilhada é uma colisão,
logo $z_{ij}=1$ (A6). (ii) Cada encontro de $i$ segue no máximo uma líder.
(iii) $m_j-\sum_k g_{jk}$ é o número de encontros em que $j$ é líder; cada
uma dessas posições tem no máximo uma seguidora por período abaixo de $p_j$.
(iv) Se uma posição contém alguma disciplina de $U_t$, sua líder (maior
$\sigma p$) também está em $U_t$; logo os encontros de $U_t$ ocupam
$M(U_t)-\sum_{i\in U_t}\sum_j g_{ij}$ posições distintas, no máximo $B$. Todas
as desigualdades valem para toda solução inteira, e $g$ é contínua e
auxiliar: o conjunto de grades viáveis e o objetivo não mudam.

**Por que fortalece.** A9/A10 permitem que uma disciplina "barata" colida
fracionariamente com muitas outras, contando $\min(m_i,m_j)$ economias por
par. A11 limita a economia de cada disciplina aos seus próprios encontros e o
número de seguidoras por encontro líder. Os conjuntos $U_t$ são apenas os
"superiores" na orientação, porque a líder precisa pertencer ao conjunto; por
isso usam-se as duas orientações. Com subconjuntos arbitrários o corte seria
inválido.

### A12. Quebra de simetria opcional (`--quebrar-simetria`)

Seja $i^*$ a disciplina de turma única com mais encontros (desempate pelo código) e $S = (s_1, \dots, s_{|S|})$. Impõe-se que $i^*$ ocupe exatamente os dias $s_1, \dots, s_{m_{i^*}}$. Com horários disjuntos, impõe-se ainda que esses encontros usem o primeiro horário.

**Validade:** todas as restrições e o objetivo são invariantes por permutação de dias; com horários disjuntos, também por permutação dos horários de um mesmo dia. Qualquer solução pode ser permutada para satisfazer A12 com o mesmo objetivo. A solução inicial é permutada da mesma forma.

## 7. Decisões de modelagem e justificativas

| Decisão | Justificativa e consequência |
|---|---|
| **Fixar a turma 1 como representante.** | Todas as turmas de uma disciplina têm os mesmos créditos, horários admissíveis e restrições; seus rótulos podem ser permutados. Qualquer solução do modelo original com outra turma representativa pode ser renomeada para usar a turma 1, preservando o objetivo. As soluções com rótulos fixos mudam, mas o valor ótimo não. Essa simetria deixaria de valer se turmas passassem a ter disponibilidades ou outras características individuais. |
| **Agregar a grade por período e clique.** | Substitui várias desigualdades por pares de disciplinas por uma desigualdade por período, dia e clique. Garante uma seleção conjunta sem conflitos e fortalece a relaxação linear da grade. |
| **Criar $q$ somente quando necessário.** | Para duas disciplinas de turma única, a combinação é conhecida e nenhuma variável de escolha é necessária. Com múltiplas turmas, $q$ continua independente da grade de referência. |
| **Adicionar cortes de capacidade válidos.** | Os cortes fornecem limites inferiores positivos quando a quantidade de encontros de disciplinas de turma única excede a capacidade de uma grade sem conflitos. Eles não alteram as soluções inteiras viáveis. |
| **Fornecer uma solução inicial ao solver.** | Uma construção gulosa agenda primeiro as turmas representativas sem choques internos e tenta reduzir conflitos ponderados entre períodos. Se ela consegue completar a grade, suas variáveis são passadas como *MIP start*. Trata-se apenas de um incumbente inicial; CBC ou Gurobi continuam resolvendo o PLIM. Se a construção falha, o solver executa sem essa inicialização. |
| **Manter o objetivo original.** | Criticidade estrutural, distância entre períodos e critério de conflito inevitável permanecem iguais. |

## 8. Execução, resultados e limitações

Exemplos de execução:

```bash
python modeling/formulation_2/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
python modeling/formulation_2/optimization.py --periodos 1 2 3 4 5 6 7 --tempo 300 --solver gurobi
```

Também estão disponíveis `--turmas` para o CSV de quantidades de turmas, `--threads` para o número de threads, `--saida` para o diretório de resultados, `--fortalecer-capacidade` para ativar A9, `--fortalecer-subconjuntos` para ativar A10 e `--max-cortes-subconjuntos` para limitar a separação. Na terceira etapa, foram acrescentadas `--horarios-reduzidos` (seção 9.1), `--cortes-lider` (A11), `--quebrar-simetria` (A12), `--formulacao dia` (seção 9.3) e `--gurobi-param NOME=VALOR`, que repassa parâmetros ao Gurobi. Sem essas opções, o modelo gerado é idêntico ao anterior. Sem `--tempo`, o limite padrão é **300 segundos**; não há execução sem limite configurada nessa interface. Por padrão, usam-se até quatro threads, respeitando a quantidade de CPUs informada pelo sistema.

Os resultados ficam em `experiments/development/formulation_2/`. Cada execução salva o log do solver e, quando há solução viável, `horarios.csv` e `conflitos.csv`, dentro de `runs/`. Suas métricas são acrescentadas diretamente a `experiments/development/formulation_2/metrics.csv`. Os experimentos comparativos de fortalecimento estão descritos em `experiments/development/formulation_2/README.md`. A barra no terminal mostra a fração do **limite de tempo consumida**, não o avanço da otimização. Quando o tempo acaba, o programa conserva o melhor incumbente, se existir, e registra limite inferior, gap e status sem declarar otimalidade indevida.

O CSV de conflitos distingue `penalizado_z` de `conflito_efetivo`: um incumbente interrompido pode ter $z_{ij}=1$ para um par que, nos horários exportados, possui combinação compatível. A exportação verifica encontros por turma, dias distintos, ausência de choques na grade de referência e consistência do objetivo penalizado.

**Limitações do escopo:** o modelo não considera disponibilidade de professores, salas, capacidade, demanda de estudantes, eletivas nem regras completas de matrícula. Os cortes de capacidade não cobrem disciplinas com múltiplas turmas. Um limite inferior positivo não garante gap pequeno; a dificuldade computacional pode continuar elevada em instâncias grandes. O uso de Gurobi depende de instalação e licença válidas.

## 9. Terceira etapa: redução de horários e reformulação por dia

### 9.1. Horários representantes (`--horarios-reduzidos`)

Percorra $H$ em ordem crescente e escolha como representante todo $h$ que
difere em mais de uma hora do último representante; cada horário é mapeado
para o maior representante $\le h$. Com o padrão, $8\to7$, $10\to9$,
$14\to13$, $16\to15$, e restam $R=\{7,9,13,15,17\}$.

**Proposição.** Existe uma solução ótima que usa apenas $R$.
*Prova.* A pré-imagem de cada representante $r$ está contida em $\{r,r+1\}$,
uma clique. Representantes distintos diferem em pelo menos duas horas e não
colidem. Mova todo encontro para o seu representante. Se dois encontros
colidem depois, estão no mesmo representante e, portanto, já colidiam antes.
Logo nenhuma colisão é criada: a grade de referência continua sem choques,
A1–A2 continuam valendo, e todo $z_{ij}=0$ continua admissível. O objetivo
não aumenta. $\square$

Nota-se que $|R|=\alpha(H)$, então $B$ não muda. Com $R$, as colisões passam a
ser "mesma posição" e as cliques de A3, A5 e A6 têm um único horário. O
modelo fica menor (para 7 períodos: 1.280 variáveis $a,z$ em vez de 1.940),
mas as posições de um dia tornam-se totalmente intercambiáveis. Por isso a
redução deve ser usada com A12. A grade exportada é uma grade válida do
problema original.

### 9.2. Por que a relaxação ainda é fraca

Os cortes de capacidade (A7, A9, A10) e A11 só enxergam **quantos** encontros
precisam dividir posições. Na solução inteira, $k$ disciplinas numa mesma
posição geram $\binom{k}{2}$ pares em conflito, não $k-1$. A formulação
agregada não representa essa estrutura, e o PL a contorna com valores
fracionários de $a$.

### 9.3. Formulação por dia, F2-D (`--formulacao dia`)

Válida quando todas as disciplinas têm uma turma (caso das instâncias
padrão). Com horários disjuntos, uma solução é descrita por: em que dias cada
disciplina tem encontro e, em cada dia, quais disciplinas dividem posição.
A identidade da posição é irrelevante. Variáveis: $x_{is}\in\{0,1\}$ (a
disciplina $i$ tem encontro no dia $s$); $y_{ijs}\in\{0,1\}$ para
$(i,j)\in D$ (dividem posição no dia $s$); $\ell_{is}\in[0,1]$; e $z_{ij}$.

$$
\begin{aligned}
&\textstyle\sum_s x_{is}=m_i;\qquad y_{ijs}\le x_{is},\ y_{ijs}\le x_{js},\ y_{ijs}\le z_{ij};\\
&\textstyle\sum_{i\in I_p}y_{ijs}\le x_{js}\quad(p\ne p_j)\qquad\text{(no máximo uma parceira por período)};\\
&y_{ijs}+y_{jks}-y_{iks}\le1\ \text{(e rotações)},\quad p_i,p_j,p_k\ \text{distintos}\qquad\text{(transitividade)};\\
&\textstyle\ell_{is}\ge x_{is}-\sum_{j:\,p_j>p_i}y_{ijs},\qquad\sum_i\ell_{is}\le|R|.
\end{aligned}
$$

**Exatidão.** Com $x,y$ inteiros, a transitividade e o limite de parceiras
fazem de $y_{\cdot\cdot s}$ uma partição das disciplinas do dia em classes com
períodos distintos (cliques). Em cada classe, só a disciplina de maior período
não tem parceira acima e precisa de $\ell=1$; logo $\sum_i\ell_{is}\le|R|$
equivale a "no máximo $|R|$ classes". Atribuindo a cada classe um horário de
$R$, obtém-se uma grade do modelo reduzido com o mesmo $z$. Reciprocamente,
toda grade com horários em $R$ define $x,y$ viáveis. Pela seção 9.1, o valor
ótimo é o do modelo original. $\square$

A F2-D elimina a simetria entre horários de um mesmo dia. Torna explícito, por
transitividade, o custo $\binom{k}{2}$ de empilhar $k$ disciplinas. Aceita
A7, A9, A10, A11 e A12, que dependem só de $z$, e A12 fixa os dias de $i^\*$.
A solução é convertida para horários por `solucao_dia_para_grade` e validada
pela mesma rotina de exportação.

## 10. Quarta etapa: cortes estrela e decomposição de Benders (F2-B)

### 10.1. Cortes estrela

Com horários disjuntos e $i\in I^1$, para todo $S\subseteq I^1$:

$$
\boxed{\sum_{j\in S}z_{ij}-\sum_{j<k\in S}z_{jk}\le m_i.}
$$

**Prova.** Seja $T\subseteq S$ o conjunto de disciplinas que colidem com
$i$. Cada $j\in T$ divide um dos $m_i$ horários de $i$; agrupe $T$ por
horário, com tamanhos $n_1,\dots,n_c$ e $c\le m_i$. Disciplinas do mesmo
grupo ocupam a mesma posição, logo colidem duas a duas e estão em períodos
distintos. Assim, $\sum_{j<k\in S}z_{jk}\ge\sum_k\binom{n_k}{2}\ge\sum_k(n_k-1)$,
e o lado esquerdo vale no máximo $|T|-\sum_k(n_k-1)=c\le m_i$. Usou-se
$z_{ij}=1$ só quando $i$ e $j$ colidem. Isso vale em **toda solução ótima**,
porque os pesos são positivos; soluções com $z$ "penalizado sem colisão" são
dominadas. O corte preserva, portanto, todas as soluções ótimas e o valor
ótimo. O caso $S=I_q$ (um período, sem arestas internas) dá a **cobertura**
$\sum_{j\in I_q}z_{ij}\le m_i$.

### 10.2. F2-B: Benders baseado em lógica (`modeling/formulation_2/benders.py`)

**Mestre.** $\min \sum w_{ij} z_{ij}$ com $z$ binário, A7, A9, A11 e cobertura. A10 e as estrelas são separados de forma gulosa como restrições preguiçosas em cada solução inteira, e como cortes de usuário no nó raiz.

**Subproblema (CP-SAT).** Dado $z^*$ inteiro sem cortes violados, existe uma grade com horários representantes (A1–A3, A12) em que só colidem pares com $z^*_{ij} = 1$?

O subproblema é modelado em CP-SAT na forma por dia da seção 9.3, com $y$ apenas para os pares permitidos: transitividade, no máximo uma parceira por período, até $|R|$ líderes por dia e dias da âncora fixados. Ele não tem simetria entre horários. A versão inicial, com posições explícitas, não decidia em 60 s na instância de 7 períodos.

Se o CP-SAT não decide dentro do limite, a execução é **interrompida com erro**; uma solução nunca é aceita sem certificado. No filtro de remoção, uma disciplina só é retirada quando o restante é *provadamente* inviável.

* **Se existe:** a solução é aceita. A grade colide no máximo nesses pares, então o seu custo real é no máximo $w \cdot z^*$.
* **Se não existe:** o filtro de remoção encontra um subconjunto inviável $U$, mínimo por inclusão, e acrescenta o corte:

$$
\sum_{i < j \in U,\ (i,j) \in D,\ z^*_{ij} = 0} z_{ij} \ge 1 .
$$

**Validade.** Toda solução viável com $z \ge \text{colisões}$ satisfaz o corte. Se nenhum par livre de $U$ colidisse, a restrição dessa grade a $U$ seria uma solução do subproblema em $U$, que é inviável.

**Exatidão.** Todos os cortes do mestre valem para toda solução ótima (10.1, A9–A11, no-good), então o *best bound* do mestre é um limite inferior válido. Todo incumbente foi certificado pelo subproblema, e a grade é exportada e validada por `validar_e_exportar`. Com gap zero, o incumbente é ótimo para a Formulação 2 (seção 9.1). Requer uma turma por disciplina, `gurobipy` e `ortools`.