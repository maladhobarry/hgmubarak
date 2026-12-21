"""Catalogue des droits (module DRT, ADR 0008) : parties de l'application et actions possibles.

Les codes sont stables (enregistrés en base) ; les libellés sont dans l'interface (traduisibles).
"""

from enum import StrEnum


class Module(StrEnum):
    ORGANISATION = "organisation"
    CAISSES = "caisses"
    CREDITS = "credits"
    FOURNISSEURS = "fournisseurs"
    PIECES = "pieces"
    TABLEAUX = "tableaux"
    PARAMETRES = "parametres"
    AUDIT = "audit"
    UTILISATEURS = "utilisateurs"


class Action(StrEnum):
    LIRE = "lire"
    CREER = "creer"
    MODIFIER = "modifier"
    SUPPRIMER = "supprimer"  # annuler avec un motif : rien n'est effacé
    VALIDER = "valider"
    EXPORTER = "exporter"


# Actions autorisées pour un rôle en lecture seule (auditeur).
READ_ONLY_ACTIONS = frozenset({Action.LIRE, Action.EXPORTER})

Grant = tuple[Module, Action]


def grants(spec: dict[Module, str]) -> frozenset[Grant]:
    """{Module.CAISSES: "LCMV"} -> droits ; L C M S V E = lire, créer, modifier, supprimer…"""
    letters = {
        "L": Action.LIRE,
        "C": Action.CREER,
        "M": Action.MODIFIER,
        "S": Action.SUPPRIMER,
        "V": Action.VALIDER,
        "E": Action.EXPORTER,
    }
    return frozenset((module, letters[c]) for module, codes in spec.items() for c in codes)


ALL_GRANTS = frozenset((m, a) for m in Module for a in Action)


def permission_map(granted: frozenset[Grant]) -> dict[str, list[str]]:
    """Droits sous forme lisible par l'interface, dans l'ordre du catalogue."""
    return {
        module.value: [a.value for a in Action if (module, a) in granted]
        for module in Module
        if any((module, a) in granted for a in Action)
    }
