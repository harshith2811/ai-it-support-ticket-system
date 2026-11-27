# AI-Based IT Support Ticket Triage & Automated Response Drafting System

An end-to-end, production-structured IT Support Ticket Management System built with **Python**, **FastAPI**, **Streamlit**, **Google Gemini API (`google-genai`)**, **ChromaDB (RAG)**, **Pydantic**, and **SQLite**.

---

## 1. System Architecture

```text
+-------------------------------------------------------------------------+
|                        Streamlit Web UI (Port 8501)                     |
|  [Submit & Track Tickets]  [Admin Triage & Approval]  [KB PDF Upload]   |
+-----------------------------------+-------------------------------------+
                                    | HTTP / JSON (httpx)
                                    v
+-------------------------------------------------------------------------+
|                       FastAPI Backend API (Port 8000)                   |
|  - Pydantic Request/Response Validation                                 |
|  - TicketService Orchestration & Audit Trail                            |
+------------+-------------------------+-------------------------+--------+
             |                         |                         |
             v                         v                         v
+--------------------+     +-----------------------+     +----------------+
|   Gemini Service   |     |  ChromaDB RAG Service |     | SQLite Storage |
|  (google-genai)    |     |  - pypdf extraction   |     | - tickets      |
|  - Classification  |     |  - overlapping chunks |     | - kb_documents |
|  - Priority &      |     |  - Gemini / Local     |     | - email_logs   |
|    Critical Check  |     |    embeddings         |     | - ticket_events|
|  - Grounded Draft  |     |  - cosine search      |     +----------------+
+--------------------+     +-----------------------+
             |
             v
+-------------------------------------------------------------------------+
|         Human-in-the-Loop Approval & Critical Escalation Gate           |
|  - Critical tickets auto-escalate to Senior IT Engineering              |
|  - No reply is sent until an IT Admin reviews, edits, and clicks        |
|    "Approve & Send Reply"                                               |
+-------------------------------------------------------------------------+
```

### Workflow Lifecycle

1. **Ticket Submission (Streamlit -> FastAPI)**: Employee submits Name, Email, Department, Subject, and Issue Description. Pydantic validates all inputs and FastAPI generates a unique Ticket ID (`TKT-YYYYMMDD-XXXX`).
2. **AI Classification (Gemini API)**: `GeminiService.classify_ticket` identifies the category (8 supported IT categories), priority (`Low`, `Medium`, `High`, `Critical`), and whether the issue is `Critical`.
3. **RAG Retrieval (ChromaDB + Embeddings)**: `RAGService` embeds the ticket query and retrieves the most relevant troubleshooting chunks from indexed PDF documents in ChromaDB.
4. **Critical Escalation Check**:
   - If `Critical`, the ticket is flagged `Escalated` and routed to the appropriate Senior IT Engineering team.
   - Gemini generates a safe holding/escalation acknowledgment email and **never** sends unverified technical steps.
5. **Grounded Email Drafting (Gemini API)**: Using the ticket, category, priority, and retrieved KB excerpts, Gemini drafts a polite, strictly KB-grounded email reply.
6. **Human Approval Gate**: IT Support Admins inspect the ticket, retrieved KB chunks, and AI draft in the Admin Dashboard. Admins can edit the draft, regenerate it with guidance, **Approve & Send**, or **Reject**. Emails are dispatched only upon explicit approval.

---

## 2. Project Folder Structure

```text
it_support_ticket_system/
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── backend/
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── container.py
│       ├── database.py
│       ├── models.py
│       ├── routers/
│       │   ├── tickets.py
│       │   └── knowledge_base.py
│       └── services/
│           ├── pdf_processor.py
│           ├── embedding_service.py
│           ├── rag_service.py
│           ├── gemini_service.py
│           ├── email_service.py
│           └── ticket_service.py
├── frontend/
│   ├── app.py
│   ├── api_client.py
│   └── components/
│       └── styles.py
├── sample_docs/
│   ├── Network_and_VPN_Troubleshooting_Guide.pdf
│   ├── Hardware_and_Software_Support_SOP.pdf
│   ├── Email_Account_and_Database_Playbook.pdf
│   └── sample_tickets.json
├── scripts/
│   ├── generate_sample_pdfs.py
│   └── run_dev.ps1
├── tests/
│   ├── test_pdf_and_rag.py
│   ├── test_ticket_workflow.py
│   └── test_gemini_mocked.py
└── data/
    ├── uploads/
    ├── chroma_db/
    └── support_tickets.db
```

---

## 3. Setup & Installation (VS Code / Windows PowerShell)

### Step 1: Open the project folder in VS Code

```powershell
cd it_support_ticket_system
```

### Step 2: Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

*(On macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate`)*

### Step 3: Install dependencies

```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

### Step 4: Configure environment variables

Copy `.env.example` to `.env` and add your Google Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey):

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

```env
GEMINI_API_KEY=your_real_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_PROVIDER=gemini
```

> **Note:** Never commit `.env` or hardcode API keys in source files. If `GEMINI_API_KEY` is left blank during initial offline testing, the backend cleanly enters fallback mode (`local` ONNX embeddings + deterministic rule-based fallback) and clearly displays the status in the Streamlit sidebar.

### Step 5: Generate / verify sample troubleshooting PDFs (already included in `sample_docs/`)

```powershell
python scripts/generate_sample_pdfs.py
```

---

## 4. Running the Project

### Option A: Single PowerShell Launcher

```powershell
.\scripts\run_dev.ps1
```

### Option B: Two VS Code Terminals (Recommended for Development)

**Terminal 1 — FastAPI Backend:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

API Swagger docs will be available at: `http://127.0.0.1:8000/docs`
Dedicated Web Portal Pages (Real-Time Sync via WebSocket `/ws/events`):
- Employee Helpdesk (Raise & Track Tickets): `http://127.0.0.1:8000/` (or `/employee`)
- IT Technician & Admin Review Console: `http://127.0.0.1:8000/admin`
- QA Scenario Test Bench: `http://127.0.0.1:8000/testbench`
- Two-Window Launcher (Employee + IT Support side by side): `.\scripts\open_two_browsers.ps1`

**Terminal 2 — Streamlit Frontend:**

```powershell
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py --server.port 8501
```

Dashboard URL: `http://localhost:8501`

---

## 5. Testing Walkthrough

1. Open **Knowledge Base (RAG)** in the Streamlit sidebar and click **Load Sample Troubleshooting PDFs** (or upload your own `.pdf` files).
2. Test semantic retrieval in the **Semantic Similarity Search Tester** (e.g., `VPN Error 619 MFA timeout`).
3. Switch to **Submit & Track Support**, pick a sample ticket (or enter a new one), and click **Submit Support Request**.
4. Switch to **Admin Triage & Approval** to inspect the detected category, priority, retrieved PDF chunks, and AI-drafted reply.
5. Edit the draft if needed and click **Approve & Send Reply** (or test **Reject Draft**).
6. Submit a Critical ticket (e.g., *Production billing PostgreSQL database down*) to verify automatic **Critical Escalation** highlighting and safe holding response behavior.
7. Check **Analytics & Sent Outbox** to confirm replies appear in the outbox **only after human approval**.

### Run Automated Test Suite

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
