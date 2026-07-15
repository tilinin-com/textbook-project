// Reception SPA: submission-form lifecycle, requests-table polling, result popup,
// delete confirmation, and theme switching. Vanilla ES2022 module — no bundler.
// See docs/mvp/requirements/workflows.md *Browser* sections, *Theming*, *Result popup rendering*.

const REFRESH_MS = window.RECEPTION_REFRESH_INTERVAL_MS || 3000;

const CHECK = "\u2713"; // green success
const CROSS = "\u2717"; // red failure
const RETRY = "\u21bb"; // manual-retry arrow
const TRASH = "\u{1f5d1}"; // trashbin
const VIEW = "\u2197"; // view-result arrow

// ---------------------------------------------------------------------------
// Theme
// ---------------------------------------------------------------------------
const themeSelect = document.getElementById("theme-select");
const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");

function getCookie(name) {
  const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
  return match ? decodeURIComponent(match[1]) : null;
}

function setSessionCookie(name, value) {
  // No expires/max-age => session cookie (cleared when the browser closes).
  document.cookie = `${name}=${encodeURIComponent(value)}; path=/; SameSite=Lax`;
}

function resolveTheme(mode) {
  if (mode === "system") return darkQuery.matches ? "dark" : "light";
  return mode;
}

function applyTheme() {
  const mode = getCookie("theme") || "system";
  document.documentElement.dataset.theme = resolveTheme(mode);
  themeSelect.value = mode;
}

themeSelect.addEventListener("change", () => {
  setSessionCookie("theme", themeSelect.value);
  applyTheme();
});

darkQuery.addEventListener("change", () => {
  if ((getCookie("theme") || "system") === "system") applyTheme();
});

applyTheme();

// ---------------------------------------------------------------------------
// Submission form
// ---------------------------------------------------------------------------
const form = document.getElementById("upload-form");
const fileList = document.getElementById("file-list");
const chooseBtn = document.getElementById("choose-files");
const submitBtn = document.getElementById("submit-btn");
const fileInput = document.getElementById("file-input");

const AUTO_ATTEMPTS = 1;
const RETRY_DELAY_MS = 3000;

let candidates = [];
let batchActive = false;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

chooseBtn.addEventListener("click", () => fileInput.click());

fileInput.addEventListener("change", () => {
  for (const file of fileInput.files) {
    candidates.push({ file, state: "pending", reason: null });
  }
  fileInput.value = ""; // allow re-selecting the same file later
  renderList();
});

function resetForm() {
  candidates = [];
  batchActive = false;
  submitBtn.textContent = "Submit";
  delete submitBtn.dataset.mode;
  submitBtn.disabled = false;
  chooseBtn.hidden = false;
  renderList();
}

function renderList() {
  fileList.replaceChildren();
  for (const c of candidates) {
    fileList.appendChild(renderRow(c));
  }
  chooseBtn.hidden = batchActive;
}

function renderRow(c) {
  const li = document.createElement("li");
  li.className = "file-row";

  const name = document.createElement("span");
  name.className = "file-name";
  name.textContent = c.file.name;
  li.appendChild(name);

  const status = document.createElement("span");
  status.className = "file-status";
  if (c.state === "uploading") {
    status.innerHTML = '<span class="spinner"></span> uploading\u2026';
  } else if (c.state === "success") {
    status.innerHTML = `<span class="ok">${CHECK}</span>`;
  } else if (c.state === "failure") {
    const cross = document.createElement("span");
    cross.className = "err";
    cross.textContent = CROSS;
    if (c.reason) cross.title = c.reason;
    status.appendChild(cross);
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry-btn";
    retry.textContent = RETRY;
    retry.title = "Retry";
    retry.addEventListener("click", () => manualRetry(c, retry));
    status.appendChild(retry);
  }
  li.appendChild(status);

  if (!batchActive) {
    const trash = document.createElement("button");
    trash.type = "button";
    trash.className = "trash-btn";
    trash.textContent = TRASH;
    trash.title = "Remove";
    trash.addEventListener("click", () => {
      candidates = candidates.filter((x) => x !== c);
      renderList();
    });
    li.appendChild(trash);
  }
  return li;
}

