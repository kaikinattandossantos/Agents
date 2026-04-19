# StatsBomb Local API

Projeto local em Python para importar todo o StatsBomb Open Data encontrado no disco para PostgreSQL e expor uma API FastAPI inicial de leitura.

## Arquitetura

- `app/models`: schema relacional em SQLAlchemy 2.x.
- `app/services/dataset.py`: descoberta automática da raiz do dataset StatsBomb.
- `app/services/ingestion.py`: pipeline de importação idempotente por etapa.
- `app/services/betsapi.py`: cliente da BetsAPI com cache curto, tolerância a rate limit e fallback por fixtures.
- `app/services/live_analysis.py`: orquestração realtime, scorecards dos 40 modelos e saídas dos agents.
- `app/repositories`: consultas de leitura para a API.
- `app/api`: rotas FastAPI e dependências.
- `app/static/live.html`: página realtime para busca por time, timeline e análise modelo a modelo.
- `scripts/`: comandos locais para `init_db` e importações.
- `alembic/`: migration inicial do schema.

## Página realtime

- rota: `/live`
- busca jogos em andamento via BetsAPI e consolida um snapshot com:
  - scoreboard ao vivo
  - timeline de incidentes
  - baselines locais do StatsBomb
  - 40 scorecards analíticos
  - 10 saídas de agents
- quando o ambiente não consegue acessar a BetsAPI ou cai em rate limit, a app tenta usar fixtures locais de demonstração para o jogo sample `Man City x Arsenal`.

## Landing Page StatCore

- rota principal: `/`
- rota dedicada: `/statcore`
- entrega:
  - hero de produto do `StatCore`
  - catálogo dos 40 modelos com descrição de entrada e saída
  - simulação visual do fluxo lance a lance
  - CTA de solicitação de acesso via `POST /api/statcore/access-request`

## Documentação dos modelos realtime

O detalhamento dos 40 modelos da página `/live` foi separado para não inflar este `README`.

- índice geral: [`docs/realtime-models/README.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/README.md)
- fluxo da requisição até os scorecards: [`docs/realtime-models/flow.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/flow.md)
- sinais compartilhados, fórmulas-base e semântica de score: [`docs/realtime-models/shared-signals.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/shared-signals.md)
- modelos `01-10`: [`docs/realtime-models/models-01-10.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/models-01-10.md)
- modelos `11-20`: [`docs/realtime-models/models-11-20.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/models-11-20.md)
- modelos `21-30`: [`docs/realtime-models/models-21-30.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/models-21-30.md)
- modelos `31-40`: [`docs/realtime-models/models-31-40.md`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docs/realtime-models/models-31-40.md)

## Pipeline de ML Inicial

O projeto agora já tem as duas primeiras bases `ML-trained` do runtime realtime:

