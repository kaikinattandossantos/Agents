from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import db_session
from app.repositories.statsbomb import StatsBombRepository
from app.schemas.common import HealthResponse, PaginatedResponse
from app.schemas.event import EventRead
from app.schemas.live import LiveMatchAnalysisRead, LiveSearchResponse, NarrativeHistoryResponseRead
from app.schemas.match import MatchDetailRead, MatchLineupTeamRead, MatchRead
from app.schemas.reference import CompetitionSeasonRead, PlayerRead, TeamRead
from app.schemas.statcore import StatCoreAccessRequestCreate, StatCoreAccessRequestResponse, StatCoreLandingRead
from app.services.betsapi import BetsApiError
from app.services.live_analysis import LiveMatchAnalysisService
from app.services.live_narration import LiveNarrationService
from app.services.statcore_catalog import build_statcore_landing_payload

router = APIRouter()
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
logger = logging.getLogger(__name__)


@router.get("/", include_in_schema=False)
def statcore_home_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "statcore.html")


@router.get("/statcore", include_in_schema=False)
def statcore_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "statcore.html")


@router.get("/health", response_model=HealthResponse)
def health(session: Session = Depends(db_session)) -> HealthResponse:
    repository = StatsBombRepository(session)
    if not repository.ping():
        raise HTTPException(status_code=500, detail="Database ping failed")
    return HealthResponse()


@router.get("/live", include_in_schema=False)
def live_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "live.html")


@router.get("/api/statcore/landing", response_model=StatCoreLandingRead)
def get_statcore_landing() -> StatCoreLandingRead:
    return build_statcore_landing_payload()


@router.post("/api/statcore/access-request", response_model=StatCoreAccessRequestResponse)
def create_statcore_access_request(
    payload: StatCoreAccessRequestCreate,
) -> StatCoreAccessRequestResponse:
    logger.info(
        "StatCore access request received: name=%s email=%s company=%s team=%s",
        payload.name,
        payload.email,
        payload.company,
        payload.team,
    )
    return StatCoreAccessRequestResponse(
        summary=(
            f"Solicitação recebida de {payload.name} ({payload.company}). "
            f"O time favorito informado foi {payload.team or 'não informado'}."
        )
    )


@router.get("/competitions", response_model=PaginatedResponse[CompetitionSeasonRead])
def list_competitions(
    competition_id: int | None = None,
    season_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
) -> PaginatedResponse[CompetitionSeasonRead]:
    repository = StatsBombRepository(session)
    items, total = repository.list_competitions(
        competition_id=competition_id,
        season_id=season_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[CompetitionSeasonRead](total=total, limit=limit, offset=offset, items=items)


@router.get("/matches", response_model=PaginatedResponse[MatchRead])
def list_matches(
    competition_id: int | None = None,
    season_id: int | None = None,
    team_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
) -> PaginatedResponse[MatchRead]:
    repository = StatsBombRepository(session)
    items, total = repository.list_matches(
        competition_id=competition_id,
        season_id=season_id,
        team_id=team_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[MatchRead](total=total, limit=limit, offset=offset, items=items)


@router.get("/matches/{match_id}", response_model=MatchDetailRead)
def get_match(match_id: int, session: Session = Depends(db_session)) -> MatchDetailRead:
    repository = StatsBombRepository(session)
    match_payload = repository.get_match(match_id)
    if not match_payload:
        raise HTTPException(status_code=404, detail="Match not found")
    return MatchDetailRead.model_validate(match_payload)


@router.get("/matches/{match_id}/events", response_model=PaginatedResponse[EventRead])
def list_match_events(
    match_id: int,
    team_id: int | None = None,
    player_id: int | None = None,
    type_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
) -> PaginatedResponse[EventRead]:
    repository = StatsBombRepository(session)
    items, total = repository.list_match_events(
        match_id,
        team_id=team_id,
        player_id=player_id,
        type_id=type_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[EventRead](total=total, limit=limit, offset=offset, items=items)


@router.get("/matches/{match_id}/lineups", response_model=list[MatchLineupTeamRead])
def get_match_lineups(match_id: int, session: Session = Depends(db_session)) -> list[MatchLineupTeamRead]:
    repository = StatsBombRepository(session)
    return [MatchLineupTeamRead.model_validate(item) for item in repository.get_match_lineups(match_id)]


@router.get("/players/{player_id}", response_model=PlayerRead)
def get_player(player_id: int, session: Session = Depends(db_session)) -> PlayerRead:
    repository = StatsBombRepository(session)
    payload = repository.get_player(player_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Player not found")
    return PlayerRead.model_validate(payload)


@router.get("/teams/{team_id}", response_model=TeamRead)
def get_team(team_id: int, session: Session = Depends(db_session)) -> TeamRead:
    repository = StatsBombRepository(session)
    payload = repository.get_team(team_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Team not found")
    return TeamRead.model_validate(payload)


@router.get("/events/{event_id}", response_model=EventRead)
def get_event(event_id: str, session: Session = Depends(db_session)) -> EventRead:
    repository = StatsBombRepository(session)
    payload = repository.get_event(event_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Event not found")
    return EventRead.model_validate(payload)


@router.get("/players/{player_id}/matches", response_model=PaginatedResponse[MatchRead])
def list_player_matches(
    player_id: int,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
) -> PaginatedResponse[MatchRead]:
    repository = StatsBombRepository(session)
    items, total = repository.list_player_matches(player_id, limit=limit, offset=offset)
    return PaginatedResponse[MatchRead](total=total, limit=limit, offset=offset, items=items)


@router.get("/api/live/search", response_model=LiveSearchResponse)
def search_live_matches(
    team: str = Query(..., min_length=2, max_length=120),
    session: Session = Depends(db_session),
) -> LiveSearchResponse:
    service = LiveMatchAnalysisService(session)
    try:
        return service.search_live_matches(team)
    except BetsApiError as exc:
        return LiveSearchResponse(query=team, total=0, stale=False, warning=str(exc), items=[])


@router.get("/api/live/matches/{event_id}", response_model=LiveMatchAnalysisRead)
def get_live_match_analysis(
    event_id: str,
    team: str | None = Query(default=None, max_length=120),
    session: Session = Depends(db_session),
) -> LiveMatchAnalysisRead:
    service = LiveMatchAnalysisService(session)
    try:
        return service.get_live_match_analysis(event_id, focus_team_name=team)
    except BetsApiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/api/live/matches/{event_id}/history", response_model=NarrativeHistoryResponseRead)
def get_live_match_history(
    event_id: str,
    mode: str = Query(default="short_text", max_length=32),
    before: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=12, ge=1, le=50),
) -> NarrativeHistoryResponseRead:
    service = LiveNarrationService()
    try:
        return service.list_history_for_event(
            event_id,
            mode=mode,
            before=before,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
