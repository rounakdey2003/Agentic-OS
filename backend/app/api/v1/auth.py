from __future__ import annotations

import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserContext, _load_user_context, get_current_user, require_permission
from app.business.audit_service import record_audit_log
from app.core.bootstrap import bootstrap_organization
from app.core.database import get_db
from app.core.demo_seed import seed_extended_demo_records
from app.core.security import create_access_token, hash_password, verify_password
from app.models.auth import Organization, Permission, Role, User, UserRole

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)
    department: str = "Operations"
    organization_name: str = Field(default="", max_length=160)
    organization_slug: str = Field(default="", max_length=80)
    headquarters: str = Field(default="", max_length=160)
    currency: str = Field(default="USD", max_length=10)


class AssignRoleRequest(BaseModel):
    role_id: str


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "enterprise-org"


def _issue_auth_response(
    db: Session,
    user: User,
    action: str,
    details: dict | None = None,
    extra_claims: dict | None = None,
) -> dict:
    ctx = _load_user_context(db, user)
    token = create_access_token(
        subject=ctx.id,
        organization_id=ctx.organization_id,
        roles=ctx.roles,
        permissions=sorted(ctx.permissions),
        extra_claims=extra_claims,
    )
    record_audit_log(
        db,
        organization_id=ctx.organization_id,
        actor_type="user",
        actor_id=ctx.email,
        action=action,
        resource_type="user",
        resource_id=ctx.id,
        details=details or {},
    )
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": ctx.id,
            "organization_id": ctx.organization_id,
            "email": ctx.email,
            "full_name": ctx.full_name,
            "department": ctx.department,
            "roles": ctx.roles,
            "permissions": sorted(ctx.permissions),
        },
    }


@router.get("/setup-status")
def get_setup_status(db: Session = Depends(get_db)):
    user_count = db.query(User).filter(User.deleted_at.is_(None)).count()
    orgs = db.query(Organization).filter(Organization.deleted_at.is_(None)).all()
    return {
        "setup_required": user_count == 0,
        "has_users": user_count > 0,
        "organizations": [{"slug": o.slug, "name": o.name} for o in orgs],
    }


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .filter(User.email == payload.email.lower(), User.deleted_at.is_(None), User.is_active.is_(True))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    return _issue_auth_response(db, user, action="auth.login")


def ensure_guest_workspace_user(
    db: Session,
    forced_org_id: str | None = None,
    forced_user_id: str | None = None,
) -> User:
    """Idempotently provision the isolated guest-workspace org, Admin role, user, and demo records."""
    guest_slug = "guest-workspace"
    guest_email = "guest@agenticos.demo"

    org = db.query(Organization).filter(Organization.slug == guest_slug).first()
    if not org and forced_org_id:
        org = db.query(Organization).filter(Organization.id == forced_org_id).first()
    if not org:
        org = Organization(
            id=forced_org_id or "00000000-0000-4000-8000-000000000001",
            name="Guest Explorer Workspace",
            slug=guest_slug,
            industry="Cross-Departmental Enterprise",
            headquarters="Cloud Sandbox",
            currency="USD",
            settings_json={
                "auto_approval_limit_inr": 25000,
                "max_employee_workload_pct": 85,
                "require_approval_for_customer_notifications": True,
                "demo_mode": True,
                "guest_workspace": True,
            },
        )
        db.add(org)
        db.flush()

    role_objs = bootstrap_organization(db, org.id)
    user = db.query(User).filter(User.email == guest_email).first()
    if not user and forced_user_id:
        user = db.query(User).filter(User.id == forced_user_id).first()
    if not user:
        user = User(
            id=forced_user_id or "00000000-0000-4000-8000-000000000002",
            organization_id=org.id,
            email=guest_email,
            full_name="Guest Explorer",
            password_hash=hash_password(secrets.token_urlsafe(24)),
            department="Operations",
            is_active=True,
        )
        db.add(user)
        db.flush()
        admin_role = role_objs.get("Admin") or db.query(Role).filter(Role.organization_id == org.id).first()
        if admin_role:
            db.add(UserRole(user_id=user.id, role_id=admin_role.id))
            db.flush()

    seed_extended_demo_records(db, org.id, user.id)
    return user


