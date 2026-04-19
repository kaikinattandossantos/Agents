from __future__ import annotations

from typing import Any

from app.schemas.statcore import (
    StatCoreCTARead,
    StatCoreBrandRead,
    StatCoreDifferentialRead,
    StatCoreHeroMetricRead,
    StatCoreLandingRead,
    StatCoreModelCatalogItemRead,
    StatCoreSimulationImpactRead,
    StatCoreSimulationStepRead,
)
from app.services.live_analysis import MODEL_DEFINITIONS


MODEL_DETAILS: dict[str, dict[str, str]] = {
    "player_baseline_engine": {
        "stage": "ML foundation ativa",
        "what_it_does": "Compara o protagonismo do jogador foco contra o baseline individual esperado naquele contexto.",
        "expected_input": "jogador foco, menções recentes, baseline local, volume ofensivo e finalizações no alvo",
        "expected_output": "score de ativação individual e confiança do match local do atleta",
    },
    "player_form_index": {
        "stage": "ML-trained",
        "what_it_does": "Mede a forma curta do jogador a partir de janelas recentes e histórico local comparável.",
        "expected_input": "xG gap, toques recentes, progressão, pressão, baseline individual e completude do feed",
        "expected_output": "índice de forma recente do jogador com leitura acima ou abaixo do esperado",
    },
    "match_state_adjuster": {
        "stage": "ML-trained",
        "what_it_does": "Recalibra toda a leitura do jogo com base em placar, relógio, mando, xG recente e vantagem numérica.",
        "expected_input": "placar do time foco, minuto, mando, xG gap, ataques perigosos, posse e cartões vermelhos",
        "expected_output": "score contextual do estado da partida e probabilidade implícita W/D/L",
    },
    "next_action_predictor": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Projeta a próxima ação mais provável do fluxo ofensivo ou defensivo do time foco.",
        "expected_input": "ritmo recente, posse, share de ataques, último evento, pressão e contexto territorial",
        "expected_output": "probabilidade de a próxima ação favorecer progressão, retenção, ruptura ou perda",
    },
    "next_zone_predictor": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Estima para qual zona do campo a jogada tende a migrar nos próximos eventos.",
        "expected_input": "coordenadas recentes, ataques perigosos, posse, corredor dominante e ganho territorial",
        "expected_output": "chance de avanço espacial para terço final, half-space, corredor ou área",
    },
    "possession_value_engine": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Valora a posse atual do time foco considerando progressão, ameaça e contexto de finalização.",
        "expected_input": "xG proxy, box entries, ataques perigosos, estado do jogo e duração da posse",
        "expected_output": "valor esperado da posse em andamento para gerar evento perigoso",
    },
    "chance_creation_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Mede se a sequência corrente está se convertendo em criação real de chance.",
        "expected_input": "corners, passes-chave proxy, ataques perigosos, chutes no alvo e presença no último terço",
        "expected_output": "score de criação de chance e tendência ofensiva imediata",
    },
    "shot_outcome_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Avalia a qualidade esperada do chute atual ou iminente.",
        "expected_input": "xG proxy, finalizações no alvo, pressão do lance, contexto espacial e sequência anterior",
        "expected_output": "probabilidade de desfecho favorável para o chute",
    },
    "finishing_oe_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Compara a conversão real do time com o nível de finalização esperado.",
        "expected_input": "gols marcados, xG proxy acumulado, volume de chutes e contexto do adversário",
        "expected_output": "saldo de finishing acima ou abaixo do esperado",
    },
    "goalkeeper_shotstop_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Lê a eficiência do goleiro contra o volume e a qualidade dos chutes sofridos.",
        "expected_input": "defesas, chutes no alvo sofridos, gols contra e contexto do chute",
        "expected_output": "score de shot stopping do goleiro do lado em análise",
    },
    "press_effectiveness_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Avalia se a pressão do time está realmente encurtando o rival e forçando erro.",
        "expected_input": "pressões, recuperações altas, segurança de bola do adversário e intensidade coletiva",
        "expected_output": "eficiência do pressing e capacidade de recuperação alta",
    },
    "transition_attack_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Mede o poder do time em atacar logo após recuperar a bola.",
        "expected_input": "verticalidade, ataques perigosos, chutes gerados após recuperação e ganho de metros",
        "expected_output": "potência de ataque em transição",
    },
    "transition_defense_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Lê a proteção do time contra contra-ataques e rupturas rápidas.",
        "expected_input": "ataques perigosos sofridos, chutes no alvo sofridos e estabilidade após perda",
        "expected_output": "resiliência defensiva em transição",
    },
    "defensive_disruption_score": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Quantifica o quanto a defesa está quebrando o fluxo ofensivo rival.",
        "expected_input": "recuperações, interceptações proxy, baseline de bolas recuperadas e ameaça sofrida",
        "expected_output": "nível de disrupção defensiva aplicado ao adversário",
    },
    "team_style_classifier": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Classifica o estilo de jogo atual do time a partir do comportamento ao vivo.",
        "expected_input": "posse, share de ataques, corners, verticalidade e territorialidade",
        "expected_output": "rótulo de estilo dominante e score de aderência",
    },
    "formation_effectiveness_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Relaciona a formação em campo com o rendimento coletivo observado naquele momento.",
        "expected_input": "formação, volume ofensivo, substituições e produtividade do sistema",
        "expected_output": "eficácia da formação atual do time foco",
    },
    "tactical_shift_impact_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Detecta se uma troca de peça ou ajuste de plano mudou o comportamento do time.",
        "expected_input": "substituições, eventos recentes, momentum e mudança de distribuição ofensiva",
        "expected_output": "impacto provável de ajuste tático recente",
    },
    "role_suitability_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Avalia se o jogador foco está sendo usado em um papel compatível com seu perfil.",
        "expected_input": "baseline individual, progressão, contexto tático, posição e exigência do jogo",
        "expected_output": "aderência do jogador ao papel atual",
    },
    "pair_synergy_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Lê a coesão entre pares e microparcerias que sustentam o jogo do time.",
        "expected_input": "estabilidade de lineup, frequência conjunta de ações e fluxo ofensivo recente",
        "expected_output": "força de sinergia entre duplas-chave da equipe",
    },
    "passing_network_influence": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Identifica quem mais organiza a rede de circulação e conexão do time.",
        "expected_input": "posse, ataques, distribuição de passes proxy e centralidade do fluxo",
        "expected_output": "nível de influência na rede de passe e dependência da equipe",
    },
    "matchup_advantage_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Combina força base e contexto live para medir vantagem relativa no confronto.",
        "expected_input": "win rate local, xG gap, placar e histórico comparável do adversário",
        "expected_output": "vantagem contextual de matchup para o time foco",
    },
    "momentum_shift_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Resume a virada de tendência emocional e estatística do jogo em um score contínuo.",
        "expected_input": "momentum delta, posse, incidentes recentes, ataques e pressão ofensiva",
        "expected_output": "força do momentum atual e direção da curva do jogo",
    },
    "fatigue_proxy_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Usa sinais indiretos para inferir desgaste físico e perda de intensidade.",
        "expected_input": "minuto, cartões, faltas, substituições e queda de volume",
        "expected_output": "proxy de fadiga e risco de perda de controle físico",
    },
    "card_risk_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Estima risco disciplinar de amarelo, vermelho ou sequência de faltas críticas.",
        "expected_input": "cartões, faltas, minuto, agressividade e contexto do placar",
        "expected_output": "score de risco disciplinar do time ou atleta em foco",
    },
    "substitution_impact_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Lê se as substituições melhoraram ou pioraram a capacidade de resposta do time.",
        "expected_input": "substituições, momentum, ritmo ofensivo e recorte antes/depois da troca",
        "expected_output": "impacto provável do banco no estado atual da partida",
    },
    "sequence_pattern_miner": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Detecta agrupamentos de sequência que merecem leitura narrativa ou alerta.",
        "expected_input": "eventos recentes, bola parada, cartões, chutes e recorrência de padrões",
        "expected_output": "rótulo da sequência dominante e intensidade do padrão",
    },
    "performance_anomaly_detector": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Aponta desvios relevantes em relação ao comportamento histórico esperado.",
        "expected_input": "shots, xG, baselines locais, progressão e intensidade recente",
        "expected_output": "nível de anomalia positiva ou negativa no desempenho",
    },
    "clutch_performance_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Mede capacidade de resposta quando o contexto da partida está mais tenso.",
        "expected_input": "placar apertado, minuto alto, ataques perigosos e reação sob pressão",
        "expected_output": "score de desempenho em momento clutch",
    },
    "player_involvement_forecast": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Projeta se o jogador foco tende a entrar ainda mais no jogo nos próximos lances.",
        "expected_input": "menções, toques recentes, chutes, contexto do time e baseline individual",
        "expected_output": "previsão de envolvimento do atleta na sequência",
    },
    "next_dangerous_event_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Estima a chance de o próximo evento virar um lance realmente perigoso.",
        "expected_input": "xG proxy, momentum, ataques perigosos e ritmo do jogo",
        "expected_output": "probabilidade de próximo evento perigoso a curtíssimo prazo",
    },
    "threat_escalation_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Mede a aceleração da ameaça ofensiva e não apenas o nível absoluto.",
        "expected_input": "ataques perigosos, corners, chutes no alvo e escalada recente do volume",
        "expected_output": "índice de escalada de ameaça para alerta e narração",
    },
    "narrative_feature_builder": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Converte os sinais analíticos em blocos narrativos para a camada de linguagem.",
        "expected_input": "incidentes, completude, modelos ativos, contexto e tendências",
        "expected_output": "features prontas para narrador, comentarista e resumos",
    },
    "agent_confidence_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Controla o quanto os agents podem afirmar algo com segurança.",
        "expected_input": "completude, fallback ativo, cobertura de dados e estabilidade dos sinais",
        "expected_output": "nível de confiança operacional para a camada de IA",
    },
    "realtime_alert_priority_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Prioriza o que merece virar push, highlight ou intervenção humana.",
        "expected_input": "minuto, placar, seed de alerta, escalada de ameaça e criticidade do evento",
        "expected_output": "prioridade de alerta ao vivo para operações e mídia",
    },
    "player_behavior_profile_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Lê padrão comportamental do jogador em confiança, agressividade e risco.",
        "expected_input": "cartões, faltas, menções, pressão, envolvimento e contexto emocional",
        "expected_output": "perfil comportamental ativo do atleta no jogo",
    },
    "territorial_control_proxy": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Resume domínio territorial em uma leitura simples e contínua.",
        "expected_input": "posse, share ofensivo, ataques perigosos e permanência em zonas avançadas",
        "expected_output": "score de controle territorial no recorte live",
    },
    "space_occupation_score": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Estima qualidade de ocupação de espaço mesmo sem 360 completo no feed.",
        "expected_input": "posse, corners, ataques, circulação e contexto espacial disponível",
        "expected_output": "nível de ocupação útil de espaços ofensivos e defensivos",
    },
    "shot_pressure_context_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Contextualiza a pressão do chute quando freeze frame não está totalmente disponível.",
        "expected_input": "bloqueios, faltas, cartões, pressão e qualidade da sequência do chute",
        "expected_output": "pressão contextual do arremate e qualidade do cenário do chute",
    },
    "counterpress_recovery_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Mede a capacidade de recuperar a bola logo após perder a posse.",
        "expected_input": "baseline de recuperação, pressão, segurança do rival e sequência pós-perda",
        "expected_output": "eficiência de counterpress e recuperação curta",
    },
    "second_ball_rebound_model": {
        "stage": "Teacher + roadmap ML",
        "what_it_does": "Detecta vantagem do time em rebotes, segundas bolas e bolas vivas.",
        "expected_input": "bloqueios, escanteios, chutes desviados e volume de disputa na área",
        "expected_output": "potencial de segunda bola e rebote ofensivo",
    },
}


