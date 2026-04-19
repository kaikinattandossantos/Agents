# Modelos Realtime

Esta pasta documenta os 40 modelos analíticos exibidos na página `/live` e retornados por `GET /api/live/matches/{event_id}`.

Fonte de verdade da implementação atual:

- `[app/services/live_analysis.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py)`
- `[app/repositories/live.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/repositories/live.py)`
- `[app/schemas/live.py](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/schemas/live.py)`

Escopo desta documentação:

- fluxo completo da requisição realtime até a montagem dos cards
- auditoria operacional do estado real do runtime
- catálogo dos agents e de como eles leem os cards
- sinais compartilhados e fórmulas base
- regra matemática atual de cada modelo
- entradas esperadas, saídas, fallback, limitações e direção de evolução

Leitura recomendada:

1. [Fluxo end-to-end](./flow.md)
2. [Auditoria operacional do runtime](./runtime-audit.md)
3. [Catálogo dos agents](./agents.md)
4. [Sinais compartilhados e semântica do score](./shared-signals.md)
5. [Deep dive de ML do Model 01](./player-baseline-engine-ml.md)
6. [Deep dive de ML do Model 02](./player-form-index-ml.md)
7. [Deep dive de ML do Model 03](./match-state-adjuster-ml.md)
8. [Modelos 01 a 10](./models-01-10.md)
9. [Modelos 11 a 20](./models-11-20.md)
10. [Modelos 21 a 30](./models-21-30.md)
11. [Modelos 31 a 40](./models-31-40.md)

## Deep dives

- [Model 01: `player_baseline_engine` como teacher model e fundação de ML](./player-baseline-engine-ml.md)
- [Model 02: `player_form_index` como índice treinável de forma recente](./player-form-index-ml.md)
- [Model 03: `match_state_adjuster` como classificador contextual do estado do jogo](./match-state-adjuster-ml.md)

Status de implementação ML no runtime (27/03/2026):

- Modelos 01 a 10 já têm caminho de treino com artefatos locais e fallback para regra.
- Modelos 02 e 03 seguem com pipeline supervisionado dedicado.
- Modelos 01 e 04 a 10 usam booster tabular de distillation do teacher como baseline operacional v1.
- Modelos 24 e 30 já têm pipeline supervisionado por label natural no codigo.
- O uso efetivo de 24 e 30 em modo ML depende da presenca local dos bundles `.pkl`.
- A pagina `/live` tambem expõe `10` agents deterministas e uma camada separada de narrativa via `gpt-5.4`.

## Diretriz de evolução

Meta do projeto:

- todo modelo deve migrar para uma versão `ML-trained`
- a engine rule-based atual deve permanecer apenas como:
  - `teacher model`
  - fallback operacional
  - guardrail de confiança

Sequência recomendada por modelo:

1. documentar a regra real
2. identificar features e labels
3. gerar snapshots históricos
4. treinar um baseline supervisionado
5. comparar `teacher_score` vs `ml_score`
6. promover o modelo treinado para produção com fallback do teacher

## Convenções

- A numeração segue exatamente a ordem de `MODEL_DEFINITIONS` e a ordem mostrada no frontend.
- Todo modelo retorna o contrato `ModelCardRead`:
  - `name`: id interno estável
  - `label`: nome amigável no card
  - `category`: família analítica
  - `mode`: tipo técnico declarado
  - `score`: valor entre `0` e `100`
  - `confidence`: valor entre `0.05` e `1.00`
  - `status`: `ok`, `watch`, `risk` ou `hot`
  - `trend`: `up`, `steady` ou `down`
  - `summary`: frase curta pronta para UI e agents
  - `signals`: até 4 sinais de suporte
  - `fallback`: explicação quando faltam dados mais ricos

## Semântica de maturidade

- `MVP proxy`: heurística direta com dados live e pesos fixos.
- `MVP híbrido`: combina live com baseline local leve ou lineup.
- `Pronto para upgrade`: já tem responsabilidade bem definida e pode ser trocado depois por modelo treinado batch + online.

## Observacao importante

A implementacao atual nao e um conjunto homogêneo de modelos supervisionados promovidos por threshold. Ela e uma stack hibrida de baixa latencia que mistura:

- bundles treinados ja integrados
- heuristicas e proxies realtime
- fallback de seguranca
- narrativa editorial persistida em banco

Isso e intencional nesta fase porque:

