/* Employee Support Portal behavior with real-time WebSocket updates. */

const TRACKED_STORAGE_KEY = "employee_tracked_ticket_ids";

const employeeState = {
  trackedIds: new Set(JSON.parse(sessionStorage.getItem(TRACKED_STORAGE_KEY) || "[]")),
  lastSearchQuery: "",
  showingRecent: false,
};

function persistTrackedIds() {
  sessionStorage.setItem(TRACKED_STORAGE_KEY, JSON.stringify([...employeeState.trackedIds]));
}

async function submitEmployeeTicket(event) {
  event.preventDefault();
  const btn = document.getElementById("btn-submit-ticket");
  const confirmBox = document.getElementById("submit-confirmation");
  btn.disabled = true;

  const payload = {
    employee_name: document.getElementById("emp-name").value,
    employee_email: document.getElementById("emp-email").value,
    employee_department: document.getElementById("emp-dept").value,
    employee_id: document.getElementById("emp-id").value || null,
    subject: document.getElementById("ticket-subject").value,
    description: document.getElementById("ticket-desc").value,
  };

  try {
    const { data: ticket } = await apiFetch("/api/tickets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    employeeState.trackedIds.add(ticket.ticket_id);
    employeeState.showingRecent = false;
    persistTrackedIds();

    confirmBox.classList.remove("hidden", "critical");
    if (ticket.is_critical) confirmBox.classList.add("critical");

    confirmBox.innerHTML = `
      <strong>✅ Support Ticket Submitted — ID: <code>${escapeHtml(ticket.ticket_id)}</code></strong>
      <div style="margin:0.4rem 0;">
        ${categoryBadge(ticket.category)} ${priorityBadge(ticket.priority)} ${statusBadge(ticket.ticket_status)}
      </div>
      <p style="margin:0;">
        ${
          ticket.is_critical
            ? `🚨 Marked as <strong>Critical</strong> and immediately escalated to <strong>${escapeHtml(
                ticket.escalated_to
              )}</strong>. Updates will appear here automatically in real time.`
            : "Your ticket has been queued for an IT Support Technician. This page updates live as soon as the technician replies."
        }
      </p>
    `;

    document.getElementById("track-query").value = ticket.ticket_id;
    await refreshTrackedView();
    showToast(`Ticket ${ticket.ticket_id} raised successfully!`, "success");
    document.getElementById("ticket-subject").value = "";
    document.getElementById("ticket-desc").value = "";
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

async function lookupEmployeeTickets(loadRecent = false) {
  const query = document.getElementById("track-query").value.trim();
  employeeState.showingRecent = loadRecent || !query;
  employeeState.lastSearchQuery = query;

  try {
    if (employeeState.showingRecent) {
      const { data } = await apiFetch("/api/tickets");
      const top = data.slice(0, 8);
      top.forEach((t) => employeeState.trackedIds.add(t.ticket_id));
      persistTrackedIds();
      renderEmployeeTickets(top);
      return;
    }

    if (query.toUpperCase().startsWith("TKT-")) {
      const { data } = await apiFetch(`/api/tickets/${encodeURIComponent(query)}`);
      employeeState.trackedIds.add(data.ticket_id);
      persistTrackedIds();
      renderEmployeeTickets([data]);
    } else if (query.includes("@")) {
      const { data } = await apiFetch(`/api/tickets?employee_email=${encodeURIComponent(query)}`);
      data.forEach((t) => employeeState.trackedIds.add(t.ticket_id));
      persistTrackedIds();
      renderEmployeeTickets(data);
    } else {
      const { data } = await apiFetch(`/api/tickets?search=${encodeURIComponent(query)}`);
      data.forEach((t) => employeeState.trackedIds.add(t.ticket_id));
      persistTrackedIds();
      renderEmployeeTickets(data);
    }
  } catch (err) {
    showToast(err.message, "error");
    renderEmployeeTickets([]);
  }
}

async function refreshTrackedView() {
  if (employeeState.lastSearchQuery || employeeState.showingRecent) {
    await lookupEmployeeTickets(employeeState.showingRecent);
    return;
  }

  if (!employeeState.trackedIds.size) return;

  const ids = [...employeeState.trackedIds].reverse().slice(0, 8);
  const fetched = await Promise.all(
    ids.map((id) =>
      apiFetch(`/api/tickets/${encodeURIComponent(id)}`)
        .then((r) => r.data)
        .catch(() => null)
    )
  );
  renderEmployeeTickets(fetched.filter(Boolean));
}

function renderEmployeeTickets(tickets) {
  const container = document.getElementById("track-results");
  if (!tickets.length) {
    container.innerHTML = `<div class="empty-state">No matching tickets found. Verify your Ticket ID or email.</div>`;
    return;
  }

  container.innerHTML = tickets
    .map((t) => {
      let resolutionHtml = "";
      if (t.approval_status === "Approved" && t.final_response) {
        resolutionHtml = `
          <div class="result-banner" style="margin-top:0.65rem; background:#f0fdf4; border-color:#86efac;">
            <strong>✅ Verified IT Support Reply:</strong>
            <pre style="white-space:pre-wrap; font-family:inherit; margin:0.35rem 0 0;">${escapeHtml(
              t.final_response
            )}</pre>
          </div>`;
      } else if (t.approval_status === "Rejected") {
        resolutionHtml = `
          <div class="muted" style="margin-top:0.5rem;">
            🔄 Status Update: Your ticket is being handled directly by an IT Specialist${
              t.is_escalated ? ` (${escapeHtml(t.escalated_to)})` : ""
            }.
          </div>`;
      } else {
        resolutionHtml = `
          <div class="muted" style="margin-top:0.5rem;">
            ⏳ Pending Technician Review — Live updates enabled; the reply will appear here automatically once approved.
          </div>`;
      }

      const timelineHtml = (t.events || []).length
        ? `<details style="margin-top:0.55rem;">
             <summary style="cursor:pointer; font-size:0.8rem; color:#475569; font-weight:600;">Status History (${t.events.length})</summary>
             <ul class="timeline">
               ${t.events
                 .map(
                   (ev) =>
                     `<li><code>${escapeHtml(ev.created_at)}</code> · <strong>${escapeHtml(
                       ev.event_type
                     )}</strong>: ${escapeHtml(ev.details)}</li>`
                 )
                 .join("")}
             </ul>
           </details>`
        : "";

      return `
        <div class="ticket-item ${t.is_critical ? "is-critical" : ""}">
          <div class="ticket-item-top">
            <code>${escapeHtml(t.ticket_id)}</code>
            <span>${escapeHtml(t.created_at)}</span>
          </div>
          <div class="ticket-item-title">${escapeHtml(t.subject)}</div>
          <div style="margin-bottom:0.3rem;">
            ${categoryBadge(t.category)} ${priorityBadge(t.priority)} ${statusBadge(t.ticket_status)}
          </div>
          ${
            t.is_escalated
              ? `<div style="color:#b91c1c; font-size:0.82rem; margin-top:0.3rem;">🚨 Escalated to: <strong>${escapeHtml(
                  t.escalated_to
                )}</strong></div>`
              : ""
          }
          ${resolutionHtml}
          ${timelineHtml}
        </div>
      `;
    })
    .join("");
}

async function handleRealtimeEmployeeEvent(msg) {
  const { event, data } = msg;
  if (!data) return;

  const activeEmail = document.getElementById("emp-email").value.trim().toLowerCase();
  const isTracked =
    employeeState.trackedIds.has(data.ticket_id) ||
    (activeEmail && String(data.employee_email || "").toLowerCase() === activeEmail) ||
    employeeState.showingRecent;

  if (event === "ticket_approved" && isTracked) {
    employeeState.trackedIds.add(data.ticket_id);
    persistTrackedIds();
    await refreshTrackedView();
    showToast(`✅ Your ticket ${data.ticket_id} was answered by IT Support!`, "success");
  } else if ((event === "ticket_rejected" || event === "ticket_regenerated") && isTracked) {
    await refreshTrackedView();
    showToast(`🔄 Status updated for ${data.ticket_id}.`, "info");
  } else if (event === "ticket_created" && isTracked) {
    await refreshTrackedView();
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("employee-ticket-form").addEventListener("submit", submitEmployeeTicket);
  document.getElementById("btn-track-search").addEventListener("click", () => lookupEmployeeTickets(false));
  document.getElementById("btn-track-recent").addEventListener("click", () => lookupEmployeeTickets(true));
  document.getElementById("track-query").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      lookupEmployeeTickets(false);
    }
  });

  await refreshHeaderTelemetry();
  await refreshTrackedView();
  connectRealtime(handleRealtimeEmployeeEvent);
});