SIMULATION_STEPS: list[dict[str, Any]] = [
    {
        "step": 1,
        "minute": "12:14",
        "title": "Recepção orientada e recuperação alta",
        "payload": "Evento bruto chega como recuperação no corredor esquerdo + passe curto sob pressão.",
        "normalized_state": "O pipeline normaliza coordenadas, identifica time foco, janela recente e contexto de pressing.",
        "expected_outcome": "O sistema eleva sinais de controle territorial e muda o relógio de ameaça da posse.",
        "agent_focus": "Feature Interpretation Agent explica que o time encurtou o campo e começou a empurrar o rival.",
        "impacts": [
            {"model_id": 11, "model_name": "press_effectiveness_model", "expected_signal": "pressão converteu em erro rival", "score_delta": "+9"},
            {"model_id": 22, "model_name": "momentum_shift_model", "expected_signal": "momentum vira para o time foco", "score_delta": "+7"},
            {"model_id": 36, "model_name": "territorial_control_proxy", "expected_signal": "domínio territorial sobe", "score_delta": "+6"},
        ],
    },
    {
        "step": 2,
        "minute": "12:28",
        "title": "Condução progressiva quebrando linha",
        "payload": "Novo lance chega como carry progressivo até o half-space com dois defensores recuando.",
        "normalized_state": "O motor marca ganho territorial, acelera a posse e atualiza a ocupação do corredor central.",
        "expected_outcome": "A posse ganha valor e os modelos de progressão sobem antes mesmo do chute existir.",
        "agent_focus": "Tactical Analyst Agent destaca o corredor dominante e a vantagem de progressão por dentro.",
        "impacts": [
            {"model_id": 5, "model_name": "next_zone_predictor", "expected_signal": "chance maior de chegar ao terço final", "score_delta": "+8"},
            {"model_id": 6, "model_name": "possession_value_engine", "expected_signal": "posse ganha valor esperado", "score_delta": "+10"},
            {"model_id": 37, "model_name": "space_occupation_score", "expected_signal": "ocupação de espaço melhora", "score_delta": "+7"},
        ],
    },
    {
        "step": 3,
        "minute": "12:34",
        "title": "Passe vertical que quebra a última linha",
        "payload": "O feed recebe um passe entrelinhas para a entrada da área após três ações em sequência.",
        "normalized_state": "A cadeia lance a lance reconhece progressão, contexto de chance criada e aproximação da área.",
        "expected_outcome": "Os modelos de criação e de próximo evento perigoso entram em zona quente.",
        "agent_focus": "Narrador Agent passa de descrição neutra para tom de lance promissor com risco alto de finalização.",
        "impacts": [
            {"model_id": 7, "model_name": "chance_creation_model", "expected_signal": "chance real em formação", "score_delta": "+14"},
            {"model_id": 30, "model_name": "next_dangerous_event_model", "expected_signal": "próximo lance perigoso muito provável", "score_delta": "+16"},
            {"model_id": 31, "model_name": "threat_escalation_model", "expected_signal": "ameaça acelera", "score_delta": "+12"},
        ],
    },
    {
        "step": 4,
        "minute": "12:37",
        "title": "Chute sob pressão e defesa parcial",
        "payload": "Chega um shot sob pressão com bloqueio parcial do goleiro e bola viva na pequena área.",
        "normalized_state": "O sistema atualiza xG proxy, contexto do chute, on target, rebote e risco imediato de segunda bola.",
        "expected_outcome": "Modelos de chute, pressão e rebote sobem juntos; o alerta vai para alta prioridade.",
        "agent_focus": "Realtime Alert Agent marca o lance como crítico e pronto para highlight imediato.",
        "impacts": [
            {"model_id": 8, "model_name": "shot_outcome_model", "expected_signal": "chute com desfecho favorável provável", "score_delta": "+11"},
            {"model_id": 38, "model_name": "shot_pressure_context_model", "expected_signal": "pressão contextual do chute é alta", "score_delta": "+9"},
            {"model_id": 40, "model_name": "second_ball_rebound_model", "expected_signal": "rebote muito vivo", "score_delta": "+15"},
            {"model_id": 34, "model_name": "realtime_alert_priority_model", "expected_signal": "alerta vai para hot", "score_delta": "+18"},
        ],
    },
    {
        "step": 5,
        "minute": "12:39",
        "title": "Gol e reequilíbrio do estado da partida",
        "payload": "O rebote termina em gol e o placar muda imediatamente do ponto de vista do time foco.",
        "normalized_state": "O match state é recalculado, a timeline é enriquecida e os agents recebem novo pacote contextual.",
        "expected_outcome": "Os modelos de estado de jogo, finishing e momentum são recalibrados em milissegundos.",
        "agent_focus": "Comentarista Estatístico Agent compara conversão, pressão anterior e vantagem construída lance a lance.",
        "impacts": [
            {"model_id": 3, "model_name": "match_state_adjuster", "expected_signal": "P(vitória) sobe de forma relevante", "score_delta": "+13"},
            {"model_id": 9, "model_name": "finishing_oe_model", "expected_signal": "saldo de conversão melhora", "score_delta": "+8"},
            {"model_id": 22, "model_name": "momentum_shift_model", "expected_signal": "momento confirma a tendência", "score_delta": "+10"},
        ],
    },
    {
        "step": 6,
        "minute": "12:42",
        "title": "Gap detector pede novo modelo",
        "payload": "A IA observa um padrão recorrente de aceleração após lateral ofensivo que ainda não está bem explicado.",
        "normalized_state": "O motor registra uma lacuna de modelagem e marca o padrão para análise offline supervisionada.",
        "expected_outcome": "O sistema abre trilha para criação de um novo modelo sem interromper o scoring live atual.",
        "agent_focus": "Confidence & Safety Agent comunica que há padrão novo útil, mas ainda fora da família de modelos ativa.",
        "impacts": [
            {"model_id": 32, "model_name": "narrative_feature_builder", "expected_signal": "explica o padrão novo em linguagem natural", "score_delta": "+6"},
            {"model_id": 33, "model_name": "agent_confidence_model", "expected_signal": "marca confiança moderada na hipótese nova", "score_delta": "+4"},
            {"model_id": 34, "model_name": "realtime_alert_priority_model", "expected_signal": "cria alerta de oportunidade analítica", "score_delta": "+5"},
        ],
    },
]


