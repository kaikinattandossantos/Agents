# Auditoria Operacional Realtime

Data de corte desta auditoria: `2026-03-27`.

Objetivo: registrar o estado real do runtime de `/live` com base no codigo, nos testes e nos artefatos locais presentes em `artifacts/`.

## Resumo executivo

- O runtime expoe `40` model cards unicos em ordem fixa.
- O runtime expoe `10` agents deterministas de leitura e orquestracao.
- A tela `/live` hoje combina:
  - scorecards dos modelos
  - agents derivados dos cards
  - narrativa por IA via `gpt-5.4`
  - historico narrado via SQLite
- O workspace local tinha artefatos treinados para os modelos `01..10` no inicio desta auditoria.
- Os caminhos supervisionados de `card_risk_model` e `next_dangerous_event_model` ja existem no codigo, mas dependem da presenca local de bundle para sair do fallback heuristico.

## O que foi verificado

Verificacoes executadas nesta auditoria:

1. Inventario de `MODEL_DEFINITIONS` em `app/services/live_analysis.py`.
2. Montagem sintetica do pipeline com fallback forcado:
   - `40` cards gerados
   - `10` agents gerados
   - nomes unicos em ambos os conjuntos
3. Presenca de artefatos `.pkl` e `.metrics.json` em `artifacts/`.
4. Suite de testes do repositorio.

Comandos usados:

```bash
.venv/bin/python -m unittest tests.test_live_analysis_inventory
.venv/bin/python -m unittest discover -s tests
```

## Status por grupo de modelos

### Grupo A: bundles locais presentes

- `01 player_baseline_engine`
- `02 player_form_index`
- `03 match_state_adjuster`
- `04 next_action_predictor`
- `05 next_zone_predictor`
- `06 possession_value_engine`
- `07 chance_creation_model`
- `08 shot_outcome_model`
- `09 finishing_oe_model`
- `10 goalkeeper_shotstop_model`

Leitura correta do estado atual:

- `02` e `03` usam pipelines supervisionados dedicados.
- `01` e `04..10` usam booster tabular com distillation do teacher.
- Todos continuam com fallback para a regra original quando o bundle nao existe.

### Grupo B: caminho supervisionado ja implementado no codigo

- `24 card_risk_model`
- `30 next_dangerous_event_model`

Estado atual:

- o runtime ja chama `load_horizon_card_model_bundle(...)`
- a inferencia supervisionada so entra quando o arquivo local existir
- sem bundle, o sistema cai para a formula heuristica do proprio card

### Grupo C: heuristico ou hibrido, sem trainer operacional ainda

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

## Metricas locais relevantes

Resumo dos artefatos presentes no workspace no momento da auditoria:

### Modelos com bundle local

- `player_baseline_engine`
  - `trained_at`: `2026-03-26T18:14:21Z`
  - `mae_teacher=0.1116`
  - `rmse_teacher=0.2382`
  - `row_count=3504`
- `player_form_index`
  - `trained_at`: `2026-03-26T18:14:55Z`
  - `mae=8.1511`
  - `teacher_mae=64.4678`
  - `row_count=10436`
- `match_state_adjuster`
  - `trained_at`: `2026-03-26T18:15:09Z`
  - `accuracy=0.4465`
  - `teacher_accuracy=0.5036`
  - `log_loss=3.8842`
  - `row_count=3504`
- `next_action_predictor`
  - `trained_at`: `2026-03-26T18:15:22Z`
  - `mae_teacher=0.1452`
- `next_zone_predictor`
  - `trained_at`: `2026-03-26T18:15:35Z`
  - `mae_teacher=0.2134`
- `possession_value_engine`
  - `trained_at`: `2026-03-26T18:15:48Z`
  - `mae_teacher=0.4069`
- `chance_creation_model`
  - `trained_at`: `2026-03-26T18:16:01Z`
  - `mae_teacher=0.4823`
- `shot_outcome_model`
  - `trained_at`: `2026-03-26T18:16:14Z`
  - `mae_teacher=0.4134`
- `finishing_oe_model`
  - `trained_at`: `2026-03-26T18:16:27Z`
  - `mae_teacher=0.1496`
- `goalkeeper_shotstop_model`
  - `trained_at`: `2026-03-26T18:16:39Z`
  - `mae_teacher=0.4013`

## Findings

### Finding 1: `match_state_adjuster` esta operacional, mas a metrica salva nao supera o teacher

No bundle local atual:

- `accuracy=0.4465`
- `teacher_accuracy=0.5036`

Implicacao:

- o modelo esta "ligado" no runtime quando o bundle existe
- porem, pelo proprio criterio documentado de promocao, ele ainda nao demonstra superioridade ao teacher nesta validacao

Leitura pragmatica:

- o pipeline esta funcional
- a promocao automatica ainda nao esta protegida por threshold de metricas

### Finding 2: `card_risk_model` e `next_dangerous_event_model` ja estao integrados, mas dependem do estado local dos artefatos

Implicacao:

- no codigo, os dois modelos ja aceitam bundles supervisionados
- no runtime real, a decisao entre ML e heuristica depende da existencia dos `.pkl`

## Agents: estado operacional

Os `10` agents sao todos montados em `build_agent_outputs(...)`.

Importante:

- eles nao sao sub-agents de execucao
- eles nao fazem chamada separada para LLM
- eles sao camadas deterministas de resumo sobre `model_cards`, `alerts` e `history_payload`

Lista atual:

1. `orchestrator_agent`
2. `match_state_agent`
3. `feature_interpretation_agent`
4. `narrador_agent`
5. `comentarista_estatistico_agent`
6. `comentarista_comportamental_agent`
7. `tactical_analyst_agent`
8. `realtime_alert_agent`
9. `context_retrieval_agent`
10. `confidence_safety_agent`

Detalhamento completo em [agents.md](./agents.md).

## Narrativa por IA

O fluxo de narrativa esta separado dos agents.

Estado atual:

- o snapshot de `/api/live/matches/{event_id}` e enriquecido por `LiveNarrationService`
- a chamada externa usa `gpt-5.4`
- o retorno e salvo em SQLite
- existe rota de historico dedicada:
  - `GET /api/live/matches/{event_id}/history`

Isso significa que hoje existem duas camadas textuais distintas:

- `agent_outputs`: determinista, derivado dos cards
- `narrative_timeline` e `narrative_history`: texto editorial salvo em banco

## Recomendacao de governanca

Estado recomendado para seguir com seguranca:

1. manter `01..10` versionados com metricas e data de treino
2. revisar a promocao do `match_state_adjuster` por threshold de metrica
3. garantir bundle local para `24` e `30` quando a stack for implantada
4. priorizar a proxima onda supervisionada em `11`, `12`, `13`, `39` e `40`