- o feed live da BetsAPI não entrega a granularidade completa do StatsBomb evento a evento
- o baseline local foi reduzido para modo realtime leve
- só o `player_baseline_engine` já reativou baseline individual local; os demais modelos individuais ainda dependem majoritariamente do modo leve

Na pratica, alguns campos de baseline citados nos modelos hoje entram como `0.0` porque o repositório local leve ainda nao os materializa em runtime. Isso esta explicitado em cada bloco.

Para o estado operacional consolidado da stack, leia [runtime-audit.md](./runtime-audit.md).

## Índice dos 40 modelos

- [Model 01: player_baseline_engine](./models-01-10.md#model-01-player_baseline_engine)
- [Model 02: player_form_index](./models-01-10.md#model-02-player_form_index)
- [Model 03: match_state_adjuster](./models-01-10.md#model-03-match_state_adjuster)
- [Model 04: next_action_predictor](./models-01-10.md#model-04-next_action_predictor)
- [Model 05: next_zone_predictor](./models-01-10.md#model-05-next_zone_predictor)
- [Model 06: possession_value_engine](./models-01-10.md#model-06-possession_value_engine)
- [Model 07: chance_creation_model](./models-01-10.md#model-07-chance_creation_model)
- [Model 08: shot_outcome_model](./models-01-10.md#model-08-shot_outcome_model)
- [Model 09: finishing_oe_model](./models-01-10.md#model-09-finishing_oe_model)
- [Model 10: goalkeeper_shotstop_model](./models-01-10.md#model-10-goalkeeper_shotstop_model)
- [Model 11: press_effectiveness_model](./models-11-20.md#model-11-press_effectiveness_model)
- [Model 12: transition_attack_model](./models-11-20.md#model-12-transition_attack_model)
- [Model 13: transition_defense_model](./models-11-20.md#model-13-transition_defense_model)
- [Model 14: defensive_disruption_score](./models-11-20.md#model-14-defensive_disruption_score)
- [Model 15: team_style_classifier](./models-11-20.md#model-15-team_style_classifier)
- [Model 16: formation_effectiveness_model](./models-11-20.md#model-16-formation_effectiveness_model)
- [Model 17: tactical_shift_impact_model](./models-11-20.md#model-17-tactical_shift_impact_model)
- [Model 18: role_suitability_model](./models-11-20.md#model-18-role_suitability_model)
- [Model 19: pair_synergy_model](./models-11-20.md#model-19-pair_synergy_model)
- [Model 20: passing_network_influence](./models-11-20.md#model-20-passing_network_influence)
- [Model 21: matchup_advantage_model](./models-21-30.md#model-21-matchup_advantage_model)
- [Model 22: momentum_shift_model](./models-21-30.md#model-22-momentum_shift_model)
- [Model 23: fatigue_proxy_model](./models-21-30.md#model-23-fatigue_proxy_model)
- [Model 24: card_risk_model](./models-21-30.md#model-24-card_risk_model)
- [Model 25: substitution_impact_model](./models-21-30.md#model-25-substitution_impact_model)
- [Model 26: sequence_pattern_miner](./models-21-30.md#model-26-sequence_pattern_miner)
- [Model 27: performance_anomaly_detector](./models-21-30.md#model-27-performance_anomaly_detector)
- [Model 28: clutch_performance_model](./models-21-30.md#model-28-clutch_performance_model)
- [Model 29: player_involvement_forecast](./models-21-30.md#model-29-player_involvement_forecast)
- [Model 30: next_dangerous_event_model](./models-21-30.md#model-30-next_dangerous_event_model)
- [Model 31: threat_escalation_model](./models-31-40.md#model-31-threat_escalation_model)
- [Model 32: narrative_feature_builder](./models-31-40.md#model-32-narrative_feature_builder)
- [Model 33: agent_confidence_model](./models-31-40.md#model-33-agent_confidence_model)
- [Model 34: realtime_alert_priority_model](./models-31-40.md#model-34-realtime_alert_priority_model)
- [Model 35: player_behavior_profile_model](./models-31-40.md#model-35-player_behavior_profile_model)
- [Model 36: territorial_control_proxy](./models-31-40.md#model-36-territorial_control_proxy)
- [Model 37: space_occupation_score](./models-31-40.md#model-37-space_occupation_score)
- [Model 38: shot_pressure_context_model](./models-31-40.md#model-38-shot_pressure_context_model)
- [Model 39: counterpress_recovery_model](./models-31-40.md#model-39-counterpress_recovery_model)
- [Model 40: second_ball_rebound_model](./models-31-40.md#model-40-second_ball_rebound_model)
