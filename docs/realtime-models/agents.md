# Agents Realtime

Data de referencia: `2026-03-27`.

Os agents da pagina `/live` sao montados em [`build_agent_outputs`](../../app/services/live_analysis.py). Eles nao executam inferencia propria e nao fazem chamadas extras para LLM. Sao uma camada de leitura deterministicamente derivada de:

- `model_cards`
- `alerts`
- `history_payload`
- `state`

## Inventario

### 1. `orchestrator_agent`

- Papel: resumir o estado do pipeline no snapshot atual.
- Entradas principais: quantidade de `model_cards`, quantidade de `alerts`, `realtime_alert_priority_model`, `completeness`.
- Saida: resumo executivo do snapshot e dois bullets de operacao.

### 2. `match_state_agent`

- Papel: explicar o estado bruto do jogo do ponto de vista do time foco.
- Entradas principais: `focus_score`, `opponent_score`, `minute`, `match_state_adjuster`, `momentum_shift_model`.
- Saida: placar contextualizado e leitura do momento da partida.

### 3. `feature_interpretation_agent`

- Papel: traduzir os cards centrais de territorio e ameaca.
- Entradas principais: `territorial_control_proxy`, `threat_escalation_model`, `alerts`.
- Saida: resumo curto de dominio territorial e aceleracao de risco.

### 4. `narrador_agent`

- Papel: montar a leitura de transmissao do lance.
- Entradas principais: `score_diff`, `momentum_shift_model`, `next_dangerous_event_model`, `incidents`.
- Saida: uma frase principal mais os dois incidentes recentes mais relevantes.

### 5. `comentarista_estatistico_agent`

- Papel: comentar o jogo por volume e producao.
- Entradas principais: `focus_attack_intensity`, `opponent_attack_intensity`, `territorial_control_proxy`, `focus_live_xg_proxy`, `opponent_live_xg_proxy`, `dangerous_attacks`.
- Saida: resumo numerico de volume ofensivo e controle.

### 6. `comentarista_comportamental_agent`

- Papel: ler comportamento e desgaste.
- Entradas principais: `player_behavior_profile_model`, `fatigue_proxy_model`.
- Saida: leitura de comportamento e fadiga do recorte atual.

### 7. `tactical_analyst_agent`

- Papel: explicar efeito de formacao e mudancas de banco.
- Entradas principais: `formation_effectiveness_model`, `tactical_shift_impact_model`.
- Saida: resumo tatico curto com duas alavancas de interpretacao.

### 8. `realtime_alert_agent`

- Papel: expor o alerta principal da stack.
- Entradas principais: lista de `alerts`.
- Saida: resumo com o primeiro alerta e bullets com todos os alertas correntes.

### 9. `context_retrieval_agent`

- Papel: informar quanto contexto historico o snapshot tem.
- Entradas principais: `history_payload.h2h`, `history_payload.home`, `history_payload.away`.
- Saida: resumo da disponibilidade de historico e contagem por bloco.

### 10. `confidence_safety_agent`

- Papel: modular o quanto a UI deve confiar no snapshot.
- Entradas principais: `completeness`, `agent_confidence_model`.
- Saida: leitura de robustez do sinal com foco em seguranca interpretativa.

## O que os agents nao fazem

- nao escolhem modelo
- nao treinam nada
- nao substituem `narrative_timeline`
- nao salvam historico por conta propria
- nao usam OpenAI diretamente

## Relacao com a narrativa por IA

Hoje existem duas familias textuais:

1. `agent_outputs`
   - deterministicos
   - derivados dos cards
   - uteis para painel tecnico

2. `narrative_timeline` e `narrative_history`
   - texto editorial via `gpt-5.4`
   - salvo em SQLite
   - focado em linguagem mais acessivel

## Risco atual

Os agents exibem muitos numeros de score diretamente no texto. Isso e coerente com a implementacao atual, mas nao e a camada mais amigavel para usuario final leigo. Para UX externa, a narrativa por IA e a trilha principal; os agents funcionam melhor como camada operacional ou diagnostica.
