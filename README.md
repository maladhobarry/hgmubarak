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
make seed      # crée une organisation et deux comptes de démonstration (données fictives)
make admin     # crée un vrai administrateur (saisie masquée), aussi en production
make dev       # lance l'API (port 8010) et l'interface (port 5173)
make check     # formatage, analyse, types et tests : à lancer avant chaque demande de fusion
```

Copier `.env.example` en `.env` et l'adapter. Aucun secret réel dans le dépôt.

Comptes de démonstration créés par `make seed` (mot de passe `demo-hgm-2026`, refusé en production) :

| Numéro | Rôle | Pour tester |
| --- | --- | --- |
| 77 000 00 01 | Administrateur | Organisation en modification |
| 77 000 00 02 | Caissière (Branche 1) | Organisation en lecture, code PIN dans « Mon compte » |

## Règles de travail

Voir `CONTRIBUTING.md` (branches, commits, relecture) et `SECURITY.md` (signaler une faille).
