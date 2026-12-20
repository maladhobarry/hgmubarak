# 0006. Organisation et codification des entités

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Exigences ORG-01 à ORG-05 et COD-01 à COD-05 du cahier des charges v2. Le porteur du projet a renommé « Maison centrale » en « Boutique mère ».

## Décision

- Niveaux : société mère, pays, boutique mère, branche, sous-branche (profondeur libre).
- Segments de code : `SM` + numéro, code pays ISO à 2 lettres, `BM` + numéro, `B` + numéro, `S` + numéro. Exemple : `SM01-SN-BM01-B02-S01`.
- Le serveur attribue le prochain numéro libre ; un numéro n'est jamais réutilisé.
- Table `entity` avec colonne `ltree` (`SM01.SN.BM01.B02`) et index GiST : « cette entité et tout ce qui est en dessous » en une requête.
- La base refuse toute modification du code, du chemin, du parent ou du type, et toute suppression (déclencheur `entity_guard`). Une entité se désactive avec un motif.
- Chaque création, modification, désactivation ou réactivation est inscrite au journal d'audit chaîné.
- Les routes `/entites` demandent une session (ADR 0007) : lecture pour toute personne connectée, écriture pour l'administrateur en attendant la grille des droits (DRT).

## Conséquences

Déplacer une branche sous un autre parent (ORG-04) demandera une opération dédiée, tracée, qui conserve l'ancien code dans l'historique ; elle n'est pas dans cette livraison.
