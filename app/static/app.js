const recordList = document.querySelector("#record-list");
const emptyState = document.querySelector("#empty-state");
const searchInput = document.querySelector("#search-input");
const typeFilter = document.querySelector("#type-filter");
const statusFilter = document.querySelector("#status-filter");
const captureForm = document.querySelector("#capture-form");
const captureMessage = document.querySelector("#capture-message");
const toast = document.querySelector("#toast");
const authScreen = document.querySelector("#auth-screen");
const appShell = document.querySelector("#app-shell");
const authForm = document.querySelector("#auth-form");
const authMessage = document.querySelector("#auth-message");

const typeLabels = {
  note: "Note",
  decision: "Decision",
  commitment: "Commitment",
  deliverable: "Deliverable",
};

const typeIcons = {
  note: "≡",
  decision: "◇",
  commitment: "↗",
  deliverable: "▤",
};

let toastTimeout;
let currentView = "today";
let authMode = "register";

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => {
    const replacements = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return replacements[character];
  });
}

function formatDate(value) {
  if (!value) return "No due date";
  const parsedDate = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsedDate.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
  }).format(parsedDate);
}

function formatRelativeTime(value) {
  const parsedDate = new Date(value);
  if (Number.isNaN(parsedDate.getTime())) return "Recently";
  const elapsedMinutes = Math.max(0, Math.floor((Date.now() - parsedDate.getTime()) / 60_000));
  if (elapsedMinutes < 1) return "Just now";
  if (elapsedMinutes < 60) return `${elapsedMinutes}m ago`;
  const elapsedHours = Math.floor(elapsedMinutes / 60);
  if (elapsedHours < 24) return `${elapsedHours}h ago`;
  const elapsedDays = Math.floor(elapsedHours / 24);
  if (elapsedDays < 7) return `${elapsedDays}d ago`;
  return formatDate(parsedDate.toISOString().slice(0, 10));
}

async function requestJson(path, options = {}) {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || "The request could not be completed");
    error.status = response.status;
    throw error;
  }
  return result;
}

function showAuthScreen(registrationOpen) {
  authScreen.classList.remove("hidden");
  appShell.classList.add("hidden");
  authMode = registrationOpen ? "register" : "login";
  renderAuthMode();
}

function renderAuthMode() {
  const isRegister = authMode === "register";
  document.querySelector("#auth-title").textContent = isRegister
    ? "Create your local workspace"
    : "Sign in to zDesk";
  document.querySelector("#auth-subtitle").textContent = isRegister
    ? "Set up the single owner account for this local prototype."
    : "Pick up your projects and keep the context connected.";
  document.querySelector("#auth-submit").textContent = isRegister ? "Create account" : "Sign in";
  document.querySelector("#auth-mode-prompt").textContent = isRegister
    ? "Already registered?"
    : "First time here?";
  document.querySelector("#auth-mode-toggle").textContent = isRegister
    ? "Sign in instead"
    : "Create the local owner account";
  document.querySelector("#auth-password").autocomplete = isRegister
    ? "new-password"
    : "current-password";
  document.querySelector("#auth-password").minLength = isRegister ? 12 : 1;
  document.querySelector("#auth-password-hint").hidden = !isRegister;
  authMessage.textContent = "";
}

function showWorkspace(user) {
  authScreen.classList.add("hidden");
  appShell.classList.remove("hidden");
  document.querySelector("#signed-in-email").textContent = user.email;
  refreshWorkspace();
}

async function initializeAuth() {
  try {
    const response = await fetch("/api/auth/me", { cache: "no-store" });
    if (response.ok) {
      showWorkspace(await response.json());
      return;
    }
    const authStatus = await requestJson("/api/auth/status");
    showAuthScreen(authStatus.registration_open);
  } catch (error) {
    showAuthScreen(false);
    authMessage.textContent = error.message;
  }
}

async function submitAuth(event) {
  event.preventDefault();
  authMessage.textContent = "";
  const formData = new FormData(authForm);
  const endpoint = authMode === "register"
    ? "/api/auth/create-account"
    : "/api/auth/login";

  try {
    document.querySelector("#auth-submit").disabled = true;
    const user = await requestJson(endpoint, {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(formData.entries())),
    });
    authForm.reset();
    showWorkspace(user);
  } catch (error) {
    authMessage.textContent = error.message;
  } finally {
    document.querySelector("#auth-submit").disabled = false;
  }
}

