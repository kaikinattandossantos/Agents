const state = {
  selectedEventId: null,
  selectedTeam: null,
  pollHandle: null,
  loading: false,
  historyLoading: false,
  historyItems: [],
  historyHasMore: true,
  historyBefore: null,
  narrativeMode: "short_text",
  lastPayload: null,
};

const HISTORY_PAGE_SIZE = 8;

const dom = {
  form: document.getElementById("search-form"),
  teamInput: document.getElementById("team-input"),
  warningBanner: document.getElementById("warning-banner"),
  searchResults: document.getElementById("search-results"),
  teamsLine: document.getElementById("teams-line"),
  scoreLine: document.getElementById("score-line"),
  clockLine: document.getElementById("clock-line"),
  matchMeta: document.getElementById("match-meta"),
  alertList: document.getElementById("alert-list"),
  timeline: document.getElementById("timeline"),
  aiQueryMeta: document.getElementById("ai-query-meta"),
  aiQueryResult: document.getElementById("ai-query-result"),
  aiQueryOpen: document.getElementById("ai-query-open"),
  aiQueryModal: document.getElementById("ai-query-modal"),
  aiQueryClose: document.getElementById("ai-query-close"),
  aiModalMeta: document.getElementById("ai-modal-meta"),
  aiSystemPrompt: document.getElementById("ai-system-prompt"),
  aiUserPrompt: document.getElementById("ai-user-prompt"),
  aiRequestPayload: document.getElementById("ai-request-payload"),
  aiResponsePayload: document.getElementById("ai-response-payload"),
  agentGrid: document.getElementById("agent-grid"),
  baselineGrid: document.getElementById("baseline-grid"),
  statsGrid: document.getElementById("stats-grid"),
  modelGrid: document.getElementById("model-grid"),
  historyGrid: document.getElementById("history-grid"),
  modelCounter: document.getElementById("model-counter"),
  narrativeModeButtons: Array.from(document.querySelectorAll("[data-narrative-mode]")),
};

if (dom.aiQueryOpen) {
  dom.aiQueryOpen.addEventListener("click", () => {
    if (!state.lastPayload?.narration_trace) {
      return;
    }
    openAiQueryModal(state.lastPayload.narration_trace);
  });
}

if (dom.aiQueryClose) {
  dom.aiQueryClose.addEventListener("click", closeAiQueryModal);
}

if (dom.aiQueryModal) {
  dom.aiQueryModal.addEventListener("click", (event) => {
    if (event.target === dom.aiQueryModal) {
      closeAiQueryModal();
    }
  });
}

dom.narrativeModeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    state.narrativeMode = button.dataset.narrativeMode || "short_text";
    updateNarrativeModeButtons();
    if (state.lastPayload) {
      renderTimeline(state.lastPayload.narrative_timeline || [], state.lastPayload.incidents || []);
      renderHistory(state.lastPayload);
    }
    if (state.selectedEventId) {
      void loadNarrativeHistory({ reset: true });
    }
  });
});

dom.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const team = dom.teamInput.value.trim();
  if (!team) {
    showWarning("Digite um time antes de buscar.");
    return;
  }
  const url = new URL(window.location.href);
  url.searchParams.set("team", team);
  url.searchParams.delete("event_id");
  window.history.replaceState({}, "", url);
  await searchMatches(team);
});

