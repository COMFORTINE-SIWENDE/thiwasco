const dashboardState = {
  sensors: [],
  alerts: [],
  reports: [],
  thresholds: [],
  users: [],
};

function setSession() {
  $("#sessionStatus").textContent = appState.user ? `${appState.user.full_name} - ${appState.user.role}` : "Signed out";
}

function renderMetrics(history = []) {
  $("#sensorCount").textContent = dashboardState.sensors.length;
  $("#activeAlertCount").textContent = dashboardState.alerts.filter((alert) => alert.status === "active").length;
  $("#readingCount").textContent = history.length;
  $("#reportCount").textContent = dashboardState.reports.length;
}

function renderSensors() {
  const body = $("#sensorsTable");
  if (!dashboardState.sensors.length) {
    rowEmpty(body, 5, "No sensors have reported yet.");
    return;
  }
  body.innerHTML = dashboardState.sensors.map((sensor) => `
    <tr data-sensor-id="${sensor.id}">
      <td><strong>${sensor.code}</strong></td>
      <td>${sensor.name}</td>
      <td>${sensor.location}</td>
      <td><span class="status ${statusClass(sensor.status)}">${sensor.status}</span></td>
      <td>${fmtDate(sensor.created_at)}</td>
    </tr>
  `).join("");
}

function renderReadings(readings) {
  const body = $("#readingsTable");
  if (!readings.length) {
    rowEmpty(body, 5, "No readings are available.");
    return;
  }
  body.innerHTML = readings.map((reading) => `
    <tr>
      <td>${reading.sensor?.name || reading.sensor_id}</td>
      <td>${reading.parameter}</td>
      <td><strong>${reading.value}</strong> ${reading.unit}</td>
      <td>${fmtDate(reading.recorded_at)}</td>
      <td>${reading.quality_flag}</td>
    </tr>
  `).join("");
}

function renderAlerts(stats = {}) {
  const body = $("#alertsTable");
  const total = Object.values(stats).reduce((sum, value) => sum + Number(value), 0);
  $("#alertStats").textContent = `${total} total`;
  if (!dashboardState.alerts.length) {
    rowEmpty(body, 5, "No alerts have been raised.");
    return;
  }
  body.innerHTML = dashboardState.alerts.map((alert) => `
    <tr>
      <td><span class="status ${statusClass(alert.severity)}">${alert.severity}</span></td>
      <td><span class="status ${statusClass(alert.status)}">${alert.status}</span></td>
      <td>${alert.parameter}</td>
      <td>${alert.message}</td>
      <td class="actions-cell">
        <button class="secondary" data-action="ack-alert" data-id="${alert.id}" type="button">Ack</button>
        <button class="danger" data-action="resolve-alert" data-id="${alert.id}" type="button">Resolve</button>
      </td>
    </tr>
  `).join("");
}

function renderReports() {
  const list = $("#reportsList");
  if (!dashboardState.reports.length) {
    list.innerHTML = `<p class="muted">No reports generated yet.</p>`;
    return;
  }
  list.innerHTML = dashboardState.reports.slice(0, 6).map((report) => `
    <div class="list-item">
      <strong>${report.title}</strong>
      <span class="muted">${report.report_type} - ${report.status} - ${fmtDate(report.created_at)}</span>
      <div>
        <button class="secondary" data-action="download-report" data-id="${report.id}" type="button">Download</button>
        <button class="danger" data-action="delete-report" data-id="${report.id}" type="button">Delete</button>
      </div>
    </div>
  `).join("");
}

function renderThresholds() {
  const list = $("#thresholdsList");
  if (!dashboardState.thresholds.length) {
    list.innerHTML = `<p class="muted">No thresholds configured.</p>`;
    return;
  }
  list.innerHTML = dashboardState.thresholds.map((threshold) => `
    <div class="list-item">
      <strong>${threshold.parameter} (${threshold.unit})</strong>
      <span class="muted">Min ${threshold.min_value ?? "-"} / Max ${threshold.max_value ?? "-"} / Warning ${threshold.warning_min_value ?? "-"} to ${threshold.warning_max_value ?? "-"}</span>
    </div>
  `).join("");
}

function renderUsers() {
  const body = $("#usersTable");
  if (!dashboardState.users.length) {
    rowEmpty(body, 5, "No users found.");
    return;
  }
  body.innerHTML = dashboardState.users.map((user) => `
    <tr>
      <td>${user.full_name}</td>
      <td>${user.email}</td>
      <td>${user.role}</td>
      <td>${user.is_active ? "yes" : "no"}</td>
      <td class="actions-cell"><button class="danger" data-action="delete-user" data-id="${user.id}" type="button">Disable</button></td>
    </tr>
  `).join("");
}

