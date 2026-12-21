# HGMubarak

Plateforme de gestion financière pour une boutique mère et ses branches : caisses, mouvements, crédits clients, comptes fournisseurs en devises, pièces avec QR, tableaux de bord. Sans gestion de stock dans cette version.

Références : cahier des charges v2 et dossier de choix techniques (liens dans `docs/README.md`).

## Contenu du dépôt

| Dossier | Rôle |
| --- | --- |
| `apps/api` | Serveur Python : FastAPI, SQLAlchemy 2, Alembic, PostgreSQL |
| `apps/web` | Interface : React, Vite, TypeScript |
| `docs/adr` | Décisions d'architecture, une par fichier |
| `.github` | Intégration continue, contrôles de sécurité, modèles |

## Démarrer

Prérequis : Python 3.13 avec [uv](https://docs.astral.sh/uv/), Node.js 22 avec pnpm 10, PostgreSQL 17 (ou Docker).

```bash
make setup     # installe les dépendances aux versions verrouillées
make db        # lance PostgreSQL 17 dans Docker
make migrate   # applique les migrations Alembic
make seed      # crée deux organisations et des comptes de démonstration (données fictives)
make plateforme  # crée un compte plateforme réel (saisie masquée), aussi en production
make taux      # récupère le taux du jour (tâche à planifier toutes les heures)
make dev       # lance l'API (port 8010) et l'interface (port 5173)
make check     # formatage, analyse, types et tests : à lancer avant chaque demande de fusion
```

Copier `.env.example` en `.env` et l'adapter. Aucun secret réel dans le dépôt.

Comptes de démonstration créés par `make seed` (mot de passe `demo-hgm-2026`, refusé en production) :

| Numéro | Compte | Pour tester |
| --- | --- | --- |
| 77 000 00 00 | Plateforme | Créer et suspendre des organisations clientes, sans voir leurs données |
| 77 000 00 01 | Administrateur, Organisation principale | Organisation, utilisateurs et droits |
| 77 000 00 02 | Caissière, Branche 1 | Sa caisse : entrée, sortie, versement ; clients ; code PIN dans « Mon compte » |
| 77 000 00 03 | Gérant, Branche 1 | Ne voit que sa branche |
| 77 000 00 04 | Responsable, Boutique mère Dakar | Toutes les caisses de la boutique mère, argent en transit à confirmer |
| 77 000 00 11 | Administrateur, Boutiques Diallo | Une autre organisation : rien de commun avec la principale |

Les administrateurs, auditeurs et le compte plateforme doivent activer la double authentification à leur première connexion (application Google Authenticator, Microsoft Authenticator…). Pour tester sans téléphone en local seulement : `HGM_MFA_ENFORCED=false` dans `.env`.

L'interface existe en français et en anglais (bouton FR / EN) ; les messages du serveur suivent la langue choisie.

## Règles de travail

Voir `CONTRIBUTING.md` (branches, commits, relecture) et `SECURITY.md` (signaler une faille).
