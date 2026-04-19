# Modelos 11 A 20

<a id="model-11-press_effectiveness_model"></a>
## Model 11: press_effectiveness_model

- Metadados: `label=Press Effectiveness`, `category=Pressure`, `mode=hybrid`, `nível atual=MVP híbrido`.
- Objetivo: medir eficiência da pressão do time foco.
- Entradas principais: `baseline_pressures`, `opponent.ball_safe`, `focus.ball_safe`, `attack_share`.
- Fórmula atual:

```text
score = clamp(
  44
  + baseline_pressures*0.8
  - (opponent_ball_safe - focus_ball_safe)*0.05
  + attack_share*16
)
```

- Saída esperada: score `0..100` de pressão eficaz.
- O que faz hoje: usa retenção de posse do oponente e volume ofensivo como proxy de pressão.
- O que deve fazer: medir pressão convertida em turnover, perda forçada, passe recuado ou ação quebrada.
- Limitações e evolução: `baseline_pressures` hoje costuma ser `0.0` no modo leve.

<a id="model-12-transition_attack_model"></a>
## Model 12: transition_attack_model

- Metadados: `label=Transition Attack`, `category=Transition`, `mode=classification`, `nível atual=MVP proxy`.
- Objetivo: estimar quão ameaçador é o ataque em transição.
- Entradas principais: `focus_dangerous_attacks`, `focus_attacks`, `focus_on_target`.
- Fórmula atual:

```text
directness = dangerous_attacks / max(1, attacks)
score = clamp(42 + directness*40 + on_target*4)
```

- Saída esperada: score `0..100` para transição ofensiva.
- O que faz hoje: trata relação entre ataques perigosos e ataques totais como índice de verticalidade.
- O que deve fazer: medir tempo até progressão, box entry e shot após recuperação.
- Limitações e evolução: precisa sequência temporal de eventos por posse.

<a id="model-13-transition_defense_model"></a>
## Model 13: transition_defense_model

- Metadados: `label=Transition Defense`, `category=Transition`, `mode=classification`, `nível atual=MVP proxy`.
- Objetivo: medir a capacidade do time foco de resistir à transição adversária.
- Entradas principais: `opponent_dangerous_attacks`, `opponent_attacks`, `opponent_on_target`.
- Fórmula atual:

```text
score = clamp(58 - (opponent_dangerous_attacks/max(1, opponent_attacks))*45 - opponent_on_target*4)
```

- Saída esperada: score `0..100`; quanto maior, melhor a contenção.
- O que faz hoje: penaliza a defesa quando o oponente transforma muitos ataques em ataques perigosos e chutes no alvo.
- O que deve fazer: medir vulnerabilidade após turnover, desorganização pós-perda e recuperação de bloco.
- Limitações e evolução: não distingue origem do contra-ataque nem zona da perda.

<a id="model-14-defensive_disruption_score"></a>
## Model 14: defensive_disruption_score

- Metadados: `label=Defensive Disruption`, `category=Defense`, `mode=rule-based`, `nível atual=MVP híbrido`.
- Objetivo: medir o quanto o time foco interrompe a progressão rival.
- Entradas principais: `focus_baseline.avg_ball_recoveries`, `opponent_dangerous_attacks`.
- Fórmula atual:

```text
score = clamp(46 + avg_ball_recoveries*2 - opponent_dangerous_attacks*0.35)
```

- Saída esperada: score `0..100` de ruptura defensiva.
- O que faz hoje: usa queda do volume ofensivo adversário como sinal indireto de disrupção.
- O que deve fazer: integrar interceptações, pressões vencedoras, duelos e recuperações por zona.
- Limitações e evolução: `avg_ball_recoveries` ainda não entra de fato no modo leve.

<a id="model-15-team_style_classifier"></a>
## Model 15: team_style_classifier

- Metadados: `label=Team Style Classifier`, `category=Style`, `mode=classification`, `nível atual=MVP híbrido`.
- Objetivo: classificar o estilo dominante do time foco no recorte atual.
- Entradas principais: `attack_share`, `focus_possession`, `focus_corners`, `opponent_corners`.
- Fórmula atual:

```text
style_score = attack_share*40 + (possession/100)*30 + (corners/max(1, corners + opponent_corners))*20
score = clamp(35 + style_score)
```

- Saída esperada: score `0..100` e `signals` com rótulo qualitativo de estilo.
- O que faz hoje: combina posse, domínio de corners e pressão ofensiva para chamar o estilo de `controle territorial`, `transicao vertical`, `bloco medio com escapes` ou `misto equilibrado`.
- O que deve fazer: classificar estilo por múltiplas fases do jogo com clustering ou classificador supervisionado.
- Limitações e evolução: ainda não usa shape, rede de passes nem altura média de recuperação.