async function refreshDashboard() {
  try {
    const [health, sensors, readings, alerts, stats, reports, thresholds, users, history] = await Promise.all([
      api("/admin/health"),
      api("/sensors"),
      api("/monitoring/current"),
      api("/alerts"),
      api("/alerts/stats"),
      api("/reports"),
      api("/admin/thresholds"),
      api("/admin/users"),
      api("/monitoring/history?limit=500"),
    ]);
    dashboardState.sensors = sensors;
    dashboardState.alerts = alerts;
    dashboardState.reports = reports;
    dashboardState.thresholds = thresholds;
    dashboardState.users = users;
    $("#healthPill").textContent = `Database ${health.database}`;
    $("#healthPill").className = "pill";
    renderMetrics(history);
    renderSensors();
    renderReadings(readings);
    renderAlerts(stats);
    renderReports();
    renderThresholds();
    renderUsers();
  } catch (error) {
    $("#healthPill").textContent = "Database error";
    $("#healthPill").className = "pill danger";
    toast(error.message);
  }
}

async function requireSession() {
  if (!appState.token) {
    window.location.replace("/login");
    return;
  }
  try {
    appState.user = await api("/auth/me");
    setSession();
    await refreshDashboard();
  } catch {
    clearSession();
    window.location.replace("/login");
  }
}

$("#logoutButton").addEventListener("click", async () => {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch {
    /* Logout is local even if the server rejects the request. */
  }
  clearSession();
  window.location.href = "/login";
});

$("#refreshButton").addEventListener("click", refreshDashboard);

$("#ingestForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = formPayload(event.currentTarget);
  try {
    await api("/sensors/data", {
      method: "POST",
      headers: { "X-Sensor-Api-Key": form.sensor_key },
      body: {
        sensor_code: form.sensor_code,
        sensor_name: form.sensor_name,
        location: form.location,
        readings: [
          { parameter: "ph", value: Number(form.ph), unit: "pH" },
          { parameter: "turbidity", value: Number(form.turbidity), unit: "NTU" },
        ],
      },
    });
    toast("Reading submitted.");
    await refreshDashboard();
  } catch (error) {
    toast(error.message);
  }
});

$("#sensorStatus").addEventListener("change", async (event) => {
  const firstSensor = dashboardState.sensors[0];
  if (!firstSensor) {
    toast("No sensor selected.");
    return;
  }
  try {
    await api(`/sensors/${firstSensor.id}/status`, {
      method: "PUT",
      body: { status: event.target.value },
    });
    toast(`${firstSensor.code} status updated.`);
    await refreshDashboard();
  } catch (error) {
    toast(error.message);
  }
});

$("#reportForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/reports/generate", { method: "POST", body: formPayload(event.currentTarget) });
    toast("Report generated.");
    await refreshDashboard();
  } catch (error) {
    toast(error.message);
  }
});

$("#thresholdForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = formPayload(event.currentTarget);
  const numeric = (value) => (value === "" ? null : Number(value));
  try {
    await api("/admin/thresholds", {
      method: "PUT",
      body: {
        thresholds: [{
          parameter: form.parameter,
          unit: form.unit,
          min_value: numeric(form.min_value),
          max_value: numeric(form.max_value),
          warning_min_value: numeric(form.warning_min_value),
          warning_max_value: numeric(form.warning_max_value),
          is_active: true,
        }],
      },
    });
    toast("Threshold saved.");
    await refreshDashboard();
  } catch (error) {
    toast(error.message);
  }
});

$("#userForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/admin/users", { method: "POST", body: formPayload(event.currentTarget) });
    event.currentTarget.reset();
    toast("User created.");
    await refreshDashboard();
  } catch (error) {
    toast(error.message);
  }
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const id = button.dataset.id;
  const action = button.dataset.action;
  try {
    if (action === "ack-alert") {
      await api(`/alerts/${id}/acknowledge`, { method: "POST" });
      toast("Alert acknowledged.");
    }
    if (action === "resolve-alert") {
      await api(`/alerts/${id}/resolve`, { method: "POST" });
      toast("Alert resolved.");
    }
    if (action === "delete-report") {
      await api(`/reports/${id}`, { method: "DELETE" });
      toast("Report deleted.");
    }
    if (action === "download-report") {
      const report = await api(`/reports/${id}/download`);
      const blob = new Blob([report.content || report.summary || ""], { type: "text/plain" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `${report.title || "thiwasco-report"}.txt`;
      link.click();
      URL.revokeObjectURL(link.href);
    }
    if (action === "delete-user") {
      await api(`/admin/users/${id}`, { method: "DELETE" });
      toast("User disabled.");
    }
    await refreshDashboard();
  } catch (error) {
    toast(error.message);
  }
});

requireSession();
