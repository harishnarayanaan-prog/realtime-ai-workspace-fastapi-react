"""Workspace and membership management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from rtworkspace.database import get_db
from rtworkspace.models import Membership, User, Workspace, WorkspaceRole
from rtworkspace.schemas import MemberAddRequest, MembershipOut, WorkspaceCreate, WorkspaceOut
from rtworkspace.security import get_current_user, get_membership_or_404

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceOut]:
    """List workspaces the current user belongs to."""
    rows = db.execute(
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == current_user.id)
        .order_by(Workspace.id)
    ).all()
    return [
        WorkspaceOut(
            id=ws.id,
            name=ws.name,
            created_by=ws.created_by,
            role=WorkspaceRole(role),
            created_at=ws.created_at,
        )
        for ws, role in rows
    ]


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceOut:
    """Create a new workspace and assign the creator as owner."""
    ws = Workspace(name=payload.name.strip(), created_by=current_user.id)
    db.add(ws)
    db.flush()

    membership = Membership(
        workspace_id=ws.id,
        user_id=current_user.id,
        role=WorkspaceRole.OWNER,
    )
    db.add(membership)
    db.commit()
    db.refresh(ws)

    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        created_by=ws.created_by,
        role=WorkspaceRole.OWNER,
        created_at=ws.created_at,
    )


@router.post(
    "/{workspace_id}/members",
    response_model=MembershipOut,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    workspace_id: int,
    payload: MemberAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MembershipOut:
    """Add or update a member's role in a workspace (owner only)."""
    get_membership_or_404(db, workspace_id, current_user.id, min_role=WorkspaceRole.OWNER)

    target_user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found",
        )

    existing = db.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace_id,
            Membership.user_id == target_user.id,
        )
    )
    if existing is not None:
        existing.role = payload.role
        db.commit()
        db.refresh(existing)
        membership = existing
    else:
        membership = Membership(
            workspace_id=workspace_id,
            user_id=target_user.id,
            role=payload.role,
        )
        db.add(membership)
        db.commit()
        db.refresh(membership)

    return MembershipOut(
        id=membership.id,
        workspace_id=membership.workspace_id,
        user_id=target_user.id,
        email=target_user.email,
        username=target_user.username,
        role=WorkspaceRole(membership.role),
    )
