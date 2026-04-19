# Modelos 31 A 40

<a id="model-31-threat_escalation_model"></a>
## Model 31: threat_escalation_model

- Metadados: `label=Threat Escalation`, `category=Realtime`, `mode=classification`, `nível atual=MVP proxy`.
- Objetivo: medir escalada recente de ameaça.
- Entradas principais: `recent_focus_count`, `focus_on_target`, `focus_corners`.
- Fórmula atual:

```text
score = clamp(28 + recent_focus_count*6 + on_target*7 + corners*2.5)
trend = choose_trend(score)
```

- Saída esperada: score `0..100` de escalada de ameaça.
- O que faz hoje: identifica combinação de repetição de incidentes e pressão de finalização.
- O que deve fazer: medir aceleração temporal da ameaça, não só seu nível absoluto.
- Limitações e evolução: ainda não usa decaimento temporal contínuo.

<a id="model-32-narrative_feature_builder"></a>
## Model 32: narrative_feature_builder

- Metadados: `label=Narrative Feature Builder`, `category=LLM`, `mode=rule-based`, `nível atual=MVP proxy`.
- Objetivo: indicar se já existe densidade suficiente de fatos para geração narrativa.
- Entradas principais: `len(incidents)`, `completeness`.
- Fórmula atual:

```text
score = clamp(30 + incident_count*1.6 + completeness*40)
```

- Saída esperada: score `0..100` de prontidão narrativa.
- O que faz hoje: mede riqueza do contexto e volume factual disponível.
- O que deve fazer: produzir pacote estruturado para LLM com fatos, contexto, incerteza e tese principal.
- Limitações e evolução: hoje só gera score; a montagem semântica ainda está espalhada nos agents.

<a id="model-33-agent_confidence_model"></a>
## Model 33: agent_confidence_model

- Metadados: `label=Agent Confidence`, `category=LLM`, `mode=classification`, `nível atual=MVP híbrido`.
- Objetivo: resumir a robustez do snapshot para consumo dos agents.
- Entradas principais: `completeness`.
- Fórmula atual:

```text
score = clamp(20 + completeness*65)
confidence = completeness
```

- Saída esperada: score `0..100` e confidence global do pipeline.
- O que faz hoje: centraliza qualidade do feed, lineup, baseline e incidents.
- O que deve fazer: incluir incerteza do modelo, drift de dados, ausência de 360 e confiabilidade por fonte.
- Limitações e evolução: ainda não diferencia falta crítica de dado estrutural e falta leve de detalhe.

<a id="model-34-realtime_alert_priority_model"></a>
## Model 34: realtime_alert_priority_model

- Metadados: `label=Realtime Alert Priority`, `category=Realtime`, `mode=ranking`, `nível atual=MVP híbrido`.
- Objetivo: ordenar urgência de disparo de alerta ao vivo.
- Entradas principais: `minute`, `score_diff`, `build_alert_seed(state)`.
- Fórmula atual:

```text
alert_seed = dangerous_attacks*0.02 + on_target*0.6 + max(0, momentum_delta)*0.05
score = clamp(20 + max(0, minute - 65)*0.5 + abs(score_diff)*3 + alert_seed*18)
status = hot se score >= 78; watch se score >= 60; senao ok
```

- Saída esperada: score `0..100`, `status` e priorização operacional.
- O que faz hoje: combina contexto tardio do jogo, placar e ameaça ofensiva.
- O que deve fazer: ranquear alertas por criticidade, novidade, relevância editorial e confiança.
- Limitações e evolução: ainda não incorpora preferência de produto, tipo de usuário ou canal.

<a id="model-35-player_behavior_profile_model"></a>
## Model 35: player_behavior_profile_model

- Metadados: `label=Player Behavior Profile`, `category=Behavior`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: resumir traço comportamental do ator foco no recorte atual.
- Entradas principais: `focus_cards`, `recent_named_players`, `fouls`.
- Fórmula atual:

```text
score = clamp(40 + cards*8 + recent_named_players_count*4 + fouls*1.5)
confidence = completeness*(0.72 se houver nomes recentes senao 0.3)
```

- Saída esperada: score `0..100` e fallback quando não há visibilidade individual.
- O que faz hoje: interpreta disciplina e recorrência textual como sinais comportamentais.
- O que deve fazer: detectar confiança, impulsividade, persistência após erro, jogo físico e autocontrole.
- Limitações e evolução: depende de um feed textual muito raso para comportamento de jogador.