<a id="model-16-formation_effectiveness_model"></a>
## Model 16: formation_effectiveness_model

- Metadados: `label=Formation Effectiveness`, `category=Tactical`, `mode=hybrid`, `nível atual=MVP híbrido`.
- Objetivo: estimar se a formação corrente está funcionando.
- Entradas principais: `lineup_focus.formation`, `attack_share`, `focus_subs`.
- Fórmula atual:

```text
score = clamp(45 + attack_share*26 + substitutions*1.5)
confidence = completeness*(0.8 se formacao conhecida senao 0.45)
```

- Saída esperada: score `0..100`, `signals` com a formação realtime, `fallback` quando lineup não existe.
- O que faz hoje: usa a formação apenas como contexto textual; o score em si depende mais do rendimento coletivo.
- O que deve fazer: comparar o comportamento ofensivo e defensivo atual com benchmarks da mesma estrutura tática.
- Limitações e evolução: precisa lineup confiável, mapa posicional e amostra histórica por formação.

<a id="model-17-tactical_shift_impact_model"></a>
## Model 17: tactical_shift_impact_model

- Metadados: `label=Tactical Shift Impact`, `category=Tactical`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: medir se uma mudança de banco alterou o fluxo do jogo.
- Entradas principais: `focus_subs`, `recent_focus_count`.
- Fórmula atual:

```text
score = clamp(38 + substitutions*6 + recent_focus_count*4)
confidence = completeness*(0.75 se houve substituicao senao 0.45)
```

- Saída esperada: score `0..100`, `fallback` quando ainda não houve substituição.
- O que faz hoje: interpreta substituição mais volume recente como indício de ajuste tático.
- O que deve fazer: comparar janelas antes/depois da troca, por formação, corredor e criação de vantagem.
- Limitações e evolução: não identifica quem saiu, quem entrou nem o papel tático alterado.

<a id="model-18-role_suitability_model"></a>
## Model 18: role_suitability_model

- Metadados: `label=Role Suitability`, `category=Tactical`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: avaliar se o ator de destaque está adequado à função.
- Entradas principais: `focus_player.avg_progressive_actions`.
- Fórmula atual:

```text
score = clamp(48 + avg_progressive_actions*3)
confidence = completeness*(0.82 se houver focus_player senao 0.35)
```

- Saída esperada: score `0..100`, fallback quando não existe jogador matchado.
- O que faz hoje: quase sempre devolve leitura neutra por falta do baseline individual.
- O que deve fazer: comparar ações do jogador com o perfil esperado da função atual, não só da posição nominal.
- Limitações e evolução: depende de lookup individual, role tagging e histórico por contexto tático.

<a id="model-19-pair_synergy_model"></a>
## Model 19: pair_synergy_model

- Metadados: `label=Pair Synergy`, `category=Network`, `mode=hybrid`, `nível atual=MVP proxy`.
- Objetivo: estimar coesão entre pares relevantes da equipe.
- Entradas principais: tamanho de `startinglineup`, `recent_focus_count`.
- Fórmula atual:

```text
lineup_count = len(startinglineup)
score = clamp(42 + lineup_count*0.7 + recent_focus_count*3)
confidence = completeness*0.55
```

- Saída esperada: score `0..100` e fallback explicando ausência de grafo de passes realtime.
- O que faz hoje: usa estabilidade da escalação e presença recente no feed como aproximação de sinergia.
- O que deve fazer: modelar pares A-B por frequência, direção e valor das conexões.
- Limitações e evolução: sem rede real de passes, é apenas um marcador de coesão superficial.

<a id="model-20-passing_network_influence"></a>
## Model 20: passing_network_influence

- Metadados: `label=Passing Network Influence`, `category=Network`, `mode=graph`, `nível atual=MVP proxy`.
- Objetivo: medir influência estrutural do time foco na rede de circulação.
- Entradas principais: `focus_possession`, `focus_attacks`.
- Fórmula atual:

```text
score = clamp(40 + possession*0.3 + attacks*0.12)
confidence = completeness*0.52
```

- Saída esperada: score `0..100` com fallback de ausência de rede minuto a minuto.
- O que faz hoje: posse e volume ofensivo substituem centralidade de rede.
- O que deve fazer: calcular centralidade, dependência do nó dominante, largura e profundidade da rede.
- Limitações e evolução: precisa passes ordenados no tempo e, idealmente, janelas por fase do jogo.
