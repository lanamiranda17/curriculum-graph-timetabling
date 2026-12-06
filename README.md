# Otimização de horários com criticidade curricular

Projeto acadêmico de **Programação Matemática (GCC118/UFLA)** para construir e avaliar grades de cursos de graduação. O desenvolvimento usou a matriz de Ciência da Computação. A função objetivo penaliza conflitos inevitáveis entre disciplinas de períodos diferentes. O peso de cada par considera a criticidade no grafo de pré-requisitos e a distância entre os períodos. **Quanto menor o objetivo, melhor a grade segundo esse critério.** A grade de referência (turma 1) deve respeitar os horários permitidos e não pode sobrepor disciplinas do mesmo período.

O repositório contém duas formulações matemáticas resolvidas por CBC ou Gurobi, duas heurísticas construtivas (H1 e H2), busca local para melhorar grades completas e uma validação cruzada que confere grades heurísticas com horários fixados na Formulação 2. As estratégias executáveis de busca local são `swap`, `relocate`, `combinada` e `relocate_swap`.

## Métodos implementados

| Método | Como funciona | Código |
|---|---|---|
| Formulação 1 | Modelo por pares de conflitos, com escolha de turmas representantes. | [`model.md`](modeling/formulation_1/model.md) · [`optimization.py`](modeling/formulation_1/optimization.py) |
| Formulação 2 | Modelo agregado com restrições adicionais para fortalecer a resolução. | [`model.md`](modeling/formulation_2/model.md) · [`optimization.py`](modeling/formulation_2/optimization.py) |
| H1 | Ordena dinamicamente as disciplinas pelo grau ponderado de conflito e, para cada uma, escolhe uma alternativa viável de menor custo imediato. | [`greedy.py`](heuristics/greedy.py) · [`constructive_order.py`](heuristics/constructive_order.py) |
| H2 | Parte da mesma ordenação, seleciona até **N** alternativas por custo ou diversidade e simula as próximas **k** disciplinas antes de decidir. | [`lookahead.py`](heuristics/lookahead.py) |
| Busca local | Parte de uma grade completa da H1 ou H2 e procura a melhor melhoria viável em cada vizinhança. | [`local_search.py`](heuristics/local_search.py) |

As heurísticas constroem grades sem solver. Depois de escolher uma disciplina, H1 atualiza os graus das que ainda faltam e agenda a alternativa de menor custo imediato. H2 usa uma previsão limitada do efeito das próximas `k` disciplinas; a seleção das `N` candidatas pode combinar custo e diversidade (padrão) ou usar apenas custo. Em ambas, cada alternativa deve respeitar as restrições da grade de referência. A implementação comum da função objetivo e da validação está em [`greedy.py`](heuristics/greedy.py).

Na busca local, **Relocate** muda um encontro para outro horário permitido e **Swap** troca encontros de disciplinas diferentes. `combinada` examina os dois tipos. `relocate_swap` examina um Relocate intermediário **viável e neutro** seguido de um Swap viável; só incorpora a sequência completa se o objetivo final for menor que o da grade original. A seleção usa *best improvement* com desempate determinístico. Por padrão, a política `melhor_parcial` aceita a melhor melhoria já encontrada quando tempo, avaliações ou sequências interrompem uma varredura; `varredura_completa` mantém a política histórica. Cada grade aceita é validada novamente.

## Resultados representativos

Os valores abaixo vêm das [execuções de desenvolvimento com Ciência da Computação](experiments/development/README.md). Cada linha compara a **mesma grade inicial** antes e depois da busca local. Valores menores são melhores.

| Instância | Construção | Objetivo construído | Busca local | Objetivo após busca |
|---|---|---:|---|---:|
| 3 períodos | H1 | 18,5 | Relocate ou combinada | 14,5 |
| 3 períodos | H2 (`k=1`, `N=10`, diversidade) | 13,5 | Movimentos simples | 13,5 |
| 7 períodos | H1 | 67,55 | Swap ou combinada | 61,333333 |
| 7 períodos | H2 (`k=15`, `N=15`, custo) | 56,0 | Relocate + Swap | 55,75 |

Na grade H2 de sete períodos, os movimentos simples não melhoraram 56,0, mas a sequência composta chegou a 55,75. Isso mostra o efeito dessa vizinhança **na grade testada**. Um resultado de busca local não comprova ótimo global; quando uma execução termina por limite computacional, também não certifica ótimo local. As formulações exatas, os parâmetros, os tempos, a validação e os experimentos históricos estão documentados no [guia dos experimentos](experiments/development/README.md) e no [guia da busca local](experiments/development/local_search/README.md).

Como referência, os históricos dos solvers registram soluções viáveis de **12,5** para 3 períodos e **51,966667** para 7 períodos. Nenhuma dessas duas execuções comprovou otimalidade.

## Executar

Requer Python e as dependências de [`requirements.txt`](requirements.txt). Na raiz do repositório:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

O [guia de experimentos](experiments/README.md) descreve o fluxo do PDF do SIG até a consolidação por matriz e fase. Os exemplos abaixo usam os dados de Ciência da Computação em [`data/output_files/g010_202301/`](data/output_files/g010_202301/) e escrevem em `experiments/development/`. CBC é o solver padrão nas formulações. Gurobi exige instalação e licença próprias.

Exemplos de execução:

```bash
# Construir grades
python -m heuristics.greedy --periodos 1 2 3
python -m heuristics.lookahead --periodos 1 2 3 --k 2 --candidatos 10 --selecao diversidade

# Melhorar uma grade H1 já registrada
python -m heuristics.local_search --estrategia combinada --tempo 20 --iteracoes 10 --avaliacoes 20000 experiments/development/heuristic_h1/runs/P1-2-3_h1_20261121_010150_940310

# Resolver a mesma instância com uma formulação exata
python modeling/formulation_2/optimization.py --periodos 1 2 3 --tempo 120 --solver cbc
```

As execuções acrescentam métricas aos CSVs consolidados em `experiments/` e guardam as grades exportadas nas respectivas pastas `runs/`. Para localizar todos os arquivos, executar a validação cruzada e reproduzir comparações, consulte o [guia dos experimentos](experiments/development/README.md). O código experimental que não integra mais a versão atual, como a ILS, está identificado no [histórico da busca local](experiments/development/local_search/README.md).

Os experimentos de fortalecimento da Formulação 2 (cortes A9–A11, reformulações e decomposição de Benders) estão descritos em [`experiments/development/formulation_2/README.md`](experiments/development/formulation_2/README.md).