async function attemptUpload(file) {
  try {
    const resp = await fetch("/api/submit", {
      method: "PUT",
      body: file,
      headers: { "Content-Type": "application/x-yaml" },
    });
    if (resp.ok) return { ok: true };
    let reason = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      if (body && body.error) reason = body.error;
    } catch {
      /* non-JSON error body */
    }
    // 5xx is retryable; any 4xx is terminal.
    return { ok: false, terminal: resp.status < 500, reason };
  } catch (err) {
    return { ok: false, terminal: false, reason: String(err) };
  }
}

async function uploadWithRetries(c) {
  for (let attempt = 1; attempt <= AUTO_ATTEMPTS; attempt += 1) {
    c.state = "uploading";
    c.reason = null;
    renderList();
    const res = await attemptUpload(c.file);
    if (res.ok) {
      c.state = "success";
      renderList();
      return;
    }
    c.reason = res.reason;
    if (res.terminal) {
      c.state = "failure";
      renderList();
      return;
    }
    if (attempt < AUTO_ATTEMPTS) await sleep(RETRY_DELAY_MS);
  }
  c.state = "failure";
  renderList();
}

async function manualRetry(c, button) {
  button.disabled = true;
  c.state = "uploading";
  renderList();
  const res = await attemptUpload(c.file);
  if (res.ok) {
    c.state = "success";
  } else {
    c.state = "failure";
    c.reason = res.reason;
  }
  renderList();
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();

  if (submitBtn.dataset.mode === "more") {
    resetForm();
    fileInput.click();
    return;
  }
  if (candidates.length === 0 || batchActive) return;

  batchActive = true;
  submitBtn.disabled = true;
  renderList();

  for (const c of candidates) {
    await uploadWithRetries(c);
  }

  submitBtn.disabled = false;
  submitBtn.textContent = "Upload more files";
  submitBtn.dataset.mode = "more";
  renderList();
  pollData();
});

// ---------------------------------------------------------------------------
// Requests table
// ---------------------------------------------------------------------------
const tbody = document.getElementById("requests-body");
let latestRows = [];

function formatDuration(start, stop) {
  if (!start || !stop) return "";
  const seconds = (new Date(stop).getTime() - new Date(start).getTime()) / 1000;
  return `${seconds.toFixed(2)} s`;
}

function renderTable(rows) {
  tbody.replaceChildren();
  for (const row of rows) {
    tbody.appendChild(renderTableRow(row));
  }
}

function cell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}

function renderTableRow(row) {
  const tr = document.createElement("tr");
  tr.appendChild(cell(new Date(row.received_at).toLocaleString()));
  tr.appendChild(cell(row.name));
  tr.appendChild(cell(row.type));
  tr.appendChild(cell(formatDuration(row.processing_start, row.processing_stop)));

  const statusTd = cell(row.status);
  statusTd.className = `status status-${row.status}`;
  tr.appendChild(statusTd);

  const actions = document.createElement("td");
  actions.className = "actions";
  if (row.status === "done" || row.status === "error") {
    const view = document.createElement("button");
    view.type = "button";
    view.className = "icon-btn view-btn";
    view.textContent = VIEW;
    view.title = "View result";
    view.addEventListener("click", () => openResult(row));
    actions.appendChild(view);
  }
  if (row.status !== "processing") {
    const del = document.createElement("button");
    del.type = "button";
    del.className = "icon-btn delete-btn";
    del.textContent = TRASH;
    del.title = "Delete";
    del.addEventListener("click", () => openDeleteDialog(row.id));
    actions.appendChild(del);
  }
  tr.appendChild(actions);
  return tr;
}

async function pollData() {
  try {
    const resp = await fetch("/api/data");
    if (!resp.ok) return;
    latestRows = await resp.json();
    renderTable(latestRows);
  } catch {
    /* transient; next poll retries */
  }
}