async function signOut() {
  try {
    await requestJson("/api/auth/logout", { method: "POST", body: "{}" });
    const authStatus = await requestJson("/api/auth/status");
    showAuthScreen(authStatus.registration_open);
  } catch (error) {
    showToast(error.message);
  }
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("show");
  window.clearTimeout(toastTimeout);
  toastTimeout = window.setTimeout(() => toast.classList.remove("show"), 2400);
}

function renderRecord(record) {
  const type = escapeHtml(record.record_type);
  const status = escapeHtml(record.status);
  const title = escapeHtml(record.title);
  const summary = escapeHtml(record.summary);
  const projectName = record.project_name ? escapeHtml(record.project_name) : "Unlinked";
  const dueClass = record.due_on && record.status !== "done" ? "due-alert" : "";
  const dueLabel = record.due_on ? `Due ${escapeHtml(formatDate(record.due_on))}` : "No due date";
  const nextStatus = record.status === "done" ? "open" : "done";

  return `
    <article class="record-card" data-record-id="${escapeHtml(record.id)}">
      <div class="record-type-icon ${type}" aria-hidden="true">${typeIcons[record.record_type] || "•"}</div>
      <div class="record-main">
        <div class="record-title-row">
          <h3 class="record-title">${title}</h3>
          <span class="tag status-${status}">${status}</span>
        </div>
        <p class="record-summary">${summary}</p>
        <div class="record-meta">
          <span>${escapeHtml(typeLabels[record.record_type] || "Record")}</span>
          <span class="meta-dot">·</span>
          <span>${projectName}</span>
          <span class="meta-dot">·</span>
          <span class="${dueClass}">${dueLabel}</span>
        </div>
      </div>
      <div class="record-actions">
        <label class="visually-hidden" for="status-${escapeHtml(record.id)}">Change status for ${title}</label>
        <select id="status-${escapeHtml(record.id)}" data-status-id="${escapeHtml(record.id)}" aria-label="Change status for ${title}">
          <option value="open" ${record.status === "open" ? "selected" : ""}>Open</option>
          <option value="waiting" ${record.status === "waiting" ? "selected" : ""}>Waiting</option>
          <option value="done" ${record.status === "done" ? "selected" : ""}>Done</option>
        </select>
      </div>
    </article>
  `;
}

function renderProject(project, index) {
  const initials = project.name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
  const recordCount = project.record_count ?? 0;
  const openCount = project.open_count ?? 0;

  return `
    <div class="project-row">
      <span class="project-mark tone-${index % 3}">${escapeHtml(initials)}</span>
      <span class="project-copy">
        <strong>${escapeHtml(project.name)}</strong>
        <small>${escapeHtml(project.area)} · ${recordCount} records</small>
      </span>
      <span class="project-open-count">${openCount} open</span>
    </div>
  `;
}

function renderActivity(activity) {
  const action = activity.event_type === "created" ? "Captured" : "Updated";
  const detail = escapeHtml(activity.detail);
  return `
    <div class="activity-row ${escapeHtml(activity.event_type)}">
      <span class="activity-mark" aria-hidden="true"></span>
      <span class="activity-copy">
        <p><strong>${action}:</strong> ${escapeHtml(activity.title)}</p>
        <small>${detail} · ${escapeHtml(formatRelativeTime(activity.created_at))}</small>
      </span>
    </div>
  `;
}

function updateViewLabels() {
  const today = new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  }).format(new Date());
  document.querySelector("#today-date").textContent = today.toUpperCase();
}

async function loadOverview() {
  const overview = await requestJson("/api/overview");
  const counts = overview.counts;
  document.querySelector("#stat-open").textContent = counts.open;
  document.querySelector("#stat-waiting").textContent = counts.waiting;
  document.querySelector("#stat-due").textContent = counts.due;
  document.querySelector("#stat-projects").textContent = overview.projects.length;
  document.querySelector("#nav-open-count").textContent = counts.open;

  window.zdeskProjects = overview.projects;
  document.querySelector("#project-list").innerHTML = overview.projects
    .map(renderProject)
    .join("");
  document.querySelector("#activity-list").innerHTML = overview.activity.length
    ? overview.activity.map(renderActivity).join("")
    : '<p class="record-summary">Nothing has changed yet.</p>';

  const projectSelect = document.querySelector("#capture-project");
  const selectedProject = projectSelect.value;
  projectSelect.innerHTML = '<option value="">No project linked</option>' + overview.projects
    .map((project) => `<option value="${escapeHtml(project.id)}">${escapeHtml(project.name)}</option>`)
    .join("");
  if (overview.projects.some((project) => project.id === selectedProject)) {
    projectSelect.value = selectedProject;
  }
}

