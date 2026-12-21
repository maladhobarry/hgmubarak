"""Routes du module Organisation (exigences ORG-01 à ORG-05, COD-01 à COD-05).

Droits (ADR 0008) : module « organisation » de la grille ; lire, créer, modifier, supprimer
(= désactiver avec un motif). Chacun ne voit et ne touche que son périmètre : son entité, et
ses sous-entités si son rôle le prévoit. Chaque écriture est inscrite au journal d'audit.
"""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.codification import (
    CodificationError,
    EntityType,
    check_child_type,
    child_code,
    code_to_path,
    country_segment,
    expected_child_type,
    lineage_codes,
    next_number,
    numbered_segment,
)
from hgmubarak_api.deps import FORBIDDEN, Principal, SessionDep, client_ip, require
from hgmubarak_api.i18n import error, field_error
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.permissions import Action, Module

router = APIRouter(prefix="/entites", tags=["organisation"])

CanRead = Annotated[Principal, Depends(require(Module.ORGANISATION, Action.LIRE))]
CanCreate = Annotated[Principal, Depends(require(Module.ORGANISATION, Action.CREER))]
CanEdit = Annotated[Principal, Depends(require(Module.ORGANISATION, Action.MODIFIER))]
CanDisable = Annotated[Principal, Depends(require(Module.ORGANISATION, Action.SUPPRIMER))]


# ---------- schémas ----------


class EntiteCreate(BaseModel):
    parent_code: str | None = Field(default=None, max_length=255)
    type: EntityType
    name: str = Field(min_length=1, max_length=120)
    country_code: str | None = Field(default=None, description="Obligatoire pour un pays (SN, GN…)")
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=32)
    manager_name: str | None = Field(default=None, max_length=120)


class EntiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=32)
    manager_name: str | None = Field(default=None, max_length=120)