<a id="model-36-territorial_control_proxy"></a>
## Model 36: territorial_control_proxy

- Metadados: `label=Territorial Control Proxy`, `category=Spatial`, `mode=rule-based`, `nível atual=MVP híbrido`.
- Objetivo: medir controle territorial do time foco.
- Entradas principais: `focus_possession`, `attack_share`.
- Fórmula atual:

```text
score = clamp(26 + possession*0.45 + attack_share*28)
trend = choose_trend(score)
```

- Saída esperada: score `0..100` e trend territorial.
- O que faz hoje: usa posse e volume relativo de pressão ofensiva.
- O que deve fazer: medir field tilt, ações no último terço, altura de recuperação e ocupação do campo.
- Limitações e evolução: ainda não usa coordenadas nem mapa por zona.

<a id="model-37-space_occupation_score"></a>
## Model 37: space_occupation_score

- Metadados: `label=Space Occupation Score`, `category=Spatial`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: medir quão bem o time foco ocupa zonas úteis.
- Entradas principais: `focus_dangerous_attacks`, `focus_possession`.
- Fórmula atual:

```text
score = clamp(35 + dangerous_attacks*0.35 + possession*0.22)
confidence = completeness*0.44
```

- Saída esperada: score `0..100` e fallback explícito de ausência de 360.
- O que faz hoje: usa intensidade ofensiva e posse como aproximação de ocupação espacial.
- O que deve fazer: usar freeze frame e 360 para medir largura, profundidade, spacing e superioridade zonal.
- Limitações e evolução: sem coordenadas dos jogadores, a interpretação espacial ainda é apenas nominal.

<a id="model-38-shot_pressure_context_model"></a>
## Model 38: shot_pressure_context_model

- Metadados: `label=Shot Pressure Context`, `category=Spatial`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: estimar pressão contextual de finalização.
- Entradas principais: `shots_blocked`, `opponent_cards`.
- Fórmula atual:

```text
score = clamp(40 + shots_blocked*4 - opponent_cards*2)
confidence = completeness*0.48
```

- Saída esperada: score `0..100` e fallback de ausência de freeze frame.
- O que faz hoje: usa bloqueios como indicativo de congestionamento defensivo e cartões do rival como redução de agressividade defensiva.
- O que deve fazer: medir distância do defensor mais próximo, linhas de bloqueio, visibilidade do goleiro e espaço livre.
- Limitações e evolução: sem freeze frame, é apenas um proxy contextual.

<a id="model-39-counterpress_recovery_model"></a>
## Model 39: counterpress_recovery_model

- Metadados: `label=Counterpress Recovery`, `category=Pressure`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: estimar capacidade de recuperar rápido após perder a bola.
- Entradas principais: `avg_ball_recoveries`, `avg_pressures`, `opponent.ball_safe`.
- Fórmula atual:

```text
score = clamp(38 + avg_ball_recoveries*3 + avg_pressures*1.2 - opponent_ball_safe*0.04)
confidence = completeness*0.58
```

- Saída esperada: score `0..100` e fallback por ausência de cadeia de posse evento a evento.
- O que faz hoje: combina baseline de recuperação, baseline de pressão e segurança de posse do rival.
- O que deve fazer: medir recuperações em até `N` segundos após turnover e em que zona aconteceram.
- Limitações e evolução: no modo leve, os termos de baseline costumam entrar zerados.

<a id="model-40-second_ball_rebound_model"></a>
## Model 40: second_ball_rebound_model

- Metadados: `label=Second Ball Rebound`, `category=Transition`, `mode=classification`, `nível atual=MVP proxy`.
- Objetivo: estimar probabilidade de o time foco ganhar ou aproveitar a segunda bola.
- Entradas principais: `shots_blocked`, `corners`, `off_target`.
- Fórmula atual:

```text
score = clamp(34 + shots_blocked*5 + corners*3 + off_target*2)
confidence = completeness*0.56
```

- Saída esperada: score `0..100` para contexto de rebote e bola viva.
- O que faz hoje: infere segunda bola a partir de finalizações bloqueadas, corners e volume de tentativas imprecisas.
- O que deve fazer: capturar rebote real após defesa, bloqueio ou disputa aérea e modelar quem recolhe a sobra.
- Limitações e evolução: sem sequência granular, o rebote ainda é apenas uma hipótese estatística.
