# Experimentos de horário

- [Desenvolvimento](development/README.md) reúne os experimentos históricos de Ciência da Computação e os comandos para reproduzi-los.
- `calibration/` recebe as execuções para selecionar os parâmetros das heurísticas.
- [Avaliação dos cinco cursos](evaluation/benchmark/analysis/evaluation_summary.csv) em `evaluation/benchmark/`, com os parâmetros selecionados na calibração. A referência exata é a F2 agregada com horários reduzidos e cortes A9, A10, A11 e A12.
- [Análise de sensibilidade](evaluation/sensitivity/analysis/README.md) em `evaluation/sensitivity/`, organizada por cenário.
- [Comparação com a grade real da UFLA](evaluation/real_schedule/README.md) em `evaluation/real_schedule/`, com a instância adaptada e a grade de referência.

Os comandos históricos sem `--dados` usam a matriz de Ciência da Computação em `data/output_files/g010_202301/` e escrevem em `development/`. Com `--dados`, o código lê o curso e a base de `matriz.json` e usa a fase `evaluation` por padrão, com saída em `evaluation/benchmark/`. A opção `--saida` permite informar um destino específico.

## Preparar uma matriz

Use o PDF do Currículo Pleno exportado do SIG. O identificador vem do cabeçalho, mesmo que o arquivo tenha outro nome.

```bash
python data/extract_curriculum.py --pdf data/input_files/matriz_curricular_202301-g014.pdf
dados=data/output_files/g014_202301
```

Em `$dados/matriz.json`, preencha `"excluir"` com os códigos dos componentes fora do agendamento. Por exemplo, `"excluir": ["TCC1448"]`. Também é possível acrescentar códigos com `--excluir` nos comandos de validação dos dados e de execução. O grafo e a criticidade continuam usando todos os componentes obrigatórios.

```bash
python data/validate_data.py --dados "$dados"
python data/stats.py --dados "$dados"
python data/create_graph.py --dados "$dados"
python data/plots.py --dados "$dados"
python data/curriculum_compatibility.py --dados "$dados"
```

`stats.py` gera o CSV de criticidade usado na otimização. Grafo, gráficos e tabela de compatibilidade são saídas auxiliares. Ao extrair novamente o PDF ou editar os CSVs curriculares, recalcule a criticidade antes de executar os métodos.

## Calibrar e avaliar

Fixe o mesmo recorte curricular, calendário e dados de turmas para os métodos que serão comparados. `--periodos` aceita `1 2 3` ou `1-2-3`. Quando omitido, inclui todos os períodos com componentes agendáveis. As opções `--dias`, `--horas`, `--turmas`, `--encontros` e `--pesos` mantêm sua semântica. Os componentes agendados de uma nova matriz exigem créditos positivos e pares. `--encontros` permite ajustar a quantidade de encontros dentro das hipóteses de duração e disponibilidade do modelo.

```bash
python heuristics/lookahead.py --dados "$dados" --fase calibration \
  --periodos 1-2-3-4-5 --k 7 --N 10 --selecao custo
```

O exemplo gera `experiments/calibration/g014_202301/heuristic_h2/metrics.csv` e uma pasta como `runs/P1-2-3-4-5_h2_k7_n10_custo_<data>/`. Para a avaliação, use os parâmetros escolhidos na calibração. Neste exemplo, os mesmos valores aparecem apenas para ilustrar a interface.

```bash
instancia=(--dados "$dados" --fase evaluation)
periodos=(--periodos 1-2-3-4-5)

python modeling/formulation_2/optimization.py "${instancia[@]}" "${periodos[@]}" \
  --solver gurobi --threads 1 --tempo 300 --gurobi-param Seed=1 \
  --formulacao agregada --horarios-reduzidos --fortalecer-capacidade \
  --fortalecer-subconjuntos --max-cortes-subconjuntos 10 --cortes-lider --quebrar-simetria

python -m heuristics.greedy "${instancia[@]}" "${periodos[@]}"
python -m heuristics.lookahead "${instancia[@]}" "${periodos[@]}" \
  --k 7 --candidatos 10 --selecao custo
```

Use em `GRADE` a pasta de execução exibida por H1 ou H2. Repasse os ajustes de calendário, turmas, encontros, pesos e exclusões usados na construção. Busca local e validação recuperam os períodos da grade.

```bash
GRADE=experiments/evaluation/benchmark/g014_202301/heuristic_h2/runs/ID_DA_EXECUCAO
python -m heuristics.local_search "$GRADE" "${instancia[@]}" --estrategia combinada --tempo 30
python -m experiments.validate_fixed_schedule "$GRADE" "${instancia[@]}"
# A validação também aceita a pasta final exibida pela busca local.
python -m experiments.consolidate_results --fase evaluation
```

Os resultados seguem `<raiz>/<curso-base>/<metodo>/`. As raízes padrão da calibração e da avaliação são `experiments/calibration/` e `experiments/evaluation/benchmark/`, respectivamente. Cada execução de construção, busca ou otimização tem um `instancia.json` com a matriz, os períodos, os componentes, o calendário, os encontros, as turmas, a criticidade estrutural, as sobrescritas de pesos e os parâmetros do método. A avaliação continua registrada como fase `evaluation` nos metadados. A validação guarda o resultado vinculado à grade e à identidade da instância em `validation/<metodo>/resultado.csv`.

O consolidador grava `analysis/consolidated_metrics.csv` dentro da raiz selecionada. Ele associa os limites e incumbentes da F2 à mesma instância. O tempo total exato soma construção e resolução. Com uma saída personalizada, informe `--raiz` apontando para o diretório que contém as matrizes. Para consolidar um cenário de sensibilidade, use `--fase evaluation --raiz experiments/evaluation/sensitivity/<cenario>`. As referências automáticas da busca local usam os históricos no caminho padrão da fase e da matriz. Para tabelas e figuras históricas, siga os comandos do [guia de desenvolvimento](development/README.md).

Os caminhos da síntese e do registro de acompanhamento apontam para a localização atual das execuções. Os logs brutos do Gurobi preservam o caminho registrado pelo solver no momento da execução.
