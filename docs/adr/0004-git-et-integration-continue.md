# 0004. Git, relecture et intégration continue

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Dépôt GitHub privé sur le compte personnel du porteur du projet, sans plan payant. La protection de branche et la relecture obligatoire ne sont pas disponibles sur un dépôt privé gratuit.

## Décision

- GitHub Flow, Conventional Commits, le titulaire du dépôt est l'auteur des commits.
- La discipline remplace la protection technique : aucune fusion sans intégration continue au vert ni relecture.
- Intégration continue GitHub Actions : formatage, analyse, types, tests (dont migrations sur PostgreSQL 17), construction, audit des dépendances (pip-audit, pnpm audit), recherche de secrets (Gitleaks), analyse statique (Semgrep).
- Peu d'actions tierces, pour limiter le risque de chaîne d'approvisionnement ; Dependabot met à jour actions et dépendances chaque semaine.

## Conséquences

Si l'équipe grandit ou si une erreur passe en `main`, reconsidérer le plan GitHub Pro ou Team pour imposer la protection de branche.
