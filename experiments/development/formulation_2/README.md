# Formulação 2: fortalecimento e experimentos

Este guia reúne tudo o que foi implementado para fortalecer a Formulação 2
(MILP agregado, `modeling/formulation_2/`) e os experimentos feitos. As
definições formais e as provas estão em `modeling/formulation_2/model.md`.

**Objetivo.** Provar a otimalidade da instância de 7 períodos (37
disciplinas, 66 encontros semanais, todas com uma turma). A de 3 períodos
serve de controle.

**Diagnóstico.** O gargalo é a relaxação linear, não o tempo de execução:
- é preciso encaixar 66 encontros em $B = 25$ posições sem conflito (5 dias
  × 5 horários sem sobreposição);
- o PL só enxerga essa capacidade de forma agregada e "espalha" valores
  fracionários de $z$;
- o PL ignora que $k$ disciplinas num mesmo horário geram $\binom{k}{2}$
  conflitos;
- há muita simetria entre dias e entre horários.

## 1. O que foi implementado

Todas as melhorias são opcionais. Sem as opções, o modelo gerado é o
original, o que permite comparar versões.

| Sigla | Opção | O que faz | Seção em `model.md` |
|---|---|---|---|
| A9 | `--fortalecer-capacidade` | Para cada grupo de períodos com mais encontros que $B$: $\sum \min(m_i,m_j)\,z_{ij} \ge M - B$, ou seja, exige colisões suficientes. | A9 |
| A10 | `--fortalecer-subconjuntos` | O mesmo corte para subconjuntos quaisquer de disciplinas, escolhidos por busca gulosa sobre o PL. | A10 |
| Horários reduzidos | `--horarios-reduzidos` | Usa só os inícios 7, 9, 13, 15 e 17. É exato: deslocar 8→7, 10→9, 14→13 e 16→15 nunca cria colisão nova. | 9.1 |
| A11 | `--cortes-lider` | Cortes líder/seguidor: em cada horário, a disciplina de maior período é a "líder"; cada disciplina só economiza os seus próprios encontros. Exige horários reduzidos. | A11 |
| A12 | `--quebrar-simetria` | Fixa os dias (e o horário) de uma disciplina âncora. | A12 |
| F2-D | `--formulacao dia` | Reformulação por dia: quem tem aula em cada dia e quem divide horário, com transitividade e contagem de líderes. Elimina a simetria entre horários. | 9.3 |
| Estrela / cobertura | em `benders.py` | Se $i$ colide com várias disciplinas, elas cabem em no máximo $m_i$ horários: $\sum_{j\in S} z_{ij} - \sum_{j<k\in S} z_{jk} \le m_i$. | 10.1 |
| F2-B | `modeling/formulation_2/benders.py` | Benders baseado em lógica. O mestre (Gurobi) usa só $z$, com A10 e estrelas como restrições lazy. O subproblema (CP-SAT, por dia) verifica se existe uma grade com aqueles conflitos; se não existir, entra um corte no-good mínimo. É exato. | 10.2 |

A exatidão é testada em `tests/test_formulacao_terceira_etapa.py` (mesmo
ótimo do modelo original em instâncias aleatórias, validade de A11, F2-B)
e em `tests/test_otimizacao_alternativa.py` (A9 e A10).

## 2. Estrutura das pastas

```
experiments/development/formulation_2/
├── README.md                      este guia
├── runs/, metrics.csv             execuções de optimization.py (curadoria da branch heuristic)
├── scripts/                       scripts dos experimentos
│   ├── benchmark_a9_capacidade.py     sem cortes × A9 (Gurobi)
│   ├── benchmark_a10_subconjuntos.py  sem cortes × A9 × A10 × A9+A10 (PL e Gurobi)
│   ├── benchmark_reformulacoes.py     A9+A10 × horários reduzidos × F2-D (Gurobi)
│   └── projecao_z.py                  limite inferior usando só z e cortes
└── resultados/                    um diretório por experimento principal
    ├── a9_300s/                   experimento 2
    ├── a9_12h/                    experimento 3
    ├── a10_300s/                  experimento 4
    ├── a10_1h/                    experimento 5
    ├── reformulacoes_300s/        experimento 6
    ├── projecao_z/                experimento 7
    ├── benders_30min/             experimento 8
    └── novas_execucoes/           saída padrão de novas execuções (criada sob demanda)
```

