import {
  apiFetch,
  escapeHtml,
  formatDuration,
  setFieldErrors,
  showToast,
} from "./common.js?v=appearance-1";

const rowsEl = document.getElementById("reviewRows");

if (rowsEl) {
  const filterForm = document.getElementById("reviewFilters");
  const filterStudent = document.getElementById("filterStudent");
  const filterFrom = document.getElementById("filterFrom");
  const filterTo = document.getElementById("filterTo");
  const filterStatus = document.getElementById("filterStatus");
  const alertEl = document.getElementById("reviewAlert");
  const metaEl = document.getElementById("reviewMeta");
  const prevBtn = document.getElementById("reviewPrev");
  const nextBtn = document.getElementById("reviewNext");
  const pendingCountEl = document.getElementById("reviewPendingCount");
  const summaryModalEl = document.getElementById("reviewSummaryModal");
  const summaryModal = new bootstrap.Modal(summaryModalEl);
  const summaryText = document.getElementById("reviewSummaryText");
  let summaryTrigger;
  summaryModalEl.addEventListener("hidden.bs.modal", () => summaryTrigger?.focus());

  const approveModalEl = document.getElementById("approveModal");
  const rejectModalEl = document.getElementById("rejectModal");
  const approveModal = approveModalEl
    ? new bootstrap.Modal(approveModalEl)
    : null;
  const rejectModal = rejectModalEl
    ? new bootstrap.Modal(rejectModalEl)
    : null;
  const approveForm = document.getElementById("approveForm");
  const rejectForm = document.getElementById("rejectForm");
  const approveContext = document.getElementById("approveContext");
  const rejectContext = document.getElementById("rejectContext");
  const approveSummary = document.getElementById("approveSummary");
  const approveClockWrap = document.getElementById("approveClockWrap");
  const approveClockOut = document.getElementById("approveClockOut");
  const approveRemarks = document.getElementById("approveRemarks");
  const rejectRemarks = document.getElementById("rejectRemarks");
  const approveSubmit = document.getElementById("approveSubmit");
  const rejectSubmit = document.getElementById("rejectSubmit");

  const logsUrl = rowsEl.dataset.logsUrl;
  const approveUrlTemplate = rowsEl.dataset.approveUrlTemplate;
  const rejectUrlTemplate = rowsEl.dataset.rejectUrlTemplate;

  const STATUS = {
    OPEN: { label: "Open", variant: "secondary" },
    PENDING: { label: "Pending", variant: "warning" },
    APPROVED: { label: "Approved", variant: "success" },
    REJECTED: { label: "Rejected", variant: "danger" },
  };

  let page = 1;
  let totalPages = 1;
  let currentLogs = new Map();

  const setAlert = (message) => {
    alertEl.textContent = message || "";
    alertEl.classList.toggle("d-none", !message);
  };

  const setPendingCount = (value) => {
    if (!pendingCountEl) return;
    pendingCountEl.textContent = `${Math.max(0, value)} pending`;
  };

  const decrementPending = () => {
    if (!pendingCountEl) return;
    const current =
      Number.parseInt(pendingCountEl.textContent, 10) || 0;
    setPendingCount(current - 1);
  };

  const clearFieldErrors = (form) => {
    if (!form) return;
    form.querySelectorAll(".is-invalid").forEach((el) => {
      el.classList.remove("is-invalid");
    });
    form.querySelectorAll("[data-error-for]").forEach((el) => {
      el.textContent = "";
    });
  };

  const rowUrl = (template, id) =>
    String(template || "").replace("/0/", `/${id}/`);

  const statusHtml = (status) => {
    const meta = STATUS[status] || {
      label: status || "Unknown",
      variant: "secondary",
    };
    return `<span class="badge text-bg-${meta.variant}">${escapeHtml(meta.label)}</span>`;
  };

  const rowHtml = (log) => {
    const summary = log.task_summary?.trim()
      ? `<button type="button" class="btn btn-link p-0 text-start w-100"
           style="max-width: 22rem" data-action="summary" aria-haspopup="dialog"
           data-log-id="${escapeHtml(log.id)}"
           aria-label="Read full task summary for ${escapeHtml(log.student?.name)} on ${escapeHtml(log.log_date)}">
           <span class="d-block text-truncate text-body">${escapeHtml(log.task_summary)}</span>
           <span class="small"><i class="bi bi-arrows-angle-expand me-1" aria-hidden="true"></i>View full summary</span>
         </button>`
      : '<span class="text-muted">No summary</span>';
    const auto = log.auto_closed
      ? '<span class="badge text-bg-secondary ms-1">Auto-closed</span>'
      : "";
    const actions =
      log.status === "PENDING"
        ? `<button type="button" class="btn btn-success btn-sm" data-action="approve" data-log-id="${escapeHtml(log.id)}" data-url="${escapeHtml(rowUrl(approveUrlTemplate, log.id))}">Approve</button>
           <button type="button" class="btn btn-outline-danger btn-sm" data-action="reject" data-log-id="${escapeHtml(log.id)}" data-url="${escapeHtml(rowUrl(rejectUrlTemplate, log.id))}">Reject</button>`
        : '<span class="text-muted small">—</span>';

    return `<tr>
      <td class="text-nowrap">${escapeHtml(log.log_date)}</td>
      <td>
        <div>${escapeHtml(log.student?.name)}</div>
        <div class="text-muted small">${escapeHtml(log.student?.student_number)}</div>
      </td>
      <td class="text-nowrap">${escapeHtml(formatDuration(log.duration_minutes))}</td>
      <td class="text-nowrap">${statusHtml(log.status)}${auto}</td>
      <td>
        ${summary}
      </td>
      <td class="text-end text-nowrap">${actions}</td>
    </tr>`;
  };

  const render = (payload) => {
    const logs = payload.data?.logs || [];
    const meta = payload.meta || {};
    currentLogs = new Map(logs.map((log) => [String(log.id), log]));

    if (!logs.length) {
      rowsEl.innerHTML =
        '<tr><td colspan="6" class="text-center text-muted py-4">No logs match these filters.</td></tr>';
    } else {
      rowsEl.innerHTML = logs.map(rowHtml).join("");
    }

    page = Number(meta.page) || 1;
    totalPages = Number(meta.total_pages) || 0;
    if (metaEl) {
      metaEl.textContent = totalPages
        ? `Page ${page} of ${totalPages} · ${meta.total} log(s)`
        : "No logs";
    }
    if (prevBtn) prevBtn.disabled = page <= 1;
    if (nextBtn) nextBtn.disabled = totalPages === 0 || page >= totalPages;
  };

  const loadLogs = async (targetPage = 1) => {
    setAlert("");
    const params = new URLSearchParams();
    const student = (filterStudent?.value || "").trim();
    const from = (filterFrom?.value || "").trim();
    const to = (filterTo?.value || "").trim();
    const status = (filterStatus?.value || "").trim();
    if (student) params.set("student", student);
    if (from) params.set("from", from);
    if (to) params.set("to", to);
    if (status) params.set("status", status);
    params.set("page", String(targetPage));
    params.set("page_size", "10");

    try {
      const payload = await apiFetch(`${logsUrl}?${params.toString()}`);
      render(payload);
    } catch (error) {
      setAlert(error.message || "Could not load the review queue.");
      rowsEl.innerHTML =
        '<tr><td colspan="6" class="text-center text-muted py-4">Could not load logs.</td></tr>';
      if (metaEl) metaEl.textContent = "";
      if (prevBtn) prevBtn.disabled = true;
      if (nextBtn) nextBtn.disabled = true;
    }
  };

  const toLocalInput = (iso) => {
    if (!iso) return "";
    const value = new Date(iso);
    if (Number.isNaN(value.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(
      value.getDate()
    )}T${pad(value.getHours())}:${pad(value.getMinutes())}`;
  };

  const openApprove = (log, url) => {
    const summary = (log.task_summary || "").trim();
    if (!summary) {
      showToast(
        "This log has no task summary. Reject it or ask the student to edit and resubmit.",
        "danger"
      );
      return;
    }
    approveForm.dataset.url = url;
    clearFieldErrors(approveForm);
    approveForm.reset();
    if (approveContext) {
      approveContext.textContent = `${log.student?.name || "Student"} · ${log.log_date}`;
    }
    if (approveSummary) approveSummary.textContent = summary;
    const isAuto = Boolean(log.auto_closed);
    if (approveClockWrap) {
      approveClockWrap.classList.toggle("d-none", !isAuto);
    }
    if (approveClockOut) {
      approveClockOut.required = isAuto;
      approveClockOut.value = isAuto ? toLocalInput(log.clock_out) : "";
    }
    approveModal?.show();
  };

  const openReject = (log, url) => {
    rejectForm.dataset.url = url;
    clearFieldErrors(rejectForm);
    rejectForm.reset();
    if (rejectContext) {
      rejectContext.textContent = `${log.student?.name || "Student"} · ${log.log_date}`;
    }
    rejectModal?.show();
  };

  filterForm?.addEventListener("submit", (event) => {
    event.preventDefault();
    loadLogs(1);
  });

  filterForm?.addEventListener("reset", () => {
    window.setTimeout(() => loadLogs(1), 0);
  });

  prevBtn?.addEventListener("click", () => {
    if (page > 1) loadLogs(page - 1);
  });

  nextBtn?.addEventListener("click", () => {
    if (page < totalPages) loadLogs(page + 1);
  });

  rowsEl.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const log = currentLogs.get(button.dataset.logId);
    if (!log) return;
    if (button.dataset.action === "summary") {
      summaryTrigger = button;
      summaryText.textContent = log.task_summary;
      summaryModal.show(button);
    } else if (button.dataset.action === "approve") {
      openApprove(log, button.dataset.url);
    } else if (button.dataset.action === "reject") {
      openReject(log, button.dataset.url);
    }
  });

  approveForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFieldErrors(approveForm);
    const isAuto = !approveClockWrap?.classList.contains("d-none");
    const clockOut = (approveClockOut?.value || "").trim();
    if (isAuto && !clockOut) {
      setFieldErrors(approveForm, {
        clock_out: ["A confirmed clock-out is required."],
      });
      return;
    }

    const body = { remarks: (approveRemarks?.value || "").trim() };
    if (isAuto) body.clock_out = clockOut;

    approveSubmit.disabled = true;
    try {
      await apiFetch(approveForm.dataset.url, {
        method: "POST",
        body,
      });
      approveModal?.hide();
      showToast("Log approved.");
      decrementPending();
      await loadLogs(page);
    } catch (error) {
      const fields = error.payload?.error?.fields;
      if (fields) {
        setFieldErrors(approveForm, fields);
      } else {
        showToast(error.message || "Could not approve log.", "danger");
      }
    } finally {
      approveSubmit.disabled = false;
    }
  });

  rejectForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFieldErrors(rejectForm);
    const remarks = (rejectRemarks?.value || "").trim();
    if (remarks.length < 5) {
      setFieldErrors(rejectForm, {
        remarks: ["Enter at least 5 characters."],
      });
      return;
    }

    rejectSubmit.disabled = true;
    try {
      await apiFetch(rejectForm.dataset.url, {
        method: "POST",
        body: { remarks },
      });
      rejectModal?.hide();
      showToast("Log rejected.");
      decrementPending();
      await loadLogs(page);
    } catch (error) {
      const fields = error.payload?.error?.fields;
      if (fields) {
        setFieldErrors(rejectForm, fields);
      } else {
        showToast(error.message || "Could not reject log.", "danger");
      }
    } finally {
      rejectSubmit.disabled = false;
    }
  });

  loadLogs(1);
}
