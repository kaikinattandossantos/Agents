# Modelos 01 A 10

<a id="model-01-player_baseline_engine"></a>
## Model 01: player_baseline_engine

- Metadados: `label=Player Baseline`, `category=Player`, `mode=hybrid`, `nível atual=ML híbrido v1 com fallback`.
- Deep dive de evolução para ML: [player-baseline-engine-ml.md](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/player-baseline-engine-ml.md)
- Objetivo: medir se o jogador foco do time está performando acima do baseline individual esperado.
- Entradas principais: `focus_player_recent_mentions`, `focus_player.avg_progressive_actions`, `focus_player.avg_cards`, `focus_on_target`, `attack_share`.
- Fórmula atual:

```text
if focus_player and focus_player.match_sample:
  score = clamp(
    50
    + focus_player_recent_mentions*5
    + avg_progressive_actions*2
    + on_target*4
    - avg_cards*12
  )
else:
  score = clamp(45 + attack_share*18)
  confidence = completeness*0.45
```

- Saída esperada: score `0..100`, confidence penalizada na ausência de player matchado, `signals` com jogador foco, baseline e xG local, `fallback` quando o modelo cai para proxy coletiva.
- O que faz hoje: resolve o jogador local por similaridade, escolhe o foco por menções recentes do time e calcula baseline individual com `avg_shots`, `avg_xg`, `avg_progressive_actions`, `avg_pressures` e `avg_cards`; quando há artefato `player_baseline_engine_model.pkl`, usa score ML treinado.
- O que deve fazer: virar um modelo treinado de ativação contextual do jogador acima do baseline esperado, com a regra atual servindo como teacher.
- Limitações e evolução: ainda depende de feed textual para saliência do jogador e ainda não possui `snapshot builder` nem `teacher/student pipeline`.

<a id="model-02-player_form_index"></a>
## Model 02: player_form_index

- Metadados: `label=Player Form Index`, `category=Player`, `mode=hybrid`, `nível atual=MVP híbrido com caminho ML ativo`.
- Deep dive de evolução para ML: [player-form-index-ml.md](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/player-form-index-ml.md)
- Objetivo: representar forma recente do ator principal em janela curta.
- Entradas principais: `xg_gap`, `recent_focus_count`, presença de `focus_player`.
- Fórmula atual:

```text
score = clamp(48 + xg_gap*22 + recent_focus_count*4)
confidence = completeness*(0.62 se houver focus_player senao 0.38)
```

- Saída esperada: score `0..100`, confidence rebaixada sem granularidade individual, `fallback` quando a forma individual é inferida pela forma coletiva.
- O que faz hoje: já tem pipeline histórico para treino, geração de snapshots e consumo de artefato treinado; sem artefato, continua usando a regra original.
- O que deve fazer: evoluir o baseline atual para uma versão calibrada, com melhor seleção de features temporais e comparação contra baseline contextual por posição.
- Limitações e evolução: o target supervisionado inicial ainda é proxy de forma futura; a próxima etapa é enriquecer labels com xA, box entries e participação em chance criada.

<a id="model-03-match_state_adjuster"></a>
## Model 03: match_state_adjuster

- Metadados: `label=Match State Adjuster`, `category=Context`, `mode=hybrid`, `nível atual=MVP híbrido com caminho ML ativo`.
- Deep dive de evolução para ML: [match-state-adjuster-ml.md](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/match-state-adjuster-ml.md)
- Objetivo: ajustar todo o raciocínio analítico ao contexto do placar e do minuto.
- Entradas principais: `minute`, `score_diff`, `is_home`, `xg_gap`, `attack_share`, `shots_on_target_gap`, `dangerous_attack_gap`, `possession_share`, `red_card_diff`.
- Fórmula atual:

```text
teacher_score = clamp(
  50
  + score_diff*16
  + xg_gap*9
  + (attack_share - 0.5)*28
  + red_card_diff*7
  + time_pressure*8
)

ml_score = 100*P(vitória) + 50*P(empate) + 0*P(derrota)
```

- Saída esperada: score `0..100`, confidence calibrada por `completeness`, `signals` com probabilidades `W/D/L` e metadados do modelo, `fallback` para a regra antiga quando o bundle não existir.
- O que faz hoje: já tem pipeline histórico, geração de snapshots, label supervisionado por resultado final, treino com `HistGradientBoostingClassifier` e consumo do artefato no runtime live quando disponível.
- O que deve fazer: modular downstream models por estado do jogo com sensibilidade real a mando, xG recente, pressão ofensiva, vantagem numérica e fase do relógio.
- Limitações e evolução: o target atual ainda é resultado final do match; a próxima etapa é adicionar labels auxiliares por horizonte e força do adversário.

<a id="model-04-next_action_predictor"></a>
## Model 04: next_action_predictor

- Metadados: `label=Next Action Predictor`, `category=Sequence`, `mode=classification`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar se a próxima ação relevante tende a favorecer o time foco.
- Entradas principais: `attack_share`, `focus_possession`.
- Fórmula atual:

```text
score = clamp(42 + attack_share*42 + possession*0.18)
trend = choose_trend(score)
```

- Saída esperada: score `0..100`, trend qualitativa da próxima ação.
- O que faz hoje: associa domínio territorial e posse a probabilidade proxy; quando há artefato `next_action_predictor_model.pkl`, usa score ML treinado.
- O que deve fazer: classificar próxima ação entre passe progressivo, finalização, perda, falta sofrida, recuperação ou ruptura.
- Limitações e evolução: hoje não é um sequence model; precisa cadeia de eventos para Markov, XGBoost sequencial ou transformer tabular.

