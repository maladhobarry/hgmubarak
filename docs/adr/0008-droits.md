# 0008. Droits : rôles, grille par module et par action, périmètre

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Exigences DRT du cahier des charges v2 et maquette « Droits » validée (lot 0). Référence : OWASP ASVS 5.0, niveau L3 pour le contrôle d'accès (V8).

## Décision

**Grille**
- 9 parties de l'application : organisation, caisses, crédits, fournisseurs, pièces, tableaux de bord, paramètres, journal d'audit, utilisateurs et droits.
- 6 actions : lire, créer, modifier, supprimer (= annuler avec un motif, rien n'est effacé), valider, exporter.
- Rien n'est permis sans être coché. Le serveur vérifie chaque route ; l'interface ne fait que masquer ce qui n'est pas permis.

**Rôles** (tables `role` et `role_permission`)
- Fournis : super administrateur, responsable boutique mère, gérant de branche, caissier, auditeur. Grilles par défaut reprises de la maquette.
- Super administrateur : tous les droits, grille non modifiable. Seul à modifier les rôles.
- Auditeur : lecture seule ; seules les actions Lire et Exporter peuvent être cochées.
- Caissier : seul rôle fourni qui autorise la connexion par code PIN.
- « Copier ce rôle » crée un nouveau rôle à partir d'une grille existante.
- Une modification de grille s'applique immédiatement (les droits sont relus à chaque requête).

**Périmètre**
- Chaque personne est rattachée à une entité, ou à toute l'organisation.
- Selon son rôle, elle voit son entité et ses sous-entités, ou son entité seule (caissier).
- Hors de son périmètre, une entité ou un compte est « introuvable » (404) : on ne révèle pas son existence.

**Garde-fous contre l'élévation de droits**
- On ne gère que les comptes de son périmètre.
- On n'attribue qu'un rôle dont on possède soi-même tous les droits.
- Seul un super administrateur crée, modifie ou débloque un super administrateur.
- Personne ne change son propre rôle ou rattachement, ni ne désactive son propre compte.
- Changer le rôle ou le rattachement d'une personne ferme ses sessions : les nouveaux droits s'appliquent à sa reconnexion.

**Traçabilité** : chaque changement de rôle, de grille ou de compte est inscrit au journal d'audit avec son auteur, l'avant et l'après.

## Conséquences

- La sécurité par ligne de PostgreSQL (RLS) viendra avec les premières données financières (caisses), en complément de ce contrôle applicatif.
- La double authentification (TOTP) de l'administrateur et de l'auditeur est la prochaine étape.
