"""Données de démonstration fictives : `uv run python -m hgmubarak_api.seed`.

Idempotent : ce qui existe déjà n'est pas recréé. Refusé en production.
Comptes de démonstration (mot de passe DEMO_PASSWORD, à ne jamais réutiliser ailleurs) :
- plateforme 77 000 00 00 (crée les organisations clientes, ne voit pas leurs données) ;
- organisation « principale » : administrateur 77 000 00 01, caissière 77 000 00 02,
  gérant 77 000 00 03, responsable de la boutique mère 77 000 00 04 ; caisses, clients et
  particuliers de démonstration (lot 1) ;
- organisation « Boutiques Diallo » (pour voir l'isolation) : administrateur 77 000 00 11.
"""

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.codification import EntityType
from hgmubarak_api.config import get_settings
from hgmubarak_api.db import bypass, get_engine, use_bypass, use_tenant
from hgmubarak_api.entites import EntiteCreate, create_entity
from hgmubarak_api.ledger import org_settings, today
from hgmubarak_api.models.entity import Entity
from hgmubarak_api.models.finance import (
    Category,
    Client,
    CreditKind,
    CreditOp,
    Currency,
    Direction,
    ExchangeRate,
    Movement,
    MovementKind,
    PaymentMode,
    Person,
    PersonKind,
    PersonOp,
    RateSource,
    Transfer,
    TransferStatus,
)
from hgmubarak_api.models.tenant import Tenant
from hgmubarak_api.models.user import User, UserRole
from hgmubarak_api.security import hash_secret
from hgmubarak_api.tenants import provision_tenant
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
    UserCreate(
        phone="+221770000004",
        full_name="Fatou Responsable",
        role=UserRole.RESPONSABLE,
        entity_code="SM01-SN-BM01",
    ),
]

DEMO_CURRENCIES = (
    ("USD", "Dollar américain", "$", 2, "605.40"),
    ("CNY", "Yuan chinois", "¥", 2, "83.15"),
    ("AED", "Dirham des Émirats", "د.إ", 2, "164.80"),
    ("GNF", "Franc guinéen", "FG", 0, "0.0703"),
)
# (entité, mode, sens, montant, catégorie)
DEMO_MOVES = (
    ("SM01-SN-BM01", "especes", Direction.IN, 2_450_000, "Apport"),
    ("SM01-SN-BM01", "orange_money", Direction.IN, 830_000, "Vente au comptant"),
    ("SM01-SN-BM01", "wave", Direction.IN, 615_500, "Vente au comptant"),
    ("SM01-SN-BM01", "virement", Direction.IN, 4_200_000, "Apport"),
    ("SM01-SN-BM01-B01", "especes", Direction.IN, 640_000, "Vente au comptant"),
    ("SM01-SN-BM01-B01", "orange_money", Direction.IN, 142_500, "Vente au comptant"),
    ("SM01-SN-BM01-B01", "wave", Direction.IN, 56_000, "Vente au comptant"),
    ("SM01-SN-BM01-B01", "especes", Direction.OUT, 5_000, "Transport"),
    ("SM01-SN-BM01-B02", "especes", Direction.IN, 512_000, "Vente au comptant"),
    ("SM01-SN-BM01-B02", "wave", Direction.IN, 210_000, "Vente au comptant"),
)


def _tenant(session: Session, code: str, name: str) -> Tenant:
    use_bypass(session)
    tenant = session.scalar(select(Tenant).where(Tenant.code == code))
    if tenant is None:
        tenant = Tenant(code=code, name=name)
        session.add(tenant)
        session.flush()
        provision_tenant(session, tenant)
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

    created += _seed_finance(session)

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


