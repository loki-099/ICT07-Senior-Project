import {
  apiFetch,
  escapeHtml,
  formatDuration,
  formatTime,
  showToast,
} from "./common.js?v=appearance-1";

const card = document.getElementById("logsCard");

if (card) {
  const logsUrl = card.dataset.logsUrl;
  const body = document.getElementById("logsBody");
  const statusFilter = document.getElementById("statusFilter");
  const logCount = document.getElementById("logCount");
  const pageInfo = document.getElementById("pageInfo");
  const prevPage = document.getElementById("prevPage");
  const nextPage = document.getElementById("nextPage");

  const STATUS_META = {
    OPEN: { label: "Open", variant: "secondary" },
    PENDING: { label: "Pending", variant: "warning" },
    APPROVED: { label: "Approved", variant: "success" },
    REJECTED: { label: "Rejected", variant: "danger" },
  };

  let page = 1;
  let totalPages = 1;
  let logsById = new Map();

  const statusBadge = (status) => {
    const meta = STATUS_META[status] || {
      label: status,
      variant: "secondary",
    };
    return `<span class="badge text-bg-${meta.variant}">${escapeHtml(meta.label)}</span>`;
  };

  const setPagination = (meta) => {
    page = Number(meta.page) || 1;
    totalPages = Number(meta.total_pages) || 1;
    const total = Number(meta.total) || 0;
    const noun = total === 1 ? "log" : "logs";
    logCount.textContent = `${total} ${noun}`;
    pageInfo.textContent = `Page ${page} of ${totalPages}`;
    prevPage.disabled = page <= 1;
    nextPage.disabled = page >= totalPages;
  };

  const rowHtml = (log) => {
    const autoBadge = log.auto_closed
      ? ' <span class="badge text-bg-info">Auto-closed</span>'
      : "";
    const action = log.can_edit
      ? `<button type="button" class="btn btn-outline-primary btn-sm" data-edit-id="${escapeHtml(String(log.id))}">Edit summary</button>`
      : "";
    return `
      <tr data-log-row="${escapeHtml(String(log.id))}">
        <td>${escapeHtml(log.log_date)}</td>
        <td>${escapeHtml(formatTime(log.clock_in))}</td>
        <td>${escapeHtml(formatTime(log.clock_out))}</td>
        <td>${escapeHtml(formatDuration(log.duration_minutes))}</td>
        <td>${statusBadge(log.status)}${autoBadge}</td>
        <td>${log.task_summary?.trim() ? `
          <div class="summary-text summary-preview">${escapeHtml(log.task_summary)}</div>
          <button type="button" class="btn btn-link btn-sm px-0 text-start" data-summary-trigger
                  data-bs-toggle="modal" data-bs-target="#reviewSummaryModal" aria-haspopup="dialog">
            <i class="bi bi-arrows-angle-expand me-1" aria-hidden="true"></i>View full summary
            <span class="visually-hidden"> for ${escapeHtml(log.log_date)}</span>
          </button>
        ` : '<span class="text-muted">No summary</span>'}</td>
        <td class="text-break">${escapeHtml(log.remarks || "—")}</td>
        <td class="text-end">${action}</td>
      </tr>`;
  };

  const bindEditButtons = () => {
    body.querySelectorAll("[data-edit-id]").forEach((button) => {
      button.addEventListener("click", () => {
        startEdit(button.dataset.editId);
      });
    });
  };

  const startEdit = (id) => {
    const log = logsById.get(String(id));
    const row = body.querySelector(
      `[data-log-row="${CSS.escape(String(id))}"]`
    );
    if (!log || !row) return;
    const safeId = escapeHtml(String(log.id));

    row.innerHTML = `
      <td colspan="8">
        <form data-edit-form="${safeId}" class="d-flex flex-column gap-2" novalidate>
          <label class="form-label small mb-0" for="editSummary-${safeId}">Task summary</label>
          <textarea class="form-control" id="editSummary-${safeId}" name="task_summary" rows="3" minlength="10" maxlength="2000" required>${escapeHtml(log.task_summary || "")}</textarea>
          <div class="d-flex justify-content-between align-items-center gap-2">
            <div class="text-danger small" data-edit-error role="alert"></div>
            <div class="d-flex gap-2">
              <button type="button" class="btn btn-outline-secondary btn-sm" data-edit-cancel>Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm" data-edit-save>Save</button>
            </div>
          </div>
        </form>
      </td>`;

    const editForm = row.querySelector("form");
    const textarea = editForm.querySelector('[name="task_summary"]');
    const errorEl = editForm.querySelector("[data-edit-error]");
    const saveBtn = editForm.querySelector("[data-edit-save]");

    row.querySelector("[data-edit-cancel]").addEventListener("click", () => {
      loadLogs();
    });

    editForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const summary = textarea.value.trim();
      errorEl.textContent = "";

      if (summary.length < 10) {
        errorEl.textContent = "Enter at least 10 characters.";
        textarea.focus();
        return;
      }
      if (summary.length > 2000) {
        errorEl.textContent =
          "Keep the summary to 2000 characters or fewer.";
        textarea.focus();
        return;
      }

      saveBtn.disabled = true;
      try {
        await apiFetch(`${logsUrl}${log.id}/`, {
          method: "PATCH",
          body: { task_summary: summary },
        });
        showToast("Summary updated.");
        await loadLogs();
      } catch (error) {
        const fields = error.payload?.error?.fields;
        errorEl.textContent =
          fields?.task_summary?.join(" ") ||
          error.message ||
          "Could not save summary.";
      } finally {
        saveBtn.disabled = false;
      }
    });
  };

  const renderLogs = (logs, meta) => {
    logsById = new Map(logs.map((log) => [String(log.id), log]));
    setPagination(meta);

    if (logs.length === 0) {
      body.innerHTML = `
        <tr>
          <td colspan="8" class="text-center text-muted py-4">No logs found.</td>
        </tr>`;
      return;
    }

    body.innerHTML = logs.map(rowHtml).join("");
    bindEditButtons();
  };

  const loadLogs = async () => {
    body.innerHTML = `
      <tr>
        <td colspan="8" class="text-center text-muted py-4">Loading…</td>
      </tr>`;
    const params = new URLSearchParams({ page: String(page) });
    if (statusFilter.value) {
      params.set("status", statusFilter.value);
    }
    try {
      const payload = await apiFetch(`${logsUrl}?${params.toString()}`);
      renderLogs(payload.data.logs || [], payload.meta || {});
    } catch (error) {
      body.innerHTML = `
        <tr>
          <td colspan="8" class="text-center text-danger py-4">Could not load logs.</td>
        </tr>`;
      logCount.textContent = "";
      pageInfo.textContent = "";
      prevPage.disabled = true;
      nextPage.disabled = true;
      showToast(error.message || "Could not load logs.", "danger");
    }
  };

  statusFilter.addEventListener("change", () => {
    page = 1;
    loadLogs();
  });

  prevPage.addEventListener("click", () => {
    if (page > 1) {
      page -= 1;
      loadLogs();
    }
  });

  nextPage.addEventListener("click", () => {
    if (page < totalPages) {
      page += 1;
      loadLogs();
    }
  });

  loadLogs();
}
