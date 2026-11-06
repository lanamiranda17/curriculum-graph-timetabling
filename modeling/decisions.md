# Decisões de Modelagem

## 1. Escopo do problema

O trabalho tem como objetivo **minimizar os conflitos de horários entre disciplinas obrigatórias de diferentes períodos curriculares**, priorizando a redução dos conflitos que envolvem disciplinas de maior criticidade estrutural.

Serão mantidos os períodos recomendados definidos na matriz curricular 2023/01 de Ciência da Computação da UFLA. A otimização atuará exclusivamente sobre a distribuição dos horários das disciplinas.

Considera-se que todas as disciplinas obrigatórias são ofertadas a cada semestre letivo.

## 2. Restrições e critérios de otimização

- **Restrições rígidas:** disciplinas obrigatórias pertencentes ao mesmo período curricular não poderão apresentar conflitos de horários.
- **Restrições flexíveis:** conflitos entre disciplinas de períodos diferentes serão permitidos, mas penalizados na função objetivo conforme a criticidade curricular.
- **Relações curriculares:** serão considerados os pré-requisitos fortes e mínimos na análise de criticidade. Os correquisitos permanecerão armazenados na base de dados, mas fora do escopo inicial.

## 3. Representação dos horários

A grade será representada por intervalos discretos, sem necessidade de associar inicialmente os blocos a salas ou professores.

**Hipóteses iniciais de horários:**

- Dias disponíveis: segunda a sexta-feira.
- Turnos considerados: manhã e tarde, excluindo o período noturno.
- Duração de cada encontro: duas aulas consecutivas de 50 minutos, totalizando 100 minutos.
- Horários permitidos para início dos encontros:
  - Manhã: 7h, 8h, 9h e 10h.
  - Tarde: 13h, 14h, 15h, 16h e 17h.
- Não serão permitidas aulas durante o intervalo entre 12h e 13h.
- Disciplinas com múltiplos encontros semanais deverão distribuí-los em dias diferentes.
- Encontros que apresentem sobreposição parcial de horários serão considerados conflitantes.

Os horários considerados foram definidos preliminarmente com base na experiência acadêmica da autora, adquirida ao longo do curso de Ciência da Computação da UFLA, por meio das disciplinas obrigatórias já cursadas ou em andamento. Essas hipóteses serão revisadas após a obtenção de dados oficiais sobre os horários de oferta da universidade.

## 4. Limitações e aplicação

O modelo não considerará inicialmente disponibilidade de professores, salas, conflitos com disciplinas de outros cursos ou restrições operacionais de infraestrutura.

A solução representará uma **proposta otimizada de distribuição de horários sob as hipóteses adotadas**, e não uma grade diretamente implementável pela universidade.

Sua aplicação prática dependerá da integração com mecanismos adicionais de gerenciamento de recursos acadêmicos.

## 5. Validação e trabalhos futuros

Pretende-se comparar os resultados do modelo com grades reais de semestres anteriores, avaliando a quantidade de conflitos e suas penalizações por criticidade.

Possíveis extensões incluem a consideração de correquisitos, turmas noturnas, disponibilidade de professores e salas, além de informações sobre estudantes com pendências curriculares.

**Estado:** decisões preliminares, sujeitas a ajustes durante a formulação matemática e a validação dos dados.