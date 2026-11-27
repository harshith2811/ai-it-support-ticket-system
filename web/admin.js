/* IT Technician & Admin Review Console behavior. */

const adminState = {
  tickets: [],
  selectedTicketId: null,
};

function switchAdminTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });

  if (tabName === "review") refreshAdminQueue();
  if (tabName === "kb") refreshKBDocuments();
  if (tabName === "outbox") refreshAnalyticsAndOutbox();
}

async function refreshAdminQueue(options = {}) {
  const { preserveDetail = false } = options;
  try {
    const params = new URLSearchParams();
    const cat = document.getElementById("filter-category").value;
    const prio = document.getElementById("filter-priority").value;
    const app = document.getElementById("filter-approval").value;
    const critOnly = document.getElementById("filter-critical-only").checked;
    const search = document.getElementById("filter-search").value.trim();

    if (cat) params.set("category", cat);
    if (prio) params.set("priority", prio);
    if (app) params.set("approval_status", app);
    if (critOnly) params.set("critical_only", "true");
    if (search) params.set("search", search);

    const [analyticsRes, ticketsRes] = await Promise.all([
      apiFetch("/api/analytics"),
      apiFetch(`/api/tickets?${params.toString()}`),
    ]);

    const a = analyticsRes.data;
    document.getElementById("kpi-total").textContent = a.total_tickets;
    document.getElementById("kpi-pending").textContent = a.pending_approval;
    document.getElementById("kpi-critical").textContent = a.critical_tickets;
    document.getElementById("kpi-resolved").textContent = a.resolved_tickets;
    document.getElementById("kpi-chunks").textContent = a.kb_chunks_count;
    document.getElementById("badge-pending").textContent = a.pending_approval;

    adminState.tickets = ticketsRes.data;

    const pendingCritical = adminState.tickets.filter(
      (t) => t.is_critical && t.approval_status === "Pending"
    );
    const critBanner = document.getElementById("critical-alert-banner");
    if (pendingCritical.length) {
      critBanner.classList.remove("hidden");
      critBanner.innerHTML = `
        <strong>🚨 CRITICAL PROBLEMS ESCALATED FOR SENIOR TECH REVIEW (${pendingCritical.length})</strong>
        <ul style="margin:0.35rem 0 0 1.2rem;">
          ${pendingCritical
            .map(
              (t) =>
                `<li><code>${escapeHtml(t.ticket_id)}</code> — ${escapeHtml(t.subject)} (<em>${escapeHtml(
                  t.escalated_to || "Senior IT"
                )}</em>) <button class="btn btn-ghost btn-sm" style="margin-left:0.4rem;" onclick="selectAdminTicket('${escapeHtml(
                  t.ticket_id
                )}')">Open</button></li>`
            )
            .join("")}
        </ul>
      `;
    } else {
      critBanner.classList.add("hidden");
    }

    if (!adminState.tickets.length) {
      adminState.selectedTicketId = null;
      document.getElementById("admin-ticket-list").innerHTML = `<div class="empty-state">No employee tickets match the current filters.</div>`;
      document.getElementById("admin-detail-panel").innerHTML = `<div class="empty-state">No ticket selected.</div>`;
      return;
    }

    const hadSelection = Boolean(adminState.selectedTicketId);
    const stillExists = adminState.tickets.some((t) => t.ticket_id === adminState.selectedTicketId);
    if (!stillExists) {
      adminState.selectedTicketId = adminState.tickets[0].ticket_id;
    }

    renderQueueList();
    // Avoid overwriting an actively edited draft when another ticket arrives
    if (!preserveDetail || !hadSelection || !stillExists) {
      await loadTicketDetail(adminState.selectedTicketId);
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderQueueList() {
  const listEl = document.getElementById("admin-ticket-list");
  listEl.innerHTML = adminState.tickets
    .map((t) => {
      const sel = t.ticket_id === adminState.selectedTicketId ? "selected" : "";
      const crit = t.is_critical ? "is-critical" : "";
      return `
        <div class="ticket-item ${sel} ${crit}" onclick="selectAdminTicket('${escapeHtml(t.ticket_id)}')">
          <div class="ticket-item-top">
            <strong>${escapeHtml(t.ticket_id)}</strong>
            <span>${escapeHtml(t.created_at)}</span>
          </div>
          <div class="ticket-item-title">${escapeHtml(t.subject)}</div>
          <div class="muted" style="margin-bottom:0.35rem;">${escapeHtml(t.employee_name)} · ${escapeHtml(
            t.employee_department
          )}</div>
          <div>${priorityBadge(t.priority)} ${categoryBadge(t.category)} ${statusBadge(t.ticket_status)}</div>
        </div>
      `;
    })
    .join("");
}

window.selectAdminTicket = async function (ticketId) {
  adminState.selectedTicketId = ticketId;
  renderQueueList();
  await loadTicketDetail(ticketId);
};

async function loadTicketDetail(ticketId) {
  const panel = document.getElementById("admin-detail-panel");
  try {
    const { data: t } = await apiFetch(`/api/tickets/${encodeURIComponent(ticketId)}`);
    const isApproved = t.approval_status === "Approved";

    const sourcesHtml = (t.retrieved_sources || []).length
      ? t.retrieved_sources
          .map(
            (c, i) => `
            <div class="kb-chunk">
              <strong>KB Match ${i + 1}:</strong> ${escapeHtml(c.filename)} (Page ${c.page_number} · Relevance <code>${Number(
                c.relevance_score
              ).toFixed(2)}</code>)
              <pre>${escapeHtml(c.content)}</pre>
            </div>`
          )
          .join("")
      : `<div class="empty-state">No Knowledge Base chunks met the similarity threshold for this issue. Handle manually or seed/upload troubleshooting PDFs.</div>`;

    const eventsHtml = (t.events || [])
      .map(
        (ev) =>
          `<li><code>${escapeHtml(ev.created_at)}</code> · <strong>${escapeHtml(ev.event_type)}</strong> (${escapeHtml(
            ev.actor
          )}): ${escapeHtml(ev.details)}</li>`
      )
      .join("");

    panel.innerHTML = `
      <div class="card-header">
        <div>
          <h2>${escapeHtml(t.ticket_id)} — ${escapeHtml(t.subject)}</h2>
          <p class="muted">Reported by <strong>${escapeHtml(t.employee_name)}</strong> (${escapeHtml(
            t.employee_email
          )}) · Dept: ${escapeHtml(t.employee_department)}${
            t.employee_id ? ` · ID: ${escapeHtml(t.employee_id)}` : ""
          }</p>
        </div>
        <div>${priorityBadge(t.priority)} ${categoryBadge(t.category)} ${statusBadge(t.ticket_status)}</div>
      </div>

      ${
        t.is_critical
          ? `<div class="critical-banner">
               <strong>🚨 CRITICAL ESCALATION</strong> → Assigned to <strong>${escapeHtml(t.escalated_to)}</strong><br/>
               Reason: ${escapeHtml(t.escalation_reason || "Critical severity")}<br/>
               Safety Policy: Do NOT send unverified technical workarounds without Senior Engineer sign-off.
             </div>`
          : ""
      }

      <div class="stack-gap">
        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:0.85rem;">
          <strong>Employee Problem Description:</strong>
          <p style="margin:0.35rem 0 0.5rem;">${escapeHtml(t.description)}</p>
          <div class="muted">AI Classification (${escapeHtml(t.ai_model_used || "N/A")}): ${escapeHtml(
            t.ai_reasoning || "N/A"
          )}</div>
        </div>

        <div>
          <h3 class="section-subtitle" style="margin-top:0.2rem;">Retrieved Knowledge Base Solutions (${
            (t.retrieved_sources || []).length
          })</h3>
          <div class="stack-gap">${sourcesHtml}</div>
        </div>

        <div>
          <h3 class="section-subtitle">Technician Response Review &amp; Approval</h3>
          <label class="field">
            <span>AI-Drafted Reply to Employee (Edit before approving &amp; sending)</span>
            <textarea id="admin-draft-editor" rows="9" ${isApproved ? "disabled" : ""}>${escapeHtml(
              t.final_response || t.ai_draft_response
            )}</textarea>
          </label>
        </div>

        ${
          isApproved
            ? `<div class="result-banner" style="background:#f0fdf4; border-color:#86efac;">
                 ✅ Approved &amp; Sent by <strong>${escapeHtml(t.reviewed_by)}</strong> at <code>${escapeHtml(
                t.reviewed_at
              )}</code>.
                 ${t.review_notes ? `<div class="muted">Technician Notes: ${escapeHtml(t.review_notes)}</div>` : ""}
               </div>`
            : `<div class="grid-2-tight">
                 <label class="field">
                   <span>Technician Name</span>
                   <input type="text" id="admin-reviewer" value="${
                     t.is_critical ? "Senior IT Engineer" : "IT Support Technician"
                   }" />
                 </label>
                 <label class="field">
                   <span>Review / Rejection Notes</span>
                   <input type="text" id="admin-notes" placeholder="Optional for approval, required for rejection..." />
                 </label>
               </div>
               <div class="search-bar" style="margin-bottom:0;">
                 <input type="text" id="admin-guidance" placeholder="Optional instruction to regenerate AI draft..." />
                 <button class="btn btn-ghost" onclick="regenerateTicketDraft('${escapeHtml(
                   t.ticket_id
                 )}')">🔄 Regenerate Draft</button>
               </div>
               <div class="btn-group" style="align-items:center;">
                 <button class="btn btn-success" onclick="approveTicket('${escapeHtml(
                   t.ticket_id
                 )}')">✅ Approve &amp; Send Reply</button>
                 <button class="btn btn-danger" onclick="rejectTicket('${escapeHtml(
                   t.ticket_id
                 )}')">❌ Reject Draft</button>
                 <label class="checkbox-inline">
                   <input type="checkbox" id="admin-escalate-reject" ${t.is_critical ? "checked" : ""} />
                   <span>Escalate on Reject</span>
                 </label>
               </div>`
        }

        <div>
          <h3 class="section-subtitle">Ticket Audit Trail</h3>
          <ul class="timeline">${eventsHtml}</ul>
        </div>
      </div>
    `;
  } catch (err) {
    panel.innerHTML = `<div class="empty-state">${escapeHtml(err.message)}</div>`;
  }
}

window.approveTicket = async function (ticketId) {
  const edited = document.getElementById("admin-draft-editor").value;
  const reviewer = document.getElementById("admin-reviewer").value || "IT Support Technician";
  const notes = document.getElementById("admin-notes").value;
  try {
    await apiFetch(`/api/tickets/${encodeURIComponent(ticketId)}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        edited_response: edited,
        reviewed_by: reviewer,
        review_notes: notes || null,
      }),
    });
    showToast(`Reply approved and dispatched for ${ticketId}!`, "success");
    await refreshHeaderTelemetry();
    await refreshAdminQueue();
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.rejectTicket = async function (ticketId) {
  const reviewer = document.getElementById("admin-reviewer").value || "IT Support Technician";
  const notes = document.getElementById("admin-notes").value.trim();
  const escalate = document.getElementById("admin-escalate-reject").checked;
  if (!notes) {
    showToast("Please enter a rejection reason in Review / Rejection Notes.", "error");
    return;
  }
  try {
    await apiFetch(`/api/tickets/${encodeURIComponent(ticketId)}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reviewed_by: reviewer,
        review_notes: notes,
        escalate_to_senior: escalate,
      }),
    });
    showToast(`Draft rejected for ${ticketId}. No email was sent.`, "info");
    await refreshHeaderTelemetry();
    await refreshAdminQueue();
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.regenerateTicketDraft = async function (ticketId) {
  const guidance = document.getElementById("admin-guidance").value.trim();
  try {
    await apiFetch(`/api/tickets/${encodeURIComponent(ticketId)}/regenerate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ admin_guidance: guidance || null }),
    });
    showToast(`Regenerated AI draft for ${ticketId}.`, "success");
    await loadTicketDetail(ticketId);
  } catch (err) {
    showToast(err.message, "error");
  }
};

