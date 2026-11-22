# Diagnóstico e teste do corte de capacidade por colisões

## Modelo examinado

A Formulação 2 usa `a[i,t,s,h]` para encontros, `q[i,j,t,u]` para escolher uma
combinação de turmas quando há mais de uma, e `z[i,j]` para penalizar pares de
disciplinas de períodos distintos. O custo de `z[i,j]` é
`(1 + C_i + C_j) / |p_i - p_j|`. A turma 1 de cada disciplina compõe a grade de
referência de seu período e não pode sobrepor outra turma 1 do mesmo período.
Para `z[i,j]=0`, uma combinação escolhida deve ser livre de colisões em toda a
semana; as demais combinações podem colidir. Os pesos positivos fazem `z`
coincidir com o conflito inevitável em um ótimo, embora um incumbente ainda
possa conter penalização excedente.

A ligação original entre `a` e `z` é local, por dia e clique de horários. Na
relaxação, `a` e `z` podem ser fracionários; as restrições locais não expressam
quantas colisões são necessárias quando o total de encontros excede a
capacidade da grade. Os cortes A7 existentes impõem apenas um `z` positivo por
grupo minimamente excedente. Nos dados padrão, há 25 posições sem conflito por
semana e 66 encontros de turmas únicas nos períodos 1 a 7. A permutação de
disciplinas e horários equivalentes também cria muitas soluções simétricas.
Como as turmas são únicas nos dados padrão, as variáveis `q` não explicam a
dificuldade dessas instâncias; elas são necessárias no caso de múltiplas turmas.

## Evidência histórica

| Períodos | Fonte | Variáveis | Restrições | Incumbente viável | Limite inferior | Gap |
|---|---|---:|---:|---:|---:|---:|
| 1–3 | Gurobi, 120 s, 16 threads, 2026-11-06 | 861 | 3.568 | 12,5 | 0,5 | 96,0% |
| 1–7 | Gurobi, 300 s, 4 threads, 2026-11-06 | 1.940 | 16.394 | 52,467 | 3,033 | 94,22% |
| 1–7 | Gurobi, 41.480 s, 4 threads, 2026-11-21 | 1.940 | 16.394 | 51,483 | 3,033 | 94,11% |

Os valores vêm dos logs em `runs/`. O limite inferior não é uma grade viável.
O log longo reforça que a prova de otimalidade, não apenas a busca de
incumbentes, é um obstáculo. Essas execuções históricas não são comparações
controladas da mudança feita aqui.

## Mudança implementada

A opção `--fortalecer-capacidade` adiciona A9, documentada em
`modeling/formulation_2/model.md`, para todos os grupos de períodos cujo total
de encontros de disciplinas de turma única excede a capacidade. O modo padrão
mantém a formulação anterior. A desigualdade limita a quantidade de colisões
que cada par de disciplinas pode explicar; sua prova usa a capacidade de uma
grade sem conflitos, a restrição de no máximo um encontro por dia e a
incompatibilidade das turmas 1 do mesmo período. Ela não usa turmas múltiplas,
porque o `q` pode escolher uma combinação diferente da grade de referência.

Alternativas consideradas: agregar cliques entre pares de períodos e usar
desigualdades de conflito em trios pode fortalecer mais a relaxação, mas
acrescenta muitas linhas e ainda precisa de avaliação separada. Eliminar `q`
em pares com múltiplas turmas não é válido; fixar as turmas escolhidas para
todos os pares também mudaria o problema. Novas regras de quebra de simetria
exigem prova antes de implantação.

## Validação rápida, CBC, uma thread

| Instância | Versão | Variáveis | Restrições | Ótimo da relaxação linear | Incumbente em tempo curto | Limite em tempo curto |
|---|---|---:|---:|---:|---:|---:|
| 1–3 | original | 861 | 3.568 | 0,5 | 21,0 (8 s) | 0,5 |
| 1–3 | com A9 | 861 | 3.569 | 7,0 | 21,0 (8 s) | 7,0 |
| 1–7 | original | 1.940 | 16.394 | 3,033 | 70,5 (5 s) | 3,033 |
| 1–7 | com A9 | 1.940 | 16.484 | 17,633 | 70,5 (5 s) | 18,017 |

As comparações usaram os mesmos dados, CBC, uma thread e a mesma solução
inicial; os logs temporários não foram preservados. Os incumbentes das duas
versões têm o mesmo valor nesses testes. O aumento do limite da versão nova em
sete períodos, de 17,633 na raiz para 18,017 após poucos segundos, não é um
novo horário. O teste pequeno com quatro disciplinas prova ótimo inteiro 6
nas duas versões e relaxação 3 versus 6; outro teste com múltiplas turmas
confirma que uma combinação sem choque impede penalização. A solução inicial
dos sete períodos satisfaz todas as restrições de A9. A suíte completa teve
19 testes aprovados e 3 testes de Gurobi ignorados por exigirem licença.

## Limites da conclusão

A validade matemática de A9 preserva a região inteira e o objetivo, mas a
comparação computacional ainda é curta e usa CBC. Um limite inferior maior
não garante menor tempo total nem melhor incumbente. O aumento de linhas pode
prejudicar instâncias com muitos períodos; para oito períodos, a geração ainda
é pequena, mas a seleção de cortes deve ser medida. O próximo experimento
controlado seria executar Gurobi com o mesmo hardware, threads e limite de
tempo para as duas versões, em diretórios novos de resultados. Antes de uma
execução longa, definir limite e obter autorização.
