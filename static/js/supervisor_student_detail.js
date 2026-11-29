import { apiFetch, renderRiskBadge, weeklyHoursChart } from "./common.js?v=appearance-1";

const detail = document.getElementById("studentDetail");
const progressText = document.getElementById("detailProgressText");
const progress = document.getElementById("detailProgress");
const reasons = document.getElementById("detailRiskReasons");

async function loadDetail() {
  try {
    const { data } = await apiFetch(detail.dataset.url);
    const { approved_hours, pending_hours, required_hours, percent, days_left } = data.progress;
    progressText.textContent = `${approved_hours} / ${required_hours} hours approved · ${pending_hours} pending · ${days_left} days left`;
    progress.setAttribute("aria-valuenow", String(percent));
    progress.firstElementChild.style.width = `${percent}%`;
    renderRiskBadge(document.getElementById("detailRisk"), data.risk);
    reasons.replaceChildren(...data.risk.reasons.map((reason) => {
      const item = document.createElement("li");
      item.textContent = reason;
      return item;
    }));
  } catch (error) {
    progressText.textContent = error.message || "Could not load progress.";
  }
}

loadDetail();
weeklyHoursChart(
  document.getElementById("detailHoursChart"), document.getElementById("detailChartMessage"),
)();
