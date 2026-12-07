# Otimização de grades horárias com criticidade curricular

Projeto desenvolvido na disciplina de **Programação Matemática (GCC118/UFLA)**, que investiga uma variante do *University Course Timetabling Problem* (UCTP) orientada à progressão curricular dos estudantes.

[Relatório técnico final (PDF)](docs/deliverables/Entrega_5_Relatorio_Final.pdf): apresentação detalhada da proposta, formulação matemática e experimentos computacionais.

## Contexto e objetivo

As grades horárias convencionais priorizam a compatibilidade entre disciplinas de um mesmo período, mas conflitos entre períodos distintos podem dificultar a progressão de estudantes com pendências curriculares.

A proposta consiste em minimizar conflitos de horário ponderados pela criticidade estrutural das disciplinas na rede de pré-requisitos e pela distância entre seus períodos recomendados, considerando também a possibilidade de oferta de múltiplas turmas.

## Metodologia

- **Programação inteira:** desenvolvimento de duas formulações matemáticas (F1 e F2), com técnicas de redução e fortalecimento do modelo.
- **Heurísticas construtivas:** construção gulosa (H1) e construção com antecipação de decisões (*look-ahead*, H2).
- **Métodos de melhoria:** busca local com movimentos Relocate e Swap, além de uma investigação experimental da metaheurística Iterated Local Search (ILS).
- **Avaliação experimental:** calibração dos parâmetros, comparação entre métodos exatos e heurísticos, análise de sensibilidade e estudo de caso com uma grade horária adaptada da UFLA.

A configuração heurística final combina H2 (`k = 15`, `N = 10`, seleção por custo) e busca local combinada.

## Principais resultados

Os métodos foram avaliados em 15 instâncias provenientes de cinco matrizes curriculares da UFLA: Ciência da Computação, Sistemas de Informação, Administração Pública, Física e Direito.

- A F2 comprovou a otimalidade em menos de um segundo nas cinco instâncias de três períodos.
- Nas dez instâncias maiores, a heurística apresentou menor tempo computacional e superou quatro das soluções encontradas pelo Gurobi sob o limite de resolução adotado.
- A análise de sensibilidade evidenciou a capacidade da ponderação proposta de reduzir conflitos envolvendo disciplinas críticas, além dos efeitos da oferta de turmas e da disponibilidade de horários.
- No estudo de caso com a grade adaptada da UFLA, os métodos exato e heurístico reduziram o custo ponderado em 97,08% e 95,77%, respectivamente, eliminando os oito conflitos críticos identificados na referência.

Os resultados indicam a complementaridade dos métodos, respeitadas as limitações do modelo e das instâncias selecionadas. A comparação com a grade adaptada não representa uma estimativa direta de melhoria operacional da grade institucional.

## Documentação dos experimentos

- [Desenvolvimento das formulações e heurísticas](experiments/development/README.md)
- [Calibração dos parâmetros](experiments/calibration/README.md)
- [Avaliação computacional dos cinco cursos](experiments/evaluation/benchmark/analysis/README.md)
- [Análise de sensibilidade](experiments/evaluation/sensitivity/analysis/README.md)
- [Estudo de caso da grade adaptada da UFLA](experiments/evaluation/real_schedule/analysis/README.md)

## Execução

O projeto utiliza Python, PuLP, Gurobi, CBC e NetworkX.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

A utilização do Gurobi requer instalação e licença próprias.

Consulte o [guia de experimentos](experiments/README.md) para preparar novas instâncias, executar os métodos e reproduzir as análises.

A grade institucional original, fornecida pela UFLA como documento interno, não está disponibilizada neste repositório.
