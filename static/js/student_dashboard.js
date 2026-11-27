import {
  apiFetch,
  formatElapsed,
  formatTime,
  setFieldErrors,
  showToast,
} from "./common.js";

const widget = document.getElementById("clockWidget");

if (widget) {
  const statusUrl = widget.dataset.statusUrl;
  const clockInUrl = widget.dataset.clockInUrl;
  const clockOutUrl = widget.dataset.clockOutUrl;

  const stateEl = document.getElementById("clockState");
  const badgeEl = document.getElementById("clockBadge");
  const timerEl = document.getElementById("clockTimer");
  const helpEl = document.getElementById("clockHelp");
  const errorEl = document.getElementById("clockError");
  const clockInBtn = document.getElementById("clockInBtn");
  const clockOutBtn = document.getElementById("clockOutBtn");

  const modalEl = document.getElementById("clockOutModal");
  const modal = modalEl ? new bootstrap.Modal(modalEl) : null;
  const form = document.getElementById("clockOutForm");
  const summaryInput = document.getElementById("clockOutSummary");
  const summaryCount = document.getElementById("summaryCount");
  const submitBtn = document.getElementById("clockOutSubmit");
  const summaryFeedback = form?.querySelector(
    '[data-error-for="task_summary"]'
  );

  const STATUS_LABELS = {
    OPEN: "Open",
    PENDING: "Pending",
    APPROVED: "Approved",
    REJECTED: "Rejected",
  };
  const STATUS_VARIANTS = {
    OPEN: "secondary",
    PENDING: "warning",
    APPROVED: "success",
    REJECTED: "danger",
  };

  let timerId = null;
  let clockedInAtMs = null;
  let serverOffsetMs = 0;

  const setBadge = (text, variant) => {
    badgeEl.textContent = text;
    badgeEl.className = `badge text-bg-${variant}`;
  };

  const setError = (message) => {
    errorEl.textContent = message || "";
    errorEl.classList.toggle("d-none", !message);
  };

  const stopTimer = () => {
    if (timerId) {
      window.clearInterval(timerId);
      timerId = null;
    }
  };

  const tick = () => {
    if (clockedInAtMs === null) return;
    const serverNow = Date.now() + serverOffsetMs;
    const seconds = Math.max(
      0,
      Math.floor((serverNow - clockedInAtMs) / 1000)
    );
    timerEl.textContent = formatElapsed(seconds);
  };

  const startTimer = () => {
    stopTimer();
    tick();
    timerId = window.setInterval(tick, 1000);
  };

  const render = (state, log) => {
    stopTimer();
    clockedInAtMs = null;
    clockInBtn.classList.add("d-none");
    clockOutBtn.classList.add("d-none");
    timerEl.textContent = "00:00:00";
    setError("");

    if (state === "CLOCKED_IN" && log) {
      stateEl.textContent = "Clocked in";
      setBadge("On the clock", "success");
      helpEl.textContent = `Clocked in at ${formatTime(log.clock_in)}.`;
      clockedInAtMs = Date.parse(log.clock_in);
      if (!Number.isNaN(clockedInAtMs)) startTimer();
      clockOutBtn.classList.remove("d-none");
      return;
    }

    if (state === "PENDING_REVIEW" && log) {
      stateEl.textContent = "Awaiting review";
      setBadge(
        log.auto_closed ? "Auto-closed" : "Pending review",
        "warning"
      );
      helpEl.textContent = log.auto_closed
        ? "The system auto-closed this log. Edit your summary in My Logs if needed."
        : "Your task summary is waiting for supervisor review.";
      if (log.duration_minutes != null) {
        timerEl.textContent = formatElapsed(log.duration_minutes * 60);
      }
      return;
    }

    if (log) {
      const label = STATUS_LABELS[log.status] || log.status;
      stateEl.textContent = `Today: ${label}`;
      setBadge(label, STATUS_VARIANTS[log.status] || "secondary");
      helpEl.textContent = "You already have a log for today.";
      if (log.duration_minutes != null) {
        timerEl.textContent = formatElapsed(log.duration_minutes * 60);
      }
      return;
    }

    stateEl.textContent = "Not clocked in";
    setBadge("Idle", "secondary");
    helpEl.textContent = "Clock in when you start your OJT day.";
    clockInBtn.classList.remove("d-none");
  };

  const loadStatus = async () => {
    try {
      const payload = await apiFetch(statusUrl);
      const data = payload.data;
      const serverTime = Date.parse(data.server_time);
      if (!Number.isNaN(serverTime)) {
        serverOffsetMs = serverTime - Date.now();
      }
      render(data.state, data.log);
    } catch (error) {
      setError(error.message || "Could not load clock status.");
    }
  };

  clockInBtn?.addEventListener("click", async () => {
    setError("");
    clockInBtn.disabled = true;
    try {
      await apiFetch(clockInUrl, { method: "POST", body: {} });
      showToast("Clocked in.");
      await loadStatus();
    } catch (error) {
      setError(error.message || "Could not clock in.");
    } finally {
      clockInBtn.disabled = false;
    }
  });

  clockOutBtn?.addEventListener("click", () => {
    modal?.show();
  });

  const updateSummaryCount = () => {
    if (summaryCount && summaryInput) {
      summaryCount.textContent = String(summaryInput.value.length);
    }
  };

  modalEl?.addEventListener("show.bs.modal", () => {
    form?.reset();
    if (summaryInput) {
      summaryInput.classList.remove("is-invalid");
      summaryInput.value = "";
    }
    if (summaryFeedback) summaryFeedback.textContent = "";
    updateSummaryCount();
  });

  modalEl?.addEventListener("shown.bs.modal", () => {
    summaryInput?.focus();
  });

  summaryInput?.addEventListener("input", () => {
    updateSummaryCount();
    summaryInput.classList.remove("is-invalid");
    if (summaryFeedback) summaryFeedback.textContent = "";
  });

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const summary = (summaryInput?.value || "").trim();
    if (summary.length < 10) {
      setFieldErrors(form, {
        task_summary: ["Enter at least 10 characters."],
      });
      return;
    }
    if (summary.length > 2000) {
      setFieldErrors(form, {
        task_summary: ["Keep the summary to 2000 characters or fewer."],
      });
      return;
    }

    submitBtn.disabled = true;
    try {
      await apiFetch(clockOutUrl, {
        method: "POST",
        body: { task_summary: summary },
      });
      modal?.hide();
      showToast("Clocked out. Awaiting supervisor review.");
      await loadStatus();
    } catch (error) {
      const fields = error.payload?.error?.fields;
      if (fields) {
        setFieldErrors(form, fields);
      } else {
        showToast(error.message || "Could not clock out.", "danger");
      }
    } finally {
      submitBtn.disabled = false;
    }
  });

  loadStatus();
}
