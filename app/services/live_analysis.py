from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from sqlalchemy.orm import Session

from app.ml.match_state_adjuster import (
    load_match_state_adjuster_model_bundle,
    score_live_match_state_adjuster_with_bundle,
)
from app.ml.horizon_card_classifier import (
    load_horizon_card_model_bundle,
    score_live_horizon_card_model_with_bundle,
)
from app.ml.model_card_booster import load_card_model_bundle, score_live_card_model_with_bundle
from app.ml.player_form_index import (
    load_player_form_index_model_bundle,
    score_live_player_form_index_with_bundle,
)
from app.repositories.live import LiveAnalyticsRepository, PlayerBaseline, TeamBaseline, normalize_name
from app.schemas.live import (
    AgentOutputRead,
    LiveContextRead,
    LiveIncidentRead,
    LiveMatchAnalysisRead,
    LiveMatchHeaderRead,
    LiveMatchSearchItem,
    LiveSearchResponse,
    LiveStatPairRead,
    ModelCardRead,
    TeamBaselineRead,
)
from app.services.betsapi import BetsApiClient, BetsApiError, build_timer_label, coerce_float, coerce_int
from app.services.live_narration import LiveNarrationService


TEAM_MINUTE_PATTERN = re.compile(r"(?P<minute>\d+)'(?:\+\d+)?\s*-\s*(?P<detail>.+)")
PLAYER_TEAM_PATTERN = re.compile(r"(?P<player>[^(]+)\((?P<team>[^)]+)\)")


@dataclass(slots=True)
class ModelDefinition:
    name: str
    label: str
    category: str
    mode: str


MODEL_DEFINITIONS: list[ModelDefinition] = [
    ModelDefinition("player_baseline_engine", "Player Baseline", "Player", "hybrid"),
    ModelDefinition("player_form_index", "Player Form Index", "Player", "hybrid"),
    ModelDefinition("match_state_adjuster", "Match State Adjuster", "Context", "hybrid"),
    ModelDefinition("next_action_predictor", "Next Action Predictor", "Sequence", "classification"),
    ModelDefinition("next_zone_predictor", "Next Zone Predictor", "Sequence", "classification"),
    ModelDefinition("possession_value_engine", "Possession Value Engine", "Possession", "hybrid"),
    ModelDefinition("chance_creation_model", "Chance Creation Model", "Attack", "classification"),
    ModelDefinition("shot_outcome_model", "Shot Outcome Model", "Finishing", "classification"),
    ModelDefinition("finishing_oe_model", "Finishing Over Expected", "Finishing", "regression"),
    ModelDefinition("goalkeeper_shotstop_model", "Goalkeeper Shotstop", "Goalkeeper", "regression"),
    ModelDefinition("press_effectiveness_model", "Press Effectiveness", "Pressure", "hybrid"),
    ModelDefinition("transition_attack_model", "Transition Attack", "Transition", "classification"),
    ModelDefinition("transition_defense_model", "Transition Defense", "Transition", "classification"),
    ModelDefinition("defensive_disruption_score", "Defensive Disruption", "Defense", "rule-based"),
    ModelDefinition("team_style_classifier", "Team Style Classifier", "Style", "classification"),
    ModelDefinition("formation_effectiveness_model", "Formation Effectiveness", "Tactical", "hybrid"),
    ModelDefinition("tactical_shift_impact_model", "Tactical Shift Impact", "Tactical", "hybrid"),
    ModelDefinition("role_suitability_model", "Role Suitability", "Tactical", "hybrid"),
    ModelDefinition("pair_synergy_model", "Pair Synergy", "Network", "hybrid"),
    ModelDefinition("passing_network_influence", "Passing Network Influence", "Network", "graph"),
    ModelDefinition("matchup_advantage_model", "Matchup Advantage", "Context", "hybrid"),
    ModelDefinition("momentum_shift_model", "Momentum Shift", "Realtime", "hybrid"),
    ModelDefinition("fatigue_proxy_model", "Fatigue Proxy", "Behavior", "rule-based"),
    ModelDefinition("card_risk_model", "Card Risk", "Discipline", "classification"),
    ModelDefinition("substitution_impact_model", "Substitution Impact", "Tactical", "hybrid"),
    ModelDefinition("sequence_pattern_miner", "Sequence Pattern Miner", "Sequence", "sequence"),
    ModelDefinition("performance_anomaly_detector", "Performance Anomaly Detector", "Monitoring", "anomaly"),
    ModelDefinition("clutch_performance_model", "Clutch Performance", "Context", "hybrid"),
    ModelDefinition("player_involvement_forecast", "Player Involvement Forecast", "Player", "forecast"),
    ModelDefinition("next_dangerous_event_model", "Next Dangerous Event", "Realtime", "classification"),
    ModelDefinition("threat_escalation_model", "Threat Escalation", "Realtime", "classification"),
    ModelDefinition("narrative_feature_builder", "Narrative Feature Builder", "LLM", "rule-based"),
    ModelDefinition("agent_confidence_model", "Agent Confidence", "LLM", "classification"),
    ModelDefinition("realtime_alert_priority_model", "Realtime Alert Priority", "Realtime", "ranking"),
    ModelDefinition("player_behavior_profile_model", "Player Behavior Profile", "Behavior", "hybrid"),
    ModelDefinition("territorial_control_proxy", "Territorial Control Proxy", "Spatial", "rule-based"),
    ModelDefinition("space_occupation_score", "Space Occupation Score", "Spatial", "hybrid"),
    ModelDefinition("shot_pressure_context_model", "Shot Pressure Context", "Spatial", "hybrid"),
    ModelDefinition("counterpress_recovery_model", "Counterpress Recovery", "Pressure", "hybrid"),
    ModelDefinition("second_ball_rebound_model", "Second Ball Rebound", "Transition", "classification"),
]