async function searchMatches(team) {
  renderLoading(dom.searchResults, "Buscando jogos em andamento...");
  showWarning("");
  try {
    const response = await fetch(`/api/live/search?team=${encodeURIComponent(team)}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || "Falha ao buscar jogos realtime.");
    }
    if (payload.warning) {
      showWarning(payload.warning);
    }
    renderSearchResults(payload.items || []);
    if (payload.items && payload.items.length === 1) {
      await selectMatch(payload.items[0].event_id, payload.items[0].focus_team_name || team);
    }
  } catch (error) {
    renderEmpty(
      dom.searchResults,
      error instanceof Error ? error.message : "Falha inesperada ao buscar jogos."
    );
  }
}

function renderSearchResults(items) {
  if (!items.length) {
    renderEmpty(dom.searchResults, "Nenhum jogo em andamento encontrado para esse time.");
    return;
  }
  dom.searchResults.innerHTML = items
    .map(
      (item) => `
        <article class="result">
          <h3>${escapeHtml(item.home_team_name)} x ${escapeHtml(item.away_team_name)}</h3>
          <small>${escapeHtml(item.league_name || "Liga não informada")} · placar ${
            escapeHtml(item.score || "-")
          } · ${escapeHtml(item.timer_label || item.time_status || "sem relógio")}</small>
          <div class="pill">Foco: ${escapeHtml(item.focus_team_name || "-")}</div>
          <button type="button" data-event-id="${escapeHtml(item.event_id)}" data-team="${escapeHtml(
            item.focus_team_name || item.home_team_name
          )}">
            Acompanhar análise
          </button>
        </article>
      `
    )
    .join("");
  dom.searchResults.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", async () => {
      await selectMatch(button.dataset.eventId, button.dataset.team);
    });
  });
}

async function selectMatch(eventId, teamName) {
  state.selectedEventId = eventId;
  state.selectedTeam = teamName;
  resetNarrativeHistoryState();
  const url = new URL(window.location.href);
  url.searchParams.set("event_id", eventId);
  url.searchParams.set("team", teamName);
  window.history.replaceState({}, "", url);
  if (state.pollHandle) {
    window.clearInterval(state.pollHandle);
  }
  await loadAnalysis();
  state.pollHandle = window.setInterval(loadAnalysis, 15000);
}

async function loadAnalysis() {
  if (!state.selectedEventId || state.loading) {
    return;
  }
  state.loading = true;
  try {
    const response = await fetch(
      `/api/live/matches/${encodeURIComponent(state.selectedEventId)}?team=${encodeURIComponent(
        state.selectedTeam || ""
      )}`
    );
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || "Falha ao carregar o snapshot realtime.");
    }
    renderAnalysis(payload);
  } catch (error) {
    showWarning(error instanceof Error ? error.message : "Falha ao carregar análise realtime.");
  } finally {
    state.loading = false;
  }
}

function renderAnalysis(payload) {
  state.lastPayload = payload;
  dom.modelCounter.textContent = String((payload.model_cards || []).length || 0);
  renderHeader(payload.header, payload.context);
  renderAlerts(payload.alerts || []);
  renderTimeline(payload.narrative_timeline || [], payload.incidents || []);
  renderAiQuery(payload);
  renderAgents(payload.agent_outputs || []);
  renderBaselines(payload.context || {});
  renderStats(payload.stats || []);
  renderModels(payload.model_cards || []);
  renderHistory(payload);
  showWarning(payload.context?.warning || "");
  void loadNarrativeHistory({ reset: true });
}

function renderAiQuery(payload) {
  const trace = payload.narration_trace;
  const items = payload.narrative_timeline || [];
  if (!trace) {
    dom.aiQueryMeta.textContent = "Sem consulta registrada para este snapshot.";
    renderEmpty(dom.aiQueryResult, "Nenhuma consulta IA disponível.");
    dom.aiQueryOpen.disabled = true;
    return;
  }

  const sourceLabel = trace.source === "fallback" ? "Fallback local" : "OpenAI";
  const modelLabel = trace.model || "gpt-5.4";
  const cacheLabel = trace.cache_hit ? "cache" : "consulta nova";
  dom.aiQueryMeta.textContent = `${sourceLabel} · ${modelLabel} · ${cacheLabel}`;
  dom.aiQueryOpen.disabled = false;

  const narrativeBody = items.length
    ? items
        .map((item) => `<p>${escapeHtml(item[state.narrativeMode] || item.short_text || "")}</p>`)
        .join("")
    : `<div class="empty-state">A consulta não retornou itens de timeline.</div>`;

  dom.aiQueryResult.innerHTML = `
    <div class="ai-query-summary">
      <div class="ai-query-badges">
        <span class="timeline-badge">${escapeHtml(sourceLabel)}</span>
        <span class="timeline-badge">${escapeHtml(modelLabel)}</span>
        <span class="timeline-badge">${items.length} itens</span>
      </div>
      ${trace.error ? `<small class="ai-query-error">${escapeHtml(trace.error)}</small>` : ""}
      ${narrativeBody}
    </div>
  `;
}

function renderHeader(header, context) {
  dom.teamsLine.textContent = `${header.home_team_name} x ${header.away_team_name}`;
  dom.scoreLine.textContent = header.score || "-";
  dom.clockLine.textContent = header.timer_label || header.time_status || "--";
  const pieces = [
    header.league_name,
    header.venue,
    header.round_name ? `Rodada ${header.round_name}` : null,
    context?.stale ? "snapshot em cache" : null,
  ].filter(Boolean);
  dom.matchMeta.textContent = pieces.join(" · ") || "Contexto indisponível";
}

function renderAlerts(alerts) {
  if (!alerts.length) {
    renderEmpty(dom.alertList, "Sem alertas relevantes.");
    return;
  }
  dom.alertList.innerHTML = alerts
    .map((alertText) => `<div class="timeline-item watch"><h4>${escapeHtml(alertText)}</h4></div>`)
    .join("");
}

function renderTimeline(narrativeTimeline, incidents) {
  const narrativeItems = (narrativeTimeline || []).map(
    (item) => `
      <article class="timeline-item timeline-ai ${escapeHtml(item.source || "openai")}">
        <div class="timeline-head">
          <h4>${escapeHtml(item.title)}</h4>
          <span class="timeline-badge">${item.source === "fallback" ? "Resumo local" : "IA + dados"}</span>
        </div>
        <p>${escapeHtml(item[state.narrativeMode] || item.short_text || "")}</p>
        ${item.next_step ? `<small>Tendência: ${escapeHtml(item.next_step)}</small>` : ""}
        <small>
          ${item.minute != null ? `${item.minute}' · ` : ""}
          ${escapeHtml(item.team_name || "Jogo em análise")}
        </small>
      </article>
    `
  );
  const incidentItems = (incidents || [])
    .slice(-6)
    .reverse()
    .map(
      (incident) => `
        <article class="timeline-item ${escapeHtml(incident.emphasis || "normal")}">
          <h4>${escapeHtml(incident.text)}</h4>
          <small>
            ${incident.minute != null ? `${incident.minute}' · ` : ""}
            ${escapeHtml(incident.kind || "incidente")}
            ${incident.team_name ? ` · ${escapeHtml(incident.team_name)}` : ""}
            ${incident.player_name ? ` · ${escapeHtml(incident.player_name)}` : ""}
          </small>
        </article>
      `
    );

  if (!narrativeItems.length && !incidentItems.length) {
    renderEmpty(dom.timeline, "Sem incidentes recentes.");
    return;
  }
  dom.timeline.innerHTML = [...narrativeItems, ...incidentItems].join("");
}

function renderAgents(agentOutputs) {
  if (!agentOutputs.length) {
    renderEmpty(dom.agentGrid, "Sem saídas de agents.");
    return;
  }
  dom.agentGrid.innerHTML = agentOutputs
    .map(
      (agent) => `
        <article class="agent-card">
          <h4>${escapeHtml(agent.label)}</h4>
          <small>confiança ${Math.round((agent.confidence || 0) * 100)}%</small>
          <p>${escapeHtml(agent.summary)}</p>
          ${(agent.bullets || []).length
            ? `<ul class="signals">${agent.bullets
                .map((bullet) => `<li>${escapeHtml(bullet)}</li>`)
                .join("")}</ul>`
            : ""}
        </article>
      `
    )
    .join("");
}

function renderBaselines(context) {
  const home = context.home_baseline;
  const away = context.away_baseline;
  if (!home && !away) {
    renderEmpty(dom.baselineGrid, "Sem baseline local disponível.");
    return;
  }
  dom.baselineGrid.innerHTML = [home, away]
    .filter(Boolean)
    .map(
      (baseline) => `
        <article class="baseline-card">
          <h4>${escapeHtml(baseline.local_team_name || "Time local não casado")}</h4>
          <small>${baseline.match_sample || 0} partidas no recorte local</small>
          <p>
            Gols ${formatNumber(baseline.avg_goals_for)} / ${formatNumber(
              baseline.avg_goals_against
            )} ·
            xG ${formatNumber(baseline.avg_xg_for)} / ${formatNumber(
              baseline.avg_xg_against
            )} ·
            chutes ${formatNumber(baseline.avg_shots_for)} / ${formatNumber(
              baseline.avg_shots_against
            )}
          </p>
          <p>
            progressão ${formatNumber(baseline.avg_progressive_actions)} · pressão
            ${formatNumber(baseline.avg_pressures)} · recuperações
            ${formatNumber(baseline.avg_ball_recoveries)} · cartões
            ${formatNumber(baseline.avg_cards)}
          </p>
          ${baseline.baseline_note ? `<small>${escapeHtml(baseline.baseline_note)}</small>` : ""}
        </article>
      `
    )
    .join("");
}

function renderStats(stats) {
  if (!stats.length) {
    renderEmpty(dom.statsGrid, "Sem estatísticas ao vivo para exibir.");
    return;
  }
  dom.statsGrid.innerHTML = stats
    .map((stat) => {
      const home = numeric(stat.home_value);
      const away = numeric(stat.away_value);
      const total = Math.max(1, home + away);
      const homeWidth = (home / total) * 100;
      const awayWidth = (away / total) * 100;
      return `
        <article class="stat-card">
          <h4>${escapeHtml(stat.label)}</h4>
          <div class="stat-comparison">
            <div class="stat-row">
              <strong>${formatNumber(stat.home_value)}</strong>
              <div class="bar"><span style="width:${homeWidth}%"></span></div>
              <strong>${formatNumber(stat.away_value)}</strong>
            </div>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderModels(modelCards) {
  if (!modelCards.length) {
    renderEmpty(dom.modelGrid, "Sem modelos disponíveis.");
    return;
  }
  dom.modelGrid.innerHTML = modelCards
    .map(
      (card, index) => `
        <article class="model-card">
          <div class="model-header">
            <div>
              <small class="model-id">Modelo ${String(index + 1).padStart(2, "0")}</small>
              <h4>${escapeHtml(card.label)}</h4>
              <small>${escapeHtml(card.name)}</small>
            </div>
            <div class="model-score ${statusClass(card.status)}">${formatNumber(card.score)}</div>
          </div>
          <div class="model-meta">
            <span class="tag">${escapeHtml(card.category)}</span>
            <span class="tag">${escapeHtml(card.mode)}</span>
            <span class="tag">${Math.round((card.confidence || 0) * 100)}% conf.</span>
            <span class="tag">${escapeHtml(card.trend)}</span>
          </div>
          <p>${escapeHtml(card.summary)}</p>
          ${(card.signals || []).length
            ? `<ul class="signals">${card.signals
                .map((signal) => `<li>${escapeHtml(signal)}</li>`)
                .join("")}</ul>`
            : ""}
          ${card.fallback ? `<small>${escapeHtml(card.fallback)}</small>` : ""}
        </article>
      `
    )
    .join("");
}

function renderHistory(payload) {
  const context = payload.context || {};
  const narrativeItems = state.historyItems.length
    ? state.historyItems
    : payload.narrative_history || [];
  const sections = [
    buildNarrativeHistorySection(narrativeItems),
    buildHistorySection("Confrontos diretos", context.h2h_matches),
    buildHistorySection("Recorte mandante", context.home_recent_matches),
    buildHistorySection("Recorte visitante", context.away_recent_matches),
    buildHistorySection(
      "Jogadores reconhecidos",
      (context.matched_local_players || []).map((player) => ({
        league_name: player.local_player_name,
        score: `partidas ${player.match_sample || 0}`,
        home_team_name: `chutes ${formatNumber(player.avg_shots)}`,
        away_team_name: `xG ${formatNumber(player.avg_xg)}`,
      }))
    ),
  ].filter(Boolean);

  if (!sections.length) {
    renderEmpty(dom.historyGrid, "Sem histórico adicional.");
    return;
  }
  dom.historyGrid.innerHTML = sections.join("");
  const loadMoreButton = document.getElementById("history-load-more");
  if (loadMoreButton) {
    loadMoreButton.addEventListener("click", () => {
      void loadNarrativeHistory({ reset: false });
    });
  }
}

function buildNarrativeHistorySection(items) {
  const hasItems = Boolean(items && items.length);
  if (!hasItems && !state.selectedEventId) {
    return "";
  }
  const statusLine = state.historyLoading
    ? "Atualizando histórico narrado..."
    : `${escapeHtml(labelForNarrativeMode(state.narrativeMode))} · ${hasItems ? `${items.length} snapshots` : "sem snapshots"} carregados`;
  return `
    <article class="history-item history-item-strong">
      <h4>Histórico narrado</h4>
      <small>${statusLine}</small>
      <div class="history-stack">
        ${
          hasItems
            ? items
                .map(
                  (item) => `
                    <div class="history-entry">
                      <div class="history-entry-head">
                        <strong>${escapeHtml(item.title || "Snapshot")}</strong>
                        <span class="timeline-badge">${escapeHtml(item.timer_label || formatIsoTimestamp(item.created_at))}</span>
                      </div>
                      <small>
                        ${escapeHtml(item.focus_team_name || "Jogo")} · ${escapeHtml(item.score_line || "-")} ·
                        ${escapeHtml(formatIsoTimestamp(item.created_at))} ·
                        ${item.source === "fallback" ? "resumo local" : "narrativa IA"}
                      </small>
                      <p>${escapeHtml(resolveNarrativeText(item))}</p>
                    </div>
                  `
                )
                .join("")
            : `<div class="empty-state">Ainda não há histórico salvo para esse jogo.</div>`
        }
      </div>
      ${
        state.selectedEventId
          ? `<button
              type="button"
              id="history-load-more"
              class="timeline-mode history-more"
              ${state.historyLoading || !state.historyHasMore ? "disabled" : ""}
            >${state.historyHasMore ? "Carregar histórico anterior" : "Histórico completo carregado"}</button>`
          : ""
      }
    </article>
  `;
}

async function loadNarrativeHistory({ reset }) {
  if (!state.selectedEventId || state.historyLoading) {
    return;
  }
  if (!reset && !state.historyHasMore) {
    return;
  }
  const before = reset ? null : state.historyBefore;
  state.historyLoading = true;
  if (reset) {
    state.historyItems = [];
    state.historyHasMore = true;
    state.historyBefore = null;
    if (state.lastPayload) {
      renderHistory(state.lastPayload);
    }
  }
  try {
    const params = new URLSearchParams({
      mode: state.narrativeMode,
      limit: String(HISTORY_PAGE_SIZE),
    });
    if (before) {
      params.set("before", before);
    }
    const response = await fetch(
      `/api/live/matches/${encodeURIComponent(state.selectedEventId)}/history?${params.toString()}`
    );
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || "Falha ao carregar histórico narrado.");
    }
    const incomingItems = payload.items || [];
    state.historyItems = reset
      ? incomingItems
      : mergeHistoryItems(state.historyItems, incomingItems);
    state.historyHasMore = incomingItems.length === HISTORY_PAGE_SIZE;
    state.historyBefore = state.historyItems.length
      ? state.historyItems[state.historyItems.length - 1].created_at
      : null;
    if (state.lastPayload) {
      renderHistory(state.lastPayload);
    }
  } catch (error) {
    showWarning(error instanceof Error ? error.message : "Falha ao carregar histórico narrado.");
  } finally {
    state.historyLoading = false;
    if (state.lastPayload) {
      renderHistory(state.lastPayload);
    }
  }
}

