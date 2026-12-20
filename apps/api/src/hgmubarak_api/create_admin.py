"""Crée le premier administrateur : `make admin` (aussi en production, sur le serveur).

Le mot de passe est saisi sans s'afficher et n'apparaît dans aucun journal.
"""

import getpass

from fastapi import HTTPException
from sqlalchemy.orm import Session

from hgmubarak_api.db import get_engine
from hgmubarak_api.models.user import UserRole
from hgmubarak_api.security import RuleError, check_password, normalize_phone
from hgmubarak_api.utilisateurs import UserCreate, create_user


def main() -> None:  # pragma: no cover  (saisie interactive)
    print("Création d'un administrateur HGMubarak")
    try:
        phone = normalize_phone(input("Numéro de téléphone : "))
        full_name = input("Nom complet : ").strip()
        password = getpass.getpass("Mot de passe (au moins 8 caractères) : ")
        check_password(password, phone=phone)
        if getpass.getpass("Retapez le mot de passe : ") != password:
            raise RuleError("Les deux mots de passe sont différents.")
    except RuleError as exc:
        raise SystemExit(f"Refusé : {exc}") from exc
    with Session(get_engine()) as session:
        try:
            user = create_user(
                session,
                UserCreate(phone=phone, full_name=full_name, role=UserRole.ADMIN),
                password=password,
                must_change=False,
                actor_id=None,
                ip_address=None,
            )
        except HTTPException as exc:
            raise SystemExit(f"Refusé : {exc.detail}") from exc
    print(f"Administrateur créé : {user.full_name} ({user.phone})")


if __name__ == "__main__":
    main()
