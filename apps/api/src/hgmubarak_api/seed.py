"""Données de démonstration fictives : `uv run python -m hgmubarak_api.seed`.

Sans effet si la société mère SM01 existe déjà. Refusé en production.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.codification import EntityType
from hgmubarak_api.config import get_settings
from hgmubarak_api.db import get_engine
from hgmubarak_api.entites import EntiteCreate, create_entity
from hgmubarak_api.models.entity import Entity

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


def seed(session: Session) -> list[str]:
    """Crée l'organisation de démonstration ; renvoie les codes créés (vide si déjà présente)."""
    if session.scalar(select(Entity.id).where(Entity.code == "SM01")) is not None:
        return []
    return [create_entity(session, item, ip_address=None).code for item in DEMO]


def main() -> None:  # pragma: no cover  (point d'entrée en ligne de commande)
    if get_settings().is_production:
        raise SystemExit("Refusé : pas de données de démonstration en production.")
    with Session(get_engine()) as session:
        created = seed(session)
    print("\n".join(f"Créé : {code}" for code in created) or "Données déjà présentes.")


if __name__ == "__main__":
    main()