class LiveMatchAnalysisService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.client = BetsApiClient()
        self.repository = LiveAnalyticsRepository(session)

    def search_live_matches(self, team_query: str) -> LiveSearchResponse:
        envelope = self.client.get_inplay(sport_id=1)
        results = envelope.payload.get("results") or []
        normalized_query = normalize_name(team_query)
        items: list[LiveMatchSearchItem] = []
        for item in results:
            home_name = dig_name(item, "home")
            away_name = dig_name(item, "away")
            if not home_name or not away_name:
                continue
            matches = []
            if normalized_query in normalize_name(home_name):
                matches.append(("home", home_name))
            if normalized_query in normalize_name(away_name):
                matches.append(("away", away_name))
            if not matches:
                continue
            focus_side, focus_team_name = matches[0]
            items.append(
                LiveMatchSearchItem(
                    event_id=str(item.get("id")),
                    sport_id=str(item.get("sport_id")) if item.get("sport_id") is not None else None,
                    league_name=dig_name(item, "league"),
                    league_country_code=dig_dict(item, "league").get("cc") if isinstance(dig_dict(item, "league"), dict) else None,
                    home_team_name=home_name,
                    away_team_name=away_name,
                    score=item.get("ss"),
                    time_status=str(item.get("time_status")) if item.get("time_status") is not None else None,
                    timer_label=build_timer_label(item),
                    focus_team_name=focus_team_name,
                    focus_side=focus_side,
                    matched_on="team_name",
                    raw=item,
                )
            )

        return LiveSearchResponse(
            query=team_query,
            total=len(items),
            stale=envelope.stale,
            warning=envelope.warning,
            items=items[:20],
        )

    def get_live_match_analysis(self, event_id: str, *, focus_team_name: str | None = None) -> LiveMatchAnalysisRead:
        inplay_envelope = self.client.get_inplay(sport_id=1)
        view_envelope = self.client.get_event_view(event_id)
        history_envelope = self.client.get_event_history(event_id, qty=10)
        try:
            lineup_envelope = self.client.get_event_lineup(event_id)
        except BetsApiError:
            lineup_envelope = None

        if not inplay_envelope or not view_envelope or not history_envelope:
            raise BetsApiError(f"Nao foi possivel consolidar os dados realtime para event_id={event_id}")

        selected_inplay = find_by_event_id(inplay_envelope.payload.get("results") or [], event_id)
        view_results = view_envelope.payload.get("results") or []
        if not view_results:
            raise BetsApiError(f"Nenhum resultado encontrado para event_id={event_id}")
        view_payload = view_results[0]
        history_payload = history_envelope.payload.get("results") or {}

        lineup_payload = lineup_envelope.payload.get("results") if lineup_envelope else None
        lineup_warning = lineup_envelope.warning if lineup_envelope else None

        focus_side = resolve_focus_side(view_payload, focus_team_name)
        focus_team_name = dig_name(view_payload, focus_side)
        opponent_side = "away" if focus_side == "home" else "home"
        home_baseline = self.repository.find_best_team(dig_name(view_payload, "home"))
        away_baseline = self.repository.find_best_team(dig_name(view_payload, "away"))
        incidents = parse_incidents(view_payload.get("events") or [])
        extracted_player_names = unique_preserve_order(
            [incident.player_name for incident in incidents if incident.player_name]
        )[:5]
        matched_player_profiles = [
            (player_name, self.repository.find_best_player(player_name))
            for player_name in extracted_player_names
        ]

        state = build_state_snapshot(
            event_id=event_id,
            selected_inplay=selected_inplay,
            view_payload=view_payload,
            focus_side=focus_side,
            focus_team_name=focus_team_name,
            opponent_side=opponent_side,
            focus_baseline=home_baseline if focus_side == "home" else away_baseline,
            opponent_baseline=away_baseline if focus_side == "home" else home_baseline,
            incidents=incidents,
            lineup_payload=lineup_payload,
            matched_player_profiles=matched_player_profiles,
        )

        model_cards = build_model_cards(state)
        alerts = build_alerts(state, model_cards)
        agent_outputs = build_agent_outputs(state, model_cards, alerts, history_payload)

        warning_messages = [
            value
            for value in [inplay_envelope.warning, view_envelope.warning, history_envelope.warning, lineup_warning]
            if value
        ]
        context = LiveContextRead(
            stale=any([inplay_envelope.stale, view_envelope.stale, history_envelope.stale]),
            warning=" | ".join(unique_preserve_order(warning_messages)) if warning_messages else None,
            local_source_note=state["local_note"],
            home_baseline=TeamBaselineRead.model_validate(home_baseline.to_dict()),
            away_baseline=TeamBaselineRead.model_validate(away_baseline.to_dict()),
            h2h_matches=simplify_history_rows(history_payload.get("h2h") or []),
            home_recent_matches=simplify_history_rows(history_payload.get("home") or []),
            away_recent_matches=simplify_history_rows(history_payload.get("away") or []),
            extracted_players=extracted_player_names,
            matched_local_players=[
                profile.to_dict() for _player_name, profile in matched_player_profiles if profile.local_player_id
            ],
        )

        header = LiveMatchHeaderRead(
            event_id=event_id,
            league_name=dig_name(view_payload, "league"),
            league_country_code=dig_dict(view_payload, "league").get("cc") if isinstance(dig_dict(view_payload, "league"), dict) else None,
            home_team_name=dig_name(view_payload, "home"),
            away_team_name=dig_name(view_payload, "away"),
            focus_team_name=focus_team_name,
            focus_side=focus_side,
            score=view_payload.get("ss") or (selected_inplay or {}).get("ss"),
            time_status=str((selected_inplay or {}).get("time_status") or view_payload.get("time_status") or ""),
            timer_label=build_timer_label(selected_inplay or {}) or state["derived_clock_label"],
            kickoff_epoch=coerce_int(view_payload.get("time")),
            venue=dig_dict(view_payload, "extra").get("stadium") if isinstance(dig_dict(view_payload, "extra"), dict) else None,
            referee=dig_dict(dig_dict(view_payload, "extra"), "referee").get("name")
            if isinstance(dig_dict(dig_dict(view_payload, "extra"), "referee"), dict)
            else None,
            round_name=dig_dict(view_payload, "extra").get("round") if isinstance(dig_dict(view_payload, "extra"), dict) else None,
        )

        analysis = LiveMatchAnalysisRead(
            header=header,
            stats=build_stats_pairs(view_payload.get("stats") or {}, focus_side),
            incidents=incidents[:25],
            alerts=alerts,
            model_cards=model_cards,
            agent_outputs=agent_outputs,
            context=context,
        )
        return LiveNarrationService().enrich_analysis(analysis)


