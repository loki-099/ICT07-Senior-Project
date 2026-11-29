const csrf = document.querySelector('meta[name="csrf-token"]')?.content;

const themeToggle = document.getElementById("themeToggle");
if (themeToggle) {
  const root = document.documentElement;
  const themeKey = "ojt-theme";
  const updateToggle = () => themeToggle.setAttribute("aria-pressed", String(root.dataset.bsTheme === "dark"));
  const applyTheme = (theme) => {
    root.dataset.bsTheme = theme === "dark" ? "dark" : "light";
    updateToggle();
    document.dispatchEvent(new Event("ojt-theme-change"));
  };

  updateToggle();
  themeToggle.hidden = false;
  themeToggle.addEventListener("click", () => {
    const nextTheme = root.dataset.bsTheme === "dark" ? "light" : "dark";
    try {
      localStorage.setItem(themeKey, nextTheme);
    } catch {
      // The current page still switches when browser storage is disabled.
    }
    applyTheme(nextTheme);
  });
  window.addEventListener("storage", (event) => {
    if (event.key === themeKey || event.key === null) applyTheme(event.newValue);
  });
}

const pageSearch = document.getElementById("workspaceSearch");
if (pageSearch) {
  const trigger = document.querySelector('[data-bs-target="#workspaceSearch"]');
  const input = document.getElementById("workspaceSearchInput");
  const empty = document.getElementById("workspaceSearchEmpty");
  const links = [...pageSearch.querySelectorAll("nav a")];
  const shortcut = document.getElementById("workspaceShortcut");
  if (/Mac|iPhone|iPad/.test(navigator.platform)) shortcut.textContent = "⌘ K";

  function filterLinks() {
    const query = input.value.trim().toLowerCase();
    links.forEach((link) => {
      link.hidden = !link.textContent.toLowerCase().includes(query);
    });
    empty.hidden = links.some((link) => !link.hidden);
  }

  pageSearch.addEventListener("shown.bs.modal", () => {
    input.value = "";
    filterLinks();
    input.focus();
  });
  input.addEventListener("input", filterLinks);
  pageSearch.addEventListener("keydown", (event) => {
    const visible = links.filter((link) => !link.hidden);
    if (!visible.length) return;
    const index = visible.indexOf(document.activeElement);
    if (event.key === "Enter" && event.target === input) {
      event.preventDefault();
      visible[0].click();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = event.key === "ArrowDown" ? index + 1 : index === -1 ? visible.length - 1 : index - 1;
      (visible[next] || input).focus();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k") return;
    if (document.querySelector(".modal.show, .offcanvas.show")) return;
    event.preventDefault();
    trigger.click();
  });
}

export async function apiFetch(url, { method = "GET", body = null, isForm = false } = {}) {
  const headers = { Accept: "application/json", "X-Requested-With": "fetch" };
  if (method !== "GET") headers["X-CSRFToken"] = csrf;
  if (body && !isForm) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const res = await fetch(url, { method, headers, body, credentials: "same-origin" });
  const payload = await res.json().catch(() => ({
    ok: false,
    error: { code: "bad_response", message: "Unexpected server response." },
  }));
  if (res.status === 401 && payload.login_url) {
    window.location.assign(payload.login_url);
    return;
  }
  if (!res.ok) {
    throw Object.assign(new Error(payload.error?.message || "Request failed."), {
      status: res.status,
      payload,
    });
  }
  return payload;
}

export const escapeHtml = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));

export const debounce = (fn, ms = 300) => {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
};