async function refreshKBDocuments() {
  const container = document.getElementById("kb-docs-list");
  try {
    const { data: docs } = await apiFetch("/api/kb/documents");
    if (!docs.length) {
      container.innerHTML = `<div class="empty-state">No PDFs indexed yet. Upload PDFs above or click <strong>Load Sample PDFs</strong>.</div>`;
      return;
    }
    container.innerHTML = docs
      .map(
        (d) => `
        <div class="doc-row">
          <div>
            <strong>📄 ${escapeHtml(d.filename)}</strong> <code>${escapeHtml(d.doc_id)}</code>
            <div class="muted">${d.page_count} pages · ${d.chunk_count} chunks · ${escapeHtml(
              d.embedding_provider
            )} · ${escapeHtml(d.uploaded_at)}</div>
          </div>
          <button class="btn btn-danger btn-sm" onclick="deleteKBDoc('${escapeHtml(d.doc_id)}')">Delete</button>
        </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="empty-state">${escapeHtml(err.message)}</div>`;
  }
}

async function uploadSelectedPDFs() {
  const input = document.getElementById("kb-file-input");
  const files = Array.from(input.files || []);
  if (!files.length) {
    showToast("Choose one or more .pdf files first.", "error");
    return;
  }
  for (const file of files) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const { data } = await apiFetch("/api/kb/upload", { method: "POST", body: fd });
      showToast(`Indexed ${data.filename} (${data.chunk_count} chunks)`, "success");
    } catch (err) {
      showToast(`${file.name}: ${err.message}`, "error");
    }
  }
  input.value = "";
  await refreshKBDocuments();
  await refreshHeaderTelemetry();
}

