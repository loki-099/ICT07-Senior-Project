import { apiFetch, escapeHtml, riskBadges, setFieldErrors, showToast, themeColor } from "./common.js?v=appearance-1";

const modalEl = document.getElementById("enrollModal");
const table = document.getElementById("studentRiskTable");

if (table) {
  const filters = document.getElementById("studentRiskFilters");
  const rows = document.getElementById("studentRiskRows");
  const message = document.getElementById("studentRiskMessage");
  const previous = document.getElementById("studentPrev");
  const next = document.getElementById("studentNext");
  const riskPicker = document.getElementById("studentRisk");
  const riskButtons = [...document.querySelectorAll("#riskChartFilters [data-risk]")];
  let page = 1;
  let revision = 0;
  let searchTimer;

  function renderStudent(student) {
    const risk = riskBadges[student.risk.status];
    const percent = Math.min(100, Math.max(0, Number(student.percent) || 0));
    return `<tr>
      <th scope="row"><a href="${escapeHtml(student.detail_url)}">${escapeHtml(student.name)}</a></th>
      <td>${escapeHtml(student.student_number)}</td><td>${escapeHtml(student.company)}</td>
      <td>${escapeHtml(Number(student.approved_hours).toFixed(1))}</td>
      <td><span>${percent.toFixed(1)}%</span>
        <div class="progress" role="progressbar" aria-label="Approved progress"
          aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}">
          <div class="progress-bar bg-success" style="width:${percent}%"></div>
        </div>
      </td>
      <td>${escapeHtml(student.missed_days)}</td><td>${escapeHtml(student.overdue_reports)}</td>
      <td><span class="badge ${risk.style}" title="${escapeHtml(student.risk.reasons.join(", "))}">${risk.label}</span></td>
    </tr>`;
  }

  async function loadStudents(targetPage) {
    clearTimeout(searchTimer);
    const request = ++revision;
    const query = new URLSearchParams(new FormData(filters));
    query.set("page", targetPage);
    riskButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.risk === riskPicker.value));
    });
    previous.disabled = next.disabled = true;
    message.textContent = "Loading students…";
    try {
      const { data, meta } = await apiFetch(`${table.dataset.url}?${query}`);
      if (request !== revision) return;
      rows.innerHTML = data.students.map(renderStudent).join("");
      page = meta.page;
      previous.disabled = page <= 1;
      next.disabled = page >= meta.total_pages;
      message.textContent = meta.total
        ? `Page ${page} of ${meta.total_pages} · ${meta.total} students`
        : "No students match the filters.";
    } catch (error) {
      if (request !== revision) return;
      rows.replaceChildren();
      message.textContent = error.message || "Could not load students.";
    }
  }

  filters.elements.q.addEventListener("input", () => {
    clearTimeout(searchTimer);
    revision++;
    previous.disabled = next.disabled = true;
    searchTimer = setTimeout(() => loadStudents(1), 300);
  });
  filters.addEventListener("change", (event) => {
    if (event.target.matches("select")) loadStudents(1);
  });
  filters.addEventListener("submit", (event) => {
    event.preventDefault();
    loadStudents(1);
  });
  filters.addEventListener("reset", () => setTimeout(() => loadStudents(1), 0));
  riskButtons.forEach((button) => {
    button.addEventListener("click", () => {
      riskPicker.value = riskPicker.value === button.dataset.risk ? "" : button.dataset.risk;
      loadStudents(1);
      riskPicker.focus();
    });
  });
  previous.addEventListener("click", () => loadStudents(page - 1));
  next.addEventListener("click", () => loadStudents(page + 1));
  loadStudents(1);
  loadSummary();
  loadRiskChart();
}

async function loadSummary() {
  const container = document.getElementById("supervisorSummary");
  try {
    const { data } = await apiFetch(container.dataset.url);
    data.attention = data.at_risk + data.critical;
    container.querySelectorAll("[data-count]").forEach((item) => {
      item.textContent = data[item.dataset.count];
    });
  } catch (error) {
    showToast(error.message || "Could not load dashboard totals.", "danger");
  }
}

