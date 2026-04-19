# Player Baseline Engine: Deep Dive De ML

Este documento faz engenharia reversa conceitual do `player_baseline_engine` e o transforma em uma fundação treinável de machine learning.

Fontes de verdade do comportamento atual:

- regra do modelo: [`app/services/live_analysis.py#L392`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L392)
- seleção do jogador foco no snapshot: [`app/services/live_analysis.py#L296`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L296)
- baseline individual local: [`app/repositories/live.py#L109`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/repositories/live.py#L109)
- documentação resumida do modelo: [`docs/realtime-models/models-01-10.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/models-01-10.md#model-01-player_baseline_engine)

## 0. Estado atual implementado

O `player_baseline_engine` deixou de ser apenas um proxy coletivo.

O que já foi implementado no runtime:

- resolução local do jogador por similaridade de nome
- baseline individual real calculado sobre eventos históricos locais
- escolha do jogador foco por menções recentes do time foco
- inclusão de penalização disciplinar leve via `avg_cards`

O que ainda falta para ele virar `ML-trained`:

- snapshot builder persistente
- dataset supervisionado
- teacher/student training loop
- inferência do modelo treinado em produção

## 1. Leitura correta do engine atual

O `player_baseline_engine` não é só um score. Ele já embute uma política especialista sobre três perguntas:

1. existe observabilidade individual suficiente para falar de um jogador específico?
2. o contexto coletivo do time indica protagonismo ofensivo?
3. quando existe um jogador confiável, ele está aparecendo acima do esperado?

Essa é a inteligência inicial do engine.

### Regra exata atual

Branch `player-aware`:

```text
score = clamp(
  50
  + focus_player_recent_mentions*5
  + focus_player.avg_progressive_actions*2
  + focus_on_target*4
  - focus_player.avg_cards*12
)
```

Branch `team-proxy`:

```text
score = clamp(45 + attack_share*18)
confidence = completeness*0.45
```

### Leitura conceitual da regra

- `focus_player_recent_mentions`: proxy de saliência recente do ator foco no feed.
- `avg_progressive_actions`: prior individual de progressão, ou seja, a expectativa histórica mínima do jogador.
- `avg_cards`: freio comportamental simples contra ativação “suja”.
- `focus_on_target`: evidência de materialização ofensiva do time no presente.
- `attack_share`: fallback de dominância coletiva quando o jogador não está observável.
- `focus_player and focus_player.match_sample`: gate estrutural de confiabilidade da identidade do jogador.
- `select_focus_player_profile(...)`: política de seleção do ator mais plausível do time foco.

## 2. O que o engine realmente representa

O nome `player_baseline_engine` sugere comparação com baseline individual. Na prática, ele representa um estado latente mais amplo:

`player_activation_above_context`

Isto é:

- quão ativado o jogador foco parece estar agora
- relativo ao seu baseline esperado
- modulado pela capacidade atual do time de transformar essa ativação em ameaça

### Estados latentes implícitos

O engine atual não nomeia estados, mas eles estão implícitos:

1. `observability_state`
   - `player_resolved`
   - `player_unresolved`

2. `player_salience_state`
   - baixo: poucas ou nenhuma menção recente
   - médio: recorrência moderada
   - alto: jogador aparece repetidamente no feed

3. `player_prior_quality_state`
   - baixo baseline de progressão
   - médio
   - alto

4. `team_conversion_context`
   - fraco: pouco chute no alvo
   - médio
   - forte

5. `collective_dominance_fallback`
   - quando não existe jogador confiável, o engine troca “comportamento individual” por “dominância coletiva”

### Interpretação sênior

O engine é, na verdade, um classificador/regressor de “ativação contextual do jogador”, mas implementado com:

- um gate de observabilidade
- uma mistura linear simples
- uma política de fallback conservadora

## 3. Inputs, estados, saídas e sinais intermediários

### 3.1 Inputs observáveis

Inputs diretos do código:

- `focus_player.match_sample`
- `focus_player.avg_progressive_actions`
- `focus_player.avg_xg`
- `focus_player.avg_cards`
- `focus_player_recent_mentions`
- `focus_on_target`
- `attack_share`
- `completeness`

Inputs indiretos de upstream:

- parsing textual de incidents
- resolução do jogador foco
- baseline local do jogador
- estatísticas live do time

### 3.2 Sinais intermediários

Esses sinais não viram campos explícitos no payload, mas governam a decisão:

- `player_observable = 1 if focus_player and focus_player.match_sample else 0`
- `player_salience = focus_player_recent_mentions`
- `player_prior_progression = focus_player.avg_progressive_actions or 0`
- `player_prior_discipline = focus_player.avg_cards or 0`
- `team_finishing_context = focus_on_target`
- `team_attack_context = attack_share`
- `reliability_penalty = 0.45 when unresolved`

### 3.3 Saídas

Saídas diretas:

- `score`
- `confidence`
- `signals`
- `fallback`

Saídas implícitas:

- ramo selecionado: `player-aware` ou `team-proxy`
- interpretação narrativa do estado do jogador
- aptidão para disparar leitura dos outros agentes

## 4. Regras estruturais versus padrões aprendíveis

### 4.1 O que é regra estrutural

Essas partes não deveriam ser delegadas totalmente ao modelo:

1. `entity resolution`
   - casar nome realtime com jogador local é problema de sistema, não target do modelo principal.

2. `gating de confiabilidade`
   - se a identidade do jogador não é confiável, o sistema precisa degradar com segurança.

3. `clamp de score`
   - manter score em `0..100` é contrato de sistema.

4. `confidence floor/ceiling`
   - o runtime precisa continuar tendo uma política explícita de confiança.

5. `fallback textual`
   - isso pertence à camada de apresentação e segurança.

### 4.2 O que é aprendível

Estas partes estão codificadas manualmente, mas deveriam ser absorvidas por ML:

- peso relativo entre saliência recente e baseline individual
- quanto o contexto coletivo deve amplificar leitura individual
- nonlinearidades entre participação, progressão e ameaça
- dependência do minuto do jogo, placar e fase da posse
- diferenças por posição, adversário, estado do jogo e estilo do time
- padrões temporais que o contador de menções não capta

## 5. Mapeamento para problema de machine learning

O melhor framing não é “reproduzir a fórmula”. O melhor framing é:

`prever intensidade de ativação do jogador acima do baseline contextual`

### Formulação recomendada

Problema principal:

- regressão contínua `0..100` ou `0..1`

Alvo principal recomendado:

```text
player_activation_target(t, H)
= future_player_impact(t, H) - expected_player_impact_given_context(t)
```

onde:

- `t` é o instante atual
- `H` é o horizonte futuro, por exemplo `5 minutos` ou `8 eventos do time`
- `future_player_impact` é uma combinação futura de envolvimento útil
- `expected_player_impact_given_context` é o baseline contextual do jogador

### Targets auxiliares úteis

1. `teacher_score`
   - score atual do engine

2. `teacher_branch`
   - `player-aware` vs `team-proxy`

3. `future_involvement_rate`
   - share de eventos do jogador no horizonte

4. `future_progressive_actions`
   - passes progressivos + carries progressivos

5. `future_shot_involvement`
   - participação em shot, key pass ou pre-assist

6. `above_baseline_flag`
   - classificação binária se o impacto futuro exceder o baseline contextual por um limiar

### Por que esse framing é superior

Se o modelo aprender só o `teacher_score`, ele imita a regra, mas não supera a regra.

Se ele aprender:

- `teacher_score` como supervisão auxiliar
- e `future_player_impact_delta` como supervisão real

então ele começa fiel ao comportamento especialista e depois aprende generalizações reais.

## 6. Estratégia de teacher model

O engine atual deve ser tratado como:

- `teacher policy`
- `pseudo-ground-truth inicial`
- `prior de comportamento`

### Como usar o teacher

1. gerar snapshots históricos
2. rodar o `player_baseline_engine` nesses snapshots
3. salvar:
   - `teacher_score`
   - `teacher_branch`
   - `teacher_confidence`
4. treinar o student para:
   - imitar o teacher
   - prever outcome futuro real

### Loss recomendada

```text
L_total
= alpha * MSE(student_score, teacher_score)
+ beta  * BCE(student_branch, teacher_branch)
+ gamma * MSE(student_future_delta, true_future_delta)
+ delta * BCE(student_above_baseline, true_above_baseline_flag)
```

Essa formulação é distillation + supervised learning.

## 7. Como gerar dataset a partir da lógica existente

Existem duas fontes possíveis.

### 7.1 Fonte ideal de curto prazo

Logs do runtime live:

- payload BetsAPI bruto
- state snapshot consolidado
- score do engine
- id do jogador foco resolvido
- score futuro observado alguns minutos depois

Vantagem:

- máxima fidelidade ao ambiente real do engine

Desvantagem:

- provavelmente ainda não há histórico suficiente armazenado

### 7.2 Fonte mais realista agora

Backfill com StatsBomb Open Data simulando snapshots realtime.

#### Estratégia

Para cada partida:

1. ordenar eventos por `index` e `timestamp`
2. escolher snapshots em cada evento relevante ou a cada `30s/60s`
3. para cada snapshot `t`, escolher um candidato a jogador foco
4. construir features equivalentes ao runtime live
5. calcular `teacher_score`
6. calcular outcomes futuros no horizonte `H`

#### Como escolher o jogador foco em backfill

Opção recomendada:

- gerar uma linha por `match_id, t, player_id`
- não apenas um jogador “principal”
- deixar o modelo aprender distribuição de ativação por jogador

Isso é melhor do que replicar qualquer política fixa de seleção do runtime, mesmo agora que o jogador foco já é escolhido por menções do time.

## 8. Estrutura temporal recomendada

### Unidade de observação

A melhor unidade não é “partida inteira”. É:

`(match_id, player_id, t)`

### Janelas temporais

Recomendação prática:

- janela curta `W1 = últimos 2 minutos`
- janela média `W2 = últimos 5 minutos`
- janela longa `W3 = últimos 10 minutos`
- horizonte alvo `H = próximos 5 minutos` ou `próximos 8 eventos do time`

### Motivo

O engine atual mistura:

- memória curta de atividade recente
- baseline histórico do jogador
- contexto coletivo instantâneo

Logo, o dataset precisa refletir esses três horizontes.

## 9. Feature engineering

### 9.1 Features que vêm direto da lógica atual

- `teacher_recent_named_players_count`
- `teacher_focus_player_recent_mentions`
- `teacher_focus_on_target`
- `teacher_attack_share`
- `teacher_player_avg_progressive_actions`
- `teacher_player_avg_xg`
- `teacher_player_avg_cards`
- `teacher_player_match_sample`
- `teacher_completeness`
- `teacher_branch_available`

### 9.2 Features equivalentes melhores que a regra atual

#### Identidade e baseline do jogador

- `player_position_id`
- `player_role_cluster`
- `season_player_minutes`
- `season_progressive_actions_p90`
- `season_shot_involvement_p90`
- `season_xthreat_added_p90`
- `last_5_matches_progressive_actions_p90`
- `contextual_baseline_vs_game_state`

#### Saliência recente do jogador

- `player_event_count_last_2m`
- `player_event_count_last_5m`
- `player_touch_share_last_5m`
- `player_progressive_actions_last_5m`
- `player_shot_involvement_last_5m`
- `player_under_pressure_action_rate_last_5m`
- `player_turnover_rate_last_5m`

#### Contexto do time

- `team_shots_on_target_last_5m`
- `team_field_tilt_last_5m`
- `team_box_entries_last_5m`
- `team_xthreat_last_5m`
- `team_possession_share_last_5m`
- `team_score_diff`
- `team_is_home`

#### Contexto do jogo

- `minute`
- `period`
- `score_diff`
- `red_card_state`
- `substitution_count`
- `opponent_strength_proxy`
- `competition_stage`

#### Missingness e confiabilidade

- `player_entity_resolved_flag`
- `baseline_sample_size`
- `lineup_known_flag`
- `data_completeness`
- `recent_window_event_count`

### 9.3 Features sequenciais

Se houver modelo temporal:

- sequência dos últimos `N` eventos do jogador
- sequência dos últimos `N` eventos do time
- embeddings de tipo de evento
- coordenadas normalizadas
- flags de posse, pressão, progressão e finalização

## 10. Definição de labels

### Label principal recomendada

Regressão:

```text
future_player_impact_delta_5m
= standardized(
    w1*future_progressive_actions
  + w2*future_shot_involvement
  + w3*future_xthreat_added
  + w4*future_box_entry_involvement
  - expected_contextual_baseline
)
```

### Label binária complementar

```text
above_baseline_5m = 1 if future_player_impact_delta_5m > tau else 0
```

### Labels auxiliares do teacher

- `teacher_score_0_100`
- `teacher_branch_flag`
- `teacher_confidence`

### Labels auxiliares de utilidade

- `future_player_involvement_share_5m`
- `future_progressive_action_count_5m`
- `future_shot_involvement_flag_5m`

## 11. Melhor abordagem de modelagem

### Escolha recomendada

Primeira fundação real:

- `LightGBM` ou `XGBoost` para o modelo principal tabular
- com distillation do teacher + target real futuro

### Justificativa

O `player_baseline_engine` atual é dominado por:

- features tabulares agregadas
- missingness explícita
- interações não lineares simples, mas importantes
- necessidade de interpretabilidade
- baixa tolerância a latência

Esse contexto favorece gradient boosting antes de LSTM/GRU.

### Por que não começar por LSTM ou GRU

- o sistema ainda não tem pipeline maduro de snapshots sequenciais rotulados
- a maior parte do valor inicial está em bons agregados temporais, não em long-range memory
- tree boosting entrega um baseline forte, rápido, interpretável e fácil de calibrar

### Onde entra modelo temporal depois

Fase 2 recomendada:

- `TCN` ou `GRU` para codificar os últimos `N` eventos
- saída do encoder vira feature adicional para o booster

Escolha entre os dois:

- `TCN` tende a ser melhor primeira opção prática por treinamento mais estável e paralelo
- `GRU` é aceitável se o time já domina essa stack

### Papel de HMM

`HMM` não é o melhor preditor final aqui, mas pode ser útil offline para descobrir estados latentes:

- neutro
- crescente
- dominante
- desaparecendo

Esses estados podem virar feature de alto nível para o booster.

## 12. Pipeline de treino proposto

### Etapa 1. Snapshot builder

Gerar tabela base:

```text
player_baseline_snapshots
(
  match_id,
  player_id,
  event_index,
  snapshot_ts,
  all_features...,
  teacher_score,
  teacher_branch,
  teacher_confidence,
  future_targets...
)
```

### Etapa 2. Feature computation

- calcular janelas `2m`, `5m`, `10m`
- calcular baseline histórico do jogador
- calcular contexto do time e do jogo
- salvar flags de missingness

### Etapa 3. Label generation

- teacher labels a partir da engine
- real outcome labels a partir do futuro da sequência

### Etapa 4. Split temporal

- treino: temporadas antigas
- validação: temporada intermediária
- teste: temporada mais recente

### Etapa 5. Training

1. treinar `teacher imitation model`
2. treinar `outcome model`
3. treinar `hybrid multi-task student`

### Etapa 6. Calibration

- isotonic regression ou Platt scaling na saída binária
- calibração por bucket de posição e completude

### Etapa 7. Serving

No runtime:

1. engine calcula score legado
2. modelo calcula `ml_score`
3. regra de confiança escolhe:
   - usar `ml_score`
   - ou blend entre `engine_score` e `ml_score`
   - ou cair para regra pura quando faltarem dados críticos

## 13. Estratégia de validação

### Regras obrigatórias

- nada de random split ingênuo
- separar por tempo
- evitar vazamento entre snapshots da mesma partida
- avaliar também cenários de cold-start e missingness

### Protocolo recomendado

1. `rolling-origin evaluation`
2. `competition-season holdout`
3. `player cold-start bucket`
4. `missing data bucket`

### Buckets de validação importantes

- atacante, meia, lateral, zagueiro
- minuto `0-30`, `31-60`, `61-90+`
- vencendo, empatando, perdendo
- `player_resolved` vs `player_unresolved`
- alta vs baixa completude

## 14. Métricas recomendadas

### Teacher imitation

- `MAE` e `RMSE` do `teacher_score`
- `R²`
- `Spearman correlation`
- `branch accuracy`

### Outcome prediction

Se regressão:

- `MAE`
- `RMSE`
- `Spearman`
- `top-decile lift`

Se classificação:

- `ROC-AUC`
- `PR-AUC`
- `Brier score`
- `ECE` de calibração

### Métricas operacionais

- latência p95
- estabilidade por bucket
- degradação em missingness
- ganho sobre a regra em ranking de janelas realmente produtivas

## 15. Comparação entre engine e modelo treinado

### O que a regra faz bem

- é conservadora
- tem fallback seguro
- comunica incerteza
- é barata computacionalmente

### O que a regra faz mal

- depende de poucos sinais
- ignora não linearidades
- não aprende por posição ou contexto
- não aprende interações temporais reais
- confunde ausência de dado com ausência de comportamento

### O que o modelo treinado deve melhorar

- detectar ativação antes dela aparecer no chute no alvo
- diferenciar jogador realmente dominante de contexto apenas coletivo
- personalizar baseline por jogador, posição e estado do jogo
- manter ranking melhor de janelas futuras produtivas

## 16. Evolução recomendada do sistema

### Fase 1. Rule teacher + student tabular

- manter engine atual
- criar dataset de snapshots
- treinar LightGBM/XGBoost
- servir `engine_score`, `ml_score`, `blended_score`

### Fase 2. Híbrido operacional

- engine continua como fallback de segurança
- modelo vira fonte principal quando `entity_resolved_flag=1` e `completeness` é suficiente
- confidence vira composição entre completude + incerteza do modelo

### Fase 3. ML-first com restrições estruturais

- student passa a produzir o score principal
- regras estruturais ficam só para:
  - clamp
  - missing critical data
  - fallback
  - guardrails de confiança

### Fase 4. Sequence-enhanced

- adicionar encoder temporal
- incorporar sequência dos últimos eventos
- substituir `recent_named_players_count` por embedding temporal do comportamento

## 17. Conclusão técnica

O `player_baseline_engine` atual já é um mini-sistema especialista. Ele codifica:

- observabilidade do jogador
- prior individual
- ativação recente
- contexto coletivo de conversão
- fallback conservador

O caminho correto não é jogar essa lógica fora. O caminho correto é:

1. formalizar essa política como teacher
2. gerar snapshots temporais
3. treinar um student para imitar o teacher
4. adicionar target real de impacto futuro
5. manter as regras estruturais como guardrails

Em termos práticos, o melhor primeiro passo é um `LightGBM/XGBoost` multiobjetivo, treinado sobre snapshots temporais por `match_id, player_id, t`, com distillation do teacher e supervisão real de impacto futuro acima do baseline contextual.