def _seed_finance(session: Session) -> list[str]:
    """Caisses, clients et particuliers de démonstration (une seule fois)."""
    if session.scalar(select(Movement.id).limit(1)) is not None:
        return []
    with bypass(session):
        users = {
            u.phone: u.id
            for u in session.scalars(select(User).where(User.phone.like("+22177000000%")))
        }
    admin, awa = users["+221770000001"], users["+221770000002"]
    entities = {e.code: e for e in session.scalars(select(Entity))}
    modes = {m.code: m for m in session.scalars(select(PaymentMode))}
    categories = {(c.direction, c.name): c.id for c in session.scalars(select(Category))}
    on = today(org_settings(session))
    for code, name, symbol, decimals, rate in DEMO_CURRENCIES:
        if session.scalar(select(Currency.id).where(Currency.code == code)) is None:
            session.add(
                Currency(code=code, name=name, symbol=symbol, decimals=decimals, is_reference=False)
            )
            session.add(
                ExchangeRate(
                    currency_code=code,
                    rate=Decimal(rate),
                    rate_date=on,
                    source=RateSource.MANUAL,
                    created_by=admin,
                    note="Démonstration",
                )
            )
    for code, mode, direction, amount, category in DEMO_MOVES:
        session.add(
            Movement(
                entity_id=entities[code].id,
                mode_id=modes[mode].id,
                direction=direction,
                kind=MovementKind.ENTRY if direction is Direction.IN else MovementKind.EXIT,
                amount=amount,
                category_id=categories[(direction, category)],
                created_by=awa if code.endswith("B01") else admin,
            )
        )
    session.flush()
    b1, bm = entities["SM01-SN-BM01-B01"], entities["SM01-SN-BM01"]
    transfer = Transfer(
        from_entity_id=b1.id,
        to_entity_id=bm.id,
        from_mode_id=modes["especes"].id,
        to_mode_id=modes["especes"].id,
        amount=250_000,
        status=TransferStatus.SENT,
        note="Versement du soir",
        sent_by=awa,
    )
    session.add(transfer)
    session.flush()
    session.add(
        Movement(
            entity_id=b1.id,
            mode_id=modes["especes"].id,
            direction=Direction.OUT,
            kind=MovementKind.TRANSFER_OUT,
            amount=250_000,
            transfer_id=transfer.id,
            note=transfer.note,
            created_by=awa,
        )
    )
    fatou = Client(entity_id=b1.id, name="Fatou Ndiaye", phone="+221774123321")
    cheikh = Client(
        entity_id=entities["SM01-SN-BM01-B02"].id, name="Cheikh Mbaye", phone="+221762085410"
    )
    session.add_all([fatou, cheikh])
    session.flush()
    for client, amount, days in ((fatou, 150_000, -1), (fatou, 75_000, 7), (cheikh, 475_000, 2)):
        session.add(
            CreditOp(
                client_id=client.id,
                entity_id=client.entity_id,
                kind=CreditKind.GIVE,
                amount=amount,
                due_date=on + timedelta(days=days) if days >= 0 else None,
                created_by=awa,
            )
        )
    session.flush()
    received = Movement(
        entity_id=b1.id,
        mode_id=modes["wave"].id,
        direction=Direction.IN,
        kind=MovementKind.CREDIT,
        amount=40_000,
        client_id=fatou.id,
        created_by=awa,
    )
    session.add(received)
    session.flush()
    session.add(
        CreditOp(
            client_id=fatou.id,
            entity_id=b1.id,
            kind=CreditKind.RECEIVE,
            amount=40_000,
            movement_id=received.id,
            created_by=awa,
        )
    )
    lender = Person(entity_id=b1.id, name="Ibrahima Diop", relation="Prêteur")
    session.add(lender)
    session.flush()
    for kind, direction, amount in (
        (PersonKind.BORROW, Direction.IN, 500_000),
        (PersonKind.REPAY, Direction.OUT, 200_000),
    ):
        movement = Movement(
            entity_id=b1.id,
            mode_id=modes["especes"].id,
            direction=direction,
            kind=MovementKind.PERSON,
            amount=amount,
            person_id=lender.id,
            created_by=awa,
        )
        session.add(movement)
        session.flush()
        session.add(
            PersonOp(
                person_id=lender.id,
                entity_id=b1.id,
                kind=kind,
                amount=amount,
                due_date=on + timedelta(days=41) if kind is PersonKind.BORROW else None,
                movement_id=movement.id,
                created_by=awa,
            )
        )
    session.commit()
    return ["Caisses, clients et particuliers de démonstration"]


def main() -> None:  # pragma: no cover  (point d'entrée en ligne de commande)
    if get_settings().is_production:
        raise SystemExit("Refusé : pas de données de démonstration en production.")
    with Session(get_engine(), expire_on_commit=False) as session:
        created = seed(session)
    print("\n".join(f"Créé : {item}" for item in created) or "Données déjà présentes.")
    print(f"Mot de passe des comptes de démonstration : {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