async function loadRiskChart() {
  const canvas = document.getElementById("riskChart");
  const message = document.getElementById("riskChartMessage");
  const filterList = document.getElementById("riskChartFilters");
  try {
    const { data } = await apiFetch(canvas.dataset.url);
    filterList.querySelectorAll(".badge").forEach((badge, index) => {
      badge.textContent = data.counts[index];
    });
    filterList.hidden = false;
    const hasStudents = data.counts.some((count) => count > 0);
    canvas.parentElement.hidden = !window.Chart || !hasStudents;
    message.textContent = hasStudents ? "" : "No students to chart yet.";
    if (canvas.parentElement.hidden) return;
    const riskColors = ["--risk-ok", "--risk-warn", "--risk-crit"];
    const chart = new window.Chart(canvas, {
      type: "doughnut",
      data: {
        labels: data.labels,
        datasets: [{
          data: data.counts,
          borderColor: () => themeColor("--surface"),
          borderWidth: 3,
          backgroundColor: ({ dataIndex }) => themeColor(riskColors[dataIndex ?? 0]),
        }],
      },
      options: {
        maintainAspectRatio: false,
        animation: { duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 250 },
        cutout: "72%",
        plugins: { legend: { display: false } },
      },
    });
    document.addEventListener("ojt-theme-change", () => chart.update("none"));
  } catch (error) {
    canvas.parentElement.hidden = true;
    message.textContent = error.message || "Could not load the risk distribution.";
  }
}

if (modalEl) {
  const modal = new bootstrap.Modal(modalEl);
  const form = document.getElementById("enrollForm");
  const nameEl = document.getElementById("enrollStudentName");
  const titleEl = document.getElementById("enrollModalLabel");
  const startInput = document.getElementById("enrollStart");
  const endInput = document.getElementById("enrollEnd");
  const submitBtn = document.getElementById("enrollSubmit");
  const pendingCount = document.getElementById("pendingCount");
  let activeButton = null;

  const clearErrors = () => {
    form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
    form.querySelectorAll("[data-error-for]").forEach((el) => {
      el.textContent = "";
    });
  };

  document.querySelectorAll(".enroll-btn").forEach((button) => {
    button.addEventListener("click", () => {
      activeButton = button;
      clearErrors();
      const isEnroll = button.dataset.mode === "enroll";
      titleEl.textContent = isEnroll ? "Enroll student" : "Edit OJT dates";
      nameEl.textContent = button.dataset.studentName || "";
      startInput.value = button.dataset.start || "";
      endInput.value = button.dataset.end || "";
      submitBtn.textContent = isEnroll ? "Enroll" : "Save dates";
      modal.show();
    });
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!activeButton) return;

    const start = startInput.value;
    const end = endInput.value;
    if (!start || !end) {
      showToast("Please choose both dates.", "danger");
      return;
    }
    if (end <= start) {
      setFieldErrors(form, { end_date: ["End date must be after start date."] });
      return;
    }
    const spanDays = Math.round((Date.parse(end) - Date.parse(start)) / 86400000) + 1;
    if (spanDays < 7) {
      setFieldErrors(form, { end_date: ["The OJT period must be at least 7 days."] });
      return;
    }

    const mode = activeButton.dataset.mode;
    submitBtn.disabled = true;
    try {
      const payload = await apiFetch(activeButton.dataset.url, {
        method: mode === "enroll" ? "POST" : "PATCH",
        body: { start_date: start, end_date: end },
      });
      updateRow(payload.data.student);
      modal.hide();
      showToast(mode === "enroll" ? "Student enrolled." : "OJT dates updated.");
    } catch (error) {
      const fields = error.payload?.error?.fields;
      if (fields) setFieldErrors(form, fields);
      showToast(error.message || "Request failed.", "danger");
    } finally {
      submitBtn.disabled = false;
    }
  });

  function updateRow(student) {
    const row = document.querySelector(`[data-student-row="${student.id}"]`);
    if (!row) return;

    const datesCell = row.querySelector(".ojt-dates");
    if (datesCell) {
      datesCell.textContent = `${student.start_date} → ${student.end_date}`;
    }

    const badge = row.querySelector(".badge");
    if (badge) {
      badge.className = "badge text-bg-success";
      badge.textContent = student.enrollment_status;
    }

    const button = row.querySelector(".enroll-btn");
    if (button) {
      const wasPending = button.dataset.mode === "enroll";
      button.dataset.mode = "dates";
      button.dataset.start = student.start_date || "";
      button.dataset.end = student.end_date || "";
      button.dataset.url = button.dataset.url.replace(/\/enroll\/$/, "/dates/");
      button.textContent = "Edit dates";
      button.classList.remove("btn-outline-primary");
      button.classList.add("btn-outline-secondary");
      if (wasPending && pendingCount) {
        const current = Number.parseInt(pendingCount.textContent, 10) || 0;
        pendingCount.textContent = String(Math.max(current - 1, 0));
      }
    }
  }
}
