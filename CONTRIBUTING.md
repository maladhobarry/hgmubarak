# Contribuer

## Branches

- `main` est toujours déployable. On n'y pousse jamais directement.
- Une branche courte par tâche : `feat/lot0-codification`, `fix/arrondi-gnf`, `docs/adr-0004`.
- Fusion par demande de fusion (pull request) une fois l'intégration continue au vert et la relecture faite.

## Commits

- Format [Conventional Commits](https://www.conventionalcommits.org/fr/) : `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `security:`, `chore:`.
- Un commit = un changement cohérent, avec un message qui dit pourquoi.
- L'auteur des commits est le titulaire du dépôt.
- Citer le code d'exigence du cahier des charges quand il existe : `feat(caisse): solde en temps réel (CAI-03)`.

## Avant d'ouvrir une demande de fusion

1. `make check` passe sans erreur.
2. Les nouvelles règles métier ont leurs tests, qui citent le code d'exigence.
3. Toute migration Alembic générée a été relue et testée dans les deux sens (`upgrade`, `downgrade`).
4. Aucun secret, mot de passe ou donnée réelle dans le code, les tests ou les journaux.

## Relecture

La personne qui relit vérifie : exactitude des montants, contrôle des droits côté serveur, journal d'audit, messages en français simple, accessibilité. Les zones argent, droits et audit demandent une attention particulière.

## Décisions

Toute décision technique durable fait l'objet d'un fichier dans `docs/adr` (modèle : `docs/adr/0000-modele.md`).
