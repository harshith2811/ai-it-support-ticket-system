"""HTTP client used by the Streamlit frontend to communicate with the FastAPI backend."""

from typing import Any, Dict, List, Optional

import httpx


class BackendClientError(RuntimeError):
    """Raised when the FastAPI backend returns an error or is unreachable."""


class SupportAPIClient:
    """Synchronous wrapper over FastAPI endpoints."""

    def __init__(self, base_url: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.request(method, url, **kwargs)
            if resp.status_code >= 400:
                try:
                    detail = resp.json().get("detail", resp.text)
                except Exception:
                    detail = resp.text
                raise BackendClientError(f"API Error ({resp.status_code}): {detail}")
            return resp.json()
        except httpx.RequestError as exc:
            raise BackendClientError(
                f"Cannot reach FastAPI backend at {self.base_url}. "
                f"Ensure uvicorn is running. ({exc})"
            ) from exc

    def health(self) -> Dict[str, Any]:
        return self._request("GET", "/api/health")

    def create_ticket(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/tickets", json=payload)

    def list_tickets(self, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        clean = {k: v for k, v in (params or {}).items() if v not in (None, "", "All", False)}
        return self._request("GET", "/api/tickets", params=clean)

    def get_ticket(self, ticket_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/tickets/{ticket_id}")

    def approve_ticket(
        self,
        ticket_id: str,
        edited_response: str,
        reviewed_by: str,
        review_notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/tickets/{ticket_id}/approve",
            json={
                "edited_response": edited_response,
                "reviewed_by": reviewed_by,
                "review_notes": review_notes or None,
            },
        )

    def reject_ticket(
        self,
        ticket_id: str,
        reviewed_by: str,
        review_notes: str,
        escalate_to_senior: bool = False,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/tickets/{ticket_id}/reject",
            json={
                "reviewed_by": reviewed_by,
                "review_notes": review_notes,
                "escalate_to_senior": escalate_to_senior,
            },
        )

    def regenerate_draft(
        self,
        ticket_id: str,
        admin_guidance: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/tickets/{ticket_id}/regenerate",
            json={"admin_guidance": admin_guidance or None},
        )

    def get_analytics(self) -> Dict[str, Any]:
        return self._request("GET", "/api/analytics")

    def list_emails(self, ticket_id: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"ticket_id": ticket_id} if ticket_id else None
        return self._request("GET", "/api/emails", params=params)

    def upload_kb_pdf(self, filename: str, file_bytes: bytes) -> Dict[str, Any]:
        files = {"file": (filename, file_bytes, "application/pdf")}
        return self._request("POST", "/api/kb/upload", files=files)

    def list_kb_documents(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/kb/documents")

    def delete_kb_document(self, doc_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/api/kb/documents/{doc_id}")

    def search_kb(self, query: str, top_k: int = 4) -> Dict[str, Any]:
        return self._request("POST", "/api/kb/search", json={"query": query, "top_k": top_k})

    def seed_sample_pdfs(self) -> List[Dict[str, Any]]:
        return self._request("POST", "/api/kb/seed-samples")

    def reindex_kb(self) -> List[Dict[str, Any]]:
        return self._request("POST", "/api/kb/reindex")