Dentro de cada experimento, as subpastas `P<períodos>_<configuração>` (por
exemplo, `P7_A9_A10`) contêm:
- `gurobi.log`;
- `configuracao.json`;
- `temporal.csv` (evolução de incumbente e bound) e `amostras.csv`;
- `horarios.csv` e `conflitos.csv` da melhor solução, validados.

Na raiz de cada experimento estão `metricas.csv` e, quando existem,
`relaxacoes.csv` (valor do PL) e os gráficos `P7_best_bound.png` e
`P7_gap_percentual.png`.

Os experimentos 6 a 8 foram executados na máquina da autora.
`reformulacoes_300s/` tem uma subpasta por configuração, com log e grade.
`benders_30min/` tem o `gurobi.log` completo e a grade validada
(`horarios.csv`, `conflitos.csv`).

As execuções intermediárias e repetidas, os relatórios gerados
automaticamente e os gráficos secundários foram retirados da árvore, mas
continuam no histórico do git.

## 3. Experimentos e resultados

Salvo indicação contrária: Gurobi, 1 thread, seed 1, mesma solução inicial
gulosa. "Bound" é o melhor limite inferior provado. Em 3 períodos, o ótimo é
12,5.

**1. Execuções avulsas (`runs/` e `metrics.csv`).** Modelo original com CBC
e Gurobi, em 2, 3, 5 e 7 períodos. Só as execuções principais têm pasta em
`runs/`, incluindo a de 41.480 s em 7 períodos (incumbente 51,48, bound
3,03); o `metrics.csv` mantém as métricas de todas. É a base do relatório
geral: o PL de 7 períodos vale só 3,03, e o gap fica acima de 94%.

**2. A9 em 300 s (`a9_300s/`).** O A9 eleva o limite, mas não fecha nenhuma
das instâncias.

| Períodos | Configuração | Incumbente | Bound | Gap | Nós |
|---|---|---:|---:|---:|---:|
| 3 | sem cortes | 12,50 | 0,50 | 96,0% | 65.271 |
| 3 | A9 | 12,50 | 7,00 | 44,0% | 81.657 |
| 7 | sem cortes | 54,58 | 3,03 | 94,4% | 6.036 |
| 7 | A9 | 52,17 | 18,02 | 65,5% | 4.839 |

**3. A9 em 12 h (`a9_12h/`).** 7 períodos, 2 threads: incumbente 52,15,
bound 19,65, gap 62,3%. Mais tempo quase não move o bound.

**4. A10 em 300 s (`a10_300s/`).** O A10 fecha 3 períodos rapidamente; em 7
períodos melhora bastante o bound, mas não fecha.

| Períodos | Configuração | PL | Bound | Gap | Resultado |
|---|---|---:|---:|---:|---|
| 3 | A9 | 7,00 | 7,00 | 44,0% | limite de tempo |
| 3 | A10 | 11,09 | 12,50 | 0% | ótimo em 9,5 s |
| 3 | A9+A10 | 11,50 | 12,50 | 0% | ótimo em 1,4 s |
| 7 | A9 | 17,63 | 18,02 | 65,5% | limite de tempo |
| 7 | A10 | 21,98 | 22,18 | 58,4% | limite de tempo |
| 7 | A9+A10 | 29,51 | 30,25 | 44,1% | limite de tempo |

**5. A10 em 1 h (`a10_1h/`).** 7 períodos:
- A9: incumbente 52,17, bound 18,45, gap 64,6%.
- A9+A10: incumbente **51,78** (melhor solução conhecida), bound 30,27, gap
  41,6%.

**6. Reformulações em 300 s (`reformulacoes_300s/`).** Todas as variantes
novas usam A11 e A12. Os nomes das configurações são os do CSV.