function buildHistorySection(title, rows) {
  if (!rows || !rows.length) {
    return "";
  }
  return `
    <article class="history-item">
      <h4>${escapeHtml(title)}</h4>
      ${rows
        .slice(0, 6)
        .map(
          (row) => `
            <small>
              ${escapeHtml(row.league_name || "Contexto")} ·
              ${escapeHtml(row.home_team_name || "-")} x ${escapeHtml(row.away_team_name || "-")} ·
              ${escapeHtml(row.score || "-")}
            </small>
          `
        )
        .join("")}
    </article>
  `;
}

function renderLoading(target, text) {
  target.innerHTML = `<div class="empty-state">${escapeHtml(text)}</div>`;
}

function renderEmpty(target, text) {
  target.innerHTML = `<div class="empty-state">${escapeHtml(text)}</div>`;
}

function showWarning(message) {
  if (!message) {
    dom.warningBanner.style.display = "none";
    dom.warningBanner.textContent = "";
    return;
  }
  dom.warningBanner.style.display = "block";
  dom.warningBanner.textContent = message;
}

function openAiQueryModal(trace) {
  const modelLabel = trace.model || "gpt-5.4";
  const sourceLabel = trace.source === "fallback" ? "Fallback local" : "OpenAI";
  dom.aiModalMeta.textContent = `${sourceLabel} · ${modelLabel} · ${
    trace.cache_hit ? "cache" : "consulta nova"
  }`;
  dom.aiSystemPrompt.textContent = trace.developer_prompt || "";
  dom.aiUserPrompt.textContent = trace.user_prompt || "";
  dom.aiRequestPayload.textContent = formatJson(trace.request_payload || {});
  dom.aiResponsePayload.textContent = formatJson(trace.response_payload || {});
  if (typeof dom.aiQueryModal.showModal === "function") {
    dom.aiQueryModal.showModal();
    return;
  }
  dom.aiQueryModal.setAttribute("open", "open");
}

