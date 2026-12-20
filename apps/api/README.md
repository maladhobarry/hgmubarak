# API HGMubarak

Serveur Python : FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17. Versions exactes dans `pyproject.toml` et `uv.lock`.

## Commandes

| Action | Commande |
| --- | --- |
| Installer | `uv sync` |
| Lancer en développement | `uv run uvicorn hgmubarak_api.main:app --reload` |
| Tests | `uv run pytest` |
| Tests avec base réelle | `HGM_DATABASE_URL=postgresql+psycopg://hgm:hgm@localhost:5432/hgm uv run pytest` |
| Formatage et analyse | `uv run ruff format . && uv run ruff check .` |
| Types | `uv run mypy` |
| Appliquer les migrations | `uv run alembic upgrade head` |
| Créer une migration | `uv run alembic revision --autogenerate -m "description"` |

## Règles

- Montants en entiers dans la plus petite unité de la devise ; taux en `Decimal` (voir `money.py`).
- Toute migration est relue : une migration générée automatiquement n'est jamais fusionnée sans lecture.
- Le journal d'audit est en ajout seul ; la base refuse toute modification ou suppression.
- Aucun secret dans le code ni dans `alembic.ini` : tout passe par les variables `HGM_*`.
