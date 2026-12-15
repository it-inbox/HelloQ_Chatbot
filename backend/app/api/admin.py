"""Dashboard API (/api/admin/*). Everything except /login needs an admin token."""

from __future__ import annotations

import logging
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)

from app.admin.knowledge import KINDS, PREFIX_PATTERN, build_rows, filter_rows, summarize
from app.api.deps import client_ip, enforce, get_container, require_admin
from app.api.schemas import AdminLoginRequest, AdminTokenResponse, DocumentOut
from app.infra.security import short_hash
from app.storage.repository import KNOWN_OUTCOMES, since_days, utcnow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])

_FILENAME_UNSAFE = re.compile(r"[^A-Za-z0-9 ._()-]+")


@router.post("/login", response_model=AdminTokenResponse)
def login(payload: AdminLoginRequest, request: Request) -> AdminTokenResponse:
    container = get_container(request)
    if container.admin is None:
        raise HTTPException(503, "The admin dashboard is not configured.")
    enforce(container, container.limits.admin_login_ip_minute, client_ip(request))
    if not container.admin.check_credentials(payload.username, payload.password):
        logger.warning("Failed admin login from %s", short_hash(client_ip(request)))
        raise HTTPException(401, "Wrong username or password.")
    return AdminTokenResponse(token=container.admin.issue(), expires_in=container.admin.ttl_seconds)


@router.get("/me", dependencies=[Depends(require_admin)])
def me() -> dict[str, bool]:
    return {"ok": True}


@router.get("/stats", dependencies=[Depends(require_admin)])
def stats(request: Request, days: int = Query(7, ge=1, le=90)) -> dict[str, Any]:
    container = get_container(request)
    result = container.repo.stats(since_days(days), days)
    result["days"] = days
    result["budget"] = {
        "used": container.budget.used_today(),
        "cap": container.budget.cap,
    }
    result["ready"] = container.ready
    result["max_upload_mb"] = container.settings.max_upload_mb
    return result


@router.get("/conversations", dependencies=[Depends(require_admin)])
def conversations(
    request: Request,
    skip: int = Query(0, ge=0, le=100_000),
    limit: int = Query(25, ge=1, le=100),
    outcome: str | None = Query(None),
    q: str | None = Query(None, max_length=100),
) -> dict[str, Any]:
    if outcome and outcome not in KNOWN_OUTCOMES:
        raise HTTPException(400, "Unknown outcome.")
    return get_container(request).repo.list_conversations(skip, limit, outcome, (q or "").strip() or None)


