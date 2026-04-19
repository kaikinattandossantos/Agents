# Fluxo End-to-End

Este fluxo descreve o caminho completo de uma análise em tempo real desde a chamada HTTP até os cards de modelo, alertas e agents.

## 1. Porta de entrada

Rotas envolvidas:

- [`GET /api/live/search`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/api/routes.py#L145) procura jogos em andamento por nome do time.
- [`GET /api/live/matches/{event_id}`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/api/routes.py#L156) consolida o snapshot analítico do jogo.
- [`GET /api/live/matches/{event_id}/history`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/api/routes.py#L214) pagina o histórico narrado salvo em SQLite.
- [`/live`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/api/routes.py#L27) serve a página que consome as rotas acima.

Implementação principal:

- [`LiveMatchAnalysisService`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L77)

## 2. Coleta externa na BetsAPI

Ao analisar um `event_id`, o serviço consulta quatro fontes:

1. `get_inplay(sport_id=1)`: catálogo de jogos ao vivo e relógio.
2. `get_event_view(event_id)`: payload principal do jogo, placar, estatísticas e feed textual.
3. `get_event_history(event_id, qty=10)`: histórico simplificado, H2H e jogos recentes.
4. `get_event_lineup(event_id)`: lineup e formação, quando disponível.

Se `event_lineup` falhar, a análise segue sem lineup. Se `inplay`, `event_view` ou `event_history` falharem simultaneamente, a rota retorna erro `502`.

## 3. Definição do time foco

O serviço resolve `focus_side` como `home` ou `away`:

- se o usuário passar `team=...`, tenta casar esse nome com `home` ou `away`
- se não passar, assume o mandante por padrão

Esse passo é importante porque todos os modelos são calculados do ponto de vista do time foco.

## 4. Enriquecimento local com StatsBomb

O serviço consulta o repositório local:

- [`find_best_team`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/repositories/live.py#L80): procura o melhor match local por similaridade de nome e gera `TeamBaseline`.
- [`find_best_player`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/repositories/live.py#L105): resolve o melhor match local por similaridade de nome e gera `PlayerBaseline`.

Estado atual do baseline:

- time: disponível em modo leve, com `avg_goals_for`, `avg_goals_against` e `win_rate`
- time: métricas detalhadas de eventos ainda ficam `None` em runtime leve
- jogador: baseline individual ativo com `avg_shots`, `avg_xg`, `avg_progressive_actions`, `avg_pressures` e `avg_cards`

Isso afeta diretamente a força de alguns modelos híbridos.

## 5. Parsing do feed de incidentes

Os eventos textuais do `event_view` são normalizados em [`parse_incidents`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L659):

- extrai `minute`
- classifica `kind`
- tenta identificar `team_name`
- tenta identificar `player_name`
- define `emphasis`

Esse feed textual alimenta:

- janela recente de 10 minutos
- contagem de menções individuais
- detecção de sequência tática ou disciplinar
- comentários dos agents
- seleção do jogador foco para o `player_baseline_engine`

## 6. Construção do state snapshot

Todo o runtime dos 40 modelos depende do dicionário produzido por [`build_state_snapshot`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L233).

### 6.1 Sinais estruturantes

`focus_attack_intensity`

```text
dangerous_attacks*1.4 + attacks*0.35 + on_target*5.0 + corners*2.2
```

`focus_live_xg_proxy`

```text
on_target*0.31 + off_target*0.08 + shots_blocked*0.07 + corners*0.05 + penalties*0.75
```

`momentum_delta`

```text
(focus_attack_intensity - opponent_attack_intensity)*0.03
+ (focus_possession - opponent_possession)*0.22
+ (focus_recent_emphasis - opponent_recent_emphasis)*4.0
```

`completeness`

```text
0.25
+ 0.20 se houver stats
+ 0.15 se houver incidents
+ 0.10 se houver lineup
+ 0.15 se houver baseline local de time
+ 0.10 se houver jogadores extraídos
+ 0.05 se houver selected_inplay
```

### 6.2 Outros campos relevantes

- `score_diff`
- `focus_score` e `opponent_score`
- `recent_incidents`
- `focus_player_profile`
- `focus_player_name`
- `focus_player_recent_mentions`
- `lineup_focus`
- `derived_clock_label`
- `local_note`

## 7. Geração dos 40 cards

Os modelos são executados em ordem fixa por [`build_model_cards`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L334).

Cada card recebe:

- score entre `0` e `100`, limitado por `bounded_score`
- confidence baseada em `completeness` e rebaixada por falta de granularidade
- status
- trend
- summary
- signals
- fallback

Modelos ja com caminho `ML-trained` implementado:

- `player_baseline_engine`
- `player_form_index`
- `match_state_adjuster`
- `next_action_predictor`
- `next_zone_predictor`
- `possession_value_engine`
- `chance_creation_model`
- `shot_outcome_model`
- `finishing_oe_model`
- `goalkeeper_shotstop_model`
- `card_risk_model`
- `next_dangerous_event_model`

Leitura correta desse bloco:

- `01` e `04..10` usam booster de distillation do teacher
- `02` e `03` usam pipelines dedicados
- `24` e `30` usam classificador supervisionado de horizonte curto com label natural
- a ativacao depende da existencia local do bundle; sem bundle o runtime cai na regra original

Semântica comum:

- `trend = up` quando `score >= 67`
- `trend = down` quando `score <= 40`
- `trend = steady` no intervalo intermediário

## 8. Geração de alertas

Depois dos cards, [`build_alerts`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L554) aplica gatilhos simples:

- `next_dangerous_event_model >= 74`
- `momentum_shift_model >= 70`
- `card_risk_model >= 72`
- `tactical_shift_impact_model >= 67` e `substitutions > 0`

Se nenhum gatilho dispara, o sistema retorna um alerta neutro de monitoramento contínuo.

## 9. Geração dos agents

Com os cards e alertas prontos, [`build_agent_outputs`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_analysis.py#L576) monta 10 agents:

- `orchestrator_agent`
- `match_state_agent`
- `feature_interpretation_agent`
- `narrador_agent`
- `comentarista_estatistico_agent`
- `comentarista_comportamental_agent`
- `tactical_analyst_agent`
- `realtime_alert_agent`
- `context_retrieval_agent`
- `confidence_safety_agent`

Esses agents não treinam modelo. Eles consomem os scorecards já calculados e produzem texto curto para UI.

## 10. Narrativa e historico

Depois do `LiveMatchAnalysisRead` base ser montado, o snapshot passa por [`LiveNarrationService`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/services/live_narration.py).

Esse passo:

- chama `gpt-5.4` para gerar `narrative_timeline`
- salva snapshots, modelos e textos em SQLite
- reaproveita cache por `snapshot_key`
- expõe paginação de histórico por `event_id`, `mode` e `before`

Essa camada e separada dos agents:

- `agent_outputs`: deterministicos, montados do lado Python
- `narrative_timeline` e `narrative_history`: editoriais, persistidos e filtraveis por modo

## 11. Resposta final

O payload final segue [`LiveMatchAnalysisRead`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/schemas/live.py#L91) e contém:

- `header`
- `stats`
- `incidents`
- `alerts`
- `model_cards`
- `narrative_timeline`
- `narrative_history`
- `agent_outputs`
- `context`

O frontend em [`live.js`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/static/live.js) renderiza os modelos na mesma ordem e numeração definida no backend.

## 12. Estrategia de fallback

Fallbacks atuais do fluxo:

- ausência de `lineup`: modelos táticos operam com confiança menor
- ausência de 360 ou freeze frame: modelos espaciais usam proxy
- ausência de baseline detalhado local: modelos híbridos caem para live-only
- ausência de player matchado: modelos individuais usam sinais coletivos
- indisponibilidade da BetsAPI: cliente tenta fixture local para demonstração

## 13. Implicacao para documentacao dos modelos

Cada modelo deve ser lido em duas camadas:

1. responsabilidade analítica desejada
2. heurística concreta que o runtime usa hoje

Os arquivos de modelos abaixo documentam exatamente essas duas camadas.
