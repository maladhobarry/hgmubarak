"""Messages du serveur en plusieurs langues (français par défaut, anglais).

La langue vient de l'en-tête Accept-Language envoyé par l'interface. Chaque message a une clé
stable ; ajouter une langue (wolof…) = ajouter une colonne au catalogue, un test vérifie qu'il
n'en manque aucune.
"""

from contextvars import ContextVar
from enum import StrEnum

from fastapi import HTTPException


class Lang(StrEnum):
    FR = "fr"
    EN = "en"


DEFAULT = Lang.FR
_current: ContextVar[Lang] = ContextVar("lang", default=DEFAULT)

MESSAGES: dict[str, dict[Lang, str]] = {
    # ---------- session et droits ----------
    "not_logged_in": {
        Lang.FR: "Vous n'êtes pas connecté. Connectez-vous pour continuer.",
        Lang.EN: "You are not signed in. Sign in to continue.",
    },
    "expired": {
        Lang.FR: "Votre session a expiré. Reconnectez-vous.",
        Lang.EN: "Your session has expired. Please sign in again.",
    },
    "must_change": {
        Lang.FR: "Choisissez d'abord votre nouveau mot de passe.",
        Lang.EN: "Please choose your new password first.",
    },
    "forbidden": {
        Lang.FR: "Vous n'avez pas le droit de faire cette action.",
        Lang.EN: "You are not allowed to do this.",
    },
    "client_refused": {
        Lang.FR: "Requête refusée : client non reconnu.",
        Lang.EN: "Request refused: unknown client.",
    },
    # ---------- connexion ----------
    "wrong_credentials": {
        Lang.FR: "Numéro ou mot de passe incorrect.",
        Lang.EN: "Wrong number or password.",
    },
    "account_locked": {
        Lang.FR: "Ce compte est bloqué après 5 erreurs. Votre gérant peut le débloquer.",
        Lang.EN: "This account is locked after 5 failed attempts. Your manager can unlock it.",
    },
    "account_disabled": {
        Lang.FR: "Ce compte est désactivé. Adressez-vous à votre gérant.",
        Lang.EN: "This account is disabled. Please contact your manager.",
    },
    "wrong_pin": {Lang.FR: "Code PIN incorrect.", Lang.EN: "Wrong PIN."},
    "pin_locked": {
        Lang.FR: "Code PIN bloqué après 5 erreurs. Connectez-vous avec votre mot de passe.",
        Lang.EN: "PIN locked after 5 failed attempts. Sign in with your password.",
    },
    "pin_unavailable": {
        Lang.FR: "Le code PIN n'est pas activé sur cet appareil.",
        Lang.EN: "No PIN is set up on this device.",
    },
    "pin_not_for_role": {
        Lang.FR: "Le code PIN n'est pas prévu pour votre rôle.",
        Lang.EN: "PIN sign-in is not available for your role.",
    },
    "pin_needs_login": {
        Lang.FR: "Pour changer le code PIN, connectez-vous avec votre mot de passe.",
        Lang.EN: "To change your PIN, sign in with your password.",
    },
    "current_mismatch": {
        Lang.FR: "Le mot de passe actuel est incorrect.",
        Lang.EN: "Your current password is wrong.",
    },
    "same_password": {
        Lang.FR: "Le nouveau mot de passe doit être différent de l'actuel.",
        Lang.EN: "The new password must be different from the current one.",
    },
    # ---------- règles de saisie ----------
    "password_too_short": {
        Lang.FR: "Le mot de passe doit avoir au moins {n} caractères.",
        Lang.EN: "The password must have at least {n} characters.",
    },
    "password_too_long": {
        Lang.FR: "Le mot de passe doit avoir au plus {n} caractères.",
        Lang.EN: "The password must have at most {n} characters.",
    },
    "password_common": {
        Lang.FR: "Ce mot de passe est trop facile à deviner. Choisissez-en un autre.",
        Lang.EN: "This password is too easy to guess. Please choose another one.",
    },
    "password_has_phone": {
        Lang.FR: "Le mot de passe ne doit pas contenir votre numéro de téléphone.",
        Lang.EN: "The password must not contain your phone number.",
    },
    "passwords_differ": {
        Lang.FR: "Les deux mots de passe sont différents.",
        Lang.EN: "The two passwords do not match.",
    },
    "pin_length": {
        Lang.FR: "Le code PIN doit avoir exactement {n} chiffres.",
        Lang.EN: "The PIN must have exactly {n} digits.",
    },
    "pin_too_simple": {
        Lang.FR: "Ce code PIN est trop simple. Choisissez-en un autre.",
        Lang.EN: "This PIN is too simple. Please choose another one.",
    },
    "phone_invalid": {
        Lang.FR: "Ce numéro de téléphone n'est pas valide.",
        Lang.EN: "This phone number is not valid.",
    },
    # ---------- organisation ----------
    "entity_not_found": {
        Lang.FR: "Entité introuvable : {code}",
        Lang.EN: "Unit not found: {code}",
    },
    "entity_parent_inactive": {
        Lang.FR: "Impossible d'ajouter sous une entité désactivée.",
        Lang.EN: "You cannot add under a disabled unit.",
    },
    "entity_code_taken": {
        Lang.FR: "Ce code existe déjà : {code}",
        Lang.EN: "This code already exists: {code}",
    },
    "entity_wrong_type": {
        Lang.FR: "Impossible de créer {child} {where} : seul ce type y est possible : {expected}.",
        Lang.EN: "You cannot create {child} {where}: only this type is possible: {expected}.",
    },
    "entity_where_under": {Lang.FR: "sous {parent}", Lang.EN: "under {parent}"},
    "entity_where_root": {Lang.FR: "à la racine", Lang.EN: "at the top"},
    "entity_unexpected": {
        Lang.FR: "Type d'entité inattendu à cet endroit.",
        Lang.EN: "Unexpected unit type here.",
    },
    "country_numbered": {
        Lang.FR: "Un pays se code avec ses 2 lettres ISO, pas avec un numéro.",
        Lang.EN: "A country is coded with its 2-letter ISO code, not a number.",
    },
    "number_out_of_range": {
        Lang.FR: "Numéro hors limite (1 à {max}) : {number}",
        Lang.EN: "Number out of range (1 to {max}): {number}",
    },
    "country_code_invalid": {
        Lang.FR: "Le code pays doit faire 2 lettres, par exemple SN ou GN.",
        Lang.EN: "The country code must have 2 letters, for example SN or GN.",
    },
    "segment_without_number": {
        Lang.FR: "Segment sans numéro : {segment}",
        Lang.EN: "Segment without a number: {segment}",
    },
    "type_societe_mere": {Lang.FR: "une société mère", Lang.EN: "a parent company"},
    "type_pays": {Lang.FR: "un pays", Lang.EN: "a country"},
    "type_boutique_mere": {Lang.FR: "une boutique mère", Lang.EN: "a main shop"},
    "type_branche": {Lang.FR: "une branche", Lang.EN: "a branch"},
    "type_sous_branche": {Lang.FR: "une sous-branche", Lang.EN: "a sub-branch"},
    # ---------- utilisateurs ----------
    "user_not_found": {Lang.FR: "Utilisateur introuvable.", Lang.EN: "User not found."},
    "role_forbidden": {
        Lang.FR: "Vous ne pouvez pas attribuer ce rôle : il a des droits que vous n'avez pas.",
        Lang.EN: "You cannot give this role: it has rights you do not have.",
    },
    "not_yourself": {
        Lang.FR: "Vous ne pouvez pas faire cette action sur votre propre compte.",
        Lang.EN: "You cannot do this on your own account.",
    },
    "out_of_scope": {
        Lang.FR: "Cette entité est hors de votre périmètre.",
        Lang.EN: "This unit is outside your scope.",
    },
    "role_not_found_code": {
        Lang.FR: "Rôle introuvable : {code}",
        Lang.EN: "Role not found: {code}",
    },
    "role_not_found": {Lang.FR: "Rôle introuvable.", Lang.EN: "Role not found."},
    "phone_taken": {
        Lang.FR: "Ce numéro a déjà un compte.",
        Lang.EN: "This number already has an account.",
    },
    "device_not_found": {Lang.FR: "Appareil introuvable.", Lang.EN: "Device not found."},
    "deletion_already_requested": {
        Lang.FR: "Une demande de suppression est déjà en attente pour ce compte.",
        Lang.EN: "A deletion request is already pending for this account.",
    },
    "deletion_not_requested": {
        Lang.FR: "Aucune demande de suppression n'est en attente pour ce compte.",
        Lang.EN: "No deletion request is pending for this account.",
    },
    "already_deleted": {
        Lang.FR: "Ce compte est déjà supprimé.",
        Lang.EN: "This account is already deleted.",
    },
    "deletion_admin_only": {
        Lang.FR: "Seul un super administrateur valide une suppression.",
        Lang.EN: "Only a super administrator can approve a deletion.",
    },
    "purge_too_early": {
        Lang.FR: "Purge possible à partir du {date}.",
        Lang.EN: "Purge possible from {date}.",
    },
    "purge_not_deleted": {
        Lang.FR: "Seul un compte supprimé peut être purgé.",
        Lang.EN: "Only a deleted account can be purged.",
    },
    "four_eyes": {
        Lang.FR: "Vous avez fait la demande : un autre super administrateur doit la valider.",
        Lang.EN: "You made this request: another super administrator must approve it.",
    },
    "deleted_user_name": {Lang.FR: "Utilisateur supprimé", Lang.EN: "Deleted user"},
    # ---------- rôles ----------
    "admin_locked": {
        Lang.FR: "Le super administrateur a tous les droits : sa grille ne se modifie pas.",
        Lang.EN: "The super administrator has every right: this grid cannot be changed.",
    },
    "read_only_role": {
        Lang.FR: "Rôle en lecture seule : seules les actions Lire et Exporter sont possibles.",
        Lang.EN: "This role is read-only: only Read and Export can be ticked.",
    },
    "role_name_taken": {
        Lang.FR: "Un rôle porte déjà ce nom.",
        Lang.EN: "A role already has this name.",
    },
    # ---------- plateforme ----------
    "tenant_name_taken": {
        Lang.FR: "Une organisation porte déjà ce nom.",
        Lang.EN: "An organisation already has this name.",
    },
    "tenant_not_found": {Lang.FR: "Organisation introuvable.", Lang.EN: "Organisation not found."},
    # ---------- double authentification ----------
    "mfa_required": {
        Lang.FR: "Tapez le code à 6 chiffres de votre application d'authentification.",
        Lang.EN: "Enter the 6-digit code from your authenticator app.",
    },
    "mfa_wrong": {Lang.FR: "Code incorrect.", Lang.EN: "Wrong code."},
    "mfa_enroll_first": {
        Lang.FR: "Activez d'abord la double authentification.",
        Lang.EN: "Please turn on two-step verification first.",
    },
    "mfa_already": {
        Lang.FR: "La double authentification est déjà active.",
        Lang.EN: "Two-step verification is already on.",
    },
    "mfa_no_pending": {
        Lang.FR: "Commencez l'activation : scannez d'abord le code QR.",
        Lang.EN: "Start the setup first: scan the QR code.",
    },
    # ---------- paramètres (PRM) ----------
    "currency_code_invalid": {
        Lang.FR: "Le code devise a 3 lettres (USD, GNF…).",
        Lang.EN: "A currency code has 3 letters (USD, GNF…).",
    },
    "currency_exists": {
        Lang.FR: "La devise {code} existe déjà.",
        Lang.EN: "Currency {code} already exists.",
    },
    "currency_not_found": {
        Lang.FR: "Devise introuvable : {code}",
        Lang.EN: "Currency not found: {code}",
    },
    "currency_reference": {
        Lang.FR: "La monnaie de référence n'a pas de taux : elle vaut toujours 1.",
        Lang.EN: "The reference currency has no rate: it is always 1.",
    },
    "currency_inactive": {
        Lang.FR: "La devise {code} est désactivée.",
        Lang.EN: "Currency {code} is turned off.",
    },
    "rate_missing": {
        Lang.FR: "Aucun taux pour {code}. Saisissez-le dans les paramètres.",
        Lang.EN: "No rate for {code}. Enter it in the settings.",
    },
    "rates_failed": {
        Lang.FR: "Le service de taux n'a pas répondu. Le dernier taux connu reste proposé.",
        Lang.EN: "The rate service did not answer. The last known rate is still offered.",
    },
    "rates_manual_only": {
        Lang.FR: "Aucun service de taux choisi : saisissez les taux à la main.",
        Lang.EN: "No rate service chosen: enter the rates by hand.",
    },
    "mode_not_found": {
        Lang.FR: "Mode de paiement introuvable.",
        Lang.EN: "Payment method not found.",
    },
    "mode_exists": {
        Lang.FR: "Ce mode de paiement existe déjà.",
        Lang.EN: "This payment method already exists.",
    },
    "mode_off": {
        Lang.FR: "Le mode {mode} n'est pas actif ici.",
        Lang.EN: "{mode} is not available here.",
    },
    "category_not_found": {Lang.FR: "Catégorie introuvable.", Lang.EN: "Category not found."},
    "category_exists": {
        Lang.FR: "Cette catégorie existe déjà.",
        Lang.EN: "This category already exists.",
    },
    "category_direction": {
        Lang.FR: "Cette catégorie ne va pas avec ce sens (entrée ou sortie).",
        Lang.EN: "This category does not match the direction (in or out).",
    },
    # ---------- caisses (CAI) ----------
    "entity_inactive": {
        Lang.FR: "L'entité {code} est désactivée : aucune opération possible.",
        Lang.EN: "Unit {code} is turned off: no operation possible.",
    },
    "amount_required": {
        Lang.FR: "Tapez un montant supérieur à zéro.",
        Lang.EN: "Enter an amount above zero.",
    },
    "not_enough": {
        Lang.FR: "Il n'y a que {available} en {mode}. Saisissez {available} au plus.",
        Lang.EN: "There is only {available} in {mode}. Enter {available} at most.",
    },
    "movement_not_found": {Lang.FR: "Mouvement introuvable.", Lang.EN: "Movement not found."},
    "movement_not_cancellable": {
        Lang.FR: "Ce mouvement s'annule depuis son opération d'origine (transfert, client…).",
        Lang.EN: "Cancel this movement from its original operation (transfer, customer…).",
    },
    "already_cancelled": {
        Lang.FR: "Cette opération est déjà annulée.",
        Lang.EN: "This operation is already cancelled.",
    },
    "transfer_same_mode": {
        Lang.FR: "Choisissez un autre mode que celui de départ.",
        Lang.EN: "Choose a different method from the starting one.",
    },
    "transfer_target_refused": {
        Lang.FR: "Envoi possible vers la boutique mère, une sous-entité ou une entité voisine.",
        Lang.EN: "You can send to the parent shop, a sub-unit or a neighbouring unit.",
    },
    "transfer_not_found": {Lang.FR: "Transfert introuvable.", Lang.EN: "Transfer not found."},
    "transfer_not_pending": {
        Lang.FR: "Ce transfert n'est plus en transit.",
        Lang.EN: "This transfer is no longer in transit.",
    },
    # ---------- clients et particuliers (CRE, PAR) ----------
    "client_not_found": {Lang.FR: "Client introuvable.", Lang.EN: "Customer not found."},
    "client_phone_taken": {
        Lang.FR: "Un client a déjà ce numéro : {name}.",
        Lang.EN: "A customer already has this number: {name}.",
    },
    "receive_too_high": {
        Lang.FR: "Ce client ne doit que {balance}. Saisissez {balance} au plus.",
        Lang.EN: "This customer only owes {balance}. Enter {balance} at most.",
    },
    "due_in_past": {
        Lang.FR: "L'échéance ne peut pas être dans le passé.",
        Lang.EN: "The due date cannot be in the past.",
    },
    "op_not_found": {Lang.FR: "Opération introuvable.", Lang.EN: "Operation not found."},
    "cancel_negative": {
        Lang.FR: "Annulation impossible : annulez d'abord les remboursements qui suivent.",
        Lang.EN: "Cannot cancel: first cancel the repayments that follow.",
    },
    "person_not_found": {Lang.FR: "Particulier introuvable.", Lang.EN: "Person not found."},
    "person_receive_too_high": {
        Lang.FR: "Il ne vous doit que {balance}. Saisissez {balance} au plus.",
        Lang.EN: "They only owe you {balance}. Enter {balance} at most.",
    },
    "person_repay_too_high": {
        Lang.FR: "Vous ne lui devez que {balance}. Saisissez {balance} au plus.",
        Lang.EN: "You only owe them {balance}. Enter {balance} at most.",
    },
}