export const formatElapsed = (totalSeconds) => {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const h = String(Math.floor(safe / 3600)).padStart(2, "0");
  const m = String(Math.floor((safe % 3600) / 60)).padStart(2, "0");
  const s = String(safe % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
};

export const formatDuration = (minutes) => {
  if (minutes == null) return "—";
  const safe = Math.max(0, Math.round(Number(minutes) || 0));
  const h = Math.floor(safe / 60);
  const m = safe % 60;
  return `${h}h ${String(m).padStart(2, "0")}m`;
};

export const formatTime = (iso) => {
  if (!iso) return "—";
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return "—";
  return value.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
};

export function showToast(message, variant = "success") {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const toastEl = document.createElement("div");
  toastEl.className = `toast align-items-center text-bg-${variant} border-0`;
  toastEl.setAttribute("role", "status");
  toastEl.setAttribute("aria-live", "polite");
  toastEl.setAttribute("aria-atomic", "true");
  const flex = document.createElement("div");
  flex.className = "d-flex";
  const body = document.createElement("div");
  body.className = "toast-body";
  body.textContent = message;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "btn-close btn-close-white me-2 m-auto";
  close.setAttribute("data-bs-dismiss", "toast");
  close.setAttribute("aria-label", "Close");
  flex.append(body, close);
  toastEl.append(flex);
  container.append(toastEl);
  const toast = new bootstrap.Toast(toastEl, { delay: 4000 });
  toast.show();
  toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
}

export function setFieldErrors(form, fields) {
  if (!form || !fields) return;
  form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
  Object.entries(fields).forEach(([name, messages]) => {
    const input = form.querySelector(`[name="${CSS.escape(name)}"]`);
    if (!input) return;
    input.classList.add("is-invalid");
    let feedback = input.parentElement.querySelector(".invalid-feedback");
    if (!feedback) {
      feedback = document.createElement("div");
      feedback.className = "invalid-feedback";
      input.parentElement.append(feedback);
    }
    feedback.textContent = Array.isArray(messages) ? messages.join(" ") : String(messages);
  });
}
export const riskBadges = {
  ON_TRACK: { label: "On Track", style: "text-bg-success" },
  AT_RISK: { label: "At Risk", style: "text-bg-warning" },
  CRITICAL: { label: "Critical", style: "text-bg-danger" },
};

export function renderRiskBadge(element, risk) {
  const badge = riskBadges[risk.status];
  element.className = `badge ${badge.style}`;
  element.textContent = badge.label;
  element.title = risk.reasons.join(", ");
}

export function themeColor(property) {
  return getComputedStyle(document.documentElement).getPropertyValue(property).trim();
}

export function weeklyHoursChart(canvas, message) {
  let chart;
  return async () => {
    try {
      const { data } = await apiFetch(canvas.dataset.url);
      canvas.parentElement.hidden = !window.Chart || !data.labels.length;
      if (canvas.parentElement.hidden) {
        message.textContent = window.Chart ? "No closed logs to chart yet." : "The chart library could not load.";
        return;
      }
      canvas.setAttribute("aria-label", data.labels.map((label, index) => (
        `${label}: ${data.approved[index]} approved hours, ${data.pending[index]} pending hours`
      )).join(". "));
      const chartData = {
        labels: data.labels,
        datasets: [
          { label: "Approved", data: data.approved, backgroundColor: () => themeColor("--risk-ok"), borderRadius: 4 },
          { label: "Pending", data: data.pending, backgroundColor: () => themeColor("--risk-warn"), borderRadius: 4 },
        ],
      };
      if (chart) {
        chart.data = chartData;
        chart.update();
      } else {
        const labelColor = () => themeColor("--bs-secondary-color");
        const lineColor = () => themeColor("--bs-border-color");
        chart = new window.Chart(canvas, {
          type: "bar",
          data: chartData,
          options: {
            maintainAspectRatio: false,
            animation: { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 250 },
            scales: {
              x: { grid: { display: false }, border: { color: lineColor }, ticks: { color: labelColor } },
              y: { beginAtZero: true, grid: { color: lineColor }, border: { color: lineColor }, ticks: { color: labelColor } },
            },
            plugins: { legend: { labels: { usePointStyle: true, color: labelColor } } },
          },
        });
        document.addEventListener("ojt-theme-change", () => chart.update("none"));
      }
      message.textContent = "";
    } catch (error) {
      message.textContent = error.message || "Could not load weekly hours.";
    }
  };
}
