# Sinais Compartilhados E Semântica

Este documento centraliza os insumos, transformações e convenções usados por vários modelos ao mesmo tempo.

## Fontes brutas do feed live

O runtime usa principalmente estes campos da BetsAPI:

- placar: `ss`
- relógio: `timer.tm`
- estatísticas por lado:
  - `possession_rt`
  - `attacks`
  - `dangerous_attacks`
  - `goalattempts`
  - `on_target`
  - `off_target`
  - `shots_blocked`
  - `corners`
  - `yellowcards`
  - `redcards`
  - `substitutions`
  - `fouls`
  - `saves`
  - `ball_safe`
  - `penalties`
- incidents textuais de `event_view.events`
- lineup e formação de `event_lineup`
- histórico resumido de `event_history`

## Fontes locais do StatsBomb

### `TeamBaseline`

Campos previstos:

- `avg_goals_for`
- `avg_goals_against`
- `avg_shots_for`
- `avg_shots_against`
- `avg_xg_for`
- `avg_xg_against`
- `avg_progressive_actions`
- `avg_pressures`
- `avg_ball_recoveries`
- `avg_cards`
- `avg_substitutions`
- `win_rate`

Estado real atual do modo realtime leve:

- preenchidos: `avg_goals_for`, `avg_goals_against`, `win_rate`, `match_sample`
- não preenchidos neste runtime: `avg_shots_for`, `avg_xg_for`, `avg_progressive_actions`, `avg_pressures`, `avg_ball_recoveries`, `avg_cards`, `avg_substitutions`

Consequência:

- qualquer fórmula que use esses campos hoje tende a operar como se o termo de baseline fosse `0.0`
- o nome do modelo continua válido, mas a implementação ainda é uma proxy de produção inicial

### `PlayerBaseline`

O lookup individual está desativado no runtime leve. Hoje o objeto volta vazio com nota explicando a decisão de latência. Isso afeta:

- `player_baseline_engine`
- `player_form_index`
- `role_suitability_model`
- `player_involvement_forecast`
- `player_behavior_profile_model`

## Variáveis derivadas mais reutilizadas

`focus_cards`

```text
yellowcards + redcards*2.5
```

`attack_share`

```text
focus_attack_intensity / (focus_attack_intensity + opponent_attack_intensity)
```

`xg_gap`

```text
focus_live_xg_proxy - opponent_live_xg_proxy
```

`recent_focus_count`

```text
contagem de incidents recentes cujo team_name == focus_team_name
```

`recent_named_players`

```text
lista de player_name identificados em incidents recentes
```

## Funções utilitárias

`safe_num(value)`

- converte em `float`
- retorna `0.0` se o valor não existir ou vier inválido

`safe_share(numerator, denominator)`

- retorna `0.0` se o denominador for `<= 0`
- evita divisão por zero

`bounded_score(raw_value)`

- aplica `min(max(raw_value, 0), 100)`
- todos os scores finais passam por aqui

`choose_trend(score)`

- `up` se `score >= 67`
- `down` se `score <= 40`
- `steady` caso contrário

## Confiança

A confiança nasce de `completeness` e é reduzida por modelo quando faltam dados:

- falta de lineup reduz modelos táticos
- falta de player matchado reduz modelos individuais
- falta de 360 ou freeze frame reduz modelos espaciais
- falta de baseline detalhado reduz modelos híbridos

O backend aplica um piso final:

```text
confidence = round(max(0.05, min(confidence, 1.0)), 2)
```

## Status

Semântica atual:

- `ok`: estado normal
- `watch`: atenção moderada
- `risk`: risco alto
- `hot`: urgência alta para alertas

Nem todo modelo usa status especial. Quando não há regra específica, o valor fica `ok`.

## Resumo do contrato de saída

Todo modelo devolve:

- `score`: intensidade ou probabilidade proxy
- `confidence`: robustez do sinal
- `trend`: direção qualitativa
- `summary`: frase executiva
- `signals`: até 4 evidências curtas
- `fallback`: explicação textual da degradação do modelo

## Relação com os agents

Os agents não recalculam fórmula. Eles:

- leem `model_cards`
- sintetizam 1 ou 2 frases
- reaproveitam `alerts`, `summary` e `signals`

Por isso, a qualidade narrativa depende diretamente da qualidade dos 40 scorecards.