@router.post("/guest")
def guest_login(db: Session = Depends(get_db)):
    """
    One-click Guest Explorer sign-in without registration.
    Provisioned inside an isolated, pre-seeded 'guest-workspace' tenant so
    first-time visitors can test every module without modifying other organizations.
    """
    user = ensure_guest_workspace_user(db)
    return _issue_auth_response(
        db,
        user,
        action="auth.guest_login",
        details={"workspace": "guest-workspace"},
        extra_claims={"is_guest": True},
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    org: Organization | None = None
    assigned_role_name = "Operations Manager"

    if payload.organization_slug.strip():
        org = db.query(Organization).filter(Organization.slug == payload.organization_slug.strip()).first()
        if not org:
            raise HTTPException(status_code=404, detail="Selected organization was not found.")
        role_objs = bootstrap_organization(db, org.id)
    else:
        org_name = payload.organization_name.strip()
        if not org_name:
            existing_first = db.query(Organization).filter(Organization.deleted_at.is_(None)).first()
            if existing_first:
                org = existing_first
                role_objs = bootstrap_organization(db, org.id)
            else:
                raise HTTPException(status_code=400, detail="Organization name is required to create your workspace.")
        else:
            base_slug = _slugify(org_name)
            slug = base_slug
            suffix = 1
            while db.query(Organization).filter(Organization.slug == slug).first():
                suffix += 1
                slug = f"{base_slug}-{suffix}"

            org = Organization(
                name=org_name,
                slug=slug,
                industry="Enterprise Operations",
                headquarters=payload.headquarters.strip(),
                currency=(payload.currency.strip() or "USD").upper(),
                settings_json={
                    "auto_approval_limit_inr": 15000,
                    "max_employee_workload_pct": 85,
                    "require_approval_for_customer_notifications": True,
                },
            )
            db.add(org)
            db.flush()
            role_objs = bootstrap_organization(db, org.id)
            assigned_role_name = "Admin"

    # First user in any organization becomes Admin
    org_user_count = db.query(User).filter(User.organization_id == org.id).count()
    if org_user_count == 0:
        assigned_role_name = "Admin"

    user = User(
        organization_id=org.id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        department=payload.department.strip() or "Operations",
        is_active=True,
    )
    db.add(user)
    db.flush()

    target_role = role_objs.get(assigned_role_name) or db.query(Role).filter(Role.organization_id == org.id).first()
    if target_role:
        db.add(UserRole(user_id=user.id, role_id=target_role.id))
        db.flush()

    return _issue_auth_response(
        db,
        user,
        action="auth.register",
        details={"organization": org.name, "role": assigned_role_name},
    )


@router.get("/me")
def me(current_user: CurrentUserContext = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "organization_id": current_user.organization_id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "department": current_user.department,
        "roles": current_user.roles,
        "permissions": sorted(current_user.permissions),
    }


@router.get("/users")
def list_users(
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    users = (
        db.query(User)
        .filter(User.organization_id == current_user.organization_id, User.deleted_at.is_(None))
        .order_by(User.created_at.asc())
        .all()
    )
    items = []
    for u in users:
        ctx = _load_user_context(db, u)
        items.append(
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "department": u.department,
                "is_active": u.is_active,
                "roles": ctx.roles,
                "permissions_count": len(ctx.permissions),
                "created_at": u.created_at.isoformat(),
            }
        )
    return {"items": items}


@router.get("/roles")
def list_roles(
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    roles = db.query(Role).filter(Role.organization_id == current_user.organization_id).all()
    perms = db.query(Permission).order_by(Permission.module.asc()).all()
    return {
        "roles": [
            {
                "id": r.id,
                "name": r.name,
                "description": r.description,
                "permissions": [rp.permission.code for rp in r.role_permissions if rp.permission],
            }
            for r in roles
        ],
        "all_permissions": [
            {"id": p.id, "code": p.code, "module": p.module, "description": p.description} for p in perms
        ],
    }


@router.post("/users/{user_id}/roles")
def assign_user_role(
    user_id: str,
    payload: AssignRoleRequest,
    current_user: CurrentUserContext = Depends(require_permission("admin:manage")),
    db: Session = Depends(get_db),
):
    user = (
        db.query(User)
        .filter(User.id == user_id, User.organization_id == current_user.organization_id)
        .first()
    )
    role = (
        db.query(Role)
        .filter(Role.id == payload.role_id, Role.organization_id == current_user.organization_id)
        .first()
    )
    if not user or not role:
        raise HTTPException(status_code=404, detail="User or role not found.")

    db.query(UserRole).filter(UserRole.user_id == user.id).delete()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=current_user.email,
        action="rbac.role_assigned",
        resource_type="user",
        resource_id=user.id,
        details={"role": role.name},
    )
    db.commit()
    return {"status": "updated", "user_id": user.id, "role": role.name}
