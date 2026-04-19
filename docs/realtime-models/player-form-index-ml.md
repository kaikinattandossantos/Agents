# Player Form Index: Deep Dive De ML

Este documento estrutura o `player_form_index` como o próximo modelo a migrar para uma versão `ML-trained`.

Fontes de verdade do comportamento atual:

- regra do modelo: [`app/services/live_analysis.py#L410`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L410)
- seleção do jogador foco no snapshot: [`app/services/live_analysis.py#L296`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L296)
- contexto do player baseline já reativado: [`app/repositories/live.py#L109`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/repositories/live.py#L109)
- módulo de treino e inferência: [`app/ml/player_form_index.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/ml/player_form_index.py)
- script de export: [`scripts/export_player_form_index_dataset.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/export_player_form_index_dataset.py)
- script de treino: [`scripts/train_player_form_index.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/train_player_form_index.py)

## 0. Estado atual implementado

O `player_form_index` agora já tem a primeira fundação operacional de ML:

- builder de features live compatíveis com produção
- builder de snapshots históricos por jogador
- target supervisionado `future_form_score`
- teacher score herdado da regra atual
- treino baseline com `HistGradientBoostingRegressor`
- persistência do artefato treinado
- consumo do artefato no runtime live quando ele existir

O que isso significa na prática:

- sem artefato treinado, o runtime continua usando a regra original
- com artefato treinado, o card do `player_form_index` já passa a usar o modelo treinado

## 1. O que o engine atual realmente faz

A regra atual é:

```text
score = clamp(48 + xg_gap*22 + recent_focus_count*4)
confidence = completeness*(0.62 se houver focus_player senao 0.38)
```

Leitura real:

- `xg_gap` é um proxy coletivo do momento ofensivo do time
- `recent_focus_count` mede frequência recente de incidentes do time foco
- a presença de `focus_player` só altera confiança, não altera a função do score

Conclusão: hoje o `player_form_index` não mede forma individual de verdade. Ele é um índice coletivo de forma recente do time, com verniz de contexto individual.

## 2. Framing correto para ML

O framing recomendado é:

`prever forma recente individual do jogador acima do seu baseline contextual`

Isso deve capturar duas dimensões:

1. intensidade recente
2. sustentabilidade dessa intensidade nos próximos minutos

## 3. Estados latentes implícitos

O modelo atual sugere alguns estados latentes:

- `cold`
- `warming_up`
- `active`
- `hot`
- `overperforming`
- `regressing`

Esses estados não aparecem no código, mas são o que o produto realmente quer comunicar quando mostra “form index”.

## 4. O que é estrutural e o que é aprendível

### Estrutural

- resolução do jogador foco
- política de confiança mínima
- clamp do score `0..100`
- fallback quando não há dado individual suficiente

### Aprendível

- velocidade de entrada em boa fase
- persistência da forma nos próximos minutos
- influência de pressão, turnovers, progressão e shot involvement
- diferenças por posição e por estado do jogo
- relação não linear entre forma recente e contexto coletivo

## 5. Teacher model inicial

Mesmo sendo fraco como modelo individual, o engine atual é útil como teacher de estágio 0:

- ele marca momentos de alta coletiva que costumam coincidir com janelas de forma positiva
- ele ajuda a rotular snapshots iniciais para bootstrap

Teacher labels:

- `teacher_form_score`
- `teacher_form_confidence`
- `teacher_form_available_flag`

Mas ele não deve ser o target final. O target final precisa ser outcome futuro individual.

## 6. Definição de labels

### Label principal

```text
player_form_delta_5m
= future_player_impact_5m - rolling_player_baseline_contextual
```

### Componentes recomendados de `future_player_impact_5m`

- progressive actions futuras
- shot involvement futuro
- xg/xa proxy futuro
- box entries futuras
- under-pressure actions bem-sucedidas

### Labels auxiliares

- `above_form_baseline_flag`
- `future_player_involvement_share_5m`
- `future_progressive_actions_5m`
- `future_shot_involvement_flag_5m`

## 7. Features recomendadas

### Diretamente herdadas da regra atual

- `teacher_xg_gap`
- `teacher_recent_focus_count`
- `teacher_completeness`
- `teacher_focus_player_present_flag`

### Features individuais obrigatórias

- `player_events_last_2m`
- `player_events_last_5m`
- `player_progressive_actions_last_5m`
- `player_shots_last_5m`
- `player_xg_last_5m`
- `player_xa_proxy_last_5m`
- `player_turnovers_last_5m`
- `player_under_pressure_success_rate_last_5m`
- `player_touch_share_last_5m`

### Features de baseline

- `player_progressive_actions_p90`
- `player_shot_involvement_p90`
- `player_xg_p90`
- `player_xa_proxy_p90`
- `player_pressure_rate_p90`
- `player_turnover_rate_p90`

### Contexto do time e do jogo

- `team_xg_rate_5m`
- `team_field_tilt_5m`
- `team_possession_share_5m`
- `score_diff`
- `minute`
- `is_home`
- `red_card_state`

## 8. Melhor abordagem de modelagem

### Etapa 1 recomendada

- `LightGBM` ou `XGBoost` tabular

Motivo:

- boa tolerância a missingness
- ótimo para janelas agregadas
- explicável
- rápido para inferência realtime

### Etapa 2 recomendada

- encoder temporal leve, preferencialmente `TCN`

Uso:

- codificar a sequência dos últimos `N` eventos do jogador
- alimentar esse embedding no booster tabular

## 9. Pipeline de treino

Tabela sugerida:

```text
player_form_index_snapshots
(
  match_id,
  player_id,
  snapshot_ts,
  event_index,
  feature_windows...,
  teacher_form_score,
  teacher_form_confidence,
  future_targets...
)
```

Etapas:

1. gerar snapshots por `match_id, player_id, t`
2. calcular janelas `2m`, `5m`, `10m`
3. calcular baseline contextual do jogador
4. gerar labels futuros
5. treinar booster
6. calibrar score final

Comandos atuais:

```bash
python3 scripts/export_player_form_index_dataset.py
python3 scripts/train_player_form_index.py
```

## 10. Métricas

Para regressão:

- `MAE`
- `RMSE`
- `Spearman`

Para classificação auxiliar:

- `ROC-AUC`
- `PR-AUC`
- `Brier score`

Para produto:

- ranking gain nas janelas onde o jogador realmente vira protagonista
- ganho sobre o teacher em top-decile recall

## 11. Estratégia de produção

Versão recomendada:

- `teacher_form_score`: continua existindo
- `ml_form_score`: vira score principal quando houver dado suficiente
- `blended_form_score`: usado na transição

Regra operacional:

- baixa completude: teacher ou blend
- completude boa + jogador resolvido: ML principal

Estado atual do runtime:

- se `artifacts/player_form_index_model.pkl` existir, o card usa `ml_form_score`
- se o artefato não existir, o card volta para a regra original

## 12. Próximo passo técnico

Para o `player_form_index` virar modelo treinado de verdade, o próximo bloco de implementação deve ser:

1. snapshot builder por jogador
2. janelas temporais de features individuais
3. geração de labels futuros de impacto
4. baseline supervisionado com `LightGBM/XGBoost`

Em resumo: o `player_form_index` deve deixar de ser “xg gap do time + incidentes recentes” e virar um preditor real da forma recente do jogador acima do seu baseline contextual.
