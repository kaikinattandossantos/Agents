const landingState = {
  payload: null,
  filteredModels: [],
  simulationIndex: 0,
};

const landingDom = {
  brandSummary: document.getElementById("brand-summary"),
  heroMetrics: document.getElementById("hero-metrics"),
  differentials: document.getElementById("differentials"),
  simulationCounter: document.getElementById("simulation-counter"),
  simulationStage: document.getElementById("simulation-stage"),
  normalizedState: document.getElementById("normalized-state"),
  expectedOutcome: document.getElementById("expected-outcome"),
  agentFocus: document.getElementById("agent-focus"),
  impactList: document.getElementById("impact-list"),
  prevStep: document.getElementById("prev-step"),
  nextStep: document.getElementById("next-step"),
  modelSearch: document.getElementById("model-search"),
  catalogTotal: document.getElementById("catalog-total"),
  modelCatalog: document.getElementById("model-catalog"),
  accessForm: document.getElementById("access-form"),
  accessFeedback: document.getElementById("access-feedback"),
};

bootstrapLanding().catch((error) => {
  console.error(error);
});

async function bootstrapLanding() {
  const response = await fetch("/api/statcore/landing");
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.detail || "Falha ao carregar a landing do StatCore.");
  }

  landingState.payload = payload;
  landingState.filteredModels = payload.models || [];

  renderBrand(payload.brand);
  renderHeroMetrics(payload.hero_metrics || []);
  renderDifferentials(payload.differentiators || []);
  renderSimulation();
  renderModelCatalog();
  bindEvents();
}

function bindEvents() {
  landingDom.prevStep.addEventListener("click", () => {
    landingState.simulationIndex =
      (landingState.simulationIndex - 1 + landingState.payload.simulation.length) %
      landingState.payload.simulation.length;
    renderSimulation();
  });

  landingDom.nextStep.addEventListener("click", () => {
    landingState.simulationIndex =
      (landingState.simulationIndex + 1) % landingState.payload.simulation.length;
    renderSimulation();
  });

  landingDom.modelSearch.addEventListener("input", () => {
    const query = landingDom.modelSearch.value.trim().toLowerCase();
    landingState.filteredModels = (landingState.payload.models || []).filter((model) => {
      const haystack = [
        model.name,
        model.label,
        model.category,
        model.mode,
        model.stage,
        model.what_it_does,
        model.expected_input,
        model.expected_output,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });
    renderModelCatalog();
  });

  landingDom.accessForm.addEventListener("submit", submitAccessRequest);
}

function renderBrand(brand) {
  if (!brand) {
    return;
  }
  landingDom.brandSummary.textContent = brand.summary;
}

function renderHeroMetrics(metrics) {
  landingDom.heroMetrics.innerHTML = metrics
    .map(
      (metric) => `
        <article class="metric-card">
          <span>${escapeHtml(metric.label)}</span>
          <strong>${escapeHtml(metric.value)}</strong>
          ${metric.note ? `<small>${escapeHtml(metric.note)}</small>` : ""}
        </article>
      `
    )
    .join("");
}

function renderDifferentials(items) {
  landingDom.differentials.innerHTML = items
    .map(
      (item) => `
        <article class="differential-card">
          <h3>${escapeHtml(item.title)}</h3>
          <p>${escapeHtml(item.description)}</p>
        </article>
      `
    )
    .join("");
}

function renderSimulation() {
  const steps = landingState.payload.simulation || [];
  if (!steps.length) {
    return;
  }
  const step = steps[landingState.simulationIndex];
  landingDom.simulationCounter.textContent = `${String(step.step).padStart(2, "0")} / ${String(
    steps.length
  ).padStart(2, "0")}`;
  landingDom.simulationStage.innerHTML = `
    <span class="stage-minute">${escapeHtml(step.minute)}</span>
    <h3>${escapeHtml(step.title)}</h3>
    <p><strong>Entrada:</strong> ${escapeHtml(step.payload)}</p>
  `;
  landingDom.normalizedState.textContent = step.normalized_state;
  landingDom.expectedOutcome.textContent = step.expected_outcome;
  landingDom.agentFocus.textContent = step.agent_focus;
  landingDom.impactList.innerHTML = step.impacts
    .map(
      (impact) => `
        <article class="impact-card">
          <div class="impact-meta">
            <strong>#${String(impact.model_id).padStart(2, "0")} ${escapeHtml(impact.model_name)}</strong>
            <span class="impact-delta">${escapeHtml(impact.score_delta)}</span>
          </div>
          <span>${escapeHtml(impact.expected_signal)}</span>
        </article>
      `
    )
    .join("");
  renderModelCatalog(step.impacts.map((impact) => impact.model_id));
}

function renderModelCatalog(highlightedModelIds = []) {
  const highlightSet = new Set(highlightedModelIds);
  landingDom.catalogTotal.textContent = `${landingState.filteredModels.length} modelos`;
  landingDom.modelCatalog.innerHTML = landingState.filteredModels
    .map(
      (model) => `
        <article class="catalog-card ${
          highlightSet.has(model.id) ? "highlighted" : ""
        }" data-model-id="${model.id}">
          <div class="catalog-card-header">
            <div>
              <div class="model-chip">Modelo ${String(model.id).padStart(2, "0")}</div>
              <h3>${escapeHtml(model.label)}</h3>
            </div>
            <div class="catalog-pill">${escapeHtml(model.stage)}</div>
          </div>
          <div class="catalog-card-meta">
            <span class="model-chip">${escapeHtml(model.name)}</span>
            <span class="model-chip">${escapeHtml(model.category)}</span>
            <span class="model-chip">${escapeHtml(model.mode)}</span>
          </div>
          <p>${escapeHtml(model.what_it_does)}</p>
          <dl>
            <div>
              <dt>Entrada esperada</dt>
              <dd>${escapeHtml(model.expected_input)}</dd>
            </div>
            <div>
              <dt>Saída esperada</dt>
              <dd>${escapeHtml(model.expected_output)}</dd>
            </div>
          </dl>
        </article>
      `
    )
    .join("");
}

async function submitAccessRequest(event) {
  event.preventDefault();
  landingDom.accessFeedback.textContent = "Enviando solicitação...";
  const formData = new FormData(landingDom.accessForm);
  const payload = Object.fromEntries(formData.entries());
  try {
    const response = await fetch("/api/statcore/access-request", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.detail || "Falha ao solicitar acesso.");
    }
    landingDom.accessFeedback.textContent = body.summary;
    landingDom.accessForm.reset();
  } catch (error) {
    landingDom.accessFeedback.textContent =
      error instanceof Error ? error.message : "Falha inesperada ao solicitar acesso.";
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
