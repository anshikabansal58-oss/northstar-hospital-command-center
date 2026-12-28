const $ = (selector) => document.querySelector(selector);
const unitList = $("#unit-list");
const recommendationList = $("#recommendation-list");
const agentList = $("#agent-list");
const patientSearchInput = $("#patient-search-input");
const patientResults = $("#patient-results");
const patientListBody = $("#patient-list-body");
const patientListFilter = $("#patient-list-filter");
let toastTimer;
let patientSearchSequence = 0;
let patientSearchTimer;
let patientSearchController;

function toast(message, error = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("error", error);
  element.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 2800);
}

function renderUnits(units) {
  unitList.innerHTML = units.map((unit) => {
    const percent = Math.round(unit.occupied / unit.capacity * 100);
    return `<div class="unit-row"><span class="unit-name">${unit.name}</span><div class="unit-progress"><i class="${unit.status}" style="width:${percent}%"></i></div><span class="unit-value">${unit.occupied}/${unit.capacity} <span>${percent}%</span></span></div>`;
  }).join("");
}

function renderRecommendations(items) {
  const pending = items.filter((item) => item.status === "pending").length;
  $("#pending-count").textContent = `${pending} pending`;
  if (!items.length) {
    recommendationList.innerHTML = '<div class="empty-state">No recommendations yet. Run agent analysis to review operational opportunities.</div>';
    return;
  }
  recommendationList.innerHTML = items.slice(0, 3).map((item, index) => {
    const color = ["", "blue", "green"][index % 3];
    const icon = ["↗", "▦", "♧"][index % 3];
    const reviewed = item.status !== "pending";
    return `<div class="recommendation"><span class="recommendation-icon ${color}">${icon}</span><div><div class="recommendation-title">${escapeHtml(item.title)}</div><div class="recommendation-detail">${escapeHtml(item.detail)}</div><div class="rec-impact">↗ ${escapeHtml(item.impact)}</div></div><div><span class="priority ${item.priority}">${escapeHtml(item.priority)}</span>${reviewed ? '<div class="reviewed">✓ Reviewed</div>' : `<button class="approve" data-approve="${item.id}">Review</button>`}</div></div>`;
  }).join("");
}

function renderAgents(agents) {
  agentList.innerHTML = agents.map((agent) => `<div class="agent-row"><span class="agent-badge" style="color:${agent.color};background:${agent.color}19">✳</span><div class="agent-copy"><strong>${escapeHtml(agent.name)}</strong><small>${escapeHtml(agent.summary || agent.description)}</small></div><span class="agent-state"><i></i>Ready</span></div>`).join("");
}

function renderPatientList(patients) {
  $("#patient-list-count").textContent = `${patients.length} demo records`;
  if (!patients.length) {
    patientListBody.innerHTML = '<tr><td class="patient-table-message" colspan="5">No synthetic demo records are available.</td></tr>';
    return;
  }
  patientListBody.innerHTML = patients.map((patient) => {
    const statusClass = patient.status === "Awaiting bed placement" ? "hold"
      : patient.status === "Discharge steps in progress" ? "discharge" : "active";
    return `<tr><td><span class="patient-table-id">${escapeHtml(patient.id)}</span><span class="patient-table-tag">DEMO</span></td><td>${escapeHtml(patient.unit)}</td><td>${escapeHtml(patient.location)}</td><td><span class="patient-status-chip ${statusClass}"><i></i>${escapeHtml(patient.status)}</span></td><td class="patient-table-time">${escapeHtml(patient.elapsed)}</td></tr>`;
  }).join("");
  filterPatientList();
}

function filterPatientList() {
  const query = patientListFilter.value.trim().toLocaleLowerCase();
  let visible = 0;
  patientListBody.querySelector(".patient-filter-empty")?.remove();
  patientListBody.querySelectorAll("tr").forEach((row) => {
    const matches = !query || row.textContent.toLocaleLowerCase().includes(query);
    row.hidden = !matches;
    if (matches) visible += 1;
  });
  if (query && visible === 0 && !patientListBody.querySelector(".patient-table-message")) {
    patientListBody.insertAdjacentHTML("beforeend", '<tr class="patient-filter-empty"><td class="patient-table-message" colspan="5">No matching demo patients.</td></tr>');
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function renderPatientResults(patients) {
  const notice = '<p class="patient-demo-note">Synthetic demo records · no real patient identifiers</p>';
  if (!patients.length) {
    patientResults.innerHTML = `${notice}<p class="patient-empty">No matching demo records.</p>`;
    return;
  }
  patientResults.innerHTML = `${notice}${patients.map((patient) =>
    `<button class="patient-result" type="button" data-patient-id="${escapeHtml(patient.id)}"><span class="patient-result-top"><strong>${escapeHtml(patient.id)}</strong><span>${escapeHtml(patient.unit)}</span></span><span class="patient-result-location">${escapeHtml(patient.location)} · ${escapeHtml(patient.elapsed)}</span><span class="patient-result-status">${escapeHtml(patient.status)}</span></button>`
  ).join("")}`;
  patientResults.querySelectorAll("[data-patient-id]").forEach((button, index) => {
    button.addEventListener("click", () => {
      const patient = patients[index];
      patientResults.innerHTML = `${notice}<div class="patient-selected"><div class="patient-selected-top"><span class="patient-record-tag">DEMO RECORD</span><button type="button" class="patient-clear" aria-label="Clear selected record">×</button></div><strong>${escapeHtml(patient.id)}</strong><p>${escapeHtml(patient.unit)} <span>·</span> ${escapeHtml(patient.location)}</p><div class="patient-status-label">OPERATIONAL STATUS</div><p class="patient-selected-status">${escapeHtml(patient.status)}</p><small>${escapeHtml(patient.elapsed)}</small></div>`;
      patientResults.querySelector(".patient-clear").addEventListener("click", () => {
        patientResults.hidden = true;
        patientSearchInput.value = "";
        patientSearchInput.focus();
      });
    });
  });
}

patientSearchInput.addEventListener("input", async () => {
  const sequence = ++patientSearchSequence;
  clearTimeout(patientSearchTimer);
  const query = patientSearchInput.value.trim();
  if (!query) {
    patientResults.hidden = true;
    patientResults.replaceChildren();
    return;
  }
  patientResults.hidden = false;
  if (query.length < 2) {
    patientResults.innerHTML = '<p class="patient-demo-note">Enter at least 2 characters to search synthetic demo records.</p>';
    return;
  }
  patientResults.innerHTML = '<p class="patient-loading">Searching demo records…</p>';
  patientSearchTimer = setTimeout(async () => {
    patientSearchController?.abort();
    patientSearchController = new AbortController();
    try {
      const response = await fetch(`/api/patients?q=${encodeURIComponent(query)}`, { signal: patientSearchController.signal });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Patient search failed");
      if (sequence === patientSearchSequence) renderPatientResults(result.patients);
    } catch (error) {
      if (error.name !== "AbortError" && sequence === patientSearchSequence) {
        patientResults.innerHTML = `<p class="patient-error">${escapeHtml(error.message)}</p>`;
      }
    }
  }, 180);
});

patientSearchInput.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    patientResults.hidden = true;
    patientSearchInput.blur();
  }
});

