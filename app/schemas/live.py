from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LiveMatchSearchItem(BaseModel):
    event_id: str
    sport_id: str | None = None
    league_name: str | None = None
    league_country_code: str | None = None
    home_team_name: str
    away_team_name: str
    score: str | None = None
    time_status: str | None = None
    timer_label: str | None = None
    focus_team_name: str | None = None
    focus_side: str | None = None
    matched_on: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class LiveSearchResponse(BaseModel):
    query: str
    total: int
    stale: bool = False
    warning: str | None = None
    items: list[LiveMatchSearchItem]


class LiveStatPairRead(BaseModel):
    name: str
    label: str
    home_value: float | int | str | None = None
    away_value: float | int | str | None = None
    focus_value: float | int | str | None = None
    opponent_value: float | int | str | None = None


class LiveIncidentRead(BaseModel):
    incident_id: str | None = None
    minute: int | None = None
    kind: str
    team_name: str | None = None
    player_name: str | None = None
    emphasis: str = "normal"
    text: str


class ModelCardRead(BaseModel):
    name: str
    label: str
    category: str
    mode: str
    score: float
    confidence: float
    status: str
    trend: str
    summary: str
    signals: list[str] = Field(default_factory=list)
    fallback: str | None = None


class AgentOutputRead(BaseModel):
    name: str
    label: str
    summary: str
    confidence: float
    bullets: list[str] = Field(default_factory=list)
    fallback: str | None = None


class NarrativeTimelineItemRead(BaseModel):
    minute: int | None = None
    title: str
    short_text: str
    tactical_text: str
    journalistic_text: str
    tip_text: str
    next_step: str | None = None
    team_name: str | None = None
    primary_models: list[str] = Field(default_factory=list)
    source: str = "openai"
    created_at: str | None = None


class NarrativeHistoryItemRead(BaseModel):
    created_at: str
    timer_label: str | None = None
    score_line: str | None = None
    focus_team_name: str | None = None
    title: str
    short_text: str
    tactical_text: str
    journalistic_text: str
    tip_text: str
    selected_text: str | None = None
    source: str = "openai"


class NarrativeHistoryResponseRead(BaseModel):
    event_id: str
    mode: str
    before: str | None = None
    items: list[NarrativeHistoryItemRead] = Field(default_factory=list)


class NarrationTraceRead(BaseModel):
    provider: str = "openai"
    model: str | None = None
    source: str = "openai"
    used_ai: bool = False
    cache_hit: bool = False
    timeout_seconds: float | None = None
    developer_prompt: str
    user_prompt: str
    request_payload: dict[str, Any] = Field(default_factory=dict)
    response_payload: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class TeamBaselineRead(BaseModel):
    local_team_id: int | None = None
    local_team_name: str | None = None
    match_sample: int = 0
    avg_goals_for: float | None = None
    avg_goals_against: float | None = None
    avg_shots_for: float | None = None
    avg_shots_against: float | None = None
    avg_xg_for: float | None = None
    avg_xg_against: float | None = None
    avg_progressive_actions: float | None = None
    avg_pressures: float | None = None
    avg_ball_recoveries: float | None = None
    avg_cards: float | None = None
    avg_substitutions: float | None = None
    win_rate: float | None = None
    baseline_note: str | None = None


class LiveMatchHeaderRead(BaseModel):
    event_id: str
    league_name: str | None = None
    league_country_code: str | None = None
    home_team_name: str
    away_team_name: str
    focus_team_name: str
    focus_side: str
    score: str | None = None
    time_status: str | None = None
    timer_label: str | None = None
    kickoff_epoch: int | None = None
    venue: str | None = None
    referee: str | None = None
    round_name: str | None = None


class LiveContextRead(BaseModel):
    stale: bool = False
    warning: str | None = None
    local_source_note: str | None = None
    home_baseline: TeamBaselineRead | None = None
    away_baseline: TeamBaselineRead | None = None
    h2h_matches: list[dict[str, Any]] = Field(default_factory=list)
    home_recent_matches: list[dict[str, Any]] = Field(default_factory=list)
    away_recent_matches: list[dict[str, Any]] = Field(default_factory=list)
    extracted_players: list[str] = Field(default_factory=list)
    matched_local_players: list[dict[str, Any]] = Field(default_factory=list)


class LiveMatchAnalysisRead(BaseModel):
    header: LiveMatchHeaderRead
    stats: list[LiveStatPairRead] = Field(default_factory=list)
    incidents: list[LiveIncidentRead] = Field(default_factory=list)
    alerts: list[str] = Field(default_factory=list)
    model_cards: list[ModelCardRead] = Field(default_factory=list)
    narrative_timeline: list[NarrativeTimelineItemRead] = Field(default_factory=list)
    narrative_history: list[NarrativeHistoryItemRead] = Field(default_factory=list)
    narration_trace: NarrationTraceRead | None = None
    agent_outputs: list[AgentOutputRead] = Field(default_factory=list)
    context: LiveContextRead
