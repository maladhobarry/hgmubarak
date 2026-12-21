"""Données de démonstration fictives : `uv run python -m hgmubarak_api.seed`.

Idempotent : ce qui existe déjà n'est pas recréé. Refusé en production.
Comptes de démonstration (mot de passe DEMO_PASSWORD, à ne jamais réutiliser ailleurs) :
- plateforme 77 000 00 00 (crée les organisations clientes, ne voit pas leurs données) ;
- organisation « principale » : administrateur 77 000 00 01, caissière 77 000 00 02,
  gérant 77 000 00 03 ;
- organisation « Boutiques Diallo » (pour voir l'isolation) : administrateur 77 000 00 11.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.codification import EntityType
from hgmubarak_api.config import get_settings
from hgmubarak_api.db import bypass, get_engine, use_bypass, use_tenant
from hgmubarak_api.entites import EntiteCreate, create_entity
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.security import hash_secret
from hgmubarak_api.tenants import provision_roles
from hgmubarak_api.utilisateurs import UserCreate, create_user

DEMO_PASSWORD = "demo-hgm-2026"  # noqa: S105  (compte fictif, refusé en production)
PLATFORM_PHONE = "+221770000000"

DEMO = [
    EntiteCreate(parent_code=None, type=EntityType.SOCIETE_MERE, name="Société mère"),
    EntiteCreate(parent_code="SM01", type=EntityType.PAYS, name="Sénégal", country_code="SN"),
    EntiteCreate(parent_code="SM01-SN", type=EntityType.BOUTIQUE_MERE, name="Boutique mère Dakar"),
    EntiteCreate(parent_code="SM01-SN-BM01", type=EntityType.BRANCHE, name="Branche 1"),
    EntiteCreate(parent_code="SM01-SN-BM01", type=EntityType.BRANCHE, name="Branche 2"),
    EntiteCreate(parent_code="SM01-SN-BM01", type=EntityType.BRANCHE, name="Branche 3"),
    EntiteCreate(
        parent_code="SM01-SN-BM01-B01", type=EntityType.SOUS_BRANCHE, name="Sous-branche 1"
    ),
]

DEMO_USERS = [
    UserCreate(phone="+221770000001", full_name="Admin Démo", role=UserRole.ADMIN),
    UserCreate(
        phone="+221770000002",
        full_name="Awa Caissière",
        role=UserRole.CAISSIER,
        entity_code="SM01-SN-BM01-B01",
    ),
    UserCreate(
        phone="+221770000003",
        full_name="Moussa Gérant",
        role=UserRole.GERANT,
        entity_code="SM01-SN-BM01-B01",
    ),
]


def _tenant(session: Session, code: str, name: str) -> Tenant:
    use_bypass(session)
    tenant = session.scalar(select(Tenant).where(Tenant.code == code))
    if tenant is None:
        tenant = Tenant(code=code, name=name)
        session.add(tenant)
        session.flush()
        provision_roles(session, tenant)
        session.commit()
    use_tenant(session, tenant.id)
    return tenant


def demo_tenant_id(session: Session) -> uuid.UUID:
    return _tenant(session, "principale", "Organisation principale").id


def _user(session: Session, body: UserCreate, created: list[str]) -> None:
    with bypass(session):
        exists = session.scalar(select(User.id).where(User.phone == body.phone)) is not None
    if not exists:
        create_user(
            session, body, password=DEMO_PASSWORD, must_change=False, actor_id=None, ip_address=None
        )
        created.append(f"{body.full_name} ({body.phone})")


def seed(session: Session) -> list[str]:
    """Crée ce qui manque des données de démonstration ; renvoie ce qui a été créé."""
    created: list[str] = []
    use_bypass(session)
    if session.scalar(select(User.id).where(User.phone == PLATFORM_PHONE)) is None:
        session.add(
            User(
                phone=PLATFORM_PHONE,
                full_name="Plateforme Démo",
                is_platform=True,
                tenant_id=None,
                role_id=None,
                password_hash=hash_secret(DEMO_PASSWORD),
                must_change_password=False,
            )
        )
        session.commit()
        created.append(f"Plateforme Démo ({PLATFORM_PHONE})")

    _tenant(session, "principale", "Organisation principale")
    if session.scalar(select(Entity.id).where(Entity.code == "SM01")) is None:
        created += [create_entity(session, item, ip_address=None).code for item in DEMO]
    for user in DEMO_USERS:
        _user(session, user, created)

    _tenant(session, "boutiques-diallo", "Boutiques Diallo")
    if session.scalar(select(Entity.id).where(Entity.code == "SM01")) is None:
        root = EntiteCreate(parent_code=None, type=EntityType.SOCIETE_MERE, name="Diallo SA")
        created.append(f"Diallo : {create_entity(session, root, ip_address=None).code}")
    _user(
        session,
        UserCreate(phone="+221770000011", full_name="Mariama Diallo", role=UserRole.ADMIN),
        created,
    )
    return created


def main() -> None:  # pragma: no cover  (point d'entrée en ligne de commande)
    if get_settings().is_production:
        raise SystemExit("Refusé : pas de données de démonstration en production.")
    with Session(get_engine(), expire_on_commit=False) as session:
        created = seed(session)
    print("\n".join(f"Créé : {item}" for item in created) or "Données déjà présentes.")
    print(f"Mot de passe des comptes de démonstration : {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
