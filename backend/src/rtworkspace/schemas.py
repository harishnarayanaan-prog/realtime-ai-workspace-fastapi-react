"""Pydantic v2 schemas for REST APIs and WebSocket messages."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rtworkspace.models import WorkspaceRole


class UserOut(BaseModel):
    """Public user representation (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    username: str
    created_at: datetime


class RegisterRequest(BaseModel):
    """User registration payload."""

    email: str = Field(min_length=3, max_length=255)
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """User login payload."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """Access token response."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut


class WorkspaceCreate(BaseModel):
    """Create workspace payload."""

    name: str = Field(min_length=1, max_length=120)


class WorkspaceOut(BaseModel):
    """Workspace summary including caller's role."""

    id: int
    name: str
    created_by: int
    role: WorkspaceRole
    created_at: datetime


class MemberAddRequest(BaseModel):
    """Add or update a member in a workspace."""

    email: str = Field(min_length=3, max_length=255)
    role: WorkspaceRole


class MembershipOut(BaseModel):
    """Workspace membership representation."""

    id: int
    workspace_id: int
    user_id: int
    email: str
    username: str
    role: WorkspaceRole


class DocumentCreate(BaseModel):
    """Create document payload."""

    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=500_000)


class DocumentOut(BaseModel):
    """Document representation with server-authoritative version."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    title: str
    content: str
    version: int
    created_at: datetime
    updated_at: datetime


class OperationCreate(BaseModel):
    """Incoming edit operation with base_version."""

    op_type: Literal["insert", "delete"]
    pos: int = Field(ge=0)
    text: str | None = Field(default=None, max_length=50_000)
    length: int | None = Field(default=None, ge=1, le=50_000)
    base_version: int = Field(ge=0)
    client_op_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _validate_op_fields(self) -> "OperationCreate":
        if self.op_type == "insert":
            if self.text is None or len(self.text) == 0:
                raise ValueError("insert operation requires non-empty text")
            if self.length is not None:
                raise ValueError("insert operation must not specify length")
        elif self.op_type == "delete":
            if self.length is None or self.length <= 0:
                raise ValueError("delete operation requires positive length")
            if self.text is not None:
                raise ValueError("delete operation must not specify text")
        return self


class OperationOut(BaseModel):
    """Persisted operation log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    user_id: int
    version: int
    op_type: Literal["insert", "delete"]
    pos: int
    text: str | None = None
    length: int | None = None
    created_at: datetime


class ChatMessageOut(BaseModel):
    """Persisted chat message with sender username."""

    id: int
    document_id: int
    user_id: int
    username: str
    content: str
    created_at: datetime


class WSAuthMessage(BaseModel):
    """First-message WebSocket authentication frame."""

    type: Literal["auth"]
    token: str = Field(min_length=1, max_length=4096)


class WSOpMessage(BaseModel):
    """WebSocket operation submission frame."""

    type: Literal["op"]
    op_type: Literal["insert", "delete"]
    pos: int = Field(ge=0)
    text: str | None = Field(default=None, max_length=50_000)
    length: int | None = Field(default=None, ge=1, le=50_000)
    base_version: int = Field(ge=0)
    client_op_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _validate_op_fields(self) -> "WSOpMessage":
        if self.op_type == "insert":
            if self.text is None or len(self.text) == 0:
                raise ValueError("insert operation requires non-empty text")
            if self.length is not None:
                raise ValueError("insert operation must not specify length")
        elif self.op_type == "delete":
            if self.length is None or self.length <= 0:
                raise ValueError("delete operation requires positive length")
            if self.text is not None:
                raise ValueError("delete operation must not specify text")
        return self


class WSChatMessage(BaseModel):
    """WebSocket chat message frame."""

    type: Literal["chat"]
    content: str = Field(min_length=1, max_length=4000)


class WSAIRequestMessage(BaseModel):
    """WebSocket AI assistant request frame."""

    type: Literal["ai_request"]
    action: Literal["summarise", "rewrite-selection", "suggest-title"]
    selection: str = Field(default="", max_length=20_000)
    instruction: str = Field(default="", max_length=500)


class WSPingMessage(BaseModel):
    """WebSocket heartbeat ping frame."""

    type: Literal["ping"]


WSClientMessage = Annotated[
    WSAuthMessage | WSOpMessage | WSChatMessage | WSAIRequestMessage | WSPingMessage,
    Field(discriminator="type"),
]