window.deleteKBDoc = async function (docId) {
  try {
    await apiFetch(`/api/kb/documents/${encodeURIComponent(docId)}`, { method: "DELETE" });
    showToast("Document removed from ChromaDB.", "info");
    await refreshKBDocuments();
    await refreshHeaderTelemetry();
  } catch (err) {
    showToast(err.message, "error");
  }
};

async function searchKB() {
  const query = document.getElementById("kb-search-query").value.trim();
  const topK = Number(document.getElementById("kb-search-topk").value) || 4;
  if (!query) {
    showToast("Enter a search query.", "error");
    return;
  }
  const container = document.getElementById("kb-search-results");
  try {
    const { data } = await apiFetch("/api/kb/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: topK }),
    });
    const results = data.results || [];
    if (!results.length) {
      container.innerHTML = `<div class="empty-state">No matching chunks found in ChromaDB.</div>`;
      return;
    }
    container.innerHTML = results
      .map(
        (r, i) => `
        <div class="kb-chunk">
          <strong>Match ${i + 1}:</strong> ${escapeHtml(r.filename)} (Page ${r.page_number} · Similarity <code>${Number(
            r.relevance_score
          ).toFixed(4)}</code>)
          <pre>${escapeHtml(r.content)}</pre>
        </div>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function refreshAnalyticsAndOutbox() {
  const barsEl = document.getElementById("analytics-bars");
  const outboxEl = document.getElementById("outbox-list");
  try {
    const [analyticsRes, emailsRes] = await Promise.all([
      apiFetch("/api/analytics"),
      apiFetch("/api/emails"),
    ]);
    const a = analyticsRes.data;
    const emails = emailsRes.data;

    const renderGroup = (title, obj) => {
      const entries = Object.entries(obj || {});
      if (!entries.length) return `<div class="muted">${escapeHtml(title)}: No data yet.</div>`;
      const maxVal = Math.max(...entries.map(([, v]) => v), 1);
      return `
        <div>
          <h4 style="margin:0 0 0.45rem;">${escapeHtml(title)}</h4>
          <div class="stack-gap">
            ${entries
              .map(
                ([k, v]) => `
              <div class="bar-row">
                <div class="bar-label"><span>${escapeHtml(k)}</span><span>${v}</span></div>
                <div class="bar-track"><div class="bar-fill" style="width:${Math.round(
                  (v / maxVal) * 100
                )}%"></div></div>
              </div>`
              )
              .join("")}
          </div>
        </div>`;
    };

    barsEl.innerHTML =
      renderGroup("By Category", a.by_category) +
      renderGroup("By Priority", a.by_priority) +
      renderGroup("By Status", a.by_status);

    if (!emails.length) {
      outboxEl.innerHTML = `<div class="empty-state">No emails dispatched yet. Approve a ticket in Problem Review Queue to send a reply.</div>`;
    } else {
      outboxEl.innerHTML = emails
        .map(
          (em) => `
          <div class="kb-chunk">
            <strong>✉️ ${escapeHtml(em.subject)}</strong>
            <div class="muted">To: ${escapeHtml(em.recipient_email)} · Mode: ${escapeHtml(
              em.delivery_mode
            )} · ${escapeHtml(em.status)} · ${escapeHtml(em.sent_at)}</div>
            <pre>${escapeHtml(em.body)}</pre>
          </div>`
        )
        .join("");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchAdminTab(btn.dataset.tab));
  });

  document.getElementById("btn-refresh-admin").addEventListener("click", refreshAdminQueue);
  ["filter-category", "filter-priority", "filter-approval", "filter-critical-only"].forEach((id) => {
    document.getElementById(id).addEventListener("change", refreshAdminQueue);
  });
  document.getElementById("filter-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      refreshAdminQueue();
    }
  });

  document.getElementById("btn-upload-pdfs").addEventListener("click", uploadSelectedPDFs);
  document.getElementById("btn-kb-seed").addEventListener("click", async () => {
    try {
      const { data: docs } = await apiFetch("/api/kb/seed-samples", { method: "POST" });
      await refreshKBDocuments();
      await refreshHeaderTelemetry();
      showToast(`Loaded ${docs.length} sample PDFs into ChromaDB.`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
  document.getElementById("btn-kb-reindex").addEventListener("click", async () => {
    try {
      const { data } = await apiFetch("/api/kb/reindex", { method: "POST" });
      await refreshKBDocuments();
      await refreshHeaderTelemetry();
      showToast(`Re-indexed ${data.length} document(s).`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
  document.getElementById("btn-kb-search").addEventListener("click", searchKB);
  document.getElementById("btn-refresh-outbox").addEventListener("click", refreshAnalyticsAndOutbox);

  // Support deep link like /admin?ticket=TKT-...
  const urlParams = new URLSearchParams(window.location.search);
  const ticketParam = urlParams.get("ticket");
  if (ticketParam) {
    adminState.selectedTicketId = ticketParam;
  }

  await refreshHeaderTelemetry();
  await refreshAdminQueue();

  connectRealtime(async (msg) => {
    const { event, data } = msg;
    if (!data) return;

    if (event === "ticket_created") {
      if (data.is_critical) {
        showToast(`🚨 CRITICAL Escalation: ${data.ticket_id} — ${data.subject}`, "error");
      } else {
        showToast(`🆕 New Ticket: ${data.ticket_id} from ${data.employee_name}`, "info");
      }
      await refreshHeaderTelemetry();
      await refreshAdminQueue({ preserveDetail: true });
      if (document.getElementById("tab-outbox").classList.contains("active")) {
        await refreshAnalyticsAndOutbox();
      }
    } else if (event === "ticket_approved" || event === "ticket_rejected" || event === "ticket_regenerated") {
      await refreshHeaderTelemetry();
      const shouldReloadDetail = data.ticket_id === adminState.selectedTicketId;
      await refreshAdminQueue({ preserveDetail: !shouldReloadDetail });
      if (document.getElementById("tab-outbox").classList.contains("active")) {
        await refreshAnalyticsAndOutbox();
      }
    } else if (event === "kb_updated") {
      await refreshHeaderTelemetry();
      if (document.getElementById("tab-kb").classList.contains("active")) {
        await refreshKBDocuments();
      }
    }
  });
});
