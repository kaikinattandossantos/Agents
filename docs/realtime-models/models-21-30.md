# Modelos 21 A 30

<a id="model-21-matchup_advantage_model"></a>
## Model 21: matchup_advantage_model

- Metadados: `label=Matchup Advantage`, `category=Context`, `mode=hybrid`, `nível atual=MVP híbrido`.
- Objetivo: combinar baseline pré-jogo e desempenho live para medir vantagem contextual.
- Entradas principais: `focus_baseline.win_rate`, `opponent_baseline.win_rate`, `xg_gap`, `score_diff`.
- Fórmula atual:

```text
baseline_gap = focus_win_rate - opponent_win_rate
score = clamp(50 + baseline_gap*30 + xg_gap*18 + score_diff*8)
```

- Saída esperada: score `0..100` de vantagem de matchup.
- O que faz hoje: mistura win rate local leve com o estado live do jogo.
- O que deve fazer: combinar força relativa, mando, matchup de estilos, ausências e histórico parecido.
- Limitações e evolução: baseline local ainda é raso e não inclui métricas de evento.

<a id="model-22-momentum_shift_model"></a>
## Model 22: momentum_shift_model

- Metadados: `label=Momentum Shift`, `category=Realtime`, `mode=hybrid`, `nível atual=MVP híbrido`.
- Objetivo: detectar virada de ímpeto em favor do time foco.
- Entradas principais: `momentum_delta`.
- Fórmula atual:

```text
score = clamp(50 + momentum_delta)
trend = choose_trend(score)
```

- Saída esperada: score `0..100`, trend da direção do momentum.
- O que faz hoje: condensa pressão ofensiva, posse e ênfase recente de incidentes.
- O que deve fazer: rastrear inflexões de contexto com memória curta, decaimento temporal e validação contra eventos perigosos.
- Limitações e evolução: ainda não usa janela deslizante diferenciada por tipo de evento.

<a id="model-23-fatigue_proxy_model"></a>
## Model 23: fatigue_proxy_model

- Metadados: `label=Fatigue Proxy`, `category=Behavior`, `mode=rule-based`, `nível atual=MVP proxy`.
- Objetivo: sinalizar desgaste provável do time foco.
- Entradas principais: `minute`, `focus_cards`, `focus_subs`.
- Fórmula atual:

```text
score = clamp(22 + minute*0.55 + cards*4 - substitutions*3)
status = watch se score >= 68 senao ok
```

- Saída esperada: score `0..100` e status de atenção.
- O que faz hoje: usa avanço do relógio, carga disciplinar e reposição por substituições como proxy de fadiga.
- O que deve fazer: estimar queda de intensidade por posição, sequência de jogos e perfil físico do time.
- Limitações e evolução: não mede distância, aceleração nem volume real de sprints.

<a id="model-24-card_risk_model"></a>
## Model 24: card_risk_model

- Metadados: `label=Card Risk`, `category=Discipline`, `mode=classification`, `nível atual=MVP híbrido com caminho supervisionado`.
- Objetivo: estimar risco disciplinar no instante atual.
- Entradas principais: `focus_cards`, `fouls`, `minute`.
- Fórmula fallback atual:

```text
score = clamp(20 + cards*14 + fouls*1.2 + minute*0.18)
status = risk se score >= 72; watch se score >= 58; senao ok
```

- Caminho ML atual:

```text
load_horizon_card_model_bundle("card_risk_model")
score_live_horizon_card_model_with_bundle(...)
```

- Saída esperada: score `0..100`, `status` disciplinar e uso direto em alertas.
- O que faz hoje: usa bundle supervisionado quando existir; sem bundle, usa histórico instantâneo de faltas e cartões.
- O que deve fazer: estimar próximo cartão, expulsão e escalada disciplinar por jogador ou setor.
- Limitações e evolução: sem árbitro contextual, estilo adversário e perfil individual, o risco ainda é genérico; a entrada em modo ML depende do bundle local estar presente.

<a id="model-25-substitution_impact_model"></a>
## Model 25: substitution_impact_model

- Metadados: `label=Substitution Impact`, `category=Tactical`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: medir se as substituições elevaram o rendimento do time foco.
- Entradas principais: `focus_subs`, `momentum_delta`.
- Fórmula atual:

```text
score = clamp(40 + substitutions*7 + max(0, momentum_delta)*0.4)
confidence = completeness*(0.82 se houve substituicao senao 0.4)
```

- Saída esperada: score `0..100` e fallback quando o banco ainda não entrou.
- O que faz hoje: dá peso forte à simples ocorrência de substituição e ao momentum positivo subsequente.
- O que deve fazer: medir impacto líquido antes/depois por jogador que entrou, função e estado do jogo.
- Limitações e evolução: sem identidade do substituto e sem janela causal, o score ainda é frágil.

<a id="model-26-sequence_pattern_miner"></a>
## Model 26: sequence_pattern_miner

