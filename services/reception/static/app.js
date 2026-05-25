(function () {
  "use strict";

  const REFRESH_INTERVAL_MS = window.REFRESH_INTERVAL_MS || 2000;

  const fileInput = document.getElementById("file-input");
  const submitBtn = document.getElementById("submit-btn");
  const submitStatus = document.getElementById("submit-status");
  const tbody = document.querySelector("#data-table tbody");

  const modalBackdrop = document.getElementById("modal-backdrop");
  const modalBody = document.getElementById("modal-body");
  const modalClose = document.getElementById("modal-close");

  const confirmBackdrop = document.getElementById("confirm-backdrop");
  const confirmMessage = document.getElementById("confirm-message");
  const confirmYes = document.getElementById("confirm-yes");
  const confirmNo = document.getElementById("confirm-no");
  let confirmResolve = null;

  function askConfirm(message) {
    closeConfirm(false);
    confirmMessage.textContent = message;
    confirmBackdrop.classList.remove("hidden");
    // "Yes" is the default: focus it so Enter triggers it.
    confirmYes.focus();
    return new Promise((resolve) => {
      confirmResolve = resolve;
    });
  }

  function closeConfirm(answer) {
    confirmBackdrop.classList.add("hidden");
    const r = confirmResolve;
    confirmResolve = null;
    if (r) r(answer);
  }

  confirmYes.addEventListener("click", () => closeConfirm(true));
  confirmNo.addEventListener("click", () => closeConfirm(false));
  confirmBackdrop.addEventListener("click", (e) => {
    if (e.target === confirmBackdrop) closeConfirm(false);
  });

  function openModal(renderFn) {
    closeModal();
    modalBackdrop.classList.remove("hidden");
    renderFn(modalBody);
  }

  function closeModal() {
    modalBackdrop.classList.add("hidden");
    modalBody.innerHTML = "";
  }

  modalClose.addEventListener("click", closeModal);
  modalBackdrop.addEventListener("click", (e) => {
    if (e.target === modalBackdrop) closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!confirmBackdrop.classList.contains("hidden")) {
        closeConfirm(false);
      } else {
        closeModal();
      }
    }
  });

  submitBtn.addEventListener("click", async () => {
    const f = fileInput.files && fileInput.files[0];
    if (!f) {
      submitStatus.textContent = "pick a YAML file first";
      return;
    }
    submitBtn.disabled = true;
    submitStatus.textContent = "submitting…";
    try {
      const r = await fetch("/api/submit", {
        method: "PUT",
        body: f,
        headers: { "Content-Type": "application/x-yaml" },
      });
      const text = await r.text();
      if (r.ok) {
        submitStatus.textContent = "queued: " + text;
        fileInput.value = "";
      } else {
        submitStatus.textContent = "error " + r.status + ": " + text;
      }
    } catch (e) {
      submitStatus.textContent = "network error: " + e;
    } finally {
      submitBtn.disabled = false;
      refreshTable();
    }
  });

  async function refreshTable() {
    let rows;
    try {
      const r = await fetch("/api/data");
      if (!r.ok) return;
      rows = await r.json();
    } catch (e) {
      return;
    }
    tbody.innerHTML = "";
    for (const row of rows) {
      const tr = document.createElement("tr");

      const submitted = row.received_at
        ? new Date(row.received_at).toLocaleString()
        : "";

      tr.appendChild(cell(submitted));
      tr.appendChild(cell(row.name));
      tr.appendChild(cell(row.type));
      tr.appendChild(cell(formatProcessed(row.processing_start, row.processing_stop)));

      const statusTd = document.createElement("td");
      statusTd.textContent = row.status;
      statusTd.className = "status-" + row.status;
      tr.appendChild(statusTd);

      const resultTd = document.createElement("td");
      if (row.status === "done" || row.status === "error") {
        const a = document.createElement("span");
        a.textContent = "view result";
        a.className = "view-result";
        a.addEventListener("click", () => viewResult(row.id, row.status));
        resultTd.appendChild(a);
      }
      tr.appendChild(resultTd);

      const deleteTd = document.createElement("td");
      const del = document.createElement("span");
      del.textContent = "delete";
      del.className = "delete-row";
      del.addEventListener("click", () => confirmDelete(row));
      deleteTd.appendChild(del);
      tr.appendChild(deleteTd);

      tbody.appendChild(tr);
    }
  }

  async function confirmDelete(row) {
    const label = row.name ? '"' + row.name + '"' : "id " + row.id;
    const ok = await askConfirm("Delete " + label + "?");
    if (!ok) return;
    try {
      const r = await fetch("/api/data/" + row.id, { method: "DELETE" });
      if (!r.ok && r.status !== 404) {
        const text = await r.text();
        alert("delete failed: HTTP " + r.status + " " + text);
      }
    } catch (e) {
      alert("delete failed: " + e);
    } finally {
      refreshTable();
    }
  }

  function cell(text) {
    const td = document.createElement("td");
    td.textContent = text == null ? "" : text;
    return td;
  }

  function formatProcessed(startIso, stopIso) {
    if (!startIso || !stopIso) return "";
    const ms = new Date(stopIso) - new Date(startIso);
    if (!Number.isFinite(ms) || ms < 0) return "";
    if (ms < 60_000) return (ms / 1000).toFixed(2) + " s";
    const totalSeconds = Math.floor(ms / 1000);
    const minutes = Math.floor(totalSeconds / 60);
    const seconds = totalSeconds % 60;
    return minutes + "m " + String(seconds).padStart(2, "0") + "s";
  }

  async function viewResult(id, status) {
    let body;
    try {
      const r = await fetch("/api/data/" + id + "/result");
      body = await r.json();
      if (!r.ok) {
        openModal((root) => {
          const pre = document.createElement("pre");
          pre.className = "error-text";
          pre.textContent =
            "HTTP " + r.status + ": " + (body && body.error) || "unknown error";
          root.appendChild(pre);
        });
        return;
      }
    } catch (e) {
      openModal((root) => {
        const pre = document.createElement("pre");
        pre.className = "error-text";
        pre.textContent = "network error: " + e;
        root.appendChild(pre);
      });
      return;
    }

    if (status === "error" || (body && body.error)) {
      openModal((root) => {
        const pre = document.createElement("pre");
        pre.className = "error-text";
        pre.textContent = (body && body.error) || "unspecified error";
        root.appendChild(pre);
      });
      return;
    }

    openModal((root) => {
      const plotDiv = document.createElement("div");
      plotDiv.style.width = "100%";
      plotDiv.style.height = "100%";
      root.appendChild(plotDiv);
      Plotly.newPlot(plotDiv, body.data || [], body.layout || {}, {
        responsive: true,
      });
    });
  }

  refreshTable();
  setInterval(refreshTable, REFRESH_INTERVAL_MS);
})();
