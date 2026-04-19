# Roadmap De Treino ML (Modelos 01-40)

Data de referencia deste roadmap: `2026-03-27`.

Este documento foi atualizado para refletir o estado real do codigo e dos artefatos do workspace.

## Resposta rapida

- Os modelos `01..10` ja possuem pipeline de export, treino, bundle `.pkl` e metricas `.metrics.json`.
- Os modelos `24` e `30` ja possuem pipeline supervisionado por label natural no codigo.
- Os modelos `11..23`, `25..29` e `31..40` ainda nao possuem trainer operacional no repositorio.
- O runtime usa fallback heuristico quando o bundle nao existe.

## Status operacional por faixa

### Modelos 01..10

Estado atual:

- `01 player_baseline_engine`: booster operacional com bundle local
- `02 player_form_index`: pipeline supervisionado dedicado com bundle local
- `03 match_state_adjuster`: pipeline supervisionado dedicado com bundle local
- `04..10`: booster de distillation do teacher com bundles locais

Scripts genericos disponiveis:

```bash
PYTHONPATH=. python3 scripts/export_card_model_dataset.py --model next_action_predictor
PYTHONPATH=. python3 scripts/train_card_model.py --model next_action_predictor
PYTHONPATH=. python3 scripts/train_models_01_10.py
```

Wrappers especificos disponiveis:

- `scripts/train_player_baseline_engine.py`
- `scripts/train_player_form_index.py`
- `scripts/train_match_state_adjuster.py`
- `scripts/train_next_action_predictor.py`
- `scripts/train_next_zone_predictor.py`
- `scripts/train_possession_value_engine.py`
- `scripts/train_chance_creation_model.py`
- `scripts/train_shot_outcome_model.py`
- `scripts/train_finishing_oe_model.py`
- `scripts/train_goalkeeper_shotstop_model.py`

### Modelos 24 e 30

Estado atual:

- `24 card_risk_model`: classificador supervisionado de horizonte curto com label natural
- `30 next_dangerous_event_model`: classificador supervisionado de horizonte curto com label natural

Scripts disponiveis:

```bash
PYTHONPATH=. python3 scripts/export_horizon_card_model_dataset.py --model card_risk_model
PYTHONPATH=. python3 scripts/train_horizon_card_model.py --model card_risk_model

PYTHONPATH=. python3 scripts/export_horizon_card_model_dataset.py --model next_dangerous_event_model
PYTHONPATH=. python3 scripts/train_horizon_card_model.py --model next_dangerous_event_model
```

Wrappers especificos:

- `scripts/export_card_risk_model_dataset.py`
- `scripts/train_card_risk_model.py`
- `scripts/export_next_dangerous_event_model_dataset.py`
- `scripts/train_next_dangerous_event_model.py`

### Modelos ainda sem trainer operacional

- `11 press_effectiveness_model`
- `12 transition_attack_model`
- `13 transition_defense_model`
- `14 defensive_disruption_score`
- `15 team_style_classifier`
- `16 formation_effectiveness_model`
- `17 tactical_shift_impact_model`
- `18 role_suitability_model`
- `19 pair_synergy_model`
- `20 passing_network_influence`
- `21 matchup_advantage_model`
- `22 momentum_shift_model`
- `23 fatigue_proxy_model`
- `25 substitution_impact_model`
- `26 sequence_pattern_miner`
- `27 performance_anomaly_detector`
- `28 clutch_performance_model`
- `29 player_involvement_forecast`
- `31 threat_escalation_model`
- `32 narrative_feature_builder`
- `33 agent_confidence_model`
- `34 realtime_alert_priority_model`
- `35 player_behavior_profile_model`
- `36 territorial_control_proxy`
- `37 space_occupation_score`
- `38 shot_pressure_context_model`
- `39 counterpress_recovery_model`
- `40 second_ball_rebound_model`

## Algoritmos hoje em uso

- `player_form_index`: `HistGradientBoostingRegressor(max_iter=250)`
- `match_state_adjuster`: `HistGradientBoostingClassifier(max_iter=250)`
- `01` e `04..10`: `HistGradientBoostingRegressor(max_iter=250)` no booster tabular
- `24` e `30`: `HistGradientBoostingClassifier(max_iter=250)` no horizonte curto

## Criterio correto de promocao

Promocao nao deve ser confundida com "bundle existe".

Para considerar um modelo realmente promovido:

1. o bundle precisa existir
2. a metrica principal precisa ser melhor que a baseline teacher
3. a latencia precisa caber no budget realtime
4. o fallback precisa continuar funcional

## Achado importante desta data

O `match_state_adjuster` esta operacionalmente integrado, mas o arquivo de metricas local mostra:

- `accuracy=0.4465`
- `teacher_accuracy=0.5036`

Isso significa:

- o pipeline esta funcionando
- o bundle existe
- mas a promocao por criterio de qualidade ainda merece revisao

## Prioridade recomendada da proxima onda

### Onda B: pressao e transicao

Ordem sugerida:

1. `press_effectiveness_model`
2. `transition_attack_model`
3. `transition_defense_model`
4. `counterpress_recovery_model`
5. `second_ball_rebound_model`

### Onda C: confianca e priorizacao

Ordem sugerida:

1. `realtime_alert_priority_model`
2. `agent_confidence_model`
3. `momentum_shift_model`
4. `substitution_impact_model`

## Padrao unico para novos trainers

Todo novo modelo deve seguir este template:

1. `export_*_dataset.py`
2. `train_*_model.py`
3. `app/ml/*.py` com:
   - `feature_order`
   - bundle versionado
   - inferencia live com fallback
4. artefato `.pkl`
5. artefato `.metrics.json`
6. integracao explicita no `build_model_card`

## Proxima melhoria de plataforma

Itens de plataforma que ja fazem sentido agora:

1. gating de promocao por metrica antes de carregar bundle em producao
2. comando unico de treino por grupo
3. relatorio consolidado `teacher vs ml`
4. versionamento de dataset e split temporal por temporada