- Metadados: `label=Sequence Pattern Miner`, `category=Sequence`, `mode=sequence`, `nível atual=MVP proxy`.
- Objetivo: reconhecer padrões curtos no feed recente.
- Entradas principais: `recent_focus_count`, `focus_corners`, textos de `recent_incidents`.
- Fórmula atual:

```text
score = clamp(46 + recent_focus_count*5 + corners*2)
signal = classify_sequence_pattern(recent_incidents)
```

- Saída esperada: score `0..100` e um sinal qualitativo como `cluster de bola parada`, `sequencia disciplinar`, `janela de finalizacao`.
- O que faz hoje: faz pattern mining textual simples por palavras-chave.
- O que deve fazer: minerar sequências de eventos estruturados com suporte, confiança e impacto.
- Limitações e evolução: ainda depende de texto livre da BetsAPI.

<a id="model-27-performance_anomaly_detector"></a>
## Model 27: performance_anomaly_detector

- Metadados: `label=Performance Anomaly Detector`, `category=Monitoring`, `mode=anomaly`, `nível atual=MVP híbrido`.
- Objetivo: detectar desempenho fora do padrão recente.
- Entradas principais: `focus_on_target`, `focus_off_target`, `baseline_shots`, `focus_live_xg_proxy`, `baseline_xg`.
- Fórmula atual:

```text
anomaly_gap = (on_target + off_target) - baseline_shots
score = clamp(50 + anomaly_gap*6 + (live_xg_proxy - baseline_xg)*14)
```

- Saída esperada: score `0..100` de anomalia ofensiva.
- O que faz hoje: compara o snapshot atual com baseline leve, mas os campos detalhados do baseline costumam ser `0.0`.
- O que deve fazer: detectar desvios robustos por time, jogador ou fase usando séries temporais e z-score robusto.
- Limitações e evolução: sem baseline de shots/xG realmente preenchido, a anomalia ainda é muito dependente do live.

<a id="model-28-clutch_performance_model"></a>
## Model 28: clutch_performance_model

- Metadados: `label=Clutch Performance`, `category=Context`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: medir performance sob pressão competitiva e temporal.
- Entradas principais: `score_diff`, `minute`, `attack_share`.
- Fórmula atual:

```text
closeness = 1.0 se abs(score_diff) <= 1 senao 0.3
score = clamp(35 + closeness*25 + max(0, minute - 70)*0.5 + attack_share*20)
```

- Saída esperada: score `0..100` de atuação em contexto apertado.
- O que faz hoje: valoriza finais de jogo equilibrados com iniciativa ofensiva.
- O que deve fazer: medir execução em cenários clutch por jogador e equipe, incluindo mata-mata e game state.
- Limitações e evolução: falta contexto de competição e histórico clutch real.

<a id="model-29-player_involvement_forecast"></a>
## Model 29: player_involvement_forecast

- Metadados: `label=Player Involvement Forecast`, `category=Player`, `mode=forecast`, `nível atual=MVP proxy`.
- Objetivo: prever aumento de participação do ator mais citado.
- Entradas principais: `recent_named_players`, `focus_on_target`, presença de `focus_player`.
- Fórmula atual:

```text
score = clamp(42 + recent_named_players_count*6 + on_target*2)
confidence = completeness*(0.78 se houver focus_player senao 0.34)
```

- Saída esperada: score `0..100`, fallback quando o feed individual não é suficiente.
- O que faz hoje: usa menções textuais no feed e ritmo ofensivo do time.
- O que deve fazer: prever participação futura por jogador considerando papel, formação, fadiga e matchups.
- Limitações e evolução: hoje a identidade do jogador destaque é instável.

<a id="model-30-next_dangerous_event_model"></a>
## Model 30: next_dangerous_event_model

- Metadados: `label=Next Dangerous Event`, `category=Realtime`, `mode=classification`, `nível atual=MVP híbrido com caminho supervisionado`.
- Objetivo: estimar risco de o próximo evento relevante ser perigoso para o adversário.
- Entradas principais: `focus_live_xg_proxy`, `momentum_delta`, `focus_dangerous_attacks`.
- Fórmula fallback atual:

```text
score = clamp(30 + live_xg_proxy*24 + momentum_delta*0.45 + dangerous_attacks*0.3)
trend = choose_trend(score)
```

- Caminho ML atual:

```text
load_horizon_card_model_bundle("next_dangerous_event_model")
score_live_horizon_card_model_with_bundle(...)
```

- Saída esperada: score `0..100`, trend e gatilho direto de alerta quando `>= 74`.
- O que faz hoje: é um dos modelos centrais da página; usa bundle supervisionado quando existir e cai para a heurística quando o bundle está ausente.
- O que deve fazer: prever ocorrência de finalização, grande chance, escanteio ou box entry no curtíssimo prazo.
- Limitações e evolução: ainda não modela sequência por posse nem tempo até o próximo evento; o estado real do workspace depende da presença do artefato local.
