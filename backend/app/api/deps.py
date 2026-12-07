from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token, rate_limiter
from app.models.auth import RolePermission, User, UserRole


@dataclass
class CurrentUserContext:
    id: str
    organization_id: str
    email: str
    full_name: str
    department: str
    roles: list[str]
    permissions: set[str]


def _load_user_context(db: Session, user: User) -> CurrentUserContext:
    user_roles = db.query(UserRole).filter(UserRole.user_id == user.id).all()
    roles: list[str] = []
    perms: set[str] = set()
    for ur in user_roles:
        if ur.role:
            roles.append(ur.role.name)
            rps = db.query(RolePermission).filter(RolePermission.role_id == ur.role_id).all()
            for rp in rps:
                if rp.permission:
                    perms.add(rp.permission.code)
    return CurrentUserContext(
        id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        department=user.department,
        roles=roles,
        permissions=perms,
    )


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> CurrentUserContext:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        client_host = request.client.host if request.client else "unknown"
        rate_limiter.check(client_host)

    raw_token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    payload = decode_access_token(raw_token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")

    user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None), User.is_active.is_(True)).first()
    if not user and payload.get("is_guest"):
        from app.api.v1.auth import ensure_guest_workspace_user

        user = ensure_guest_workspace_user(
            db,
            forced_org_id=payload.get("org_id"),
            forced_user_id=user_id,
        )
        db.commit()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found or inactive.")

    return _load_user_context(db, user)


def require_permission(permission_code: str) -> Callable[[CurrentUserContext], CurrentUserContext]:
    def _checker(current_user: CurrentUserContext = Depends(get_current_user)) -> CurrentUserContext:
        if "admin:manage" in current_user.permissions or permission_code in current_user.permissions:
            return current_user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission '{permission_code}' is required for this operation.",
        )

    return _checker