function closeAiQueryModal() {
  if (!dom.aiQueryModal) {
    return;
  }
  if (typeof dom.aiQueryModal.close === "function") {
    dom.aiQueryModal.close();
    return;
  }
  dom.aiQueryModal.removeAttribute("open");
}

function numeric(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function formatNumber(value) {
  if (value == null || value === "") {
    return "-";
  }
  const parsed = Number(value);
  if (Number.isFinite(parsed)) {
    return parsed % 1 === 0 ? String(parsed) : parsed.toFixed(1);
  }
  return String(value);
}

function formatIsoTimestamp(value) {
  if (!value) {
    return "sem horário";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Recife",
  }).format(date);
}

function formatJson(value) {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value || "");
  }
}

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function updateNarrativeModeButtons() {
  dom.narrativeModeButtons.forEach((button) => {
    const isActive = button.dataset.narrativeMode === state.narrativeMode;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-pressed", isActive ? "true" : "false");
  });
}

function resolveNarrativeText(item) {
  return (
    item.selected_text ||
    item[state.narrativeMode] ||
    item.short_text ||
    ""
  );
}

function labelForNarrativeMode(mode) {
  if (mode === "tactical_text") {
    return "Modo tático";
  }
  if (mode === "journalistic_text") {
    return "Modo jornalístico";
  }
  if (mode === "tip_text") {
    return "Modo com dica";
  }
  return "Modo curto";
}

