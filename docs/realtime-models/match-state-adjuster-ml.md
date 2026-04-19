# Match State Adjuster: Deep Dive De ML

Este documento estrutura o `match_state_adjuster` como o terceiro modelo a migrar para uma versão `ML-trained`.

Fontes de verdade do comportamento atual:

- regra e fallback do runtime: [app/services/live_analysis.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py)
- módulo de treino e inferência: [app/ml/match_state_adjuster.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/ml/match_state_adjuster.py)
- script de export: [scripts/export_match_state_adjuster_dataset.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/export_match_state_adjuster_dataset.py)
- script de treino: [scripts/train_match_state_adjuster.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/train_match_state_adjuster.py)
- documentação resumida do modelo: [models-01-10.md](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/models-01-10.md#model-03-match_state_adjuster)

## 0. Estado atual implementado

O `match_state_adjuster` agora já tem a primeira fundação operacional de ML:

- builder de features live compatíveis com o `state snapshot`
- builder de eventos históricos por partida e por time
- geração de snapshots temporais a partir do histórico do StatsBomb
- `teacher_score` herdado da lógica especialista anterior
- target supervisionado categórico de resultado final do ponto de vista do time
- treino baseline com `HistGradientBoostingClassifier`
- persistência do artefato treinado
- consumo do artefato no runtime live quando ele existir

Em produção realtime isso funciona assim:

- se `artifacts/match_state_adjuster_model.pkl` existir, o card usa o classificador treinado
- se o artefato não existir, o runtime continua com a regra heurística antiga

## 1. O que o engine atual realmente faz

A regra original era:

```text
score = clamp(50 + score_diff*10 + (90 - minute)*0.12)
```

Essa fórmula era útil como proxy visual, mas misturava dois conceitos:

- vantagem atual de placar
- tempo restante de jogo

Ela não capturava:

- mandante versus visitante
- superioridade recente por volume ofensivo
- xG recente
- diferença de chutes no alvo
- expulsões
- distribuição do ritmo recente entre os times

Conclusão: o modelo antigo era um score linear de contexto, não um ajustador de estado de jogo robusto.

## 2. Framing correto para ML

O framing recomendado é:

`estimar a distribuição de resultado condicional dado o estado corrente da partida`

Classes do alvo:

- `0 = derrota` do ponto de vista do time foco
- `1 = empate`
- `2 = vitória`

O card final continua sendo um `score 0..100`, mas ele passa a ser derivado de probabilidades:

```text
match_state_score = 100*P(vitória) + 50*P(empate) + 0*P(derrota)
```

Essa escolha preserva a semântica de produto do card e torna o modelo calibrável.

## 3. Estados latentes implícitos

O modelo tenta representar estes estados latentes:

- `game_control_state`
- `scoreboard_leverage_state`
- `late_game_protection_state`
- `territorial_pressure_state`
- `manpower_advantage_state`

Esses estados não aparecem nomeados no código, mas são as variáveis latentes que o classificador tenta aproximar.

## 4. O que é estrutural e o que é aprendível

### Estrutural

- definição do time foco `home` ou `away`
- normalização do placar do ponto de vista do time foco
- contrato do score em `0..100`
- fallback para a regra antiga quando não houver artefato
- política mínima de confiança baseada em `completeness`

### Aprendível

- peso real de `score_diff` em diferentes minutos
- não linearidade entre vantagem de placar e tempo restante
- quanto o domínio recente de xG altera a leitura do placar
- efeito de cartão vermelho sobre a probabilidade final
- diferença de comportamento entre mandante e visitante
- interações entre pressão ofensiva recente e proteção de vantagem

## 5. Teacher model inicial

O `teacher_match_state_score` atual é:

```text
score =
  50
  + score_diff*16
  + xg_gap*9
  + (attack_share - 0.5)*28
  + red_card_diff*7
  + time_pressure*8
```

Esse teacher é melhor do que a regra antiga porque já inclui:

- placar
- xG recente
- share de ataques perigosos
- vantagem numérica
- pressão do relógio

Mas ele ainda é uma política fixa. O modelo treinado existe para aprender as interações reais entre esses sinais.

## 6. Estrutura do dataset

Unidade de observação:

```text
(match_id, team_id, snapshot_second)
```

Cada snapshot representa o estado da partida do ponto de vista de um dos dois times em um instante do jogo.

O builder histórico atual gera snapshots dos dois lados da mesma partida. Isso é importante porque:

- dobra a amostra útil sem inventar dado sintético
- força o modelo a aprender simetria contextual
- permite usar o mesmo evento como observação para os dois lados do placar

## 7. Features atuais

Features live e de treino na versão atual:

- `minute`
- `score_diff`
- `is_home`
- `xg_gap`
- `attack_share`
- `shots_on_target_gap`
- `dangerous_attack_gap`
- `possession_share`
- `red_card_diff`
- `focus_live_goals`
- `opponent_live_goals`
- `time_pressure`
- `completeness`

Origem conceitual das features:

- placar corrente e lado do mando: estado do jogo
- janelas recentes de eventos: pressão ofensiva e posse
- cartões vermelhos: vantagem estrutural
- completude: qualidade do snapshot

## 8. Label supervisionado

O label usado hoje é o resultado final do match do ponto de vista do time:

```text
2 se o time venceu
1 se empatou
0 se perdeu
```

Vantagens:

- fácil de definir
- temporalmente consistente
- útil para contextualização de todos os outros modelos

Limitações:

- não mede diretamente qualidade do estado atual
- pode herdar ruído de eventos futuros muito distantes do snapshot

Evolução recomendada:

- adicionar labels auxiliares por horizonte:
  - `hold_lead_15m`
  - `avoid_concession_10m`
  - `score_next_goal`
  - `result_from_minute_70_onward`

## 9. Melhor abordagem de modelagem

### Etapa 1 recomendada

- `HistGradientBoostingClassifier`

Motivo:

- forte para dados tabulares com relações não lineares
- suporta fronteiras de decisão mais realistas do que a regra linear
- rápido para inferência realtime
- simples de operar localmente

### Etapa 2 recomendada

- ensemble entre classificador tabular e modelo temporal leve

Possíveis escolhas:

- `LightGBM`
- `XGBoost`
- `Temporal Convolutional Network`

Uso futuro:

- codificar a sequência curta dos últimos `N` eventos
- combinar com o snapshot tabular agregado

## 10. Pipeline de treino

Tabela lógica sugerida:

```text
match_state_adjuster_snapshots
(
  match_id,
  team_id,
  snapshot_second,
  features...,
  teacher_score,
  teacher_confidence,
  result_class
)
```

Etapas:

1. carregar eventos históricos das partidas
2. ordenar por tempo e índice do evento
3. gerar snapshots dos dois lados para cada partida
4. calcular features de janela
5. gerar `teacher_score`
6. treinar o classificador
7. salvar artefato e métricas

Comandos atuais:

```bash
python3 scripts/export_match_state_adjuster_dataset.py
python3 scripts/train_match_state_adjuster.py
```

Saídas:

- `artifacts/match_state_adjuster_dataset.jsonl`
- `artifacts/match_state_adjuster_model.pkl`
- `artifacts/match_state_adjuster_model.metrics.json`

## 11. Métricas recomendadas

Métricas já implementadas:

- `accuracy`
- `teacher_accuracy`
- `log_loss`

Métricas recomendadas para a próxima fase:

- `balanced_accuracy`
- `Brier score` por classe agregada
- calibração por faixa de minuto
- ganho sobre o teacher em cenários:
  - vitória curta antes dos 30'
  - empate com forte xG gap
  - vantagem com cartão vermelho contrário

## 12. Estratégia de produção

Versão recomendada de coexistência:

- `teacher_score`: permanece como guardrail
- `ml_score`: score principal quando houver artefato
- `fallback_rule_score`: usado apenas se o bundle não estiver presente

Política operacional:

- bundle ausente: usar regra antiga
- bundle presente: usar probabilidades do classificador
- baixa completude: reduzir confiança, não o score

## 13. Próximos upgrades

Prioridade de evolução:

1. persistir snapshots em tabela própria, não só em JSONL
2. adicionar janela de `1m`, `5m` e `10m`
3. separar ataque posicional de transição
4. usar `competition_stage`, `is_home` e baseline de força do adversário
5. treinar modelos condicionais por fase do jogo

## 14. Leitura de produto

No produto, o `match_state_adjuster` não deve ser interpretado como “quem está melhor jogando” apenas.

Ele deve responder:

- quão favorável está o estado da partida para o time foco agora
- quão sustentado esse estado parece pelo placar e pelo contexto recente
- quanto os outros modelos devem ser moderados por esse contexto

Esse papel faz dele um modelo estrutural. Por isso a migração para `ML-trained` é importante cedo no pipeline.
