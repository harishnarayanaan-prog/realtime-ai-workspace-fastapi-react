"""Document CRUD, operation catch-up, and chat history endpoints."""

import threading
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from rtworkspace.database import get_db
from rtworkspace.models import (
    ChatMessage,
    Document,
    Operation,
    User,
    WorkspaceRole,
)
from rtworkspace.ot import TextOp, apply_ops, transform_against_history
from rtworkspace.schemas import (
    ChatMessageOut,
    DocumentCreate,
    DocumentOut,
    OperationCreate,
    OperationOut,
)
from rtworkspace.security import get_current_user, get_membership_or_404

router = APIRouter(tags=["documents"])
_doc_locks_guard = threading.Lock()
_doc_locks: dict[int, threading.Lock] = defaultdict(threading.Lock)


def _get_doc_lock(document_id: int) -> threading.Lock:
    with _doc_locks_guard:
        return _doc_locks[document_id]


def get_document_with_role(
    db: Session,
    document_id: int,
    user_id: int,
    min_role: WorkspaceRole = WorkspaceRole.VIEWER,
) -> Document:
    """Load a document and verify caller's workspace membership/role (404 if hidden)."""
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resource not found",
        )
    get_membership_or_404(db, doc.workspace_id, user_id, min_role=min_role)
    return doc


def commit_document_op(
    db: Session,
    doc: Document,
    user_id: int,
    op_type: str,
    pos: int,
    text: str | None,
    length: int | None,
    base_version: int,
) -> tuple[Document, list[Operation]]:
    """Transform an incoming operation against concurrent history and persist it.

    Serialized per document to guarantee a consistent version sequence under concurrency.
    Raises HTTP 409 if base_version is ahead of the server's current version.
    """
    lock = _get_doc_lock(doc.id)
    with lock:
        db.refresh(doc)
        if base_version > doc.version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invalid base_version {base_version}; server is at {doc.version}",
            )

        history_rows = db.scalars(
            select(Operation)
            .where(Operation.document_id == doc.id, Operation.version > base_version)
            .order_by(Operation.version.asc())
        ).all()

        history_ops = [
            TextOp(
                op_type=row.op_type,  # type: ignore[arg-type]
                pos=row.pos,
                text=row.text or "",
                length=row.length or 0,
                site_id=row.user_id,
            )
            for row in history_rows
        ]

        incoming = TextOp(
            op_type=op_type,  # type: ignore[arg-type]
            pos=pos,
            text=text or "",
            length=length or 0,
            site_id=user_id,
        )
        transformed = transform_against_history(incoming, history_ops)

        doc.content = apply_ops(doc.content, transformed)
        persisted: list[Operation] = []
        for t_op in transformed:
            doc.version += 1
            row = Operation(
                document_id=doc.id,
                user_id=user_id,
                version=doc.version,
                op_type=t_op.op_type,
                pos=t_op.pos,
                text=t_op.text if t_op.op_type == "insert" else None,
                length=t_op.length if t_op.op_type == "delete" else None,
            )
            db.add(row)
            persisted.append(row)

        db.commit()
        db.refresh(doc)
        for row in persisted:
            db.refresh(row)
        return doc, persisted


@router.get("/api/workspaces/{workspace_id}/documents", response_model=list[DocumentOut])
def list_documents(
    workspace_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    """List documents in a workspace."""
    get_membership_or_404(db, workspace_id, current_user.id, min_role=WorkspaceRole.VIEWER)
    docs = db.scalars(
        select(Document).where(Document.workspace_id == workspace_id).order_by(Document.id)
    ).all()
    return [DocumentOut.model_validate(d) for d in docs]


@router.post(
    "/api/workspaces/{workspace_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_document(
    workspace_id: int,
    payload: DocumentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Create a new document in a workspace (editor or owner only)."""
    get_membership_or_404(db, workspace_id, current_user.id, min_role=WorkspaceRole.EDITOR)
    doc = Document(
        workspace_id=workspace_id,
        title=payload.title.strip(),
        content=payload.content,
        version=0,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc)


@router.get("/api/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Fetch a single document by ID."""
    doc = get_document_with_role(db, document_id, current_user.id, min_role=WorkspaceRole.VIEWER)
    return DocumentOut.model_validate(doc)


@router.post("/api/documents/{document_id}/ops", response_model=list[OperationOut])
def submit_document_op(
    document_id: int,
    payload: OperationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OperationOut]:
    """Submit an operation via REST (editor or owner only)."""
    doc = get_document_with_role(db, document_id, current_user.id, min_role=WorkspaceRole.EDITOR)
    _, persisted = commit_document_op(
        db=db,
        doc=doc,
        user_id=current_user.id,
        op_type=payload.op_type,
        pos=payload.pos,
        text=payload.text,
        length=payload.length,
        base_version=payload.base_version,
    )
    return [OperationOut.model_validate(op) for op in persisted]


@router.get("/api/documents/{document_id}/ops", response_model=list[OperationOut])
def get_document_ops(
    document_id: int,
    since: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OperationOut]:
    """Fetch operations committed after version `since` for reconnect catch-up."""
    get_document_with_role(db, document_id, current_user.id, min_role=WorkspaceRole.VIEWER)
    ops = db.scalars(
        select(Operation)
        .where(Operation.document_id == document_id, Operation.version > since)
        .order_by(Operation.version.asc())
    ).all()
    return [OperationOut.model_validate(op) for op in ops]


@router.get("/api/documents/{document_id}/chat", response_model=list[ChatMessageOut])
def get_document_chat(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatMessageOut]:
    """Fetch persisted chat messages for a document room."""
    get_document_with_role(db, document_id, current_user.id, min_role=WorkspaceRole.VIEWER)
    rows = db.execute(
        select(ChatMessage, User.username)
        .join(User, User.id == ChatMessage.user_id)
        .where(ChatMessage.document_id == document_id)
        .order_by(ChatMessage.id.asc())
    ).all()
    return [
        ChatMessageOut(
            id=msg.id,
            document_id=msg.document_id,
            user_id=msg.user_id,
            username=username,
            content=msg.content,
            created_at=msg.created_at,
        )
        for msg, username in rows
    ]
