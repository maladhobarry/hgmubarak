# 0009. Organisations clientes isolées (multi-organisation)

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Le porteur du projet veut pouvoir vendre l'application à d'autres commerçants. Chaque client gère ses propres maisons ; ses données doivent être totalement isolées des autres. Choix validés : une base partagée, un numéro = un compte = une organisation, et un compte « plateforme » qui crée les organisations sans voir leurs données.

## Décision

**Isolation par PostgreSQL (sécurité par ligne, RLS)**
- Table `tenant` (organisation cliente). Colonne `tenant_id` sur les entités, comptes, rôles, droits, sessions et appareils.
- L'application se connecte sous le rôle `hgm_app` (`SET ROLE`), qui ne contourne pas les règles RLS.
- Chaque transaction reçoit l'organisation en cours (`app.tenant_id`). Règle sur chaque table : une ligne n'est visible et modifiable que si elle appartient à cette organisation.
- Sans organisation en cours, aucune ligne n'est visible : un oubli dans le code ne fuit rien.
- Le contournement (`app.bypass`) est réservé :
  - à la connexion (trouver un compte par son numéro, une session par son jeton) ;
  - aux opérations de la plateforme sur la table des organisations.
- `tenant_id` prend par défaut l'organisation en cours : une insertion ne peut pas atterrir ailleurs.

**Moindre privilège** : `hgm_app` n'a aucun droit de supprimer des entités, comptes, sessions ou appareils, ni de modifier le journal d'audit ou l'historique des connexions. Les déclencheurs « ajout seul » restent une deuxième barrière, même pour le propriétaire des tables.

**Unicité par organisation** : chaque organisation a sa SM01 et ses rôles « Gérant de branche », etc. Le numéro de téléphone reste unique sur toute la plateforme.

**Compte plateforme**
- Hors de toute organisation, sans rôle (contrainte en base).
- Il crée une organisation avec ses rôles fournis et son premier super administrateur, qui reçoit un mot de passe provisoire.
- Il peut désactiver une organisation : plus personne ne s'y connecte, et les données sont conservées.
- Il ne voit ni les boutiques, ni les comptes, ni les opérations des organisations.
- Création du compte : `make plateforme`.

**Journal d'audit** : il reste une seule chaîne, et chaque ligne porte l'organisation concernée (incluse dans l'empreinte).

**Données existantes** : elles rejoignent l'organisation « principale ».

## Conséquences

- Chaque nouvelle table métier doit avoir `tenant_id`, sa règle RLS et ses droits pour `hgm_app`, dans sa migration. Un test d'isolation l'accompagne.
- Une migration qui modifie des données doit le faire en propriétaire des tables, hors du rôle applicatif.
- En production, l'utilisateur de connexion doit pouvoir prendre le rôle `hgm_app` (la migration 0005 l'accorde à l'utilisateur qui migre).
- Le retour en arrière de la migration 0005 est refusé s'il existe des comptes plateforme ou plusieurs organisations.
- La double authentification du compte plateforme sera obligatoire, comme pour les administrateurs.
