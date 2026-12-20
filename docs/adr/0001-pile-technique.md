# 0001. Pile technique : Python pour le serveur, TypeScript pour l'interface

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Le dossier de choix techniques proposait TypeScript partout (NestJS + Drizzle). Le porteur du projet a choisi Alembic pour les migrations, donc un serveur Python.

## Décision

- Serveur : Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic, structlog. Dépendances gérées par uv, versions exactes dans `pyproject.toml` et `uv.lock`.
- Base : PostgreSQL 17, extension `ltree` pour l'arbre des entités, sécurité par ligne (RLS) dès le lot 0.
- Interface : React, Vite, TypeScript, application web installable (PWA). Dépendances gérées par pnpm, versions exactes.
- Mobile (plus tard) : React Native. Le client TypeScript de l'API sera généré à partir du schéma OpenAPI de FastAPI, pour que l'interface et le mobile restent alignés sur le serveur sans recopier les types.

## Conséquences

- Deux langages : les règles d'argent vivent dans le serveur (`money.py`) ; l'interface ne fait que de l'affichage (`format.ts`).
- Le contrat entre serveur et interface est le schéma OpenAPI, vérifié en intégration continue.
