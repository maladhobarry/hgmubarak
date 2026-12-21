"""Données de démonstration fictives : `uv run python -m hgmubarak_api.seed`.

Idempotent : ce qui existe déjà n'est pas recréé. Refusé en production.
Comptes de démonstration (mot de passe DEMO_PASSWORD, à ne jamais réutiliser ailleurs) :
administrateur 77 000 00 01, caissière 77 000 00 02, gérant 77 000 00 03.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.codification import EntityType
from hgmubarak_api.config import get_settings
from hgmubarak_api.db import get_engine
from hgmubarak_api.entites import EntiteCreate, create_entity
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.utilisateurs import UserCreate, create_user

DEMO_PASSWORD = "demo-hgm-2026"  # noqa: S105  (compte fictif, refusé en production)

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


def seed(session: Session) -> list[str]:
    """Crée l'organisation et les comptes de démonstration manquants ; renvoie ce qui est créé."""
    created: list[str] = []
    if session.scalar(select(Entity.id).where(Entity.code == "SM01")) is None:
        created += [create_entity(session, item, ip_address=None).code for item in DEMO]
    for user in DEMO_USERS:
        if session.scalar(select(User.id).where(User.phone == user.phone)) is None:
            create_user(
                session,
                user,
                password=DEMO_PASSWORD,
                must_change=False,
                actor_id=None,
                ip_address=None,
            )
            created.append(f"{user.full_name} ({user.phone})")
    return created


def main() -> None:  # pragma: no cover  (point d'entrée en ligne de commande)
    if get_settings().is_production:
        raise SystemExit("Refusé : pas de données de démonstration en production.")
    with Session(get_engine()) as session:
        created = seed(session)
    print("\n".join(f"Créé : {item}" for item in created) or "Données déjà présentes.")
    print(f"Mot de passe des comptes de démonstration : {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