// ---------------------------------------------------------------------------
// Result popup (hand-rolled modal)
// ---------------------------------------------------------------------------
const modalRoot = document.getElementById("modal-root");
let activeOverlay = null;
let escHandler = null;

function closePopup() {
  if (activeOverlay) {
    activeOverlay.remove();
    activeOverlay = null;
  }
  if (escHandler) {
    document.removeEventListener("keydown", escHandler);
    escHandler = null;
  }
}

function openPopupShell() {
  closePopup();
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";

  const panel = document.createElement("div");
  panel.className = "modal-panel";

  const close = document.createElement("button");
  close.type = "button";
  close.className = "modal-close";
  close.textContent = "\u00d7";
  close.title = "Close";
  close.addEventListener("click", closePopup);
  panel.appendChild(close);

  const content = document.createElement("div");
  content.className = "modal-content";
  panel.appendChild(content);

  overlay.appendChild(panel);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) closePopup();
  });

  escHandler = (e) => {
    if (e.key === "Escape") closePopup();
  };
  document.addEventListener("keydown", escHandler);

  modalRoot.appendChild(overlay);
  activeOverlay = overlay;
  return content;
}

async function openResult(row) {
  const content = openPopupShell();
  let result;
  try {
    const resp = await fetch(`/api/data/${row.id}/result`);
    result = await resp.json();
    if (!resp.ok) {
      renderError(content, row.correlation_id, result.error || `HTTP ${resp.status}`);
      return;
    }
  } catch (err) {
    renderError(content, row.correlation_id, String(err));
    return;
  }

  if (row.status === "error" || (result && result.error)) {
    renderError(content, row.correlation_id, result.error || "unknown error");
    return;
  }
  renderFigures(content, result.figures || []);
}

function renderError(content, correlationId, message) {
  content.classList.add("error-popup");
  const header = document.createElement("h3");
  header.className = "figure-header";
  header.textContent = `Correlation ID: ${correlationId}`;
  const body = document.createElement("p");
  body.className = "error-text";
  body.textContent = message;
  content.replaceChildren(header, body);
}

function renderFigures(content, figures) {
  content.replaceChildren();
  if (figures.length === 1) {
    content.classList.add("single-figure");
    const area = document.createElement("div");
    area.className = "figure-area";
    const plot = document.createElement("div");
    plot.className = "figure-plot";
    area.append(plot);
    content.appendChild(area);
    Plotly.newPlot(plot, figures[0].data, figures[0].layout, { responsive: true });
    return;
  }

  content.classList.add("multi-figure");
  content.style.gridTemplateColumns = `repeat(${figures.length}, 1fr)`;
  for (const figure of figures) {
    const col = document.createElement("div");
    col.className = "figure-cell";
    const header = document.createElement("h3");
    header.className = "figure-header";
    header.textContent = figure.name;
    const plot = document.createElement("div");
    plot.className = "figure-plot";
    col.append(header, plot);
    content.appendChild(col);
    Plotly.newPlot(plot, figure.data, figure.layout, { responsive: true });
  }
}

// ---------------------------------------------------------------------------
// Delete confirmation dialog
// ---------------------------------------------------------------------------
const deleteDialog = document.getElementById("delete-dialog");
const deleteYes = document.getElementById("delete-yes");
let pendingDeleteId = null;

function openDeleteDialog(id) {
  pendingDeleteId = id;
  deleteDialog.showModal();
  deleteYes.focus();
}

deleteDialog.addEventListener("click", (e) => {
  if (e.target === deleteDialog) {
    deleteDialog.returnValue = "no";
    deleteDialog.close();
  }
});

deleteDialog.addEventListener("close", async () => {
  const id = pendingDeleteId;
  pendingDeleteId = null;
  if (deleteDialog.returnValue !== "yes" || id == null) return;
  try {
    await fetch(`/api/data/${id}`, { method: "DELETE" });
  } catch {
    /* ignore; table will reflect actual state on next poll */
  }
  pollData();
});

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------
pollData();
setInterval(pollData, REFRESH_MS);
