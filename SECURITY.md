# Sécurité

HGMubarak manipule de l'argent et des données personnelles. Référentiel : OWASP ASVS 5.0, niveau 2 pour l'ensemble, niveau 3 pour la connexion, les droits, l'audit et les pièces.

## Signaler une faille

Ne pas ouvrir de ticket public. Écrire au titulaire du dépôt par message privé GitHub (Security > Report a vulnerability) avec : ce qui est touché, comment reproduire, l'impact estimé. Réponse sous 72 heures.

## Règles permanentes

- Aucun secret dans le dépôt : variables `HGM_*` par environnement ; fichiers secrets chiffrés (SOPS + age) le jour où il y en aura.
- Droits vérifiés côté serveur à chaque requête ; refus par défaut.
- Journal d'audit en ajout seul, scellé par chaîne d'empreintes ; la base refuse modification et suppression.
- Journaux techniques sans mot de passe, PIN, jeton ni donnée bancaire (masquage automatique dans `logging.py`).
- Dépendances à versions exactes, verrouillées (`uv.lock`, `pnpm-lock.yaml`), surveillées par Dependabot et auditées en intégration continue.
- Test d'intrusion indépendant avant la première mise en production.