def build_statcore_landing_payload() -> StatCoreLandingRead:
    models: list[StatCoreModelCatalogItemRead] = []
    for index, definition in enumerate(MODEL_DEFINITIONS, start=1):
        details = MODEL_DETAILS[definition.name]
        models.append(
            StatCoreModelCatalogItemRead(
                id=index,
                name=definition.name,
                label=definition.label,
                category=definition.category,
                mode=definition.mode,
                stage=details["stage"],
                what_it_does=details["what_it_does"],
                expected_input=details["expected_input"],
                expected_output=details["expected_output"],
            )
        )

    simulation = [
        StatCoreSimulationStepRead(
            step=item["step"],
            minute=item["minute"],
            title=item["title"],
            payload=item["payload"],
            normalized_state=item["normalized_state"],
            expected_outcome=item["expected_outcome"],
            agent_focus=item["agent_focus"],
            impacts=[
                StatCoreSimulationImpactRead(
                    model_id=impact["model_id"],
                    model_name=impact["model_name"],
                    expected_signal=impact["expected_signal"],
                    score_delta=impact["score_delta"],
                )
                for impact in item["impacts"]
            ],
        )
        for item in SIMULATION_STEPS
    ]

    return StatCoreLandingRead(
        brand=StatCoreBrandRead(
            name="StatCore",
            tagline="Real-Time Sports Prediction.",
            summary="Análise comportamental de jogos ao vivo com ingestão lance a lance, 40 modelos mínimos por evento e uma camada de IA que interpreta, narra e detecta quando um novo modelo precisa nascer.",
        ),
        hero_metrics=[
            StatCoreHeroMetricRead(label="Modelos mínimos por lance", value="40", note="Score, contexto, narrativa e alerta"),
            StatCoreHeroMetricRead(label="Agents especializados", value="10", note="Narração, tática, comportamento e segurança"),
            StatCoreHeroMetricRead(label="Loop de escuta", value="Evento a evento", note="O jogo é reavaliado a cada atualização"),
            StatCoreHeroMetricRead(label="Evolução do stack", value="Gap detector ativo", note="Identificou lacuna? Um novo modelo entra no backlog"),
        ],
        differentiators=[
            StatCoreDifferentialRead(
                title="Escuta o jogo por microestado",
                description="Cada lance entra como dado bruto, vira estado normalizado e atravessa uma bateria mínima de 40 modelos antes da saída final.",
            ),
            StatCoreDifferentialRead(
                title="Camada de IA que interpreta o jogo",
                description="A stack combina modelos analíticos, baselines históricos e agents especializados para traduzir risco, momentum, comportamento e tática.",
            ),
            StatCoreDifferentialRead(
                title="Sistema que aprende quando falta um modelo",
                description="Se um padrão relevante aparece e ainda não é explicado, a IA sinaliza a lacuna e empurra a criação do próximo modelo.",
            ),
            StatCoreDifferentialRead(
                title="Pronto para operação ao vivo",
                description="Serve narrador, produto, alertas e mesa analítica com leitura em milissegundos e documentação clara por modelo.",
            ),
        ],
        models=models,
        simulation=simulation,
        cta=StatCoreCTARead(
            title="Solicite acesso ao StatCore",
            description="Abra uma fila de avaliação com time, operação ou mídia. O fluxo está preparado para demonstração privada, piloto e integração comercial.",
            button_label="Solicitar acesso",
        ),
    )
