"""Crée un compte plateforme : `make plateforme` (aussi en production, sur le serveur).

Le compte plateforme crée les organisations clientes et leur premier administrateur ;
il ne voit aucune de leurs données. Le mot de passe est saisi sans s'afficher.
"""

import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from hgmubarak_api.audit import record_audit
from hgmubarak_api.db import get_engine, use_bypass
from hgmubarak_api.models.user import User
from hgmubarak_api.security import RuleError, check_password, hash_secret, normalize_phone


def main() -> None:  # pragma: no cover  (saisie interactive)
    print("Création d'un compte plateforme HGMubarak")
    try:
        phone = normalize_phone(input("Numéro de téléphone : "))
        full_name = input("Nom complet : ").strip()
        password = getpass.getpass("Mot de passe (au moins 8 caractères) : ")
        check_password(password, phone=phone)
        if getpass.getpass("Retapez le mot de passe : ") != password:
            raise RuleError("Les deux mots de passe sont différents.")
    except RuleError as exc:
        raise SystemExit(f"Refusé : {exc}") from exc
    with Session(get_engine(), expire_on_commit=False) as session:
        use_bypass(session)
        if session.scalar(select(User.id).where(User.phone == phone)) is not None:
            raise SystemExit("Refusé : ce numéro a déjà un compte.")
        user = User(
            phone=phone,
            full_name=full_name,
            is_platform=True,
            password_hash=hash_secret(password),
            must_change_password=False,
        )
        session.add(user)
        session.flush()
        record_audit(
            session,
            action="plateforme.creer_compte",
            object_type="utilisateur",
            object_id=str(user.id),
            after=user.audit_view(),
        )
        session.commit()
    print(f"Compte plateforme créé : {full_name} ({phone})")


if __name__ == "__main__":
    main()