patientSearchInput.addEventListener("focus", () => {
  if (patientSearchInput.value.trim().length >= 2 && patientResults.childElementCount) {
    patientResults.hidden = false;
    return;
  }
  if (!patientSearchInput.value.trim()) {
    patientResults.innerHTML = '<p class="patient-demo-note">Synthetic demo records only. Search by demo ID, unit, or status.</p><div class="patient-examples"><button type="button" data-search-example="DEMO-1042">DEMO-1042</button><button type="button" data-search-example="Emergency">Emergency</button></div>';
    patientResults.hidden = false;
  }
});

patientResults.addEventListener("click", (event) => {
  const example = event.target.closest("[data-search-example]");
  if (!example) return;
  patientSearchInput.value = example.dataset.searchExample;
  patientSearchInput.dispatchEvent(new Event("input", { bubbles: true }));
  patientSearchInput.focus();
});

document.addEventListener("click", (event) => {
  if (!event.target.closest(".patient-search")) patientResults.hidden = true;
});

async function loadState() {
  const response = await fetch("/api/state");
  if (!response.ok) throw new Error("Could not load command center data");
  const state = await response.json();
  $("#occupancy").textContent = `${Math.round(state.metrics.occupied / state.metrics.beds * 100)}%`;
  renderUnits(state.units);
  renderPatientList(state.patients);
  renderRecommendations(state.recommendations);
  renderAgents(state.agents);
  $("#ai-mode").textContent = state.llm_enabled ? "LLM agents · connected" : "Local demo mode";
  $("#updated-at").textContent = new Date(state.updated_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function updateLocalTime() {
  const now = new Date();
  const hour = now.getHours();
  $("#current-date").textContent = now.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" }).toUpperCase();
  $("#current-shift").textContent = hour >= 7 && hour < 19 ? "DAY SHIFT" : "NIGHT SHIFT";
  $("#greeting-time").textContent = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

async function refresh() {
  const connection = $("#connection-status");
  const wasOnline = !connection.classList.contains("offline");
  try {
    await loadState();
    connection.classList.remove("offline");
    connection.innerHTML = "<i></i> Live operations";
  } catch (error) {
    connection.classList.add("offline");
    connection.innerHTML = "<i></i> Reconnecting…";
    if (wasOnline) toast(error.message, true);
  }
}

$("#refresh-button").addEventListener("click", refresh);
patientListFilter.addEventListener("input", filterPatientList);
$("#run-agents").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "✳ Agents analyzing…";
  try {
    const response = await fetch("/api/agents/run", { method: "POST" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Agent analysis failed");
    await loadState();
    toast(`${result.count} agent recommendations are ready for review`);
  } catch (error) { toast(error.message, true); }
  finally { button.disabled = false; button.innerHTML = "<span>✳</span> Run agent analysis"; }
});

recommendationList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-approve]");
  if (!button) return;
  button.disabled = true;
  try {
    const response = await fetch(`/api/recommendations/${button.dataset.approve}/approve`, { method: "POST" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not review recommendation");
    await loadState();
    toast("Recommendation marked as reviewed");
  } catch (error) { toast(error.message, true); }
});

document.querySelectorAll("[data-nav]").forEach((button) => button.addEventListener("click", () => {
  document.querySelector(`[data-page="${button.dataset.nav}"]`)?.click();
}));
document.querySelectorAll(".nav-link").forEach((link) => link.addEventListener("click", (event) => {
  event.preventDefault();
  document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active"));
  link.classList.add("active");
  $("#page-title").textContent = link.textContent.trim().replace(/\s+\d+$/, "");
  document.getElementById(link.dataset.page)?.scrollIntoView({ behavior: "smooth", block: "center" });
}));

updateLocalTime();
refresh();
window.setInterval(refresh, 30_000);
window.setInterval(updateLocalTime, 60_000);