def set_language(header: str | None) -> Lang:
    """Choisit la langue d'après Accept-Language (« en-US,en;q=0.9 » → en) ; français sinon."""
    lang = DEFAULT
    for part in (header or "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in Lang._value2member_map_:
            lang = Lang(code)
            break
    _current.set(lang)
    return lang


def current_language() -> Lang:
    return _current.get()


def tr(key: str, **values: object) -> str:
    """Message `key` dans la langue de la requête en cours."""
    text = MESSAGES[key].get(_current.get()) or MESSAGES[key][DEFAULT]
    return text.format(**values) if values else text


class FieldHTTPException(HTTPException):
    """Erreur liée à un champ précis : l'interface l'affiche sous ce champ."""

    def __init__(self, status_code: int, detail: str, field: str) -> None:
        super().__init__(status_code, detail)
        self.field = field


def error(
    status_code: int, key: str, *, field: str | None = None, **values: object
) -> HTTPException:
    """Erreur HTTP avec un message traduit : `raise error(404, "user_not_found")`.

    Avec `field`, la réponse porte aussi le nom du champ : {"detail": "...", "field": "phone"}.
    """
    if field is not None:
        return FieldHTTPException(status_code, tr(key, **values), field)
    return HTTPException(status_code, tr(key, **values))


def field_error(status_code: int, exc: ValueError, field: str) -> HTTPException:
    """Erreur de règle (mot de passe, PIN, numéro…) rattachée au champ concerné."""
    return FieldHTTPException(status_code, str(exc), field)


class TranslatedError(ValueError):
    """Erreur de règle dont le message est traduit au moment où on l'affiche."""

    def __init__(self, key: str, **values: object) -> None:
        super().__init__(key)
        self.key = key
        self.values = values

    def __str__(self) -> str:
        return tr(self.key, **self.values)
