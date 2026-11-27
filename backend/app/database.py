"""SQLite persistence layer for tickets, KB metadata, audit events, and email outbox."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Dict, Generator, List, Optional

from .config import get_settings


def utc_now_iso() -> str:
    """Return UTC timestamp formatted in ISO-8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DatabaseManager:
    """Thread-safe SQLite repository manager."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else get_settings().sqlite_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """Create database tables and indexes if they do not exist."""
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    employee_name TEXT NOT NULL,
                    employee_email TEXT NOT NULL,
                    employee_department TEXT NOT NULL DEFAULT 'General',
                    employee_id TEXT,
                    subject TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    is_critical INTEGER NOT NULL DEFAULT 0,
                    is_escalated INTEGER NOT NULL DEFAULT 0,
                    escalated_to TEXT,
                    escalation_reason TEXT,
                    ai_reasoning TEXT,
                    ai_model_used TEXT,
                    ai_draft_response TEXT NOT NULL,
                    final_response TEXT,
                    retrieved_sources_json TEXT NOT NULL DEFAULT '[]',
                    approval_status TEXT NOT NULL DEFAULT 'Pending',
                    ticket_status TEXT NOT NULL DEFAULT 'Pending Approval',
                    reviewed_by TEXT,
                    review_notes TEXT,
                    reviewed_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(ticket_status);
                CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority);
                CREATE INDEX IF NOT EXISTS idx_tickets_approval ON tickets(approval_status);
                CREATE INDEX IF NOT EXISTS idx_tickets_email ON tickets(employee_email);

                CREATE TABLE IF NOT EXISTS knowledge_documents (
                    doc_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    embedding_provider TEXT NOT NULL DEFAULT 'local',
                    uploaded_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS email_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id TEXT NOT NULL,
                    recipient_email TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    delivery_mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS ticket_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE
                );
                """
            )

    def check_health(self) -> bool:
        """Verify SQLite connectivity."""
        try:
            with self.connection() as conn:
                conn.execute("SELECT 1;").fetchone()
            return True
        except Exception:
            return False

    def generate_next_ticket_id(self) -> str:
        """Generate a unique human-readable Ticket ID like TKT-20261128-0001."""
        date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
        like_pattern = f"TKT-{date_prefix}-%"
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT ticket_id FROM tickets
                WHERE ticket_id LIKE ?
                ORDER BY ticket_id DESC
                LIMIT 1
                """,
                (like_pattern,),
            ).fetchone()
            if not row:
                next_seq = 1
            else:
                try:
                    last_seq = int(row["ticket_id"].split("-")[-1])
                    next_seq = last_seq + 1
                except (ValueError, IndexError):
                    next_seq = 1
            return f"TKT-{date_prefix}-{next_seq:04d}"

    def insert_ticket(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a new triaged ticket and return the stored dictionary."""
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, employee_name, employee_email, employee_department,
                    employee_id, subject, description, category, priority,
                    is_critical, is_escalated, escalated_to, escalation_reason,
                    ai_reasoning, ai_model_used, ai_draft_response, final_response,
                    retrieved_sources_json, approval_status, ticket_status,
                    reviewed_by, review_notes, reviewed_at, created_at, updated_at
                ) VALUES (
                    :ticket_id, :employee_name, :employee_email, :employee_department,
                    :employee_id, :subject, :description, :category, :priority,
                    :is_critical, :is_escalated, :escalated_to, :escalation_reason,
                    :ai_reasoning, :ai_model_used, :ai_draft_response, :final_response,
                    :retrieved_sources_json, :approval_status, :ticket_status,
                    :reviewed_by, :review_notes, :reviewed_at, :created_at, :updated_at
                )
                """,
                {
                    **record,
                    "is_critical": 1 if record.get("is_critical") else 0,
                    "is_escalated": 1 if record.get("is_escalated") else 0,
                    "retrieved_sources_json": json.dumps(record.get("retrieved_sources", [])),
                },
            )
        return self.get_ticket(record["ticket_id"])  # type: ignore[return-value]

    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single ticket with its audit events."""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
            if not row:
                return None
            events = conn.execute(
                """
                SELECT id, ticket_id, event_type, actor, details, created_at
                FROM ticket_events
                WHERE ticket_id = ?
                ORDER BY id ASC
                """,
                (ticket_id,),
            ).fetchall()
            return self._row_to_ticket_dict(row, [dict(e) for e in events])

    def list_tickets(
        self,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        approval_status: Optional[str] = None,
        ticket_status: Optional[str] = None,
        employee_email: Optional[str] = None,
        critical_only: bool = False,
        search_query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List tickets with optional filters, critical tickets prioritized first."""
        clauses: List[str] = []
        params: List[Any] = []

        if category:
            clauses.append("category = ?")
            params.append(category)
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        if approval_status:
            clauses.append("approval_status = ?")
            params.append(approval_status)
        if ticket_status:
            clauses.append("ticket_status = ?")
            params.append(ticket_status)
        if employee_email:
            clauses.append("LOWER(employee_email) = LOWER(?)")
            params.append(employee_email.strip())
        if critical_only:
            clauses.append("is_critical = 1")
        if search_query:
            q = f"%{search_query.strip()}%"
            clauses.append(
                "(ticket_id LIKE ? OR subject LIKE ? OR description LIKE ? OR employee_name LIKE ? OR employee_email LIKE ?)"
            )
            params.extend([q, q, q, q, q])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM tickets
            {where_sql}
            ORDER BY
                is_critical DESC,
                CASE priority
                    WHEN 'Critical' THEN 1
                    WHEN 'High' THEN 2
                    WHEN 'Medium' THEN 3
                    ELSE 4
                END ASC,
                created_at DESC
        """
        with self.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [self._row_to_ticket_dict(row, []) for row in rows]

    def update_ticket(self, ticket_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update specific fields of an existing ticket."""
        if not updates:
            return self.get_ticket(ticket_id)
        normalized = dict(updates)
        if "retrieved_sources" in normalized:
            normalized["retrieved_sources_json"] = json.dumps(normalized.pop("retrieved_sources"))
        if "is_critical" in normalized:
            normalized["is_critical"] = 1 if normalized["is_critical"] else 0
        if "is_escalated" in normalized:
            normalized["is_escalated"] = 1 if normalized["is_escalated"] else 0
        normalized["updated_at"] = utc_now_iso()

        set_clause = ", ".join(f"{col} = :{col}" for col in normalized.keys())
        normalized["ticket_id"] = ticket_id
        with self.connection() as conn:
            conn.execute(
                f"UPDATE tickets SET {set_clause} WHERE ticket_id = :ticket_id",
                normalized,
            )
        return self.get_ticket(ticket_id)

    def add_ticket_event(self, ticket_id: str, event_type: str, actor: str, details: str) -> None:
        """Append an audit log entry for a ticket."""
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO ticket_events (ticket_id, event_type, actor, details, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ticket_id, event_type, actor, details, utc_now_iso()),
            )

    def insert_email_log(
        self,
        ticket_id: str,
        recipient_email: str,
        subject: str,
        body: str,
        delivery_mode: str,
        status: str,
    ) -> Dict[str, Any]:
        """Record a sent email in the SQLite outbox log."""
        sent_at = utc_now_iso()
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO email_logs (ticket_id, recipient_email, subject, body, delivery_mode, status, sent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (ticket_id, recipient_email, subject, body, delivery_mode, status, sent_at),
            )
            row = conn.execute(
                "SELECT * FROM email_logs WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_email_logs(self, ticket_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List recorded sent emails."""
        with self.connection() as conn:
            if ticket_id:
                rows = conn.execute(
                    "SELECT * FROM email_logs WHERE ticket_id = ? ORDER BY id DESC",
                    (ticket_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM email_logs ORDER BY id DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def upsert_knowledge_document(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """Insert or update metadata for an indexed PDF document."""
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_documents (
                    doc_id, filename, file_path, page_count, chunk_count, embedding_provider, uploaded_at
                ) VALUES (
                    :doc_id, :filename, :file_path, :page_count, :chunk_count, :embedding_provider, :uploaded_at
                )
                ON CONFLICT(doc_id) DO UPDATE SET
                    filename = excluded.filename,
                    file_path = excluded.file_path,
                    page_count = excluded.page_count,
                    chunk_count = excluded.chunk_count,
                    embedding_provider = excluded.embedding_provider,
                    uploaded_at = excluded.uploaded_at
                """,
                doc,
            )
            row = conn.execute(
                "SELECT * FROM knowledge_documents WHERE doc_id = ?", (doc["doc_id"],)
            ).fetchone()
            return dict(row)

    def get_knowledge_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM knowledge_documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_knowledge_documents(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_documents ORDER BY uploaded_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_knowledge_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        doc = self.get_knowledge_document(doc_id)
        if not doc:
            return None
        with self.connection() as conn:
            conn.execute("DELETE FROM knowledge_documents WHERE doc_id = ?", (doc_id,))
        return doc

    def get_analytics_summary(self, kb_chunks_count: int = 0) -> Dict[str, Any]:
        """Compute counts for the admin dashboard."""
        with self.connection() as conn:
            total = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            pending_approval = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE approval_status = 'Pending'"
            ).fetchone()[0]
            escalated = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE is_escalated = 1"
            ).fetchone()[0]
            critical = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE is_critical = 1"
            ).fetchone()[0]
            resolved = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE ticket_status = 'Resolved'"
            ).fetchone()[0]
            rejected = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE approval_status = 'Rejected'"
            ).fetchone()[0]
            kb_docs = conn.execute("SELECT COUNT(*) FROM knowledge_documents").fetchone()[0]
            emails_sent = conn.execute("SELECT COUNT(*) FROM email_logs").fetchone()[0]

            cat_rows = conn.execute(
                "SELECT category, COUNT(*) AS cnt FROM tickets GROUP BY category"
            ).fetchall()
            prio_rows = conn.execute(
                "SELECT priority, COUNT(*) AS cnt FROM tickets GROUP BY priority"
            ).fetchall()
            status_rows = conn.execute(
                "SELECT ticket_status, COUNT(*) AS cnt FROM tickets GROUP BY ticket_status"
            ).fetchall()

        return {
            "total_tickets": total,
            "pending_approval": pending_approval,
            "escalated_tickets": escalated,
            "critical_tickets": critical,
            "resolved_tickets": resolved,
            "rejected_tickets": rejected,
            "by_category": {r["category"]: r["cnt"] for r in cat_rows},
            "by_priority": {r["priority"]: r["cnt"] for r in prio_rows},
            "by_status": {r["ticket_status"]: r["cnt"] for r in status_rows},
            "kb_documents_count": kb_docs,
            "kb_chunks_count": kb_chunks_count,
            "emails_sent_count": emails_sent,
        }

    @staticmethod
    def _row_to_ticket_dict(row: sqlite3.Row, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        data = dict(row)
        raw_sources = data.pop("retrieved_sources_json", "[]")
        try:
            data["retrieved_sources"] = json.loads(raw_sources) if raw_sources else []
        except json.JSONDecodeError:
            data["retrieved_sources"] = []
        data["is_critical"] = bool(data.get("is_critical"))
        data["is_escalated"] = bool(data.get("is_escalated"))
        data["events"] = events
        return data