async function loadRecords() {
  const params = new URLSearchParams();
  if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
  if (typeFilter.value) params.set("type", typeFilter.value);
  if (statusFilter.value) params.set("status", statusFilter.value);
  const query = params.toString();
  const records = await requestJson(`/api/records${query ? `?${query}` : ""}`);
  window.zdeskRecords = records;

  const visibleRecords = records.filter((record) => record.status !== "done");
  const listRecords = currentView === "all-records" || statusFilter.value === "done"
    ? records
    : visibleRecords;
  recordList.innerHTML = listRecords.map(renderRecord).join("");
  emptyState.classList.toggle("hidden", listRecords.length > 0);
  document.querySelector("#action-count").textContent = listRecords.length;
  document.querySelector("#project-list").innerHTML = (window.zdeskProjects || [])
    .map(renderProject)
    .join("");
}

async function refreshWorkspace() {
  try {
    await loadOverview();
    await loadRecords();
  } catch (error) {
    showToast(error.message);
  }
}

async function createRecord(event) {
  event.preventDefault();
  captureMessage.textContent = "";
  const formData = new FormData(captureForm);
  const payload = Object.fromEntries(formData.entries());
  if (!payload.project_id) delete payload.project_id;
  if (!payload.due_on) delete payload.due_on;

  try {
    await requestJson("/api/records", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    captureForm.reset();
    showToast("Saved to your workspace");
    await refreshWorkspace();
    document.querySelector("#capture-title-input").focus();
  } catch (error) {
    captureMessage.textContent = error.message;
  }
}

async function changeRecordStatus(event) {
  const select = event.target.closest("[data-status-id]");
  if (!select) return;
  try {
    await requestJson(`/api/records/${encodeURIComponent(select.dataset.statusId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status: select.value }),
    });
    showToast("Status updated");
    await refreshWorkspace();
  } catch (error) {
    showToast(error.message);
    await refreshWorkspace();
  }
}

function setActiveView(view, title) {
  currentView = view;
  document.querySelectorAll(".nav-link").forEach((link) => {
    link.classList.toggle("active", link.dataset.view === view);
  });
  document.querySelector("#view-title").textContent = title;
  if (view === "projects") {
    document.querySelector("#page-heading").innerHTML = 'Your projects <span class="wave">✳</span>';
    document.querySelector("#projects-panel").scrollIntoView({ behavior: "smooth", block: "center" });
  } else if (view === "all-records") {
    document.querySelector("#page-heading").innerHTML = 'Knowledge library <span class="wave">✳</span>';
    statusFilter.value = "";
    loadRecords();
    document.querySelector("#actions-panel").scrollIntoView({ behavior: "smooth", block: "start" });
  } else {
    document.querySelector("#page-heading").innerHTML = 'Good morning, operator <span class="wave">✳</span>';
    statusFilter.value = "";
    loadRecords();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

captureForm.addEventListener("submit", createRecord);
authForm.addEventListener("submit", submitAuth);
document.querySelector("#auth-mode-toggle").addEventListener("click", () => {
  authMode = authMode === "register" ? "login" : "register";
  renderAuthMode();
});
document.querySelector("#logout-button").addEventListener("click", signOut);
recordList.addEventListener("change", changeRecordStatus);
searchInput.addEventListener("input", loadRecords);
typeFilter.addEventListener("change", loadRecords);
statusFilter.addEventListener("change", loadRecords);

document.querySelectorAll("[data-view]").forEach((link) => {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    setActiveView(link.dataset.view, link.dataset.viewTitle);
  });
});

document.querySelectorAll("[data-view-link]").forEach((button) => {
  button.addEventListener("click", () => {
    const view = button.dataset.viewLink;
    const title = view === "projects" ? "Projects" : "Knowledge";
    setActiveView(view, title);
  });
});

document.querySelector("#focus-capture").addEventListener("click", () => {
  document.querySelector("#capture-title-input").focus();
  document.querySelector("#capture-panel").scrollIntoView({ behavior: "smooth", block: "center" });
});

window.zdeskProjects = [];
window.zdeskRecords = [];
updateViewLabels();
initializeAuth();