| Períodos | Configuração | PL raiz | Bound | Incumbente | Gap | Nós |
|---|---|---:|---:|---:|---:|---:|
| 3 | agregada_A9A10 (linha de base) | 11,50 | 12,50 | 12,50 | 0% (1,50 s) | 647 |
| 3 | reduzida_A9A10A11 | 12,00 | 12,50 | 12,50 | 0% (0,14 s) | 1 |
| 3 | dia_A9A11 / dia_A9A10A11 | 12,00 | 12,50 | 12,50 | 0% (0,2 s) | 1 |
| 7 | agregada_A9A10 | 29,61 | 30,25 | 54,13 | 44,1% | 7.321 |
| 7 | reduzida_A9A10A11 | 34,97 | 36,27 | **52,67** | **31,1%** | 3.999 |
| 7 | dia_A9A11 | 31,69 | 33,13 | 65,50 | 49,4% | 46 |
| 7 | dia_A9A10A11 | 36,95 | **38,33** | 60,78 | 36,9% | 24 |

- A versão reduzida tem o melhor equilíbrio entre bound e incumbente.
- A F2-D dá o maior bound, mas cada nó é caro (cerca de 60 mil restrições).

**7. Projeção em z (`projecao_z/`).** Mestre com $z$ binário, A11 e
cobertura; A10 e estrelas são separados de forma exata a cada iteração.
- Em 30 min, o mestre chegou a **39,57**, um limite válido.
- Não convergiu: ainda havia A10 violado em todas as iterações.
- Mostrou que o A10 tinha muito mais a oferecer e motivou o F2-B.

**8. F2-B em 30 min (`benders_30min/`).** 7 períodos, Gurobi com 1 thread,
CP-SAT com 4 workers.

| Incumbente | Bound | Gap | Nós | Lazy A10 / estrela / no-good | Subproblemas |
|---:|---:|---:|---:|---|---:|
| 53,50 | **40,95** | 23,5% | 34.209 | 2.843 / 2.416 / 41 | 1.403 (478 s) |

Nos últimos 2 minutos, o bound passou só de 40,933 para 40,942 (estagnou).

## 4. Conclusões

| Configuração (7 períodos) | Bound | Gap em relação a 51,78 |
|---|---:|---:|
| sem cortes | 3,03 | 94% |
| A9 (12 h) | 19,65 | 62% |
| A9+A10 (1 h) | 30,27 | 42% |
| F2-D (300 s) | 38,33 | 26% |
| **F2-B (30 min)** | **40,95** | **20,9%** |

- **3 períodos:** o ótimo é provado no nó raiz em menos de 0,4 s.
- **7 períodos:** o ótimo **não foi provado**. O bound estagna depois da fase
  inicial, então fechar o gap exige desigualdades mais fortes, não mais
  tempo.
- **Caminhos futuros:**
  - separar A10 de forma exata nos nós da árvore;
  - extrair vários núcleos no-good por solução;
  - criar cortes sobre a estrutura de classes do subproblema por dia;
  - rodar o F2-B com `--inicial resultados/a10_1h/P7_A9_A10/horarios.csv`,
    partindo da grade de 51,78.

## 5. Como reproduzir

Comandos executados a partir da raiz do repositório. Dependências: Gurobi
com licença, `pip install -r requirements.txt` e OR-Tools para o F2-B.

```bash
# Modelo com opções (resultados em runs/ e metrics.csv)
python modeling/formulation_2/optimization.py --periodos 1 2 3 4 5 6 7 --solver gurobi \
    --tempo 300 --horarios-reduzidos --fortalecer-capacidade --cortes-lider --quebrar-simetria

# Experimentos 2, 4 e 6
python experiments/development/formulation_2/scripts/benchmark_a9_capacidade.py --instancias 3 7 --tempo 300 --threads 1 --seed 1
python experiments/development/formulation_2/scripts/benchmark_a10_subconjuntos.py --instancias 3 7 --tempo 300 --threads 1 --seed 1
python experiments/development/formulation_2/scripts/benchmark_reformulacoes.py --instancias 3 7 --tempo 300 --threads 1 --seed 1

# Experimento 7
python experiments/development/formulation_2/scripts/projecao_z.py --periodos 7 --solver gurobi --tempo-total 1800

# Experimento 8
python modeling/formulation_2/benders.py --periodos 7 --tempo 1800 --threads 1 --workers-subproblema 4
```

Novas saídas vão para `resultados/novas_execucoes/`.
