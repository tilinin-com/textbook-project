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
    if (e.key === "Escape") closeModal();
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

      tbody.appendChild(tr);
    }
  }

  function cell(text) {
    const td = document.createElement("td");
    td.textContent = text == null ? "" : text;
    return td;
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