class Motif(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class EntiteRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name: str
    type: EntityType


class EntiteOut(EntiteRef):
    parent_code: str | None
    depth: int
    is_active: bool
    address: str | None
    phone: str | None
    manager_name: str | None
    created_at: datetime


class EntiteDetail(EntiteOut):
    lineage: list[EntiteRef]
    children: list[EntiteOut]
    next_child_type: EntityType
    next_child_code: str | None


# ---------- fonctions utilitaires ----------


def _parent_code(code: str) -> str | None:
    return code.rsplit("-", 1)[0] if "-" in code else None


def _out(entity: Entity) -> EntiteOut:
    return EntiteOut(
        code=entity.code,
        name=entity.name,
        type=entity.type,
        parent_code=_parent_code(entity.code),
        depth=entity.depth,
        is_active=entity.is_active,
        address=entity.address,
        phone=entity.phone,
        manager_name=entity.manager_name,
        created_at=entity.created_at,
    )


def _get(
    session: Session,
    code: str,
    *,
    for_update: bool = False,
    principal: Principal | None = None,
) -> Entity:
    """Entité par son code ; hors du périmètre de `principal`, elle est « introuvable »."""
    query = select(Entity).where(Entity.code == code.upper())
    if for_update:
        query = query.with_for_update()
    entity = session.scalar(query)
    if entity is None or (principal is not None and not principal.covers(entity.code)):
        raise error(status.HTTP_404_NOT_FOUND, "entity_not_found", code=code)
    return entity


def _scoped(query: Any, principal: Principal, session: Session) -> Any:
    """Restreint une requête sur les entités au périmètre de la personne."""
    scope = principal.scope_code
    if scope is None:
        return query
    if principal.user.role is not None and principal.user.role.include_children:
        root = _get(session, scope)
        return query.where(Entity.path.op("<@")(root.path))
    return query.where(Entity.code == scope)


def _children(session: Session, parent: Entity | None) -> list[Entity]:
    parent_id = parent.id if parent else None
    return list(
        session.scalars(
            select(Entity)
            .where(
                Entity.parent_id.is_(None) if parent_id is None else Entity.parent_id == parent_id
            )
            .order_by(Entity.code)
        )
    )


def _next_code(session: Session, parent: Entity | None) -> tuple[EntityType, str | None]:
    child_type = expected_child_type(parent.type if parent else None)
    if child_type is EntityType.PAYS:
        return child_type, None  # le code d'un pays dépend des lettres choisies
    segments = [c.code.rsplit("-", 1)[-1] for c in _children(session, parent)]
    segment = numbered_segment(child_type, next_number(segments))
    return child_type, child_code(parent.code if parent else None, segment)


# ---------- routes ----------


@router.get("", response_model=list[EntiteOut])
def list_entites(
    principal: CanRead,
    session: SessionDep,
    sous: Annotated[
        str | None, Query(description="Code : cette entité et tout ce qui est en dessous")
    ] = None,
    q: Annotated[
        str | None, Query(max_length=120, description="Recherche dans le code ou le nom")
    ] = None,
) -> list[EntiteOut]:
    query = _scoped(select(Entity).order_by(Entity.path), principal, session)
    if sous:
        root = _get(session, sous, principal=principal)
        query = query.where(Entity.path.op("<@")(root.path))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(Entity.code.ilike(pattern) | Entity.name.ilike(pattern))
    return [_out(e) for e in session.scalars(query)]


@router.get("/{code}", response_model=EntiteDetail)
def get_entite(code: str, principal: CanRead, session: SessionDep) -> EntiteDetail:
    entity = _get(session, code, principal=principal)
    codes = [c for c in lineage_codes(entity.code) if principal.covers(c)]
    lineage = {e.code: e for e in session.scalars(select(Entity).where(Entity.code.in_(codes)))}
    next_type, next_code = _next_code(session, entity)
    return EntiteDetail(
        **_out(entity).model_dump(),
        lineage=[EntiteRef.model_validate(lineage[c]) for c in codes if c in lineage],
        children=[_out(c) for c in _children(session, entity) if principal.covers(c.code)],
        next_child_type=next_type,
        next_child_code=next_code if entity.is_active else None,
    )


def create_entity(
    session: Session,
    payload: EntiteCreate,
    *,
    ip_address: str | None,
    actor_id: str | None = None,
    principal: Principal | None = None,
) -> Entity:
    """Crée une entité avec son code automatique, inscrite au journal d'audit (ORG-01, COD-01)."""
    if payload.parent_code:
        parent = _get(session, payload.parent_code, for_update=True, principal=principal)
    elif principal is not None and principal.scope_code is not None:
        raise error(status.HTTP_403_FORBIDDEN, FORBIDDEN)
    else:
        parent = None
    if parent is not None and not parent.is_active:
        raise error(status.HTTP_409_CONFLICT, "entity_parent_inactive")
    try:
        check_child_type(parent.type if parent else None, payload.type)
        if payload.type is EntityType.PAYS and parent is not None:
            code = child_code(parent.code, country_segment(payload.country_code))
        else:
            _, next_code = _next_code(session, parent)
            if next_code is None:  # impossible : check_child_type a refusé un pays sans parent
                raise CodificationError("entity_unexpected")
            code = next_code
    except CodificationError as exc:
        if exc.key == "country_code_invalid":
            raise field_error(status.HTTP_422_UNPROCESSABLE_CONTENT, exc, "country_code") from exc
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if session.scalar(select(Entity.id).where(Entity.code == code)) is not None:
        raise error(status.HTTP_409_CONFLICT, "entity_code_taken", code=code)

    entity = Entity(
        code=code,
        path=code_to_path(code),
        parent_id=parent.id if parent else None,
        type=payload.type,
        name=payload.name.strip(),
        address=payload.address,
        phone=payload.phone,
        manager_name=payload.manager_name,
    )
    session.add(entity)
    session.flush()
    record_audit(
        session,
        action="entite.creer",
        object_type="entite",
        object_id=str(entity.id),
        entity_code=code,
        actor_id=actor_id,
        after=entity.audit_view(),
        ip_address=ip_address,
    )
    session.commit()
    session.refresh(entity)
    return entity


@router.post("", response_model=EntiteOut, status_code=status.HTTP_201_CREATED)
def create_entite(
    payload: EntiteCreate, request: Request, principal: CanCreate, session: SessionDep
) -> EntiteOut:
    entity = create_entity(
        session,
        payload,
        ip_address=client_ip(request),
        actor_id=principal.user_id,
        principal=principal,
    )
    return _out(entity)


@router.patch("/{code}", response_model=EntiteOut)
def update_entite(
    code: str, payload: EntiteUpdate, request: Request, principal: CanEdit, session: SessionDep
) -> EntiteOut:
    entity = _get(session, code, for_update=True, principal=principal)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return _out(entity)
    before = entity.audit_view()
    for field, value in changes.items():
        setattr(entity, field, value.strip() if isinstance(value, str) else value)
    session.flush()
    record_audit(
        session,
        action="entite.modifier",
        object_type="entite",
        object_id=str(entity.id),
        entity_code=entity.code,
        actor_id=principal.user_id,
        before=before,
        after=entity.audit_view(),
        ip_address=client_ip(request),
    )
    session.commit()
    session.refresh(entity)
    return _out(entity)


def _set_active(
    code: str, active: bool, motif: Motif, request: Request, principal: Principal, session: Session
) -> EntiteOut:
    actor_id = principal.user_id
    entity = _get(session, code, for_update=True, principal=principal)
    if entity.is_active is active:
        return _out(entity)
    before = entity.audit_view()
    entity.is_active = active
    session.flush()
    record_audit(
        session,
        action="entite.reactiver" if active else "entite.desactiver",
        object_type="entite",
        object_id=str(entity.id),
        entity_code=entity.code,
        actor_id=actor_id,
        before=before,
        after=entity.audit_view(),
        ip_address=client_ip(request),
        reason=motif.reason,
    )
    session.commit()
    session.refresh(entity)
    return _out(entity)


@router.post("/{code}/desactiver", response_model=EntiteOut)
def deactivate_entite(
    code: str, motif: Motif, request: Request, principal: CanDisable, session: SessionDep
) -> EntiteOut:
    """ORG-05 : une entité désactivée reste consultable, on ne peut plus rien y ajouter."""
    return _set_active(code, False, motif, request, principal, session)


@router.post("/{code}/reactiver", response_model=EntiteOut)
def reactivate_entite(
    code: str, motif: Motif, request: Request, principal: CanEdit, session: SessionDep
) -> EntiteOut:
    return _set_active(code, True, motif, request, principal, session)
