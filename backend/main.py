from __future__ import annotations

import os
import hmac
import hashlib
import json
import logging
import math
import re
import secrets
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import uuid4

import jwt
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, String, Text, UniqueConstraint, create_engine, inspect, select, text, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from jira_connector import (PUBLIC_JIRA_BROWSE_URL, JiraIssue, PublicJiraError,
                            fetch_public_jira_issues)

ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
DATABASE_URL = os.getenv("DATABASE_URL")
JWT_SECRET = os.getenv("JWT_SECRET")
if ENVIRONMENT == "production" and not JWT_SECRET:
    raise RuntimeError("JWT_SECRET must be set in production")
JWT_SECRET = JWT_SECRET or "local-development-only-change-before-deploy"
COOKIE_SECURE = ENVIRONMENT == "production"
# Bump this when scan-rule semantics change so old dismissals do not suppress a new interpretation.
SCAN_RULE_VERSION = "1"
DISMISSAL_FEEDBACK_CATEGORIES = {
    "false_positive",
    "stale_evidence",
    "duplicate",
    "expected_behavior",
    "evidence_quality",
    "other",
}
if DATABASE_URL:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
else:
    DB_PATH = Path(os.getenv("DRIFTWATCH_DB", "./data/driftwatch.db"))
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
Session = sessionmaker(engine, expire_on_commit=False)
password_hash = PasswordHash.recommended()


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(20), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    jti: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_team_org_name"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Initiative(Base):
    __tablename__ = "initiatives"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_initiative_org_name"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Active")
    owner: Mapped[str] = mapped_column(String(320), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    kind: Mapped[str] = mapped_column(String(40), default="document")
    team: Mapped[str] = mapped_column(String(120), default="Unassigned")
    initiative_id: Mapped[str | None] = mapped_column(ForeignKey("initiatives.id"), nullable=True)
    source_url: Mapped[str] = mapped_column(String(2048), default="")
    author: Mapped[str] = mapped_column(String(320), default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    content: Mapped[str] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    type: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20))
    confidence: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), default="New")
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    identity_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_state_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    teams: Mapped[list[str]] = mapped_column(JSON, default=list)
    initiatives: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    impact: Mapped[str] = mapped_column(Text, default="")
    actions: Mapped[list[str]] = mapped_column(JSON, default=list)
    owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    finding_id: Mapped[str] = mapped_column(String, index=True)
    action: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    finding_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor: Mapped[str] = mapped_column(String(120), default="Demo user")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("organization_id", "finding_id", name="uq_notification_finding"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="Unread")
    response: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class MonitoringSchedule(Base):
    __tablename__ = "monitoring_schedules"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    interval_minutes: Mapped[int] = mapped_column(default=60)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class MonitoringRun(Base):
    __tablename__ = "monitoring_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    trigger: Mapped[str] = mapped_column(String(24), default="manual")
    status: Mapped[str] = mapped_column(String(24), default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    findings_count: Mapped[int] = mapped_column(default=0)
    suppressed_count: Mapped[int] = mapped_column(default=0)
    routed_count: Mapped[int] = mapped_column(default=0)
    unrouted_count: Mapped[int] = mapped_column(default=0)
    error: Mapped[str] = mapped_column(Text, default="")


class StakeholderRoute(Base):
    __tablename__ = "stakeholder_routes"
    __table_args__ = (UniqueConstraint("organization_id", "team_name", "recipient", name="uq_stakeholder_route"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    team_name: Mapped[str] = mapped_column(String(160))
    recipient: Mapped[str] = mapped_column(String(320))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class RoutedNotification(Base):
    __tablename__ = "routed_notifications"
    __table_args__ = (UniqueConstraint("organization_id", "finding_id", "recipient", name="uq_routed_finding_recipient"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), index=True)
    recipient: Mapped[str] = mapped_column(String(320))
    monitoring_run_id: Mapped[str | None] = mapped_column(ForeignKey("monitoring_runs.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="Unread")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class InitiativeDependency(Base):
    __tablename__ = "initiative_dependencies"
    __table_args__ = (UniqueConstraint("organization_id", "source_initiative_id", "target_initiative_id", name="uq_dependency_org_pair"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    source_initiative_id: Mapped[str] = mapped_column(ForeignKey("initiatives.id"), index=True)
    target_initiative_id: Mapped[str] = mapped_column(ForeignKey("initiatives.id"), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    owner: Mapped[str] = mapped_column(String(320), default="")
    status: Mapped[str] = mapped_column(String(24), default="Proposed")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class DecisionRecord(Base):
    __tablename__ = "decision_records"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    initiative_id: Mapped[str | None] = mapped_column(ForeignKey("initiatives.id"), nullable=True, index=True)
    evidence_id: Mapped[str | None] = mapped_column(ForeignKey("evidence.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240))
    scope: Mapped[str] = mapped_column(String(240), index=True)
    decision: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="Proposed")
    owner: Mapped[str] = mapped_column(String(320), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


def initialize_schema() -> None:
    """Create new tables and safely adopt the prior local single-tenant database."""
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        inspector = inspect(connection)
        additions = {
            "teams": {"is_demo": "BOOLEAN DEFAULT 0"},
            "initiatives": {"is_demo": "BOOLEAN DEFAULT 0"},
            "evidence": {"organization_id": "VARCHAR", "initiative_id": "VARCHAR", "source_url": "VARCHAR(2048) DEFAULT ''", "author": "VARCHAR(320) DEFAULT ''", "content_hash": "VARCHAR(64) DEFAULT ''", "is_demo": "BOOLEAN DEFAULT 0"},
            "findings": {"organization_id": "VARCHAR", "fingerprint": "VARCHAR(64)",
                         "identity_fingerprint": "VARCHAR(64)", "evidence_state_hash": "VARCHAR(64)"},
            "audit_events": {"organization_id": "VARCHAR", "reason": "TEXT",
                             "feedback_category": "VARCHAR(40)",
                             "finding_fingerprint": "VARCHAR(64)"},
            "monitoring_runs": {"suppressed_count": "INTEGER NOT NULL DEFAULT 0"},
        }
        for table, columns in additions.items():
            if table in inspector.get_table_names():
                existing_columns = {column["name"] for column in inspector.get_columns(table)}
                for column_name, definition in columns.items():
                    if column_name not in existing_columns:
                        connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column_name} {definition}")
        if "audit_events" in inspector.get_table_names():
            connection.exec_driver_sql(
                "UPDATE audit_events SET reason = substr(action, 10), action = 'dismiss' "
                "WHERE action LIKE 'dismiss: %' AND reason IS NULL"
            )
        org_id = connection.execute(select(Organization.id).limit(1)).scalar_one_or_none()
        if org_id is None:
            org_id = str(uuid4())
            connection.execute(Organization.__table__.insert().values(id=org_id, name="Northstar Digital", created_at=datetime.now(timezone.utc)))
        for table in ("evidence", "findings", "audit_events"):
            connection.execute(text(f"UPDATE {table} SET organization_id = :org_id WHERE organization_id IS NULL"), {"org_id": org_id})


if ENVIRONMENT != "production" and os.getenv("DRIFTWATCH_SKIP_INIT") != "1":
    initialize_schema()
app = FastAPI(title="DriftWatch", version="0.1.0", description="Evidence-backed organisational intelligence MVP")
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-CSRF-Token"])


class RegisterRequest(BaseModel):
    organization: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)


class InitiativeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    summary: str = Field(default="", max_length=10000)
    team_id: str | None = None
    owner: str | None = Field(default=None, max_length=320)


class InitiativeUpdate(BaseModel):
    summary: str | None = Field(default=None, max_length=10000)
    status: str | None = Field(default=None, pattern="^(Proposed|Active|Paused|Completed|Cancelled)$")
    team_id: str | None = None
    owner: str | None = Field(default=None, max_length=320)


class DependencyCreate(BaseModel):
    source_initiative_id: str
    target_initiative_id: str
    description: str = Field(default="", max_length=4000)
    owner: str = Field(default="", max_length=320)
    status: str = Field(default="Proposed", pattern="^(Proposed|Active|At Risk|Blocked|Delivered|Cancelled)$")
    due_date: date | None = None


class DependencyUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=4000)
    owner: str | None = Field(default=None, max_length=320)
    status: str | None = Field(default=None, pattern="^(Proposed|Active|At Risk|Blocked|Delivered|Cancelled)$")
    due_date: date | None = None


class DecisionCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    scope: str = Field(min_length=2, max_length=240)
    decision: str = Field(min_length=2, max_length=4000)
    rationale: str = Field(default="", max_length=4000)
    initiative_id: str | None = None
    evidence_id: str | None = None
    status: str = Field(default="Proposed", pattern="^(Proposed|Accepted|Superseded)$")
    owner: str = Field(default="", max_length=320)


class DecisionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    scope: str | None = Field(default=None, min_length=2, max_length=240)
    decision: str | None = Field(default=None, min_length=2, max_length=4000)
    rationale: str | None = Field(default=None, max_length=4000)
    initiative_id: str | None = None
    evidence_id: str | None = Field(default=None, max_length=320)
    status: str | None = Field(default=None, pattern="^(Proposed|Accepted|Superseded)$")
    owner: str | None = Field(default=None, max_length=320)


class MonitoringScheduleUpdate(BaseModel):
    enabled: bool = False
    interval_minutes: int = Field(default=60, ge=15, le=10080)


class StakeholderRouteCreate(BaseModel):
    team_name: str = Field(min_length=2, max_length=160)
    recipient: str = Field(min_length=2, max_length=320)


class PublicJiraSyncRequest(BaseModel):
    project_key: str = Field(default="KAFKA", min_length=2, max_length=15,
                             pattern=r"^[A-Z][A-Z0-9]{1,14}$")
    max_results: int = Field(default=5, ge=1, le=20)


def set_session(response: Response, user: User) -> None:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=12)
    jti = str(uuid4())
    token = jwt.encode({"sub": user.id, "org": user.organization_id, "jti": jti, "iat": now, "exp": expires_at}, JWT_SECRET, algorithm="HS256")
    csrf = secrets.token_urlsafe(32)
    with Session() as db:
        db.add(AuthSession(jti=jti, user_id=user.id, organization_id=user.organization_id, expires_at=expires_at))
        db.commit()
    response.set_cookie("dw_session", token, httponly=True, secure=COOKIE_SECURE, samesite="strict", max_age=43200, path="/")
    response.set_cookie("dw_csrf", csrf, httponly=False, secure=COOKIE_SECURE, samesite="strict", max_age=43200, path="/")


def current_user(request: Request) -> User:
    token = request.cookies.get("dw_session")
    if not token:
        raise HTTPException(401, "Sign in required")
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id, organization_id, jti = claims["sub"], claims["org"], claims["jti"]
    except (jwt.InvalidTokenError, KeyError, TypeError):
        raise HTTPException(401, "Session is invalid or expired") from None
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf_cookie = request.cookies.get("dw_csrf", "")
        csrf_header = request.headers.get("X-CSRF-Token", "")
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(403, "CSRF validation failed")
    with Session() as db:
        user = db.get(User, user_id)
        session = db.scalar(select(AuthSession).where(AuthSession.jti == jti, AuthSession.user_id == user_id,
                                                      AuthSession.organization_id == organization_id, AuthSession.revoked_at.is_(None),
                                                      AuthSession.expires_at > datetime.now(timezone.utc)))
        if not user or user.organization_id != organization_id or not session:
            raise HTTPException(401, "Session is invalid or expired")
        return user


def require_workspace_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403, "Workspace administrator access is required")


@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterRequest, response: Response):
    with Session() as db:
        email = str(payload.email).lower()
        if db.scalar(select(User.id).where(User.email == email)):
            raise HTTPException(409, "An account with this email already exists")
        organization = Organization(name=payload.organization.strip())
        db.add(organization)
        db.flush()
        user = User(organization_id=organization.id, email=email, password_hash=password_hash.hash(payload.password), role="admin")
        db.add(user)
        db.commit()
        set_session(response, user)
        return {"id": user.id, "email": user.email, "role": user.role, "organization": organization.name}


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response):
    with Session() as db:
        user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
        if not user or not password_hash.verify(payload.password, user.password_hash):
            raise HTTPException(401, "Invalid email or password")
        set_session(response, user)
        organization = db.get(Organization, user.organization_id)
        return {"id": user.id, "email": user.email, "role": user.role, "organization": organization.name if organization else ""}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, user: Annotated[User, Depends(current_user)]):
    token = jwt.decode(request.cookies.get("dw_session", ""), JWT_SECRET, algorithms=["HS256"])
    with Session() as db:
        session = db.scalar(select(AuthSession).where(AuthSession.jti == token["jti"], AuthSession.user_id == user.id))
        if session:
            session.revoked_at = datetime.now(timezone.utc)
            db.commit()
    response.delete_cookie("dw_session", path="/")
    response.delete_cookie("dw_csrf", path="/")
    return {"logged_out": True}


@app.get("/api/auth/me")
def who_am_i(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        organization = db.get(Organization, user.organization_id)
        return {"id": user.id, "email": user.email, "role": user.role, "organization": organization.name if organization else ""}


@app.get("/api/teams")
def list_teams(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        return [{"id": t.id, "name": t.name, "description": t.description} for t in db.scalars(select(Team).where(Team.organization_id == user.organization_id).order_by(Team.name))]


@app.post("/api/teams", status_code=201)
def create_team(payload: TeamCreate, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        name = payload.name.strip()
        if db.scalar(select(Team.id).where(Team.organization_id == user.organization_id, Team.name == name)):
            raise HTTPException(409, "Team already exists")
        team = Team(organization_id=user.organization_id, name=name, description=payload.description.strip())
        db.add(team)
        db.commit()
        return {"id": team.id, "name": team.name, "description": team.description}


@app.get("/api/initiatives")
def list_initiatives(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        rows = db.execute(select(Initiative, Team.name).outerjoin(Team, Team.id == Initiative.team_id).where(Initiative.organization_id == user.organization_id).order_by(Initiative.name))
        return [{"id": initiative.id, "name": initiative.name, "summary": initiative.summary, "status": initiative.status,
                 "owner": initiative.owner, "team_id": initiative.team_id, "team": team_name or "Unassigned"}
                for initiative, team_name in rows]


@app.post("/api/initiatives", status_code=201)
def create_initiative(payload: InitiativeCreate, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        if db.scalar(select(Initiative.id).where(Initiative.organization_id == user.organization_id, Initiative.name == payload.name.strip())):
            raise HTTPException(409, "Initiative already exists")
        if payload.team_id and not db.scalar(select(Team.id).where(Team.id == payload.team_id, Team.organization_id == user.organization_id)):
            raise HTTPException(422, "Team is not part of this organization")
        initiative = Initiative(organization_id=user.organization_id, team_id=payload.team_id, name=payload.name.strip(),
                                summary=payload.summary.strip(), owner=str(payload.owner or ""))
        db.add(initiative)
        db.commit()
        return {"id": initiative.id, "name": initiative.name, "summary": initiative.summary, "status": initiative.status,
                "owner": initiative.owner, "team_id": initiative.team_id}


@app.patch("/api/initiatives/{initiative_id}")
def update_initiative(initiative_id: str, payload: InitiativeUpdate, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        initiative = db.scalar(select(Initiative).where(Initiative.id == initiative_id, Initiative.organization_id == user.organization_id))
        if not initiative:
            raise HTTPException(404, "Initiative not found")
        changes = payload.model_dump(exclude_unset=True)
        if changes.get("team_id") and not db.scalar(select(Team.id).where(Team.id == changes["team_id"], Team.organization_id == user.organization_id)):
            raise HTTPException(422, "Team is not part of this organization")
        for field, value in changes.items():
            setattr(initiative, field, str(value) if field == "owner" and value is not None else value)
        db.commit()
        return {"id": initiative.id, "name": initiative.name, "summary": initiative.summary, "status": initiative.status,
                "owner": initiative.owner, "team_id": initiative.team_id}


def dependency_view(db, dependency: InitiativeDependency) -> dict[str, Any]:
    source = db.get(Initiative, dependency.source_initiative_id)
    target = db.get(Initiative, dependency.target_initiative_id)
    return {"id": dependency.id, "source_initiative_id": dependency.source_initiative_id,
            "source_initiative": source.name if source else "Unknown", "target_initiative_id": dependency.target_initiative_id,
            "target_initiative": target.name if target else "Unknown", "description": dependency.description,
            "owner": dependency.owner, "status": dependency.status,
            "due_date": dependency.due_date.isoformat() if dependency.due_date else None}


def close_generated_finding(db, organization_id: str, title: str, actor: str, reason: str) -> None:
    finding = db.scalar(select(Finding).where(Finding.organization_id == organization_id, Finding.title == title))
    if not finding or finding.status in {"Resolved", "Dismissed"}:
        return
    finding.status = "Resolved"
    for notification in db.scalars(select(Notification).where(
            Notification.organization_id == organization_id, Notification.finding_id == finding.id,
            Notification.status == "Unread")):
        notification.status = "Acknowledged"
        notification.response = reason
    db.add(AuditEvent(organization_id=organization_id, finding_id=finding.id, actor=actor, action=reason))


@app.get("/api/dependencies")
def list_dependencies(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        rows = db.scalars(select(InitiativeDependency).where(InitiativeDependency.organization_id == user.organization_id)
                          .order_by(InitiativeDependency.created_at.desc()))
        return [dependency_view(db, row) for row in rows]


@app.post("/api/dependencies", status_code=201)
def create_dependency(payload: DependencyCreate, user: Annotated[User, Depends(current_user)]):
    if payload.source_initiative_id == payload.target_initiative_id:
        raise HTTPException(422, "An initiative cannot depend on itself")
    with Session() as db:
        initiative_ids = set(db.scalars(select(Initiative.id).where(
            Initiative.organization_id == user.organization_id,
            Initiative.id.in_([payload.source_initiative_id, payload.target_initiative_id]))))
        if initiative_ids != {payload.source_initiative_id, payload.target_initiative_id}:
            raise HTTPException(422, "Both initiatives must belong to this organization")
        if db.scalar(select(InitiativeDependency.id).where(
                InitiativeDependency.organization_id == user.organization_id,
                InitiativeDependency.source_initiative_id == payload.source_initiative_id,
                InitiativeDependency.target_initiative_id == payload.target_initiative_id)):
            raise HTTPException(409, "This dependency already exists")
        dependency = InitiativeDependency(organization_id=user.organization_id, **payload.model_dump())
        db.add(dependency)
        db.flush()
        db.add(AuditEvent(organization_id=user.organization_id, finding_id=f"dependency:{dependency.id}",
                          actor=user.email, action="dependency_created"))
        db.commit()
        return dependency_view(db, dependency)


@app.patch("/api/dependencies/{dependency_id}")
def update_dependency(dependency_id: str, payload: DependencyUpdate, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        dependency = db.scalar(select(InitiativeDependency).where(
            InitiativeDependency.id == dependency_id, InitiativeDependency.organization_id == user.organization_id))
        if not dependency:
            raise HTTPException(404, "Dependency not found")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(dependency, field, value)
        is_risky = dependency.status in {"At Risk", "Blocked"} or (
            dependency.due_date is not None and dependency.due_date < date.today()
            and dependency.status not in {"Delivered", "Cancelled"})
        if not is_risky:
            source = db.get(Initiative, dependency.source_initiative_id)
            target = db.get(Initiative, dependency.target_initiative_id)
            if source and target:
                close_generated_finding(db, user.organization_id,
                    f"Dependency at risk: {source.name} relies on {target.name}", user.email, "dependency_mitigated")
        db.add(AuditEvent(organization_id=user.organization_id, finding_id=f"dependency:{dependency.id}",
                          actor=user.email, action="dependency_updated"))
        db.commit()
        return dependency_view(db, dependency)


@app.delete("/api/dependencies/{dependency_id}", status_code=204)
def delete_dependency(dependency_id: str, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        dependency = db.scalar(select(InitiativeDependency).where(
            InitiativeDependency.id == dependency_id, InitiativeDependency.organization_id == user.organization_id))
        if not dependency:
            raise HTTPException(404, "Dependency not found")
        source = db.get(Initiative, dependency.source_initiative_id)
        target = db.get(Initiative, dependency.target_initiative_id)
        if source and target:
            close_generated_finding(db, user.organization_id,
                f"Dependency at risk: {source.name} relies on {target.name}", user.email, "dependency_removed")
        db.add(AuditEvent(organization_id=user.organization_id, finding_id=f"dependency:{dependency.id}",
                          actor=user.email, action="dependency_deleted"))
        db.delete(dependency)
        db.commit()


def decision_view(db, decision: DecisionRecord) -> dict[str, Any]:
    initiative = db.get(Initiative, decision.initiative_id) if decision.initiative_id else None
    evidence = db.get(Evidence, decision.evidence_id) if decision.evidence_id else None
    return {"id": decision.id, "title": decision.title, "scope": decision.scope, "decision": decision.decision,
            "rationale": decision.rationale, "status": decision.status, "owner": decision.owner,
            "initiative_id": decision.initiative_id, "initiative": initiative.name if initiative else "Unassigned",
            "evidence_id": decision.evidence_id, "evidence_title": evidence.title if evidence else ""}


def validate_decision_links(db, organization_id: str, initiative_id: str | None, evidence_id: str | None) -> None:
    if initiative_id and not db.scalar(select(Initiative.id).where(
            Initiative.id == initiative_id, Initiative.organization_id == organization_id)):
        raise HTTPException(422, "Initiative is not part of this organization")
    if evidence_id and not db.scalar(select(Evidence.id).where(
            Evidence.id == evidence_id, Evidence.organization_id == organization_id)):
        raise HTTPException(422, "Evidence is not part of this organization")


def resolve_decision_conflict_if_clear(db, organization_id: str, scope: str, actor: str) -> None:
    accepted = list(db.scalars(select(DecisionRecord).where(
        DecisionRecord.organization_id == organization_id, DecisionRecord.status == "Accepted")))
    choices = {item.decision.casefold().strip() for item in accepted
               if item.scope.casefold().strip() == scope.casefold().strip()}
    if len(choices) < 2:
        close_generated_finding(db, organization_id, f"Conflicting accepted decisions: {scope}",
                                actor, "decision_conflict_resolved")


@app.get("/api/decisions")
def list_decisions(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        rows = db.scalars(select(DecisionRecord).where(DecisionRecord.organization_id == user.organization_id)
                          .order_by(DecisionRecord.created_at.desc()))
        return [decision_view(db, row) for row in rows]


@app.post("/api/decisions", status_code=201)
def create_decision(payload: DecisionCreate, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        validate_decision_links(db, user.organization_id, payload.initiative_id, payload.evidence_id)
        decision = DecisionRecord(organization_id=user.organization_id, **payload.model_dump())
        db.add(decision)
        db.flush()
        db.add(AuditEvent(organization_id=user.organization_id, finding_id=f"decision:{decision.id}",
                          actor=user.email, action="decision_created"))
        db.commit()
        return decision_view(db, decision)


@app.patch("/api/decisions/{decision_id}")
def update_decision(decision_id: str, payload: DecisionUpdate, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        decision = db.scalar(select(DecisionRecord).where(
            DecisionRecord.id == decision_id, DecisionRecord.organization_id == user.organization_id))
        if not decision:
            raise HTTPException(404, "Decision not found")
        changes = payload.model_dump(exclude_unset=True)
        original_scope = decision.scope
        validate_decision_links(db, user.organization_id, changes.get("initiative_id", decision.initiative_id),
                                changes.get("evidence_id", decision.evidence_id))
        for field, value in changes.items():
            setattr(decision, field, value)
        db.flush()
        resolve_decision_conflict_if_clear(db, user.organization_id, original_scope, user.email)
        if decision.scope != original_scope:
            resolve_decision_conflict_if_clear(db, user.organization_id, decision.scope, user.email)
        db.add(AuditEvent(organization_id=user.organization_id, finding_id=f"decision:{decision.id}",
                          actor=user.email, action="decision_updated"))
        db.commit()
        return decision_view(db, decision)


@app.delete("/api/decisions/{decision_id}", status_code=204)
def delete_decision(decision_id: str, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        decision = db.scalar(select(DecisionRecord).where(
            DecisionRecord.id == decision_id, DecisionRecord.organization_id == user.organization_id))
        if not decision:
            raise HTTPException(404, "Decision not found")
        scope = decision.scope
        db.add(AuditEvent(organization_id=user.organization_id, finding_id=f"decision:{decision.id}",
                          actor=user.email, action="decision_deleted"))
        db.delete(decision)
        db.flush()
        resolve_decision_conflict_if_clear(db, user.organization_id, scope, user.email)
        db.commit()

TEAMS = ["Platform Engineering", "Customer Experience", "Payments", "Data & Analytics", "Security Engineering"]
INITIATIVES = [
    "Northstar Notify", "Messaging Foundation", "Customer Hub", "Payments Modernisation",
    "Unified Identity", "Customer Document Vault", "Event Data Platform", "Service Catalogue",
]
DEMO_EVIDENCE = [
    ("Notification preferences PRD", "prd", "Customer Experience", "Northstar Notify plans a customer notification service with channel preferences, delivery status and reusable templates. Target delivery Q2."),
    ("Messaging platform proposal", "architecture", "Platform Engineering", "Messaging Foundation proposes a shared notification API with channel preferences and reusable templates. Target delivery Q2. Reuse is encouraged."),
    ("API planning meeting transcript", "transcript", "Platform Engineering", "Platform Engineering confirmed the customer messaging API for Friday. The team now expects extra authentication work and says delivery may move to next Wednesday. No revised date was approved."),
    ("Customer Hub dependency ticket", "ticket", "Customer Experience", "Customer Hub depends on the Platform customer messaging API for Friday to complete its launch. Owner: CX delivery lead."),
    ("Customer Document Vault PRD", "prd", "Customer Experience", "Customer Document Vault stores personal identity documents and exposes them to customers. The requirements are approved. Security review and retention approval are still outstanding."),
    ("Identity architecture decision", "decision", "Security Engineering", "Decision: all customer-facing APIs use the central OAuth2 identity gateway. Owner: Architecture Council. Status: confirmed."),
    ("Vault implementation design", "architecture", "Payments", "Customer Document Vault service will implement local API keys and retain uploaded identity documents indefinitely. Existing decision recommends central OAuth2 gateway."),
    ("Customer Hub capability inventory", "document", "Customer Experience", "Customer Hub proposes a customer profile lookup endpoint. Unified Identity already provides a profile lookup API used by Payments and Data & Analytics."),
    ("Payments event design", "architecture", "Payments", "Payments Modernisation publishes payment events to the Event Data Platform; Data & Analytics consumes the shared event contract."),
]


def as_finding(f: Finding) -> dict[str, Any]:
    return {"id": f.id, "type": f.type, "title": f.title, "description": f.description, "severity": f.severity,
            "confidence": f.confidence, "status": f.status, "fingerprint": f.fingerprint,
            "teams": f.teams, "initiatives": f.initiatives,
            "evidence_ids": f.evidence_ids, "impact": f.impact, "actions": f.actions, "owner": f.owner,
            "created_at": f.created_at.isoformat(), "updated_at": f.updated_at.isoformat()}


def evidence_rows(db, organization_id: str) -> list[Evidence]:
    return list(db.scalars(select(Evidence).where(Evidence.organization_id == organization_id).order_by(Evidence.created_at.desc())))


FindingCandidate = tuple[str, str, str, str, float, list[str], list[str], list[str], str, list[str]]


def fingerprint_hash(value: dict[str, Any]) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def finding_identity_fingerprint(
    finding_type: str, affected_teams: list[str] | None, initiative_names: list[str] | None,
) -> str:
    def normalized(values: list[str] | None) -> list[str]:
        return sorted({str(value).strip().casefold() for value in (values or []) if str(value).strip()})

    return fingerprint_hash({
        "type": finding_type,
        "teams": normalized(affected_teams),
        "initiatives": normalized(initiative_names),
    })


def candidate_identity_fingerprint(candidate: FindingCandidate) -> str:
    typ, _, _, _, _, affected_teams, initiative_names, _, _, _ = candidate
    return finding_identity_fingerprint(typ, affected_teams, initiative_names)


def candidate_evidence_state_hash(
    candidate: FindingCandidate, evidence_by_id: dict[str, Evidence],
) -> str:
    _, _, _, _, _, _, _, evidence_ids, impact, actions = candidate
    evidence_state = []
    for evidence_id in sorted(set(evidence_ids)):
        source = evidence_by_id.get(evidence_id)
        evidence_state.append({
            "id": evidence_id,
            "title": source.title if source else "",
            "team": source.team if source else "",
            "initiative_id": source.initiative_id if source else None,
            "content_hash": hashlib.sha256(source.content.encode("utf-8")).hexdigest() if source else "",
        })
    return fingerprint_hash({
        "rule_version": SCAN_RULE_VERSION,
        "evidence": evidence_state,
        "impact": impact,
        "actions": actions,
    })


def reopening_notification_response(feedback: AuditEvent | None) -> str:
    message = "Reopened after linked evidence or material impact/actions changed."
    if feedback is None:
        return message
    details = []
    if feedback.feedback_category:
        details.append(f"category: {feedback.feedback_category}")
    if feedback.reason and feedback.reason.strip():
        details.append(f"reason: {feedback.reason.strip()}")
    if not details:
        return f"{message} The previous dismissal had no recorded reason."
    return f"{message} Previous dismissal — {'; '.join(details)}."


def latest_dismissal_feedback(db, organization_id: str, finding_id: str,
                              evidence_state_hash: str | None = None) -> AuditEvent | None:
    query = select(AuditEvent).where(
        AuditEvent.organization_id == organization_id,
        AuditEvent.finding_id == finding_id,
        AuditEvent.action == "dismiss",
    )
    if evidence_state_hash is not None:
        query = query.where(AuditEvent.finding_fingerprint == evidence_state_hash)
    return db.scalar(query.order_by(AuditEvent.created_at.desc()).limit(1))


def set_dismissed_notification(db, organization_id: str, finding: Finding,
                               notification: Notification | None, response: str) -> None:
    if notification:
        notification.status = "Dismissed"
        notification.response = response
    else:
        db.add(Notification(organization_id=organization_id, finding_id=finding.id,
                            status="Dismissed", response=response))


def preserve_legacy_dismissal(db, organization_id: str, finding: Finding,
                              notification: Notification | None, evidence_state_hash: str) -> None:
    feedback = latest_dismissal_feedback(db, organization_id, finding.id)
    if feedback:
        feedback.finding_fingerprint = evidence_state_hash
    response = feedback.reason if feedback and feedback.reason else "Previously dismissed; no reason was recorded"
    set_dismissed_notification(db, organization_id, finding, notification, response)


def reopen_dismissed_finding(db, organization_id: str, finding: Finding,
                             notification: Notification | None, evidence_state_hash: str) -> None:
    feedback = latest_dismissal_feedback(db, organization_id, finding.id)
    response = reopening_notification_response(feedback)
    finding.status = "New"
    if notification:
        notification.status = "Unread"
        notification.response = response
    else:
        db.add(Notification(organization_id=organization_id, finding_id=finding.id,
                            status="Unread", response=response))
    db.add(AuditEvent(organization_id=organization_id, finding_id=finding.id,
                      actor="DriftWatch scanner", action="finding_reopened",
                      reason=feedback.reason if feedback else None,
                      feedback_category=feedback.feedback_category if feedback else None,
                      finding_fingerprint=evidence_state_hash))


def reconcile_dismissal_feedback(
    db,
    organization_id: str,
    finding: Finding,
    previous_evidence_state_hash: str | None,
    evidence_state_hash: str,
    was_legacy_state: bool,
    was_dismissed: bool,
    was_resolved: bool,
) -> None:
    if was_resolved:
        finding.status = "Resolved"
        return
    notification = db.scalar(select(Notification).where(
        Notification.organization_id == organization_id,
        Notification.finding_id == finding.id))

    if was_legacy_state:
        if was_dismissed:
            preserve_legacy_dismissal(db, organization_id, finding, notification, evidence_state_hash)
        return

    matching_feedback = latest_dismissal_feedback(db, organization_id, finding.id, evidence_state_hash)

    if matching_feedback:
        finding.status = "Dismissed"
        set_dismissed_notification(db, organization_id, finding, notification,
                                   matching_feedback.reason or "Previously dismissed for this unchanged signal")
    elif was_dismissed and previous_evidence_state_hash != evidence_state_hash:
        reopen_dismissed_finding(db, organization_id, finding, notification, evidence_state_hash)


def scan(db, organization_id: str) -> list[Finding]:
    docs = evidence_rows(db, organization_id)
    initiatives = list(db.scalars(select(Initiative).where(Initiative.organization_id == organization_id)))
    teams = {team.id: team.name for team in db.scalars(select(Team).where(Team.organization_id == organization_id))}
    stopwords = {"about", "after", "also", "and", "are", "for", "from", "have", "into", "its", "may", "not", "our", "that", "the", "their", "them", "then", "there", "this", "through", "with", "will", "would", "your", "team", "teams", "work", "using", "used", "use", "need", "needs", "plan", "plans", "proposed", "existing", "service", "system", "customer", "customers", "api", "platform", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}

    def tokens(value: str) -> Counter[str]:
        return Counter(token for token in re.findall(r"[a-z][a-z0-9-]{2,}", value.casefold()) if token not in stopwords)

    def similarity(left: str, right: str) -> float:
        a, b = tokens(left), tokens(right)
        common = set(a) & set(b)
        if not common:
            return 0.0
        numerator = sum(a[token] * b[token] for token in common)
        return numerator / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())))

    initiative_by_id = {initiative.id: initiative for initiative in initiatives}
    contexts: dict[str, dict[str, Any]] = {}
    for initiative in initiatives:
        contexts[initiative.id] = {"name": initiative.name, "team": teams.get(initiative.team_id or "", "Unassigned"),
                                    "body": initiative.name + " " + initiative.summary, "evidence": []}
    unmatched = []
    for doc in docs:
        linked = initiative_by_id.get(doc.initiative_id or "")
        if linked:
            contexts[linked.id]["body"] += " " + doc.title + " " + doc.content
            contexts[linked.id]["evidence"].append(doc)
            if contexts[linked.id]["team"] == "Unassigned" and doc.team != "Unassigned":
                contexts[linked.id]["team"] = doc.team
        else:
            matched = next((initiative for initiative in initiatives if initiative.name.casefold() in f"{doc.title} {doc.content}".casefold()), None)
            if matched:
                contexts[matched.id]["body"] += " " + doc.title + " " + doc.content
                contexts[matched.id]["evidence"].append(doc)
            else:
                unmatched.append(doc)
    for doc in unmatched:
        contexts[f"evidence:{doc.id}"] = {"name": doc.title, "team": doc.team, "body": doc.title + " " + doc.content, "evidence": [doc]}

    candidates: list[FindingCandidate] = []
    context_rows = list(contexts.values())
    for index, left in enumerate(context_rows):
        if not left["evidence"]:
            continue
        for right in context_rows[index + 1:]:
            if not right["evidence"] or left["team"] == right["team"] or left["team"] == "Unassigned" or right["team"] == "Unassigned":
                continue
            score = similarity(left["body"], right["body"])
            common = sorted(set(tokens(left["body"])) & set(tokens(right["body"])))
            if score < 0.20 or len(common) < 3:
                continue
            names = [left["name"], right["name"]]
            title = f"Potential shared capability: {names[0]} and {names[1]}"
            candidates.append(("overlap", title, f"These separately owned initiatives share terms and concepts including {', '.join(common[:6])} (text similarity {score:.0%}). This is a review lead, not a declaration of duplicate work.", "Medium", min(.95, .55 + score / 2), [left["team"], right["team"]], names, list({d.id for d in left["evidence"] + right["evidence"]}), "Uncoordinated implementation could duplicate capability or create inconsistent ownership.", ["Compare intended outcomes and scope", "Confirm with both initiative owners whether overlap is intentional"]))
            if score >= .30 and re.search(r"\b(reuse|reusable|shared capability|already provides|already built)\b", left["body"] + " " + right["body"], re.I):
                reuse_title = f"Capability reuse opportunity: {names[0]} and {names[1]}"
                candidates.append(("capability_reuse", reuse_title, f"Evidence indicates related cross-team work and explicit reuse language, with shared concepts including {', '.join(common[:5])}. Confirm whether the existing capability fits.", "Medium", min(.9, .58 + score / 3), [left["team"], right["team"]], names, list({d.id for d in left["evidence"] + right["evidence"]}), "A suitable existing capability may reduce duplicate implementation and ongoing ownership.", ["Compare the existing capability contract with the new requirement", "Ask both owners whether reuse or extension is appropriate"]))

    central_auth = re.compile(r"\b(?:central|shared)\s+(?:oauth2?|identity gateway|authentication|auth|sso)\b", re.I)
    local_auth = re.compile(r"\b(?:local|per-service|service-specific)\s+(?:api keys?|authentication|auth)\b", re.I)
    for left_index, left_doc in enumerate(docs):
        for right_doc in docs[left_index + 1:]:
            if not ((central_auth.search(left_doc.content) and local_auth.search(right_doc.content)) or
                    (local_auth.search(left_doc.content) and central_auth.search(right_doc.content))):
                continue
            shared = set(tokens(left_doc.content)) & set(tokens(right_doc.content))
            if not shared and left_doc.initiative_id != right_doc.initiative_id:
                continue
            names = list(dict.fromkeys([initiative_by_id[doc.initiative_id].name if doc.initiative_id in initiative_by_id else doc.title
                                        for doc in (left_doc, right_doc)]))
            title = f"Architecture divergence: authentication approach for {names[0]}"
            candidates.append(("architecture", title, "Related source evidence describes a central/shared identity approach and a local/per-service credential approach. Confirm whether these choices apply to the same system and reconcile them with the current decision.", "High", .72, list(dict.fromkeys([left_doc.team, right_doc.team])), names, [left_doc.id, right_doc.id], "Inconsistent authentication patterns can increase integration complexity and create uneven ownership.", ["Confirm the system and scope each document describes", "Review the accepted architecture decision with the service owners"]))

    drift_markers = re.compile(r"\b(may slip|might slip|may move|might move|at risk|delayed|delay(?:ed)?|slip(?:ped)?|no longer|pushed back|will not meet|won't meet|changed from)\b", re.I)
    commitment_markers = re.compile(r"\b(committed|commitment|promised|deadline|due|target date|deliver by|delivery by|expected by|launch by|confirmed)\b", re.I)
    for doc in docs:
        sentences = re.split(r"(?<=[.!?])\s+", doc.content)
        risky = [sentence.strip() for sentence in sentences if drift_markers.search(sentence)]
        if not risky:
            continue
        matching = [candidate for candidate in docs if candidate.id != doc.id and (commitment_markers.search(candidate.content) or re.search(r"\b(?:by|for)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}(?:st|nd|rd|th)?(?:\s+[a-z]+)?)\b", candidate.content, re.I))
                    and (candidate.initiative_id == doc.initiative_id if doc.initiative_id else similarity(doc.content, candidate.content) >= .08)]
        evidence = [doc, *matching[:3]]
        names = [initiative_by_id[doc.initiative_id].name] if doc.initiative_id in initiative_by_id else [doc.title]
        teams_affected = list(dict.fromkeys([doc.team, *(other.team for other in matching[:3])]))
        title = f"Possible commitment change: {names[0]}"
        candidates.append(("commitment_drift", title, f"Source language suggests a delivery change: ‘{risky[0][:260]}’. The change is not treated as confirmed; compare it with the original commitment and ask the owner to verify.", "High", .78 if matching else .61, teams_affected, names, [d.id for d in evidence], "Dependent work may be planned against a date that is no longer achievable.", ["Confirm the current commitment and date with its owner", "Review dependent initiatives before changing any source-of-truth system"]))

    sensitive = re.compile(r"\b(personal data|personal information|identity documents?|payment cards?|cardholder|health records?|sensitive data|customer credentials)\b", re.I)
    security_review = re.compile(r"\b(security review (?:complete|approved|signed off)|security approved|approved by security|threat model approved)\b", re.I)
    for context in context_rows:
        body = context["body"]
        if not context["evidence"] or not sensitive.search(body) or security_review.search(body):
            continue
        title = f"Security review needed: {context['name']}"
        candidates.append(("security_governance", title, f"Evidence for {context['name']} references sensitive information but no completed security approval was found in the linked material. This is a gap signal, not a security determination.", "High", .73, [context["team"]], [context["name"]], [d.id for d in context["evidence"]], "Sensitive information may be handled before required controls and ownership are agreed.", ["Request a formal review from the security owner", "Record retention, access and data-handling decisions"]))

    accepted_decisions = list(db.scalars(select(DecisionRecord).where(
        DecisionRecord.organization_id == organization_id, DecisionRecord.status == "Accepted")))
    decisions_by_scope: dict[str, list[DecisionRecord]] = {}
    for decision in accepted_decisions:
        decisions_by_scope.setdefault(decision.scope.casefold().strip(), []).append(decision)
    for scope, scoped_decisions in decisions_by_scope.items():
        distinct_choices = {decision.decision.casefold().strip() for decision in scoped_decisions}
        if len(distinct_choices) < 2:
            continue
        initiatives_in_scope = [initiative_by_id[d.initiative_id] for d in scoped_decisions
                                if d.initiative_id in initiative_by_id]
        names = list(dict.fromkeys(i.name for i in initiatives_in_scope))
        title = f"Conflicting accepted decisions: {scoped_decisions[0].scope}"
        evidence_ids = list(dict.fromkeys(d.evidence_id for d in scoped_decisions if d.evidence_id))
        team_names = list(dict.fromkeys(teams.get(i.team_id or "", "Unassigned") for i in initiatives_in_scope))
        candidates.append(("decision_conflict", title,
                           "More than one accepted decision is recorded for the same scope. Confirm which choice is current and supersede the outdated record.",
                           "High", .88, team_names or ["Unassigned"], names or [scoped_decisions[0].scope], evidence_ids,
                           "Teams may implement against contradictory sources of truth.",
                           ["Confirm the current decision with its owner", "Mark the superseded record and notify affected teams"]))

    for dependency in db.scalars(select(InitiativeDependency).where(
            InitiativeDependency.organization_id == organization_id)):
        is_risky = dependency.status in {"At Risk", "Blocked"} or (
            dependency.due_date is not None and dependency.due_date < date.today()
            and dependency.status not in {"Delivered", "Cancelled"})
        if not is_risky:
            continue
        source = initiative_by_id.get(dependency.source_initiative_id)
        target = initiative_by_id.get(dependency.target_initiative_id)
        if not source or not target:
            continue
        evidence_ids = list(db.scalars(select(Evidence.id).where(
            Evidence.organization_id == organization_id,
            Evidence.initiative_id.in_([source.id, target.id]))))
        title = f"Dependency at risk: {source.name} relies on {target.name}"
        due_text = f" Due date: {dependency.due_date.isoformat()}." if dependency.due_date else ""
        candidates.append(("dependency_risk", title,
                           f"{source.name} depends on {target.name}. Current status: {dependency.status}. {dependency.description}{due_text}",
                           "High" if dependency.status == "Blocked" else "Medium", .9,
                           list(dict.fromkeys([teams.get(source.team_id or "", "Unassigned"),
                                               teams.get(target.team_id or "", "Unassigned")])),
                           [source.name, target.name], evidence_ids,
                           "A downstream initiative may miss its plan if the upstream capability is not delivered.",
                           ["Confirm the delivery plan with the dependency owner", "Review downstream milestones and agree a mitigation"]))

    existing_findings = list(db.scalars(select(Finding).where(Finding.organization_id == organization_id)))
    existing_by_identity: dict[str, Finding] = {}
    existing_by_title: dict[str, Finding] = {}
    for existing_finding in existing_findings:
        identity = existing_finding.identity_fingerprint or finding_identity_fingerprint(
            existing_finding.type, existing_finding.teams, existing_finding.initiatives)
        existing_by_identity.setdefault(identity, existing_finding)
        existing_by_title.setdefault(existing_finding.title, existing_finding)
    evidence_by_id = {doc.id: doc for doc in docs}
    result = []
    matched_finding_ids: set[str] = set()
    for candidate in candidates:
        typ, title, description, severity, confidence, affected_teams, initiative_names, eids, impact, actions = candidate
        identity_fingerprint = candidate_identity_fingerprint(candidate)
        evidence_state_hash = candidate_evidence_state_hash(candidate, evidence_by_id)
        f = existing_by_identity.get(identity_fingerprint)
        if f and f.id in matched_finding_ids:
            f = None
        if f is None:
            f = existing_by_title.get(title)
            if f and f.id in matched_finding_ids:
                f = None
        if f is None:
            f = Finding(organization_id=organization_id, type=typ, title=title, description=description, severity=severity, confidence=confidence,
                        teams=affected_teams, initiatives=initiative_names, evidence_ids=eids, impact=impact,
                        actions=actions, fingerprint=evidence_state_hash,
                        identity_fingerprint=identity_fingerprint,
                        evidence_state_hash=evidence_state_hash)
            db.add(f)
            db.flush()
            db.add(Notification(organization_id=organization_id, finding_id=f.id))
        else:
            previous_evidence_state_hash = f.evidence_state_hash
            was_legacy_state = f.identity_fingerprint is None or f.evidence_state_hash is None
            was_dismissed = f.status == "Dismissed"
            was_resolved = f.status == "Resolved"
            f.type = typ
            f.title = title
            f.description = description
            f.severity = severity
            f.confidence = confidence
            f.teams = affected_teams
            f.initiatives = initiative_names
            f.evidence_ids = eids
            f.impact = impact
            f.actions = actions
            f.identity_fingerprint = identity_fingerprint
            f.evidence_state_hash = evidence_state_hash
            # Keep the existing API/MCP fingerprint field as a compatibility alias for evidence state.
            f.fingerprint = evidence_state_hash
            f.updated_at = datetime.now(timezone.utc)
            reconcile_dismissal_feedback(
                db, organization_id, f, previous_evidence_state_hash, evidence_state_hash,
                was_legacy_state, was_dismissed, was_resolved,
            )
        matched_finding_ids.add(f.id)
        result.append(f)
    db.commit()
    return result


def monitoring_run_view(run: MonitoringRun) -> dict[str, Any]:
    return {"id": run.id, "trigger": run.trigger, "status": run.status,
            "started_at": run.started_at.isoformat(),
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "findings_count": run.findings_count, "suppressed_count": run.suppressed_count,
            "routed_count": run.routed_count,
            "unrouted_count": run.unrouted_count, "error": run.error}


def run_monitoring_cycle(organization_id: str, trigger: str = "manual") -> dict[str, Any]:
    """Scan one organization, route matching findings in-app, and retain an execution record."""
    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    with Session() as db:
        run = MonitoringRun(organization_id=organization_id, trigger=trigger, status="running", started_at=started_at)
        db.add(run)
        db.commit()
        run_id = run.id
        try:
            if not evidence_rows(db, organization_id):
                run.status = "skipped"
                run.error = "No evidence is available in this organization."
                run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
                return monitoring_run_view(run) | {"routed": []}

            findings = scan(db, organization_id)
            rules = list(db.scalars(select(StakeholderRoute).where(
                StakeholderRoute.organization_id == organization_id, StakeholderRoute.enabled.is_(True))))
            rules_by_team: dict[str, list[StakeholderRoute]] = {}
            for rule in rules:
                rules_by_team.setdefault(rule.team_name.casefold(), []).append(rule)

            routed: list[dict[str, Any]] = []
            unrouted_count = 0
            for finding in findings:
                if finding.status in {"Resolved", "Dismissed"}:
                    continue
                matching_rules = {rule.id: rule for team in finding.teams
                                  for rule in rules_by_team.get(team.casefold(), [])}
                recipients = {rule.recipient.casefold(): rule.recipient for rule in matching_rules.values()}
                if not recipients:
                    unrouted_count += 1
                    continue

                routed_to = []
                for recipient in recipients.values():
                    routed_to.append(recipient)
                    existing = db.scalar(select(RoutedNotification.id).where(
                        RoutedNotification.organization_id == organization_id,
                        RoutedNotification.finding_id == finding.id,
                        RoutedNotification.recipient.ilike(recipient)))
                    if existing:
                        continue
                    db.add(RoutedNotification(organization_id=organization_id, finding_id=finding.id,
                                              recipient=recipient, monitoring_run_id=run_id))
                    db.add(AuditEvent(organization_id=organization_id, finding_id=finding.id,
                                      actor="DriftWatch monitoring", action=f"auto_routed:{recipient}"))
                    run.routed_count += 1
                if not finding.owner and len(routed_to) == 1:
                    finding.owner = routed_to[0]
                routed.append({"finding_id": finding.id, "title": finding.title,
                               "teams": finding.teams, "recipients": routed_to})

            run.findings_count = len(findings)
            run.suppressed_count = sum(finding.status == "Dismissed" for finding in findings)
            run.unrouted_count = unrouted_count
            run.status = "completed"
            run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
            return monitoring_run_view(run) | {"routed": routed}
        except Exception:
            logging.exception("Monitoring cycle failed for organization %s", organization_id)
            db.rollback()
            failed_run = db.get(MonitoringRun, run_id)
            if failed_run:
                failed_run.status = "failed"
                failed_run.error = "Monitoring failed. Check the service log for details."
                failed_run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
                return monitoring_run_view(failed_run) | {"routed": []}
            raise


def run_due_monitoring_schedules(now: datetime | None = None) -> list[dict[str, Any]]:
    """Claim due organization schedules and execute each once; safe for multiple worker processes."""
    current_time = now or datetime.now(timezone.utc).replace(tzinfo=None)
    if current_time.tzinfo is not None:
        current_time = current_time.astimezone(timezone.utc).replace(tzinfo=None)
    claimed: list[str] = []
    with Session() as db:
        due_schedules = list(db.scalars(select(MonitoringSchedule).where(
            MonitoringSchedule.enabled.is_(True), MonitoringSchedule.next_run_at.is_not(None),
            MonitoringSchedule.next_run_at <= current_time)))
        for schedule in due_schedules:
            expected_next_run = schedule.next_run_at
            result = db.execute(update(MonitoringSchedule).where(
                MonitoringSchedule.id == schedule.id,
                MonitoringSchedule.enabled.is_(True),
                MonitoringSchedule.next_run_at == expected_next_run).values(
                    last_run_at=current_time,
                    next_run_at=current_time + timedelta(minutes=schedule.interval_minutes),
                    updated_at=current_time))
            if result.rowcount == 1:
                claimed.append(schedule.organization_id)
        db.commit()
    return [run_monitoring_cycle(organization_id, "scheduled") for organization_id in claimed]


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "DriftWatch"}


@app.get("/api/summary")
def summary(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        fs = list(db.scalars(select(Finding).where(Finding.organization_id == user.organization_id)))
        teams = list(db.scalars(select(Team).where(Team.organization_id == user.organization_id).order_by(Team.name)))
        initiatives = list(db.scalars(select(Initiative).where(Initiative.organization_id == user.organization_id)))
        dependencies = list(db.scalars(select(InitiativeDependency).where(
            InitiativeDependency.organization_id == user.organization_id)))
        organization = db.get(Organization, user.organization_id)
        active = [f for f in fs if f.status not in ("Resolved", "Dismissed")]
        return {"organisation": organization.name if organization else "", "teams": [team.name for team in teams], "initiatives": [initiative.name for initiative in initiatives],
            "active_initiatives": sum(initiative.status == "Active" for initiative in initiatives), "open_findings": len(active),
                "high_risks": sum(f.severity in {"Critical", "High"} for f in active),
                "commitments_at_risk": sum(f.type == "commitment_drift" for f in active),
                "potential_overlaps": sum(f.type == "overlap" for f in active),
                "unresolved_dependencies": sum(dependency.status in {"At Risk", "Blocked"} or
                    (dependency.due_date is not None and dependency.due_date < date.today() and dependency.status not in {"Delivered", "Cancelled"})
                    for dependency in dependencies),
                "dependency_count": len(dependencies),
                "decision_conflicts": sum(f.type == "decision_conflict" for f in active),
                "engineering_smells": sum(f.type in {"architecture", "capability_reuse"} for f in active),
                "security_reviews": sum(f.type == "security_governance" for f in active)}


@app.get("/api/findings")
def list_findings(user: Annotated[User, Depends(current_user)], status: str | None = None):
    with Session() as db:
        query = select(Finding).where(Finding.organization_id == user.organization_id).order_by(Finding.updated_at.desc())
        if status:
            query = query.where(Finding.status == status)
        return [as_finding(f) for f in db.scalars(query)]


@app.get("/api/findings/{finding_id}")
def get_finding(finding_id: str, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        f = db.scalar(select(Finding).where(Finding.id == finding_id, Finding.organization_id == user.organization_id))
        if not f:
            raise HTTPException(404, "Finding not found")
        row = as_finding(f)
        row["evidence"] = [{"id": e.id, "title": e.title, "kind": e.kind, "team": e.team, "content": e.content}
                           for eid in f.evidence_ids if (e := db.get(Evidence, eid))]
        return row


class FindingAction(BaseModel):
    action: str = Field(pattern="^(acknowledge|investigate|resolve|dismiss|assign)$")
    owner: str | None = None
    reason: str | None = Field(default=None, max_length=1000)
    feedback_category: Literal[
        "false_positive", "stale_evidence", "duplicate", "expected_behavior", "evidence_quality", "other",
    ] = "other"


def validate_finding_action(payload: FindingAction) -> str | None:
    reason = (payload.reason or "").strip() if payload.action == "dismiss" else None
    if payload.action == "dismiss" and not reason:
        raise HTTPException(422, "A reason is required to dismiss a finding")
    if payload.action == "assign" and not (payload.owner or "").strip():
        raise HTTPException(422, "An owner is required")
    return reason


@app.post("/api/findings/{finding_id}/actions")
def finding_action(finding_id: str, payload: FindingAction, user: Annotated[User, Depends(current_user)]):
    status = {"acknowledge": "Acknowledged", "investigate": "Investigating", "resolve": "Resolved", "dismiss": "Dismissed", "assign": "Action required"}[payload.action]
    reason = validate_finding_action(payload)
    with Session() as db:
        f = db.scalar(select(Finding).where(Finding.id == finding_id, Finding.organization_id == user.organization_id))
        if not f:
            raise HTTPException(404, "Finding not found")
        f.status = status
        if payload.owner:
            f.owner = payload.owner
        if payload.action in {"acknowledge", "resolve", "dismiss"}:
            notification_status = "Acknowledged" if payload.action == "acknowledge" else "Dismissed"
            for notification in db.scalars(select(Notification).where(Notification.finding_id == f.id, Notification.organization_id == user.organization_id, Notification.status == "Unread")):
                notification.status = notification_status
                notification.response = reason or payload.action.capitalize()
        db.add(AuditEvent(
            organization_id=user.organization_id,
            finding_id=f.id,
            actor=user.email,
            action=payload.action,
            reason=reason,
            feedback_category=payload.feedback_category if payload.action == "dismiss" else None,
            finding_fingerprint=(f.evidence_state_hash or f.fingerprint) if payload.action == "dismiss" else None,
        ))
        db.commit()
        return as_finding(f)


@app.get("/api/evidence")
def list_evidence(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        return [{"id": e.id, "title": e.title, "kind": e.kind, "team": e.team, "initiative_id": e.initiative_id,
                 "source_url": e.source_url, "author": e.author, "content": e.content, "created_at": e.created_at.isoformat()}
                for e in evidence_rows(db, user.organization_id)]


@app.post("/api/demo/start")
def start_demo(response: Response):
    if ENVIRONMENT == "production":
        raise HTTPException(404, "The sample workspace is available in local development only")
    organization_id = str(uuid4())
    user_id = str(uuid4())
    email = f"demo-{user_id}@sample.driftwatch.invalid"
    demo_user = User(id=user_id, organization_id=organization_id, email=email,
                     password_hash=password_hash.hash(secrets.token_urlsafe(32)), role="demo")
    with Session() as db:
        db.add(Organization(id=organization_id, name="Northstar Demo"))
        db.add(demo_user)
        db.commit()
    set_session(response, demo_user)
    load_demo(demo_user)
    with Session() as db:
        scan(db, organization_id)
    return {"id": user_id, "email": email, "role": "demo", "organization": "Northstar Demo"}


@app.post("/api/demo/load")
def load_demo(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        teams_by_name = {team.name: team for team in db.scalars(select(Team).where(Team.organization_id == user.organization_id))}
        for name in TEAMS:
            if name not in teams_by_name:
                team = Team(organization_id=user.organization_id, name=name, is_demo=True)
                db.add(team)
                teams_by_name[name] = team
        db.flush()
        initiatives_by_name = {item.name: item for item in db.scalars(select(Initiative).where(Initiative.organization_id == user.organization_id))}
        initiative_owners = {"Northstar Notify":"Customer Experience", "Messaging Foundation":"Platform Engineering", "Customer Hub":"Customer Experience", "Payments Modernisation":"Payments", "Unified Identity":"Security Engineering", "Customer Document Vault":"Customer Experience", "Event Data Platform":"Data & Analytics", "Service Catalogue":"Platform Engineering"}
        for name in INITIATIVES:
            if name not in initiatives_by_name:
                initiative = Initiative(organization_id=user.organization_id, team_id=teams_by_name[initiative_owners[name]].id, name=name, summary=f"{name} initiative", is_demo=True)
                db.add(initiative)
                initiatives_by_name[name] = initiative
            elif initiatives_by_name[name].summary == f"{name} initiative":
                initiatives_by_name[name].is_demo = True
        db.flush()
        demo_titles = [record[0] for record in DEMO_EVIDENCE]
        existing_evidence = {item.title: item for item in db.scalars(select(Evidence).where(
            Evidence.organization_id == user.organization_id, Evidence.title.in_(demo_titles)))}
        for title, kind, team, content in DEMO_EVIDENCE:
            if title in existing_evidence:
                previous = existing_evidence[title]
                if previous.kind != "upload" and previous.content == content:
                    previous.is_demo = True
                continue
            linked_initiative = next((initiative for name, initiative in initiatives_by_name.items() if name.casefold() in f"{title} {content}".casefold()), None)
            db.add(Evidence(organization_id=user.organization_id, title=title, kind=kind, team=team,
                            initiative_id=linked_initiative.id if linked_initiative else None, content=content,
                            content_hash=hashlib.sha256(content.encode()).hexdigest(), is_demo=True))
        db.flush()
        if not db.scalar(select(InitiativeDependency.id).where(
                InitiativeDependency.organization_id == user.organization_id,
                InitiativeDependency.source_initiative_id == initiatives_by_name["Customer Hub"].id,
                InitiativeDependency.target_initiative_id == initiatives_by_name["Messaging Foundation"].id)):
            db.add(InitiativeDependency(organization_id=user.organization_id,
                source_initiative_id=initiatives_by_name["Customer Hub"].id,
                target_initiative_id=initiatives_by_name["Messaging Foundation"].id,
                description="Customer Hub launch depends on the shared messaging API; delivery timing needs confirmation.",
                owner="Platform Engineering", status="At Risk", is_demo=True))
        demo_decisions = [
            ("Customer Vault authentication", "Use the central OAuth2 identity gateway", "Security Engineering", "Identity architecture decision"),
            ("Customer Vault authentication", "Use local API keys for vault access", "Customer Experience", "Vault implementation design"),
        ]
        for scope, choice, team_name, evidence_title in demo_decisions:
            if not db.scalar(select(DecisionRecord.id).where(
                    DecisionRecord.organization_id == user.organization_id,
                    DecisionRecord.scope == scope, DecisionRecord.decision == choice)):
                evidence = db.scalar(select(Evidence).where(
                    Evidence.organization_id == user.organization_id, Evidence.title == evidence_title))
                db.add(DecisionRecord(organization_id=user.organization_id,
                    initiative_id=initiatives_by_name["Customer Document Vault"].id,
                    evidence_id=evidence.id if evidence else None, title=f"{scope}: {team_name}", scope=scope,
                    decision=choice, rationale="Seeded sample decision for the optional demonstration.",
                    status="Accepted", owner=team_name, is_demo=True))
        db.commit()
        return {"loaded": True, "evidence_count": len(evidence_rows(db, user.organization_id))}


@app.post("/api/demo/reset")
def reset_demo(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        demo_evidence = list(db.scalars(select(Evidence).where(
            Evidence.organization_id == user.organization_id, Evidence.is_demo.is_(True))))
        demo_evidence_ids = {item.id for item in demo_evidence}
        demo_dependencies = list(db.scalars(select(InitiativeDependency).where(
            InitiativeDependency.organization_id == user.organization_id, InitiativeDependency.is_demo.is_(True))))
        demo_decisions = list(db.scalars(select(DecisionRecord).where(
            DecisionRecord.organization_id == user.organization_id, DecisionRecord.is_demo.is_(True))))
        dependency_titles = {f"Dependency at risk: {db.get(Initiative, item.source_initiative_id).name} relies on {db.get(Initiative, item.target_initiative_id).name}"
                             for item in demo_dependencies if db.get(Initiative, item.source_initiative_id) and db.get(Initiative, item.target_initiative_id)}
        decision_scopes = {item.scope for item in demo_decisions}
        decision_titles = {f"Conflicting accepted decisions: {scope}" for scope in decision_scopes}
        related_findings = [finding for finding in db.scalars(select(Finding).where(Finding.organization_id == user.organization_id))
                            if demo_evidence_ids.intersection(finding.evidence_ids or []) or finding.title in dependency_titles | decision_titles]
        finding_ids = {item.id for item in related_findings}
        related_record_ids = {f"dependency:{item.id}" for item in demo_dependencies} | {f"decision:{item.id}" for item in demo_decisions}
        audit_ids = finding_ids | related_record_ids
        if finding_ids:
            db.query(Notification).filter(Notification.organization_id == user.organization_id,
                                          Notification.finding_id.in_(finding_ids)).delete(synchronize_session=False)
            db.query(Finding).filter(Finding.organization_id == user.organization_id,
                                     Finding.id.in_(finding_ids)).delete(synchronize_session=False)
        if audit_ids:
            db.query(AuditEvent).filter(AuditEvent.organization_id == user.organization_id,
                                        AuditEvent.finding_id.in_(audit_ids)).delete(synchronize_session=False)
        for item in demo_dependencies + demo_decisions + demo_evidence:
            db.delete(item)
        demo_initiatives = list(db.scalars(select(Initiative).where(
            Initiative.organization_id == user.organization_id, Initiative.is_demo.is_(True))))
        protected_initiatives = set(db.scalars(select(InitiativeDependency.source_initiative_id).where(
            InitiativeDependency.organization_id == user.organization_id)))
        protected_initiatives.update(db.scalars(select(InitiativeDependency.target_initiative_id).where(
            InitiativeDependency.organization_id == user.organization_id)))
        protected_initiatives.update(db.scalars(select(DecisionRecord.initiative_id).where(
            DecisionRecord.organization_id == user.organization_id, DecisionRecord.initiative_id.is_not(None))))
        protected_initiatives.update(db.scalars(select(Evidence.initiative_id).where(
            Evidence.organization_id == user.organization_id, Evidence.is_demo.is_(False), Evidence.initiative_id.is_not(None))))
        for initiative in demo_initiatives:
            if initiative.id not in protected_initiatives:
                db.delete(initiative)
        db.flush()
        demo_teams = list(db.scalars(select(Team).where(
            Team.organization_id == user.organization_id, Team.is_demo.is_(True))))
        for team in demo_teams:
            if not db.scalar(select(Initiative.id).where(Initiative.team_id == team.id).limit(1)):
                db.delete(team)
        db.commit()
    load_demo(user)
    return {"reset": True}


def monitoring_schedule_view(schedule: MonitoringSchedule | None) -> dict[str, Any]:
    if schedule is None:
        return {"enabled": False, "interval_minutes": 60, "next_run_at": None, "last_run_at": None}
    return {"enabled": schedule.enabled, "interval_minutes": schedule.interval_minutes,
            "next_run_at": schedule.next_run_at.isoformat() if schedule.next_run_at else None,
            "last_run_at": schedule.last_run_at.isoformat() if schedule.last_run_at else None}


@app.get("/api/monitoring/schedule")
def get_monitoring_schedule(user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    with Session() as db:
        schedule = db.scalar(select(MonitoringSchedule).where(
            MonitoringSchedule.organization_id == user.organization_id))
        return monitoring_schedule_view(schedule)


@app.put("/api/monitoring/schedule")
def put_monitoring_schedule(payload: MonitoringScheduleUpdate, user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with Session() as db:
        schedule = db.scalar(select(MonitoringSchedule).where(
            MonitoringSchedule.organization_id == user.organization_id))
        if schedule is None:
            schedule = MonitoringSchedule(organization_id=user.organization_id)
            db.add(schedule)
        schedule.enabled = payload.enabled
        schedule.interval_minutes = payload.interval_minutes
        schedule.next_run_at = now + timedelta(minutes=payload.interval_minutes) if payload.enabled else None
        schedule.updated_at = now
        db.commit()
        return monitoring_schedule_view(schedule)


@app.get("/api/monitoring/runs")
def list_monitoring_runs(user: Annotated[User, Depends(current_user)], limit: int = 20):
    require_workspace_admin(user)
    with Session() as db:
        rows = db.scalars(select(MonitoringRun).where(
            MonitoringRun.organization_id == user.organization_id)
            .order_by(MonitoringRun.started_at.desc()).limit(max(1, min(limit, 100))))
        return [monitoring_run_view(run) for run in rows]


@app.post("/api/monitoring/run")
def trigger_monitoring_run(user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    return run_monitoring_cycle(user.organization_id, "manual")


@app.get("/api/monitoring/routes")
def list_stakeholder_routes(user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    with Session() as db:
        rows = db.scalars(select(StakeholderRoute).where(
            StakeholderRoute.organization_id == user.organization_id).order_by(
                StakeholderRoute.team_name, StakeholderRoute.recipient))
        return [{"id": route.id, "team_name": route.team_name,
                 "recipient": route.recipient, "enabled": route.enabled} for route in rows]


@app.post("/api/monitoring/routes", status_code=201)
def create_stakeholder_route(payload: StakeholderRouteCreate, user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    team_name = payload.team_name.strip()
    recipient = payload.recipient.strip()
    if not recipient:
        raise HTTPException(422, "A stakeholder name or contact is required")
    with Session() as db:
        team = next((item for item in db.scalars(select(Team).where(
            Team.organization_id == user.organization_id)) if item.name.casefold() == team_name.casefold()), None)
        if not team:
            raise HTTPException(422, "Team is not part of this organization")
        team_name = team.name
        existing_routes = list(db.scalars(select(StakeholderRoute).where(
            StakeholderRoute.organization_id == user.organization_id)))
        if any(route.team_name.casefold() == team_name.casefold() and route.recipient.casefold() == recipient.casefold()
               for route in existing_routes):
            raise HTTPException(409, "This stakeholder route already exists")
        route = StakeholderRoute(organization_id=user.organization_id, team_name=team.name,
                                 recipient=recipient)
        db.add(route)
        db.commit()
        return {"id": route.id, "team_name": route.team_name,
                "recipient": route.recipient, "enabled": route.enabled}


@app.delete("/api/monitoring/routes/{route_id}", status_code=204)
def delete_stakeholder_route(route_id: str, user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    with Session() as db:
        route = db.scalar(select(StakeholderRoute).where(
            StakeholderRoute.id == route_id, StakeholderRoute.organization_id == user.organization_id))
        if not route:
            raise HTTPException(404, "Stakeholder route not found")
        db.delete(route)
        db.commit()


@app.post("/api/scan")
def run_scan(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        if not evidence_rows(db, user.organization_id):
            raise HTTPException(400, "Load demo data or add evidence before scanning")
        found = scan(db, user.organization_id)
        return {"created_or_updated": len(found), "findings": [as_finding(f) for f in found], "execution": "deterministic-demo-rules"}


@app.post("/api/evidence/upload")
async def upload_evidence(file: Annotated[UploadFile, File(...)], user: Annotated[User, Depends(current_user)], request: Request):
    form = await request.form()
    team = str(form.get("team") or "Unassigned")
    initiative_id = str(form.get("initiative_id") or "") or None
    author = str(form.get("author") or "")
    source_url = str(form.get("source_url") or "")
    allowed = {".txt", ".md", ".markdown", ".pdf", ".docx"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(415, "Supported upload formats: TXT, Markdown, PDF and DOCX")
    raw = await file.read(5_000_001)
    if len(raw) > 5_000_000:
        raise HTTPException(413, "Maximum file size is 5 MB")
    if suffix not in {".txt", ".md", ".markdown"}:
        raise HTTPException(415, "This MVP accepts text and Markdown only; PDF/DOCX extraction is not yet configured")
    content = raw.decode("utf-8", errors="replace")
    fingerprint = hashlib.sha256(raw).hexdigest()
    with Session() as db:
        existing = db.scalar(select(Evidence).where(Evidence.organization_id == user.organization_id, Evidence.content_hash == fingerprint))
        if existing:
            return {"id": existing.id, "title": existing.title, "status": "duplicate; existing evidence retained"}
        if initiative_id and not db.scalar(select(Initiative.id).where(Initiative.id == initiative_id, Initiative.organization_id == user.organization_id)):
            raise HTTPException(422, "Initiative is not part of this organization")
        e = Evidence(organization_id=user.organization_id, title=file.filename or "Uploaded evidence", kind="upload", team=team,
                    initiative_id=initiative_id, author=author[:320], source_url=source_url[:2048], content=content, content_hash=fingerprint)
        db.add(e)
        db.commit()
        return {"id": e.id, "title": e.title, "status": "stored; run an intelligence scan to analyse"}


@app.post("/api/integrations/jira/sync")
def sync_public_jira(payload: PublicJiraSyncRequest, user: Annotated[User, Depends(current_user)]):
    require_workspace_admin(user)
    try:
        issues = fetch_public_jira_issues(payload.project_key, payload.max_results)
    except PublicJiraError as error:
        raise HTTPException(502, "The public Jira project could not be read") from error

    return _store_public_jira_issues(user.organization_id, payload.project_key, issues)


def _store_public_jira_issues(organization_id: str, project_key: str,
                              issues: list[JiraIssue], *, is_demo: bool = False) -> dict[str, Any]:
    created = updated = unchanged = 0
    with Session() as db:
        for issue in issues:
            source_url = f"{PUBLIC_JIRA_BROWSE_URL}/{issue.key}"
            title = f"{issue.key}: {issue.summary}"[:240]
            content = (f"Public Apache Jira project: {project_key}\n"
                       f"Issue: {issue.key}\nSummary: {issue.summary}\n"
                       f"Status: {issue.status}\nCreated: {issue.created}\nUpdated: {issue.updated}")
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            existing = db.scalar(select(Evidence).where(
                Evidence.organization_id == organization_id,
                Evidence.kind == "jira",
                Evidence.source_url == source_url))
            if existing:
                existing.is_demo = is_demo or existing.is_demo
                if existing.content_hash == content_hash:
                    unchanged += 1
                    continue
                existing.title = title
                existing.content = content
                existing.content_hash = content_hash
                updated += 1
                continue
            db.add(Evidence(
                organization_id=organization_id,
                title=title,
                kind="jira",
                team="Unassigned",
                source_url=source_url,
                content_hash=content_hash,
                content=content,
                is_demo=is_demo,
            ))
            created += 1
        db.commit()

    return {"project_key": project_key, "fetched": len(issues),
            "created": created, "updated": updated, "unchanged": unchanged,
            "write_back": False}


@app.post("/api/demo/jira/load")
def load_public_jira_demo(user: Annotated[User, Depends(current_user)]):
    if ENVIRONMENT == "production":
        raise HTTPException(404, "The public Jira sample is available in local development only")
    if user.role != "demo":
        raise HTTPException(403, "The public Jira sample is available only in the demo workspace")
    try:
        issues = fetch_public_jira_issues("KAFKA", 5)
    except PublicJiraError as error:
        raise HTTPException(502, "The public Jira project could not be read") from error
    return _store_public_jira_issues(user.organization_id, "KAFKA", issues, is_demo=True)


@app.get("/api/audit")
def audit(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        rows = db.scalars(select(AuditEvent).where(AuditEvent.organization_id == user.organization_id)
                          .order_by(AuditEvent.created_at.desc()))
        result = []
        for event in rows:
            subject_type, subject = "finding", event.finding_id
            if event.finding_id.startswith("dependency:"):
                subject_type = "dependency"
                dependency = db.get(InitiativeDependency, event.finding_id.removeprefix("dependency:"))
                if dependency:
                    subject = " → ".join(filter(None, [dependency_view(db, dependency)["source_initiative"],
                                                        dependency_view(db, dependency)["target_initiative"]]))
            elif event.finding_id.startswith("decision:"):
                subject_type = "decision"
                decision = db.get(DecisionRecord, event.finding_id.removeprefix("decision:"))
                subject = decision.title if decision else event.finding_id
            else:
                finding = db.get(Finding, event.finding_id)
                subject = finding.title if finding else event.finding_id
            result.append({"finding_id": event.finding_id, "subject_type": subject_type, "subject": subject,
                           "action": event.action, "reason": event.reason,
                           "feedback_category": event.feedback_category,
                           "finding_fingerprint": event.finding_fingerprint,
                           "actor": event.actor, "created_at": event.created_at.isoformat()})
        return result


@app.get("/api/notifications")
def list_notifications(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        rows = db.execute(select(Notification, Finding).join(Finding, Finding.id == Notification.finding_id)
                          .where(Notification.organization_id == user.organization_id).order_by(Notification.created_at.desc()))
        return [{"id": notification.id, "finding_id": finding.id, "title": finding.title, "severity": finding.severity,
                 "status": notification.status, "response": notification.response, "teams": finding.teams,
                 "created_at": notification.created_at.isoformat()} for notification, finding in rows]


@app.get("/api/routed-notifications")
def list_routed_notifications(user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        rows = db.execute(select(RoutedNotification, Finding).join(
            Finding, Finding.id == RoutedNotification.finding_id).where(
                RoutedNotification.organization_id == user.organization_id,
                Finding.organization_id == user.organization_id).order_by(RoutedNotification.created_at.desc()))
        return [{"id": routed.id, "finding_id": finding.id, "title": finding.title,
                 "severity": finding.severity, "status": routed.status, "teams": finding.teams,
                 "recipient": routed.recipient, "owner": finding.owner,
                 "created_at": routed.created_at.isoformat()}
                for routed, finding in rows]


@app.post("/api/routed-notifications/{routed_notification_id}/acknowledge")
def acknowledge_routed_notification(routed_notification_id: str, user: Annotated[User, Depends(current_user)]):
    with Session() as db:
        routed = db.scalar(select(RoutedNotification).where(
            RoutedNotification.id == routed_notification_id,
            RoutedNotification.organization_id == user.organization_id))
        if not routed:
            raise HTTPException(404, "Routed notification not found")
        if routed.status != "Acknowledged":
            routed.status = "Acknowledged"
            routed.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.add(AuditEvent(organization_id=user.organization_id, finding_id=routed.finding_id,
                              actor=user.email, action="routed_notification_acknowledged"))
            db.commit()
        return {"id": routed.id, "status": routed.status}


class NotificationAction(BaseModel):
    action: str = Field(pattern="^(acknowledge|dismiss)$")
    reason: str | None = Field(default=None, max_length=1000)


@app.post("/api/notifications/{notification_id}/actions")
def respond_to_notification(notification_id: str, payload: NotificationAction, user: Annotated[User, Depends(current_user)]):
    if payload.action == "dismiss" and not (payload.reason or "").strip():
        raise HTTPException(422, "A reason is required to dismiss a notification")
    with Session() as db:
        notification = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.organization_id == user.organization_id))
        if not notification:
            raise HTTPException(404, "Notification not found")
        notification.status = "Acknowledged" if payload.action == "acknowledge" else "Dismissed"
        notification.response = (payload.reason or "").strip() if payload.action == "dismiss" else "Acknowledged"
        db.add(AuditEvent(
            organization_id=user.organization_id,
            finding_id=notification.finding_id,
            actor=user.email,
            action=f"notification_{payload.action}",
            reason=notification.response if payload.action == "dismiss" else None,
        ))
        db.commit()
        return {"id": notification.id, "status": notification.status, "response": notification.response}


class FeedbackClassification(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
    finding_title: str = Field(default="", max_length=240)
    finding_type: str = Field(default="", max_length=60)


FeedbackCategory = Literal[
    "false_positive", "stale_evidence", "duplicate", "expected_behavior", "evidence_quality", "other",
]


def classify_dismissal_feedback(payload: FeedbackClassification) -> FeedbackCategory:
    text = f"{payload.reason} {payload.finding_title} {payload.finding_type}".casefold()
    if any(token in text for token in ("extraction", "format", "pdf", "docx", "word", "scan failed", "empty result", "could not read", "wrong text")):
        return "evidence_quality"
    if any(token in text for token in ("duplicate", "already covered", "covered by", "already tracked", "same finding", "same issue", "another team already")):
        return "duplicate"
    if any(token in text for token in ("stale", "old", "outdated", "no longer", "already delivered", "already resolved")):
        return "stale_evidence"
    if any(token in text for token in ("expected", "intentional", "by design", "working as intended", "acceptable")):
        return "expected_behavior"
    if any(token in text for token in ("false positive", "not applicable", "wrong finding", "incorrect", "not relevant")):
        return "false_positive"
    return "other"


@app.post("/api/ai/feedback-classify")
def feedback_classify(payload: FeedbackClassification, user: Annotated[User, Depends(current_user)]):
    payload.reason = payload.reason.strip()
    if not payload.reason:
        raise HTTPException(422, "A reason is required")
    return {"category": classify_dismissal_feedback(payload), "source": "driftwatch-backend"}