@router.get("/conversations/{conv_id}", dependencies=[Depends(require_admin)])
def conversation(request: Request, conv_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{32}", conv_id):
        raise HTTPException(404, "Conversation not found.")
    found = get_container(request).repo.get_conversation(conv_id)
    if found is None:
        raise HTTPException(404, "Conversation not found.")
    return found


@router.get("/unanswered", dependencies=[Depends(require_admin)])
def unanswered(
    request: Request,
    days: int = Query(30, ge=1, le=90),
    skip: int = Query(0, ge=0, le=100_000),
    limit: int = Query(5, ge=1, le=100),
) -> dict[str, Any]:
    return get_container(request).repo.unanswered(since_days(days), skip, limit)


# ---------------------------------------------------------------- documents
@router.get("/documents", response_model=list[DocumentOut], dependencies=[Depends(require_admin)])
def list_documents(request: Request) -> list[dict[str, Any]]:
    return get_container(request).repo.list_documents()


@router.post(
    "/documents",
    response_model=DocumentOut,
    status_code=202,
    dependencies=[Depends(require_admin)],
)
def upload_document(
    request: Request,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form("", max_length=150),
) -> dict[str, Any]:
    from app.ingestion.pdf import ingest_pdf_document

    container = get_container(request)
    if not container.ready or container.embedder is None or container.vector_store is None:
        raise HTTPException(503, "The assistant is not connected to its providers, so it cannot index files.")

    limit = container.settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {container.settings.max_upload_mb} MB.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(400, "Only PDF files are supported.")

    filename = _FILENAME_UNSAFE.sub("_", Path(file.filename or "document.pdf").name).strip(" .")[:120]
    if not filename.lower().endswith(".pdf"):
        filename = (filename or "document") + ".pdf"
    clean_title = " ".join(title.split())[:150] or Path(filename).stem

    doc_id = uuid.uuid4().hex
    now = utcnow()
    doc = {
        "id": doc_id,
        "filename": filename,
        "title": clean_title,
        "status": "queued",
        "size_bytes": len(data),
        "chunks": 0,
        "pages": 0,
        "error": "",
        "uploaded_at": now,
        "updated_at": now,
    }
    container.repo.create_document(doc)

    path = Path(tempfile.gettempdir()) / f"helloq-upload-{doc_id}.pdf"
    path.write_bytes(data)
    background.add_task(
        ingest_pdf_document,
        repo=container.repo,
        embedder=container.embedder,
        store=container.vector_store,
        cache=container.cache,
        doc_id=doc_id,
        path=path,
        title=clean_title,
        filename=filename,
    )
    return doc


# ------------------------------------------------------- knowledge base (everything the bot knows)
@router.get("/knowledge", dependencies=[Depends(require_admin)])
def knowledge(
    request: Request,
    skip: int = Query(0, ge=0, le=100_000),
    limit: int = Query(5, ge=1, le=100),
    kind: str | None = Query(None),
    q: str | None = Query(None, max_length=100),
) -> dict[str, Any]:
    if kind and kind not in KINDS:
        raise HTTPException(400, "Unknown source type.")
    container = get_container(request)
    sources: list[dict[str, Any]] = []
    error = ""
    if container.vector_store is not None:
        try:
            sources = container.vector_store.list_sources()
        except Exception:
            logger.exception("Could not list the knowledge base")
            error = "Could not read the knowledge base. Showing uploaded documents only."
    rows = build_rows(container.repo.list_documents(), sources)
    matching = filter_rows(rows, kind, (q or "").strip() or None)
    return {
        "total": len(matching),
        "items": matching[skip : skip + limit],
        "summary": summarize(rows),
        "error": error,
    }


@router.delete("/knowledge/sources/{prefix}", status_code=204, dependencies=[Depends(require_admin)])
def delete_source(request: Request, prefix: str) -> None:
    """Remove a website page or command-line PDF (found by its id prefix) from the knowledge base."""
    from app.ingestion.pdf import doc_prefix

    container = get_container(request)
    if not PREFIX_PATTERN.fullmatch(prefix) or container.vector_store is None:
        raise HTTPException(404, "Source not found.")
    if any(prefix == doc_prefix(d["id"]) for d in container.repo.list_documents()):
        raise HTTPException(409, "This is an uploaded document. Delete it from its own row.")
    try:
        removed = container.vector_store.delete_stale(prefix, set())
    except Exception:
        logger.exception("Could not remove source %s", prefix)
        raise HTTPException(502, "Could not remove it from the knowledge base.") from None
    if removed == 0:
        raise HTTPException(404, "Source not found.")
    container.cache.bump_version()


@router.delete("/documents/{doc_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_document(request: Request, doc_id: str) -> None:
    from app.ingestion.pdf import doc_prefix

    container = get_container(request)
    if not re.fullmatch(r"[0-9a-f]{32}", doc_id):
        raise HTTPException(404, "Document not found.")
    doc = container.repo.get_document(doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found.")
    if doc["status"] in ("queued", "processing"):
        raise HTTPException(409, "This document is still being processed. Try again in a minute.")

    # Remove the vectors first. If that fails, keep the record so the delete can be retried.
    if container.vector_store is not None:
        prefix = doc_prefix(doc_id)
        try:
            # By known id first (immediate), then by prefix to catch anything else.
            container.vector_store.delete_ids(
                [f"{prefix}{i:04d}" for i in range(int(doc.get("chunks") or 0))]
            )
            container.vector_store.delete_stale(prefix, set())
        except Exception:
            logger.exception("Could not remove vectors for document %s", doc_id)
            raise HTTPException(502, "Could not remove the document from the knowledge base.") from None
    container.repo.delete_document(doc_id)
    container.cache.bump_version()