def build_state_snapshot(
    *,
    event_id: str,
    selected_inplay: dict[str, Any] | None,
    view_payload: dict[str, Any],
    focus_side: str,
    focus_team_name: str,
    opponent_side: str,
    focus_baseline: TeamBaseline,
    opponent_baseline: TeamBaseline,
    incidents: list[LiveIncidentRead],
    lineup_payload: dict[str, Any] | None,
    matched_player_profiles: list[tuple[str, PlayerBaseline]],
) -> dict[str, Any]:
    stats = view_payload.get("stats") or {}
    focus_stats = stats_for_side(stats, focus_side)
    opponent_stats = stats_for_side(stats, opponent_side)
    home_score, away_score = parse_score(view_payload.get("ss"))
    focus_score = home_score if focus_side == "home" else away_score
    opponent_score = away_score if focus_side == "home" else home_score
    minute = coerce_int(dig_dict(selected_inplay or {}, "timer").get("tm") if isinstance(dig_dict(selected_inplay or {}, "timer"), dict) else None)
    if minute is None:
        minute = max((incident.minute or 0 for incident in incidents), default=0)
    score_diff = focus_score - opponent_score

    focus_attack_intensity = (
        safe_num(focus_stats.get("dangerous_attacks")) * 1.4
        + safe_num(focus_stats.get("attacks")) * 0.35
        + safe_num(focus_stats.get("on_target")) * 5.0
        + safe_num(focus_stats.get("corners")) * 2.2
    )
    opponent_attack_intensity = (
        safe_num(opponent_stats.get("dangerous_attacks")) * 1.4
        + safe_num(opponent_stats.get("attacks")) * 0.35
        + safe_num(opponent_stats.get("on_target")) * 5.0
        + safe_num(opponent_stats.get("corners")) * 2.2
    )
    focus_live_xg_proxy = (
        safe_num(focus_stats.get("on_target")) * 0.31
        + safe_num(focus_stats.get("off_target")) * 0.08
        + safe_num(focus_stats.get("shots_blocked")) * 0.07
        + safe_num(focus_stats.get("corners")) * 0.05
        + safe_num(focus_stats.get("penalties")) * 0.75
    )
    opponent_live_xg_proxy = (
        safe_num(opponent_stats.get("on_target")) * 0.31
        + safe_num(opponent_stats.get("off_target")) * 0.08
        + safe_num(opponent_stats.get("shots_blocked")) * 0.07
        + safe_num(opponent_stats.get("corners")) * 0.05
        + safe_num(opponent_stats.get("penalties")) * 0.75
    )

    recent_incidents = [incident for incident in incidents if incident.minute is not None and incident.minute >= max(0, minute - 10)]
    focus_recent_emphasis = sum(1.0 for incident in recent_incidents if incident.team_name == focus_team_name)
    opponent_recent_emphasis = sum(1.0 for incident in recent_incidents if incident.team_name and incident.team_name != focus_team_name)
    momentum_delta = (
        (focus_attack_intensity - opponent_attack_intensity) * 0.03
        + (safe_num(focus_stats.get("possession_rt")) - safe_num(opponent_stats.get("possession_rt"))) * 0.22
        + (focus_recent_emphasis - opponent_recent_emphasis) * 4.0
    )

    focus_player_profile, focus_player_name, focus_player_recent_mentions = select_focus_player_profile(
        recent_incidents,
        matched_player_profiles,
        focus_team_name=focus_team_name,
    )
    lineup_focus = dig_dict(lineup_payload or {}, focus_side) if isinstance(lineup_payload, dict) else {}

    completeness = 0.25
    completeness += 0.2 if stats else 0.0
    completeness += 0.15 if incidents else 0.0
    completeness += 0.1 if lineup_payload else 0.0
    completeness += 0.15 if focus_baseline.match_sample else 0.0
    completeness += 0.1 if matched_player_profiles else 0.0
    completeness += 0.05 if selected_inplay else 0.0

    return {
        "event_id": event_id,
        "focus_side": focus_side,
        "focus_team_name": focus_team_name,
        "opponent_team_name": dig_name(view_payload, opponent_side),
        "minute": minute,
        "score_diff": score_diff,
        "focus_score": focus_score,
        "opponent_score": opponent_score,
        "focus_stats": focus_stats,
        "opponent_stats": opponent_stats,
        "focus_attack_intensity": focus_attack_intensity,
        "opponent_attack_intensity": opponent_attack_intensity,
        "focus_live_xg_proxy": focus_live_xg_proxy,
        "opponent_live_xg_proxy": opponent_live_xg_proxy,
        "momentum_delta": momentum_delta,
        "focus_baseline": focus_baseline,
        "opponent_baseline": opponent_baseline,
        "focus_player_profile": focus_player_profile,
        "focus_player_name": focus_player_name,
        "focus_player_recent_mentions": focus_player_recent_mentions,
        "incidents": incidents,
        "recent_incidents": recent_incidents,
        "lineup_focus": lineup_focus,
        "selected_inplay": selected_inplay or {},
        "completeness": min(1.0, completeness),
        "derived_clock_label": f"{minute:02d}:00" if minute is not None else None,
        "local_note": build_local_note(focus_baseline, opponent_baseline, focus_player_profile),
    }


def build_model_cards(state: dict[str, Any]) -> list[ModelCardRead]:
    cards: list[ModelCardRead] = []
    for definition in MODEL_DEFINITIONS:
        cards.append(build_model_card(definition, state))
    return cards


