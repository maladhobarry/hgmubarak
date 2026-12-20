# 0002. Montants en entiers, taux en décimal, arrondi bancaire unique

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Une application financière ne doit jamais perdre ni créer un franc par erreur d'arrondi. Les fournisseurs facturent en CNY, AED, USD ; la monnaie de référence est le XOF (sans décimales) ; le GNF sera ajouté.

## Décision

- Montant : entier dans la plus petite unité de la devise (`BIGINT` en base). XOF, XAF, GNF : 0 décimale ; USD, EUR, CNY, AED : 2.
- Taux : `NUMERIC(20,8)` en base, `Decimal` en Python, jamais de `float`.
- Conversion : un seul arrondi, à la fin, au plus proche avec les demis vers le pair (arrondi bancaire).
- Le taux utilisé est figé sur l'opération (exigence DEV-04).

## Conséquences

Tests de propriétés (Hypothesis) sur les invariants : addition exacte, total consolidé égal à la somme des caisses, conversion au taux 1 sans perte.
