# 0003. Journal d'audit en ajout seul, scellé par chaîne d'empreintes

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Un auditeur doit pouvoir prouver qui a fait quoi, et qu'aucune trace n'a été modifiée ou effacée (exigences AUD-01 à AUD-04).

## Décision

- Table `audit_log` dans PostgreSQL ; un déclencheur refuse UPDATE, DELETE et TRUNCATE.
- Chaque ligne porte `prev_hash` et `row_hash = SHA-256(prev_hash | contenu canonique)`.
- Une vérification de la chaîne (`verify_chain`) signale la première ligne altérée ou manquante.
- Export chiffré quotidien vers un stockage externe (Cloudflare R2), à mettre en place au lot 0.
- Durée de conservation proposée : 10 ans, à confirmer avec un juriste.

## Conséquences

Une erreur ne se corrige jamais en modifiant l'audit : on ajoute une nouvelle ligne (annulation motivée). Le rôle de base de données de l'application ne recevra que le droit INSERT et SELECT sur cette table.