def build_model_card(definition: ModelDefinition, state: dict[str, Any]) -> ModelCardRead:
    minute = float(state["minute"] or 0)
    focus_stats = state["focus_stats"]
    opponent_stats = state["opponent_stats"]
    focus_baseline: TeamBaseline = state["focus_baseline"]
    opponent_baseline: TeamBaseline = state["opponent_baseline"]
    focus_player: PlayerBaseline | None = state["focus_player_profile"]
    completeness = float(state["completeness"])
    focus_possession = safe_num(focus_stats.get("possession_rt"))
    focus_attacks = safe_num(focus_stats.get("attacks"))
    focus_dangerous_attacks = safe_num(focus_stats.get("dangerous_attacks"))
    focus_on_target = safe_num(focus_stats.get("on_target"))
    focus_off_target = safe_num(focus_stats.get("off_target"))
    focus_corners = safe_num(focus_stats.get("corners"))
    focus_cards = safe_num(focus_stats.get("yellowcards")) + safe_num(focus_stats.get("redcards")) * 2.5
    focus_subs = safe_num(focus_stats.get("substitutions"))
    focus_saves = safe_num(focus_stats.get("saves"))

    opponent_on_target = safe_num(opponent_stats.get("on_target"))
    opponent_dangerous_attacks = safe_num(opponent_stats.get("dangerous_attacks"))
    opponent_cards = safe_num(opponent_stats.get("yellowcards")) + safe_num(opponent_stats.get("redcards")) * 2.5

    baseline_shots = focus_baseline.avg_shots_for or 0.0
    baseline_xg = focus_baseline.avg_xg_for or 0.0
    baseline_progressive = focus_baseline.avg_progressive_actions or 0.0
    baseline_pressures = focus_baseline.avg_pressures or 0.0
    baseline_cards = focus_baseline.avg_cards or 0.0

    attack_share = safe_share(state["focus_attack_intensity"], state["focus_attack_intensity"] + state["opponent_attack_intensity"])
    xg_gap = state["focus_live_xg_proxy"] - state["opponent_live_xg_proxy"]
    score_diff = state["score_diff"]
    recent_focus_count = sum(1 for incident in state["recent_incidents"] if incident.team_name == state["focus_team_name"])
    recent_named_players = [incident.player_name for incident in state["recent_incidents"] if incident.player_name]
    focus_player_name = state.get("focus_player_name") or (focus_player.local_player_name if focus_player else None)
    focus_player_recent_mentions = int(state.get("focus_player_recent_mentions") or 0)

    score = 50.0
    confidence = completeness
    trend = "steady"
    signals: list[str] = []
    fallback: str | None = None
    status = "ok"

    if definition.name == "player_baseline_engine":
        ml_bundle = load_card_model_bundle("player_baseline_engine")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("player_baseline_engine", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        elif focus_player and focus_player.match_sample:
            score = bounded_score(
                50
                + focus_player_recent_mentions * 5
                + (focus_player.avg_progressive_actions or 0) * 2
                + focus_on_target * 4
                - (focus_player.avg_cards or 0) * 12
            )
            signals = [
                f"{focus_player_recent_mentions} menções recentes de {focus_player_name or focus_player.local_player_name}",
                f"baseline local de progressão: {focus_player.avg_progressive_actions}",
                f"xg médio local: {focus_player.avg_xg}",
            ]
        else:
            score = bounded_score(45 + attack_share * 18)
            confidence *= 0.45
            fallback = "Sem match confiável de jogador local; usando proxy de volume ofensivo do time."
    elif definition.name == "player_form_index":
        ml_bundle = load_player_form_index_model_bundle()
        if ml_bundle and focus_player:
            ml_prediction = score_live_player_form_index_with_bundle(state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(48 + xg_gap * 22 + recent_focus_count * 4)
            confidence *= 0.62 if focus_player else 0.38
            fallback = None if focus_player else "Sem granularidade individual realtime; usando forma coletiva recente."
    elif definition.name == "match_state_adjuster":
        ml_bundle = load_match_state_adjuster_model_bundle()
        if ml_bundle:
            ml_prediction = score_live_match_state_adjuster_with_bundle(state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(50 + score_diff * 10 + (90 - minute) * 0.12)
            signals = [f"diferenca no placar: {score_diff}", f"minuto corrente: {int(minute)}"]
    elif definition.name == "next_action_predictor":
        ml_bundle = load_card_model_bundle("next_action_predictor")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("next_action_predictor", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(42 + attack_share * 42 + focus_possession * 0.18)
        trend = choose_trend(score)
    elif definition.name == "next_zone_predictor":
        ml_bundle = load_card_model_bundle("next_zone_predictor")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("next_zone_predictor", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(38 + focus_dangerous_attacks * 0.55 + focus_possession * 0.2)
    elif definition.name == "possession_value_engine":
        ml_bundle = load_card_model_bundle("possession_value_engine")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("possession_value_engine", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(35 + state["focus_live_xg_proxy"] * 28 + focus_dangerous_attacks * 0.35)
    elif definition.name == "chance_creation_model":
        ml_bundle = load_card_model_bundle("chance_creation_model")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("chance_creation_model", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(30 + focus_corners * 4 + focus_dangerous_attacks * 0.45 + focus_on_target * 8)
    elif definition.name == "shot_outcome_model":
        ml_bundle = load_card_model_bundle("shot_outcome_model")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("shot_outcome_model", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            score = bounded_score(28 + state["focus_live_xg_proxy"] * 30 + focus_on_target * 7)
    elif definition.name == "finishing_oe_model":
        ml_bundle = load_card_model_bundle("finishing_oe_model")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("finishing_oe_model", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            goals_minus_proxy = state["focus_score"] - state["focus_live_xg_proxy"]
            score = bounded_score(50 + goals_minus_proxy * 18)
            signals = [f"gols - xg proxy: {goals_minus_proxy:.2f}"]
    elif definition.name == "goalkeeper_shotstop_model":
        ml_bundle = load_card_model_bundle("goalkeeper_shotstop_model")
        if ml_bundle:
            ml_prediction = score_live_card_model_with_bundle("goalkeeper_shotstop_model", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo treinado ativo; regra original mantida como fallback."
        else:
            saves_delta = focus_saves - max(0.0, opponent_on_target - state["opponent_score"])
            score = bounded_score(52 + saves_delta * 12)
        trend = choose_trend(score)
    elif definition.name == "press_effectiveness_model":
        score = bounded_score(
            44
            + (baseline_pressures * 0.8 if baseline_pressures else 0)
            + (safe_num(opponent_stats.get("ball_safe")) - safe_num(focus_stats.get("ball_safe"))) * -0.05
            + attack_share * 16
        )
    elif definition.name == "transition_attack_model":
        directness = safe_share(focus_dangerous_attacks, max(1.0, focus_attacks))
        score = bounded_score(42 + directness * 40 + focus_on_target * 4)
    elif definition.name == "transition_defense_model":
        score = bounded_score(58 - safe_share(opponent_dangerous_attacks, max(1.0, safe_num(opponent_stats.get("attacks")))) * 45 - opponent_on_target * 4)
    elif definition.name == "defensive_disruption_score":
        score = bounded_score(46 + (focus_baseline.avg_ball_recoveries or 0) * 2 - opponent_dangerous_attacks * 0.35)
    elif definition.name == "team_style_classifier":
        style_score = attack_share * 40 + safe_share(focus_possession, 100) * 30 + safe_share(focus_corners, max(1.0, focus_corners + safe_num(opponent_stats.get("corners")))) * 20
        score = bounded_score(35 + style_score)
        signals = [classify_team_style(state)]
    elif definition.name == "formation_effectiveness_model":
        formation = str(dig_dict(state["lineup_focus"], "formation") or "desconhecida")
        score = bounded_score(45 + attack_share * 26 + focus_subs * 1.5)
        signals = [f"formacao realtime: {formation}"]
        confidence *= 0.8 if formation != "desconhecida" else 0.45
        fallback = None if formation != "desconhecida" else "Lineup indisponível; avaliando apenas rendimento coletivo."
    elif definition.name == "tactical_shift_impact_model":
        score = bounded_score(38 + focus_subs * 6 + recent_focus_count * 4)
        confidence *= 0.75 if focus_subs else 0.45
        fallback = None if focus_subs else "Sem evidência explícita de ajuste tático além do volume recente."
    elif definition.name == "role_suitability_model":
        score = bounded_score(48 + (focus_player.avg_progressive_actions if focus_player and focus_player.avg_progressive_actions else 0) * 3)
        confidence *= 0.82 if focus_player else 0.35
        fallback = None if focus_player else "Sem player matchado com confiança para avaliar aderência de função."
    elif definition.name == "pair_synergy_model":
        lineup_count = len(dig_dict(state["lineup_focus"], "startinglineup") or [])
        score = bounded_score(42 + lineup_count * 0.7 + recent_focus_count * 3)
        confidence *= 0.55
        fallback = "Sem grafo realtime de passes; usando estabilidade de escalação e coesão de eventos."
    elif definition.name == "passing_network_influence":
        score = bounded_score(40 + focus_possession * 0.3 + focus_attacks * 0.12)
        confidence *= 0.52
        fallback = "Sem rede de passes minuto a minuto; usando proxies de posse e progressão."
    elif definition.name == "matchup_advantage_model":
        baseline_gap = (focus_baseline.win_rate or 0.5) - (opponent_baseline.win_rate or 0.5)
        score = bounded_score(50 + baseline_gap * 30 + xg_gap * 18 + score_diff * 8)
    elif definition.name == "momentum_shift_model":
        score = bounded_score(50 + state["momentum_delta"])
        trend = choose_trend(score)
    elif definition.name == "fatigue_proxy_model":
        score = bounded_score(22 + minute * 0.55 + focus_cards * 4 - focus_subs * 3)
        status = "watch" if score >= 68 else "ok"
    elif definition.name == "card_risk_model":
        ml_bundle = load_horizon_card_model_bundle("card_risk_model")
        if ml_bundle:
            ml_prediction = score_live_horizon_card_model_with_bundle("card_risk_model", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo supervisionado com label natural ativo; regra original mantida como fallback."
        else:
            score = bounded_score(20 + focus_cards * 14 + safe_num(focus_stats.get("fouls")) * 1.2 + minute * 0.18)
        status = "risk" if score >= 72 else "watch" if score >= 58 else "ok"
    elif definition.name == "substitution_impact_model":
        score = bounded_score(40 + focus_subs * 7 + max(0, state["momentum_delta"]) * 0.4)
        confidence *= 0.82 if focus_subs else 0.4
        fallback = None if focus_subs else "Sem substituição registrada ainda; modelo ancorado no contexto do banco."
    elif definition.name == "sequence_pattern_miner":
        score = bounded_score(46 + recent_focus_count * 5 + focus_corners * 2)
        signals = [classify_sequence_pattern(state)]
    elif definition.name == "performance_anomaly_detector":
        anomaly_gap = (focus_on_target + focus_off_target) - baseline_shots
        score = bounded_score(50 + anomaly_gap * 6 + (state["focus_live_xg_proxy"] - baseline_xg) * 14)
    elif definition.name == "clutch_performance_model":
        closeness = 1.0 if abs(score_diff) <= 1 else 0.3
        score = bounded_score(35 + closeness * 25 + max(0, minute - 70) * 0.5 + attack_share * 20)
    elif definition.name == "player_involvement_forecast":
        score = bounded_score(42 + len(recent_named_players) * 6 + focus_on_target * 2)
        confidence *= 0.78 if focus_player else 0.34
        fallback = None if focus_player else "Sem feed individual detalhado; forecast baseado em menções textuais e ritmo do time."
    elif definition.name == "next_dangerous_event_model":
        ml_bundle = load_horizon_card_model_bundle("next_dangerous_event_model")
        if ml_bundle:
            ml_prediction = score_live_horizon_card_model_with_bundle("next_dangerous_event_model", state, ml_bundle)
            score = ml_prediction.score
            confidence = max(confidence, ml_prediction.confidence)
            signals = ml_prediction.signals
            fallback = "Modelo supervisionado com label natural ativo; regra original mantida como fallback."
        else:
            score = bounded_score(30 + state["focus_live_xg_proxy"] * 24 + state["momentum_delta"] * 0.45 + focus_dangerous_attacks * 0.3)
        trend = choose_trend(score)
    elif definition.name == "threat_escalation_model":
        score = bounded_score(28 + recent_focus_count * 6 + focus_on_target * 7 + focus_corners * 2.5)
        trend = choose_trend(score)
    elif definition.name == "narrative_feature_builder":
        score = bounded_score(30 + len(state["incidents"]) * 1.6 + completeness * 40)
    elif definition.name == "agent_confidence_model":
        score = bounded_score(20 + completeness * 65)
        confidence = completeness
    elif definition.name == "realtime_alert_priority_model":
        score = bounded_score(
            20
            + max(0, minute - 65) * 0.5
            + abs(score_diff) * 3
            + build_alert_seed(state) * 18
        )
        status = "hot" if score >= 78 else "watch" if score >= 60 else "ok"
    elif definition.name == "player_behavior_profile_model":
        score = bounded_score(40 + focus_cards * 8 + len(recent_named_players) * 4 + safe_num(focus_stats.get("fouls")) * 1.5)
        confidence *= 0.72 if recent_named_players else 0.3
        fallback = None if recent_named_players else "Sem player-level feed contínuo; perfil inferido do ritmo coletivo."
    elif definition.name == "territorial_control_proxy":
        score = bounded_score(26 + focus_possession * 0.45 + attack_share * 28)
        trend = choose_trend(score)
    elif definition.name == "space_occupation_score":
        score = bounded_score(35 + focus_dangerous_attacks * 0.35 + focus_possession * 0.22)
        confidence *= 0.44
        fallback = "Sem 360 realtime; usando proxy de ocupação por posse, ataques e corners."
    elif definition.name == "shot_pressure_context_model":
        score = bounded_score(40 + safe_num(focus_stats.get("shots_blocked")) * 4 - opponent_cards * 2)
        confidence *= 0.48
        fallback = "Sem freeze frame realtime; pressão do chute estimada por bloqueios, faltas e cartões."
    elif definition.name == "counterpress_recovery_model":
        score = bounded_score(38 + (focus_baseline.avg_ball_recoveries or 0) * 3 + (focus_baseline.avg_pressures or 0) * 1.2 - safe_num(opponent_stats.get("ball_safe")) * 0.04)
        confidence *= 0.58
        fallback = "Sem cadeia evento-a-evento de posse; usando baseline local de recuperação e pressão."
    elif definition.name == "second_ball_rebound_model":
        score = bounded_score(34 + safe_num(focus_stats.get("shots_blocked")) * 5 + focus_corners * 3 + focus_off_target * 2)
        confidence *= 0.56

    summary = build_model_summary(definition, score, state)
    if not signals:
        signals = build_default_signals(state, definition)
    return ModelCardRead(
        name=definition.name,
        label=definition.label,
        category=definition.category,
        mode=definition.mode,
        score=round(score, 1),
        confidence=round(max(0.05, min(confidence, 1.0)), 2),
        status=status,
        trend=trend,
        summary=summary,
        signals=signals[:4],
        fallback=fallback,
    )


def build_alerts(state: dict[str, Any], model_cards: list[ModelCardRead]) -> list[str]:
    alerts: list[str] = []
    index = {card.name: card for card in model_cards}
    if index["next_dangerous_event_model"].score >= 74:
        alerts.append(
            f"Risco alto de evento perigoso para {state['focus_team_name']}: {index['next_dangerous_event_model'].score:.1f}/100."
        )
    if index["momentum_shift_model"].score >= 70:
        alerts.append(
            f"Momentum virou para {state['focus_team_name']} com pressão ofensiva crescente."
        )
    if index["card_risk_model"].score >= 72:
        alerts.append(
            f"Risco disciplinar elevado para {state['focus_team_name']} no minuto {state['minute']}."
        )
    if index["tactical_shift_impact_model"].score >= 67 and safe_num(state["focus_stats"].get("substitutions")) > 0:
        alerts.append("Mudança de banco com impacto tático perceptível no fluxo da partida.")
    if not alerts:
        alerts.append("Sem gatilho crítico agora; monitoramento contínuo ativo.")
    return alerts


def build_agent_outputs(
    state: dict[str, Any],
    model_cards: list[ModelCardRead],
    alerts: list[str],
    history_payload: dict[str, Any],
) -> list[AgentOutputRead]:
    card_map = {card.name: card for card in model_cards}
    focus_team = state["focus_team_name"]
    confidence = card_map["agent_confidence_model"].confidence
    return [
        AgentOutputRead(
            name="orchestrator_agent",
            label="Orchestrator Agent",
            summary=f"Pipeline consolidado para {focus_team} com {len(model_cards)} modelos ativos e {len(alerts)} alertas.",
            confidence=confidence,
            bullets=[
                f"prioridade de alerta {card_map['realtime_alert_priority_model'].score:.1f}",
                f"completude de sinal {state['completeness']:.2f}",
            ],
        ),
        AgentOutputRead(
            name="match_state_agent",
            label="Match State Agent",
            summary=f"Placar {state['focus_score']}-{state['opponent_score']} do ponto de vista de {focus_team}, minuto {state['minute']}.",
            confidence=confidence,
            bullets=[
                f"momento do jogo {card_map['match_state_adjuster'].score:.1f}",
                f"momentum {card_map['momentum_shift_model'].score:.1f}",
            ],
        ),
        AgentOutputRead(
            name="feature_interpretation_agent",
            label="Feature Interpretation Agent",
            summary=f"Territorial control {card_map['territorial_control_proxy'].score:.1f} e threat escalation {card_map['threat_escalation_model'].score:.1f}.",
            confidence=confidence,
            bullets=alerts[:2],
        ),
        AgentOutputRead(
            name="narrador_agent",
            label="Narrador Agent",
            summary=build_narrator_line(state, card_map),
            confidence=confidence,
            bullets=[incident.text for incident in state["incidents"][:2]],
        ),
        AgentOutputRead(
            name="comentarista_estatistico_agent",
            label="Comentarista Estatístico Agent",
            summary=build_stats_commentary(state, card_map),
            confidence=confidence,
            bullets=[
                f"xg proxy {state['focus_live_xg_proxy']:.2f} vs {state['opponent_live_xg_proxy']:.2f}",
                f"ataques perigosos {safe_num(state['focus_stats'].get('dangerous_attacks'))} vs {safe_num(state['opponent_stats'].get('dangerous_attacks'))}",
            ],
        ),
        AgentOutputRead(
            name="comentarista_comportamental_agent",
            label="Comentarista Comportamental Agent",
            summary=build_behavioral_commentary(state, card_map),
            confidence=max(0.25, confidence * 0.8),
            bullets=[card_map["player_behavior_profile_model"].summary, card_map["fatigue_proxy_model"].summary],
        ),
        AgentOutputRead(
            name="tactical_analyst_agent",
            label="Tactical Analyst Agent",
            summary=build_tactical_commentary(state, card_map),
            confidence=max(0.25, confidence * 0.82),
            bullets=[
                card_map["formation_effectiveness_model"].summary,
                card_map["tactical_shift_impact_model"].summary,
            ],
        ),
        AgentOutputRead(
            name="realtime_alert_agent",
            label="Realtime Alert Agent",
            summary=alerts[0],
            confidence=confidence,
            bullets=alerts,
        ),
        AgentOutputRead(
            name="context_retrieval_agent",
            label="Context Retrieval Agent",
            summary=f"{len(history_payload.get('h2h') or [])} confrontos diretos e históricos recentes disponíveis na BetsAPI.",
            confidence=max(0.2, confidence * 0.7),
            bullets=build_history_bullets(history_payload),
        ),
        AgentOutputRead(
            name="confidence_safety_agent",
            label="Confidence & Safety Agent",
            summary=build_confidence_commentary(state, card_map),
            confidence=confidence,
            bullets=[
                f"completude: {state['completeness']:.2f}",
                card_map["agent_confidence_model"].summary,
            ],
        ),
    ]


def build_stats_pairs(stats_payload: dict[str, Any], focus_side: str) -> list[LiveStatPairRead]:
    pairs: list[LiveStatPairRead] = []
    for name, label in [
        ("possession_rt", "Posse"),
        ("attacks", "Ataques"),
        ("dangerous_attacks", "Ataques perigosos"),
        ("goalattempts", "Tentativas"),
        ("on_target", "No alvo"),
        ("off_target", "Fora"),
        ("shots_blocked", "Bloqueios"),
        ("corners", "Escanteios"),
        ("yellowcards", "Amarelos"),
        ("redcards", "Vermelhos"),
        ("substitutions", "Substituicoes"),
        ("fouls", "Faltas"),
        ("saves", "Defesas"),
    ]:
        values = stats_payload.get(name)
        if not isinstance(values, list) or len(values) < 2:
            continue
        home_value = coerce_value(values[0])
        away_value = coerce_value(values[1])
        if focus_side == "home":
            focus_value, opponent_value = home_value, away_value
        else:
            focus_value, opponent_value = away_value, home_value
        pairs.append(
            LiveStatPairRead(
                name=name,
                label=label,
                home_value=home_value,
                away_value=away_value,
                focus_value=focus_value,
                opponent_value=opponent_value,
            )
        )
    return pairs


def parse_incidents(event_rows: list[dict[str, Any]]) -> list[LiveIncidentRead]:
    incidents: list[LiveIncidentRead] = []
    for item in reversed(event_rows):
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        minute = None
        detail = text
        match = TEAM_MINUTE_PATTERN.match(text)
        if match:
            minute = coerce_int(match.group("minute"))
            detail = match.group("detail")
        kind = classify_incident(text)
        team_name = extract_team_name(text)
        player_name = extract_player_name(text)
        incidents.append(
            LiveIncidentRead(
                incident_id=str(item.get("id")) if item.get("id") is not None else None,
                minute=minute,
                kind=kind,
                team_name=team_name,
                player_name=player_name,
                emphasis=emphasis_for_kind(kind),
                text=text,
            )
        )
    return incidents


def parse_score(score: Any) -> tuple[int, int]:
    if not isinstance(score, str) or "-" not in score:
        return 0, 0
    left, right = score.split("-", 1)
    return coerce_int(left) or 0, coerce_int(right) or 0


def stats_for_side(stats_payload: dict[str, Any], side: str) -> dict[str, float]:
    index = 0 if side == "home" else 1
    values: dict[str, float] = {}
    for key, raw_pair in stats_payload.items():
        if isinstance(raw_pair, list) and len(raw_pair) > index:
            values[key] = safe_num(raw_pair[index])
    return values


def safe_num(value: Any) -> float:
    number = coerce_float(value)
    return number if number is not None else 0.0


def safe_share(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def coerce_value(value: Any) -> float | int | str | None:
    float_value = coerce_float(value)
    if float_value is not None:
        return int(float_value) if float_value.is_integer() else round(float_value, 2)
    int_value = coerce_int(value)
    if int_value is not None:
        return int_value
    return value


def bounded_score(raw_value: float) -> float:
    return max(0.0, min(100.0, raw_value))


def choose_trend(score: float) -> str:
    if score >= 67:
        return "up"
    if score <= 40:
        return "down"
    return "steady"


def build_default_signals(state: dict[str, Any], definition: ModelDefinition) -> list[str]:
    return [
        f"placar atual {state['focus_score']}-{state['opponent_score']}",
        f"minuto {state['minute']}",
        f"ataques perigosos {safe_num(state['focus_stats'].get('dangerous_attacks'))}",
        f"completude {state['completeness']:.2f}",
    ]


def build_model_summary(definition: ModelDefinition, score: float, state: dict[str, Any]) -> str:
    focus_team = state["focus_team_name"]
    if definition.name == "player_baseline_engine":
        focus_player_name = state.get("focus_player_name")
        if focus_player_name:
            return f"Player Baseline em {score:.1f}/100 para {focus_player_name} em {focus_team}."
    if definition.name == "team_style_classifier":
        return f"{focus_team} está jogando em estilo {classify_team_style(state)}."
    if definition.name == "momentum_shift_model":
        return f"Momentum em {score:.1f}/100 para {focus_team}, guiado por volume ofensivo e incidentes recentes."
    if definition.name == "next_dangerous_event_model":
        return f"Probabilidade proxy de próximo evento perigoso para {focus_team}: {score:.1f}/100."
    if definition.name == "realtime_alert_priority_model":
        return f"Prioridade de alerta ao vivo em {score:.1f}/100 para este recorte do jogo."
    return f"{definition.label} em {score:.1f}/100 para {focus_team}."


def classify_team_style(state: dict[str, Any]) -> str:
    possession = safe_num(state["focus_stats"].get("possession_rt"))
    dangerous = safe_num(state["focus_stats"].get("dangerous_attacks"))
    attacks = safe_num(state["focus_stats"].get("attacks"))
    if possession >= 58 and dangerous >= 45:
        return "controle territorial"
    if safe_share(dangerous, max(1.0, attacks)) >= 0.4:
        return "transicao vertical"
    if possession < 45 and dangerous >= 35:
        return "bloco medio com escapes"
    return "misto equilibrado"


def classify_sequence_pattern(state: dict[str, Any]) -> str:
    recent_texts = [incident.text.lower() for incident in state["recent_incidents"]]
    if sum("corner" in text for text in recent_texts) >= 2:
        return "cluster de bola parada"
    if sum("yellow card" in text for text in recent_texts) >= 2:
        return "sequencia disciplinar"
    if sum("goal" in text for text in recent_texts) >= 1:
        return "janela de finalizacao"
    return "padrao misto de progressao"


def build_alert_seed(state: dict[str, Any]) -> float:
    return (
        safe_num(state["focus_stats"].get("dangerous_attacks")) * 0.02
        + safe_num(state["focus_stats"].get("on_target")) * 0.6
        + max(0, state["momentum_delta"]) * 0.05
    )


def build_local_note(
    focus_baseline: TeamBaseline,
    opponent_baseline: TeamBaseline,
    focus_player: PlayerBaseline | None,
) -> str:
    note = (
        f"Baseline local de {focus_baseline.local_team_name or 'time foco'} "
        f"vs {opponent_baseline.local_team_name or 'oponente'} com amostra "
        f"{focus_baseline.match_sample}/{opponent_baseline.match_sample} partidas."
    )
    if focus_player and focus_player.local_player_name:
        note += f" Jogador foco local: {focus_player.local_player_name}."
    return note


def build_history_bullets(history_payload: dict[str, Any]) -> list[str]:
    bullets: list[str] = []
    for key, label in [("h2h", "H2H"), ("home", "Mandante"), ("away", "Visitante")]:
        rows = history_payload.get(key) or []
        if rows:
            bullets.append(f"{label}: {len(rows)} jogos recentes disponíveis.")
    return bullets or ["BetsAPI sem histórico adicional neste snapshot."]


def build_narrator_line(state: dict[str, Any], card_map: dict[str, ModelCardRead]) -> str:
    if state["score_diff"] > 0:
        lead_text = f"{state['focus_team_name']} controla a vantagem"
    elif state["score_diff"] < 0:
        lead_text = f"{state['focus_team_name']} corre atrás do placar"
    else:
        lead_text = f"jogo empatado para {state['focus_team_name']}"
    return (
        f"{lead_text}, com momentum {card_map['momentum_shift_model'].score:.1f} "
        f"e ameaça {card_map['next_dangerous_event_model'].score:.1f}."
    )


def build_stats_commentary(state: dict[str, Any], card_map: dict[str, ModelCardRead]) -> str:
    return (
        f"Volume ofensivo de {state['focus_team_name']} em {state['focus_attack_intensity']:.1f} "
        f"contra {state['opponent_attack_intensity']:.1f}; territorial control "
        f"{card_map['territorial_control_proxy'].score:.1f}."
    )


def build_behavioral_commentary(state: dict[str, Any], card_map: dict[str, ModelCardRead]) -> str:
    return (
        f"Perfil comportamental em {card_map['player_behavior_profile_model'].score:.1f} "
        f"e fadiga proxy em {card_map['fatigue_proxy_model'].score:.1f}."
    )


def build_tactical_commentary(state: dict[str, Any], card_map: dict[str, ModelCardRead]) -> str:
    return (
        f"Efeito de formação em {card_map['formation_effectiveness_model'].score:.1f}, "
        f"shift tático em {card_map['tactical_shift_impact_model'].score:.1f}."
    )


def build_confidence_commentary(state: dict[str, Any], card_map: dict[str, ModelCardRead]) -> str:
    if state["completeness"] >= 0.8:
        return "Sinal robusto para interpretação ao vivo."
    if state["completeness"] >= 0.55:
        return "Sinal útil, mas com lacunas parciais de feed ou lineup."
    return "Sinal fraco: conclusões fortes devem ser evitadas."


def simplify_history_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    simplified = []
    for row in rows[:6]:
        simplified.append(
            {
                "event_id": str(row.get("id")) if row.get("id") is not None else None,
                "league_name": dig_name(row, "league"),
                "home_team_name": dig_name(row, "home"),
                "away_team_name": dig_name(row, "away"),
                "score": row.get("ss"),
                "time_status": row.get("time_status"),
                "time": row.get("time"),
            }
        )
    return simplified


def unique_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def select_focus_player_profile(
    incidents: list[LiveIncidentRead],
    matched_player_profiles: list[tuple[str, PlayerBaseline]],
    *,
    focus_team_name: str,
) -> tuple[PlayerBaseline | None, str | None, int]:
    mention_counts: dict[str, int] = {}
    first_seen: dict[str, int] = {}
    for index, incident in enumerate(incidents):
        if incident.team_name != focus_team_name or not incident.player_name:
            continue
        player_name = incident.player_name
        mention_counts[player_name] = mention_counts.get(player_name, 0) + 1
        first_seen.setdefault(player_name, index)

    best_choice: tuple[PlayerBaseline, str, int, int, float] | None = None
    for raw_name, profile in matched_player_profiles:
        if not profile.local_player_id:
            continue
        mention_count = mention_counts.get(raw_name, 0)
        ranking = (
            mention_count,
            profile.match_sample,
            int(-(first_seen.get(raw_name, 10_000))),
            int((profile.avg_progressive_actions or 0) * 100),
        )
        if not best_choice or ranking > (
            best_choice[2],
            best_choice[3],
            best_choice[4],
            int((best_choice[0].avg_progressive_actions or 0) * 100),
        ):
            best_choice = (
                profile,
                raw_name,
                mention_count,
                profile.match_sample,
                float(-first_seen.get(raw_name, 10_000)),
            )

    if best_choice:
        return best_choice[0], best_choice[1], best_choice[2]

    for raw_name, profile in matched_player_profiles:
        if profile.local_player_id:
            return profile, raw_name, mention_counts.get(raw_name, 0)
    return None, None, 0


def find_by_event_id(items: list[dict[str, Any]], event_id: str) -> dict[str, Any] | None:
    for item in items:
        if str(item.get("id")) == str(event_id):
            return item
    return None


def resolve_focus_side(payload: dict[str, Any], focus_team_name: str | None) -> str:
    if not focus_team_name:
        return "home"
    normalized_focus = normalize_name(focus_team_name)
    if normalized_focus and normalized_focus in normalize_name(dig_name(payload, "away")):
        return "away"
    return "home"


def dig_dict(payload: dict[str, Any] | None, key: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    value = payload.get(key)
    return value if isinstance(value, dict) else {}


def dig_name(payload: dict[str, Any] | None, key: str) -> str:
    return str(dig_dict(payload, key).get("name") or "")


def classify_incident(text: str) -> str:
    lowered = text.lower()
    if "yellow card" in lowered:
        return "yellow_card"
    if "red card" in lowered:
        return "red_card"
    if "corner" in lowered:
        return "corner"
    if "goal" in lowered:
        return "goal"
    if "substitution" in lowered:
        return "substitution"
    if "free kick" in lowered:
        return "free_kick"
    if "cards" in lowered:
        return "segment_cards"
    if "goals" in lowered:
        return "segment_goals"
    return "incident"


def emphasis_for_kind(kind: str) -> str:
    if kind in {"goal", "red_card"}:
        return "hot"
    if kind in {"yellow_card", "corner", "substitution"}:
        return "watch"
    return "normal"


def extract_team_name(text: str) -> str | None:
    if " - " not in text:
        return None
    tail = text.rsplit(" - ", 1)[-1]
    player_match = PLAYER_TEAM_PATTERN.search(tail)
    if player_match:
        return player_match.group("team").strip()
    if tail and not tail[0].isdigit():
        return tail.strip()
    return None


def extract_player_name(text: str) -> str | None:
    player_match = PLAYER_TEAM_PATTERN.search(text)
    if not player_match:
        return None
    return player_match.group("player").strip(" -")
