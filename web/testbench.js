/* QA Test Bench page behavior. */

const tbState = {
  samples: [],
  suiteResults: [],
};

function setTrace(label, status, elapsedMs, payload) {
  document.getElementById("trace-meta").textContent = `${label} · HTTP ${status} · ${elapsedMs} ms`;
  document.getElementById("trace-output").textContent = JSON.stringify(payload, null, 2);
}

async function loadSamples() {
  try {
    const { data } = await apiFetch("/api/sample-tickets");
    tbState.samples = data;
    renderSampleCards();
  } catch (err) {
    showToast(`Failed to load sample tickets: ${err.message}`, "error");
  }
}

function renderSampleCards() {
  const grid = document.getElementById("sample-cards-grid");
  if (!tbState.samples.length) {
    grid.innerHTML = `<div class="empty-state">No sample tickets found.</div>`;
    return;
  }
  grid.innerHTML = tbState.samples
    .map((s, idx) => {
      const isCrit = s.label.toUpperCase().includes("CRITICAL");
      return `
        <div class="sample-card ${isCrit ? "sample-critical" : ""}">
          <div>
            <h4>${escapeHtml(s.label)}</h4>
            <p>${escapeHtml(s.employee_name)} · ${escapeHtml(s.employee_department)}</p>
            <p style="margin-top:0.25rem;">${escapeHtml(s.subject)}</p>
          </div>
          <div class="btn-group">
            <button class="btn btn-primary btn-sm" onclick="runSingleScenario(${idx})">Run Scenario</button>
          </div>
        </div>
      `;
    })
    .join("");
}

async function executeTicketScenario(sample) {
  const payload = {
    employee_name: sample.employee_name,
    employee_email: sample.employee_email,
    employee_department: sample.employee_department,
    employee_id: sample.employee_id || null,
    subject: sample.subject,
    description: sample.description,
  };
  const res = await apiFetch("/api/tickets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  setTrace(`POST /api/tickets (${sample.label})`, res.status, res.elapsed, res.data);
  return { label: sample.label, ticket: res.data, elapsed: res.elapsed };
}

function renderSuiteResults() {
  const tbody = document.getElementById("suite-results-body");
  if (!tbState.suiteResults.length) return;
  tbody.innerHTML = tbState.suiteResults
    .map((r) => {
      const t = r.ticket;
      return `
        <tr>
          <td>${escapeHtml(r.label)}</td>
          <td><code>${escapeHtml(t.ticket_id)}</code></td>
          <td>${categoryBadge(t.category)}</td>
          <td>${priorityBadge(t.priority)}</td>
          <td>${(t.retrieved_sources || []).length} chunk(s)</td>
          <td>${statusBadge(t.ticket_status)}</td>
          <td>${r.elapsed} ms</td>
          <td><a class="btn btn-ghost btn-sm" style="text-decoration:none;" href="/admin?ticket=${encodeURIComponent(
            t.ticket_id
          )}">Review in Admin →</a></td>
        </tr>
      `;
    })
    .join("");
}

window.runSingleScenario = async function (idx) {
  const sample = tbState.samples[idx];
  if (!sample) return;
  try {
    showToast(`Submitting scenario: ${sample.label}...`, "info");
    const res = await executeTicketScenario(sample);
    tbState.suiteResults.unshift(res);
    renderSuiteResults();
    await refreshHeaderTelemetry();
    showToast(`Created ${res.ticket.ticket_id} (${res.ticket.priority} / ${res.ticket.category})`, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
};

async function seedSampleKB() {
  const res = await apiFetch("/api/kb/seed-samples", { method: "POST" });
  setTrace("POST /api/kb/seed-samples", res.status, res.elapsed, res.data);
  await refreshHeaderTelemetry();
  return res.data;
}

async function runFullScenarioSuite() {
  const prog = document.getElementById("suite-progress");
  const btn = document.getElementById("btn-run-suite");
  btn.disabled = true;
  prog.classList.remove("hidden");

  try {
    prog.textContent = "Step 1/2: Seeding sample troubleshooting PDFs into ChromaDB...";
    await seedSampleKB();

    tbState.suiteResults = [];
    for (let i = 0; i < tbState.samples.length; i++) {
      const s = tbState.samples[i];
      prog.textContent = `Step 2/2: Running scenario ${i + 1}/${tbState.samples.length} — ${s.label}`;
      const res = await executeTicketScenario(s);
      tbState.suiteResults.push(res);
      renderSuiteResults();
    }
    prog.textContent = `Completed ${tbState.suiteResults.length}/${tbState.samples.length} test scenarios! Open Admin Console to review and approve.`;
    showToast("Full scenario suite completed!", "success");
    await refreshHeaderTelemetry();
  } catch (err) {
    prog.textContent = `Suite stopped: ${err.message}`;
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("btn-seed-kb").addEventListener("click", async () => {
    try {
      const docs = await seedSampleKB();
      showToast(`Indexed ${docs.length} sample PDFs into ChromaDB!`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
  document.getElementById("btn-run-suite").addEventListener("click", runFullScenarioSuite);
  document.getElementById("btn-clear-trace").addEventListener("click", () => {
    document.getElementById("trace-meta").textContent = "Trace cleared.";
    document.getElementById("trace-output").textContent = "{}";
  });

  await refreshHeaderTelemetry();
  await loadSamples();
});