function mergeHistoryItems(existingItems, incomingItems) {
  const merged = [...existingItems];
  const seen = new Set(existingItems.map((item) => `${item.created_at}::${item.title}`));
  incomingItems.forEach((item) => {
    const key = `${item.created_at}::${item.title}`;
    if (seen.has(key)) {
      return;
    }
    seen.add(key);
    merged.push(item);
  });
  return merged;
}

function resetNarrativeHistoryState() {
  state.historyLoading = false;
  state.historyItems = [];
  state.historyHasMore = true;
  state.historyBefore = null;
}

function statusClass(status) {
  if (status === "hot" || status === "risk") {
    return "status-hot";
  }
  if (status === "watch") {
    return "status-watch";
  }
  return "status-ok";
}

function bootstrapFromQuery() {
  const params = new URLSearchParams(window.location.search);
  const team = params.get("team");
  const eventId = params.get("event_id");
  if (team) {
    dom.teamInput.value = team;
  }
  if (team && eventId) {
    state.selectedEventId = eventId;
    state.selectedTeam = team;
    loadAnalysis();
    state.pollHandle = window.setInterval(loadAnalysis, 15000);
    return;
  }
  if (team) {
    searchMatches(team);
  }
}

updateNarrativeModeButtons();
bootstrapFromQuery();
