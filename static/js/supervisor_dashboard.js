import { apiFetch, setFieldErrors, showToast } from "./common.js";

const modalEl = document.getElementById("enrollModal");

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
      button.classList.remove("btn-primary");
      button.classList.add("btn-outline-secondary");
      if (wasPending && pendingCount) {
        const current = Number.parseInt(pendingCount.textContent, 10) || 0;
        pendingCount.textContent = String(Math.max(current - 1, 0));
      }
    }
  }
}
