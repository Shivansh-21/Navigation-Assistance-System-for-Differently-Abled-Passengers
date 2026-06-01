const totalObstacles = document.getElementById("totalObstacles");
const totalEvents = document.getElementById("totalEvents");
const totalAlerts = document.getElementById("totalAlerts");
const commonObject = document.getElementById("commonObject");
const barChart = document.getElementById("barChart");
const logList = document.getElementById("logList");
const logCount = document.getElementById("logCount");
const clearLogs = document.getElementById("clearLogs");

function title(value) {
  if (!value) return "None";
  return String(value).replace(/_/g, " ").replace(/-/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

async function loadBackendAnalytics() {
  if (window.location.protocol === "file:") return null;
  try {
    const response = await fetch("/api/analytics");
    if (!response.ok) return null;
    return await response.json();
  } catch (error) {
    return null;
  }
}

function localAnalytics() {
  const logs = NavAssistStore.read();
  const guidanceLogs = logs.filter((log) => log.type === "guidance");
  const alerts = logs.filter((log) => log.type === "emergency");
  const counts = {};
  guidanceLogs.forEach((log) => {
    (log.objects || []).forEach((object) => {
      if (object === "path") return;
      counts[object] = (counts[object] || 0) + 1;
    });
  });
  const sorted = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  return {
    total_obstacles: sorted.reduce((sum, item) => sum + item[1], 0),
    total_events: guidanceLogs.length,
    total_alerts: alerts.length,
    most_common_obstacle: sorted[0] ? sorted[0][0] : null,
    object_counts: Object.fromEntries(sorted),
    recent_logs: logs.slice(-50).reverse().map((log, index) => ({
      id: index,
      timestamp: log.time,
      event_type: log.type,
      severity: log.severity,
      instruction: log.instruction,
      direction: log.direction,
      objects: log.objects || [],
      metadata: {},
    })),
  };
}

function renderBars(objectCounts) {
  const sorted = Object.entries(objectCounts || {}).sort((a, b) => b[1] - a[1]);
  barChart.innerHTML = "";
  if (!sorted.length) {
    barChart.innerHTML = '<p class="muted">No obstacle data yet. Start live navigation to generate analytics.</p>';
    return;
  }
  const max = sorted[0][1];
  sorted.slice(0, 8).forEach(([name, count]) => {
    const row = document.createElement("div");
    row.className = "bar-row";
    row.innerHTML = `
      <header><strong>${title(name)}</strong><span>${count}</span></header>
      <div class="bar-track"><div class="bar-fill" style="width: ${(count / max) * 100}%"></div></div>
    `;
    barChart.appendChild(row);
  });
}

function renderLogs(logs) {
  logList.innerHTML = "";
  if (!logs.length) {
    logList.innerHTML = '<p class="muted">No logs available yet.</p>';
    return;
  }
  logs.slice(0, 14).forEach((log) => {
    const item = document.createElement("article");
    item.className = "log-item";
    item.innerHTML = `
      <strong>${title(log.severity)} - ${title(log.event_type)}</strong>
      <span>${log.instruction || "Navigation event saved."}</span>
      <time>${new Date(log.timestamp).toLocaleString()}</time>
    `;
    logList.appendChild(item);
  });
}

async function renderAnalytics() {
  const data = (await loadBackendAnalytics()) || localAnalytics();
  totalObstacles.textContent = data.total_obstacles;
  totalEvents.textContent = data.total_events;
  totalAlerts.textContent = data.total_alerts;
  commonObject.textContent = title(data.most_common_obstacle);
  logCount.textContent = `${data.recent_logs.length} logs`;
  renderBars(data.object_counts);
  renderLogs(data.recent_logs);
}

clearLogs.addEventListener("click", async () => {
  try {
    await fetch("/api/logs", { method: "DELETE" });
  } catch (error) {
    NavAssistStore.clear();
  }
  NavAssistStore.clear();
  renderAnalytics();
});

renderAnalytics();