- `player_form_index`
  - módulo ML: [`app/ml/player_form_index.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/ml/player_form_index.py)
  - export do dataset: [`scripts/export_player_form_index_dataset.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/export_player_form_index_dataset.py)
  - treino do modelo: [`scripts/train_player_form_index.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/train_player_form_index.py)
- `match_state_adjuster`
  - módulo ML: [`app/ml/match_state_adjuster.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/app/ml/match_state_adjuster.py)
  - export do dataset: [`scripts/export_match_state_adjuster_dataset.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/export_match_state_adjuster_dataset.py)
  - treino do modelo: [`scripts/train_match_state_adjuster.py`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/scripts/train_match_state_adjuster.py)

Comandos:

```bash
python3 scripts/export_player_form_index_dataset.py
python3 scripts/train_player_form_index.py
python3 scripts/export_match_state_adjuster_dataset.py
python3 scripts/train_match_state_adjuster.py
```

Saídas esperadas:

- dataset em `artifacts/player_form_index_dataset.jsonl`
- modelo treinado em `artifacts/player_form_index_model.pkl`
- métricas em `artifacts/player_form_index_model.metrics.json`
- dataset em `artifacts/match_state_adjuster_dataset.jsonl`
- modelo treinado em `artifacts/match_state_adjuster_model.pkl`
- métricas em `artifacts/match_state_adjuster_model.metrics.json`

## Detecção do dataset

A estrutura foi detectada automaticamente procurando `competitions.json` sob um diretório `data/` que também tivesse `matches/`, `events/` e `lineups/`, com `three-sixty/` opcional. No workspace atual, o layout encontrado foi:

- raiz: `datasets/statsbomb`
- `data/competitions.json`
- `data/matches/{competition_id}/{season_id}.json`
- `data/events/{match_id}.json`
- `data/lineups/{match_id}.json`
- `data/three-sixty/{match_id}.json`

Resumo observado neste dataset local:

- `competitions.json`: 75 pares competição-temporada
- `matches`: 75 arquivos de temporada distribuídos em 21 diretórios de competição
- `events`: 3464 arquivos por partida
- `lineups`: 3464 arquivos por partida
- `three-sixty`: 326 arquivos por partida

## Decisões de modelagem

### Entidades principais identificadas

- competição, temporada e relacionamento competição-temporada
- estágios da competição
- países
- times
- jogadores
- técnicos
- estádios
- árbitros
- partidas
- lineups por partida
- eventos por partida
- vínculos entre eventos relacionados
- freeze frames de eventos de chute
- frames de 360 por evento

### Estratégia de normalização

- Dimensões estáveis com `id/name` viraram tabelas de referência: `countries`, `positions`, `event_types`, `play_patterns`, `competition_stages`.
- Entidades principais com ID próprio do StatsBomb viraram tabelas dedicadas: `competitions`, `seasons`, `teams`, `players`, `managers`, `stadiums`, `referees`, `matches`, `events`.
- Arrays nested com cardinalidade própria viraram tabelas filhas: `match_managers`, `match_lineup_players`, `match_lineup_player_positions`, `match_lineup_player_cards`, `event_related_events`, `event_freeze_frames`, `three_sixty_frame_players`.
- Campos específicos e variáveis por tipo de evento ficaram em `events.event_data` como `JSONB`.
- `visible_area` do 360 ficou em `three_sixty_frames.visible_area` como `JSONB`.

### Colunas tipadas principais

- `matches`: IDs de competição, temporada, estágio, mandante, visitante, placar, datas, status, estádio, árbitro, `metadata`.
- `events`: `id`, `match_id`, `index`, `period`, `timestamp`, `minute`, `second`, `possession`, `possession_team_id`, `play_pattern_id`, `team_id`, `player_id`, `position_id`, `type_id`, `location_x`, `location_y`, `location_z`, `duration`, `under_pressure`, `off_camera`, `out`, `counterpress`.
- `match_lineup_players`: `match_id`, `team_id`, `player_id`, `jersey_number`.
- `three_sixty_frame_players` e `event_freeze_frames`: `player_id`, `position_id`, `teammate`, `actor`, `keeper`, `location_x`, `location_y`.

### JSONB mantidos

- `matches.metadata`
- `events.event_data`
- `event_freeze_frames.extra_data`
- `three_sixty_frames.visible_area`
- `three_sixty_frame_players.extra_data`

### Chaves e relacionamentos

- PKs naturais preservadas sempre que existem: `competition_id`, `season_id`, `team_id`, `player_id`, `match_id`, `events.id`, `three_sixty_frames.event_uuid`.
- `competitions_seasons` usa unicidade em `(competition_id, season_id)`.
- `match_managers` usa unicidade em `(match_id, team_id, manager_id, manager_role)`.
- `match_lineups` usa unicidade em `(match_id, team_id)`.
- `match_lineup_players` usa unicidade em `(match_id, team_id, player_id)`.
- `event_related_events` usa unicidade em `(event_id, related_event_id)`.

### Índices básicos recomendados agora

- `matches`: `competition_id`, `season_id`, `match_date`, `home_team_id`, `away_team_id`
- `events`: `match_id`, `index`, `period`, `minute`, `type_id`, `team_id`, `player_id`, `play_pattern_id`
- `match_lineup_players`: `match_id`, `team_id`, `player_id`
- `three_sixty_frames`: `match_id`

### Idempotência da ingestão

- UPSERT em dimensões e tabelas principais onde há chave natural estável.
- Para arrays nested sem chave natural simples, a estratégia é `replace per match/event`:
  - lineups: remove filhos do `match_id` e reinsere.
  - related events e event freeze frames: remove por `event_id` e reinsere.
  - 360: remove por `event_uuid` e reinsere.
- Em modo padrão, erro em um arquivo é registrado e a importação continua; em modo estrito, a exceção sobe.

## Tabelas principais

- `countries(id, name)`
- `competitions(competition_id, competition_name, country_name, competition_gender, competition_international, competition_youth)`
- `seasons(season_id, season_name)`
- `competitions_seasons(id, competition_id, season_id, match_updated, match_updated_360, match_available, match_available_360)`
- `competition_stages(id, name)`
- `teams(team_id, team_name, team_gender, team_group, country_id)`
- `players(player_id, player_name, player_nickname, country_id)`
- `managers(id, manager_name, manager_nickname, date_of_birth, country_id)`
- `stadiums(id, stadium_name, country_id)`
- `referees(id, referee_name, country_id)`
- `matches(match_id, competition_id, season_id, competition_stage_id, match_date, kick_off, home_team_id, away_team_id, home_score, away_score, match_status, match_status_360, last_updated, last_updated_360, match_week, stadium_id, referee_id, metadata)`
- `match_managers(id, match_id, team_id, manager_id, manager_role, sort_order)`
- `match_lineups(id, match_id, team_id)`
- `match_lineup_players(id, match_id, team_id, player_id, country_id, jersey_number, player_nickname, lineup_order)`
- `match_lineup_player_positions(id, lineup_player_id, position_id, sort_order, from_time, to_time, from_period, to_period, start_reason, end_reason)`
- `match_lineup_player_cards(id, lineup_player_id, sort_order, card_time, card_type, reason, period)`
- `event_types(id, name)`
- `play_patterns(id, name)`
- `positions(position_id, position_name)`
- `events(id, match_id, index, period, timestamp, minute, second, possession, possession_team_id, play_pattern_id, team_id, player_id, position_id, type_id, location_x, location_y, location_z, duration, under_pressure, off_camera, out, counterpress, event_data)`
- `event_related_events(id, event_id, related_event_id)`
- `event_freeze_frames(id, event_id, sort_order, player_id, position_id, teammate, actor, keeper, location_x, location_y, extra_data)`
- `three_sixty_frames(event_uuid, match_id, visible_area)`
- `three_sixty_frame_players(id, event_uuid, sort_order, player_id, position_id, teammate, actor, keeper, location_x, location_y, extra_data)`

## Setup local

### 1. Criar ambiente

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Se você preferir usar o Python do sistema e ele já for `3.14.3`, basta:

```bash
python3 -m pip install -e .
```

### 2. Configurar variáveis

O projeto lê `.env` automaticamente. A `DATABASE_URL` já está sendo usada como fonte de conexão.

Variáveis opcionais:

```env
DATASET_ROOT=/caminho/para/datasets/statsbomb
DATASET_SEARCH_ROOT=.
APP_LOG_LEVEL=INFO
```

### 3. Criar schema

Opção simples:

```bash
python3 scripts/init_db.py
```

Opção via Alembic:

```bash
alembic upgrade head
```

### 4. Importar dados

```bash
python3 scripts/import_competitions.py
python3 scripts/import_matches.py
python3 scripts/import_lineups.py
python3 scripts/import_events.py
python3 scripts/import_three_sixty.py
```

Ou tudo de uma vez:

```bash
python3 scripts/import_all.py
```

Para paralelizar por shard de arquivos:

```bash
IMPORT_SHARD_COUNT=4 IMPORT_SHARD_INDEX=0 python3 scripts/import_events.py
IMPORT_SHARD_COUNT=4 IMPORT_SHARD_INDEX=1 python3 scripts/import_events.py
IMPORT_SHARD_COUNT=4 IMPORT_SHARD_INDEX=2 python3 scripts/import_events.py
IMPORT_SHARD_COUNT=4 IMPORT_SHARD_INDEX=3 python3 scripts/import_events.py
```

O mesmo padrão vale para `import_matches.py`, `import_lineups.py` e `import_three_sixty.py`.

### 5. Rodar a API

```bash
uvicorn main:app --reload
```

## Rodando com Docker

Arquivos de containerização adicionados:

- [`Dockerfile`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/Dockerfile)
- [`docker-compose.yml`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docker-compose.yml)
- [`docker/entrypoint.sh`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/docker/entrypoint.sh)
- [`.dockerignore`](/Users/rogerioalencarfilho/Projetos/hackathon/edscript/doc/.dockerignore)

O container usa:

- Python `3.14.3`
- `uvicorn main:app --host 0.0.0.0 --port 8000`
- migrations automáticas quando `RUN_MIGRATIONS=1`

### 1. Subir a API

```bash
docker compose up --build
```

Isso vai:

- construir a imagem
- ler variáveis do `.env`
- montar `./datasets` em `/app/datasets`
- montar `./artifacts` em `/app/artifacts`
- rodar `alembic upgrade head` antes de iniciar a API

Endpoints:

- landing: `http://127.0.0.1:8000/`
- realtime: `http://127.0.0.1:8000/live`
- docs da API: `http://127.0.0.1:8000/docs`

### 2. Rodar sem migrations automáticas

```bash
RUN_MIGRATIONS=0 docker compose up --build
```

### 3. Executar importações dentro do container

Exemplos:

```bash
docker compose run --rm statcore python scripts/init_db.py
docker compose run --rm statcore python scripts/import_competitions.py
docker compose run --rm statcore python scripts/import_matches.py
docker compose run --rm statcore python scripts/import_lineups.py
docker compose run --rm statcore python scripts/import_events.py
docker compose run --rm statcore python scripts/import_three_sixty.py
```

Ou tudo de uma vez:

```bash
docker compose run --rm statcore python scripts/import_all.py
```

### 4. Treinar modelos dentro do container

```bash
docker compose run --rm statcore python scripts/export_player_form_index_dataset.py
docker compose run --rm statcore python scripts/train_player_form_index.py
docker compose run --rm statcore python scripts/export_match_state_adjuster_dataset.py
docker compose run --rm statcore python scripts/train_match_state_adjuster.py
```

### 5. Observações importantes

- O `docker-compose.yml` assume que seu dataset local está em `./datasets`.
- Se o dataset estiver em outro lugar, ajuste o volume do serviço `statcore`.
- O banco continua vindo da `DATABASE_URL` do `.env`.
- O healthcheck do container chama `GET /health`, então o banco precisa estar acessível para o container ficar saudável.

## Endpoints iniciais

- `GET /health`
- `GET /competitions?competition_id=&season_id=&limit=&offset=`
- `GET /matches?competition_id=&season_id=&team_id=&limit=&offset=`
- `GET /matches/{match_id}`
- `GET /matches/{match_id}/events?team_id=&player_id=&type_id=&limit=&offset=`
- `GET /matches/{match_id}/lineups`
- `GET /players/{player_id}`
- `GET /teams/{team_id}`
- `GET /events/{event_id}`
- `GET /players/{player_id}/matches?limit=&offset=`

## Exemplos de chamadas

```bash
curl http://127.0.0.1:8000/health
curl "http://127.0.0.1:8000/competitions?limit=10"
curl "http://127.0.0.1:8000/matches?competition_id=43&season_id=106&limit=5"
curl "http://127.0.0.1:8000/matches/3892819/events?type_id=16&limit=20"
curl http://127.0.0.1:8000/players/5503
```

## Observações

- Não há views SQL nem materialized views nesta etapa.
- Não há frontend nem Docker nesta etapa.
- O foco está em dado estruturado e evolução simples para produção.