<a id="model-05-next_zone_predictor"></a>
## Model 05: next_zone_predictor

- Metadados: `label=Next Zone Predictor`, `category=Sequence`, `mode=classification`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar se a próxima zona de ação tenderá a ser mais avançada.
- Entradas principais: `focus_dangerous_attacks`, `focus_possession`.
- Fórmula atual:

```text
score = clamp(38 + dangerous_attacks*0.55 + possession*0.2)
```

- Saída esperada: score `0..100`, leitura de avanço espacial proxy.
- O que faz hoje: lê intensidade ofensiva como aproximação de ocupação da próxima zona; quando há artefato `next_zone_predictor_model.pkl`, usa score ML treinado.
- O que deve fazer: prever próxima macrozona do lance, por exemplo defesa, meio, corredor lateral, half-space, área.
- Limitações e evolução: ainda não usa coordenadas do evento corrente nem 360.

<a id="model-06-possession_value_engine"></a>
## Model 06: possession_value_engine

- Metadados: `label=Possession Value Engine`, `category=Possession`, `mode=hybrid`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar o valor da posse atual do time foco.
- Entradas principais: `focus_live_xg_proxy`, `focus_dangerous_attacks`.
- Fórmula atual:

```text
score = clamp(35 + live_xg_proxy*28 + dangerous_attacks*0.35)
```

- Saída esperada: score `0..100` para valor ofensivo agregado da posse corrente.
- O que faz hoje: aproxima valor de posse pela soma de sinais de finalização e progressão; quando há artefato `possession_value_engine_model.pkl`, usa score ML treinado.
- O que deve fazer: valorar a posse com base no estado inicial, ganho territorial, quebra de linha e probabilidade de gerar shot ou box entry.
- Limitações e evolução: precisa posse segmentada evento a evento, não só snapshot agregado.

<a id="model-07-chance_creation_model"></a>
## Model 07: chance_creation_model

- Metadados: `label=Chance Creation Model`, `category=Attack`, `mode=classification`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar a probabilidade de o time foco estar criando chance real.
- Entradas principais: `focus_corners`, `focus_dangerous_attacks`, `focus_on_target`.
- Fórmula atual:

```text
score = clamp(30 + corners*4 + dangerous_attacks*0.45 + on_target*8)
```

- Saída esperada: score `0..100`, mais sensível a volume de pressão ofensiva.
- O que faz hoje: trata corners, ataques perigosos e chutes no alvo como sinais equivalentes de criação; quando há artefato `chance_creation_model_model.pkl`, usa score ML treinado.
- O que deve fazer: medir construção de chance por sequência, passe-chave, box entry, ruptura e qualidade da assistência.
- Limitações e evolução: precisa ligação real entre passes, carries e shots.

<a id="model-08-shot_outcome_model"></a>
## Model 08: shot_outcome_model

- Metadados: `label=Shot Outcome Model`, `category=Finishing`, `mode=classification`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar a chance de um chute recente ou iminente resultar em desfecho favorável.
- Entradas principais: `focus_live_xg_proxy`, `focus_on_target`.
- Fórmula atual:

```text
score = clamp(28 + live_xg_proxy*30 + on_target*7)
```

- Saída esperada: score `0..100`, leitura de finalização favorável.
- O que faz hoje: usa um xG proxy agregado do time e o volume de chutes no alvo; quando há artefato `shot_outcome_model_model.pkl`, usa score ML treinado.
- O que deve fazer: classificar `goal`, `save`, `block`, `off target` ou `woodwork` para cada shot individual.
- Limitações e evolução: depende de evento de chute com coordenada, parte do corpo, técnica, pressão e freeze frame.

<a id="model-09-finishing_oe_model"></a>
## Model 09: finishing_oe_model

- Metadados: `label=Finishing Over Expected`, `category=Finishing`, `mode=regression`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar se o time está convertendo acima ou abaixo do esperado.
- Entradas principais: `focus_score`, `focus_live_xg_proxy`.
- Fórmula atual:

```text
goals_minus_proxy = goals_for - live_xg_proxy
score = clamp(50 + goals_minus_proxy*18)
```

- Saída esperada: score `0..100`, `signals` com a diferença entre gols e xG proxy.
- O que faz hoje: premia conversão acima do proxy e pune subconversão; quando há artefato `finishing_oe_model_model.pkl`, usa score ML treinado.
- O que deve fazer: medir finishing over expected por jogador, time e contexto de goleiro adversário.
- Limitações e evolução: hoje usa `xg_proxy`, não `statsbomb_xg` real por chute.

<a id="model-10-goalkeeper_shotstop_model"></a>
## Model 10: goalkeeper_shotstop_model

- Metadados: `label=Goalkeeper Shotstop`, `category=Goalkeeper`, `mode=regression`, `nível atual=ML híbrido v1 com fallback`.
- Objetivo: estimar o desempenho do goleiro do time foco contra os chutes recebidos.
- Entradas principais: `focus_saves`, `opponent_on_target`, `opponent_score`.
- Fórmula atual:

```text
saves_delta = saves - max(0, opponent_on_target - opponent_goals)
score = clamp(52 + saves_delta*12)
trend = choose_trend(score)
```

- Saída esperada: score `0..100`, trend do shot stopping.
- O que faz hoje: compara defesas registradas com o saldo esperado entre chutes no alvo e gols sofridos; quando há artefato `goalkeeper_shotstop_model_model.pkl`, usa score ML treinado.
- O que deve fazer: estimar shot stopping over expected por goleiro, com qualidade do chute, ângulo, distância e pressão.
- Limitações e evolução: sem shot-level xGOT ou freeze frame, o modelo ainda é só um delta de contagem.
