# 0011. Caisses, mouvements, clients et particuliers (lot 1)

- Statut : acceptée
- Date : 2026-12-21

## Contexte

Lot 1 du cahier des charges (CAI, CRE, PAR, PRM). Choix validés par le porteur du projet le 21 décembre 2026 :
- une seule caisse par entité, filtrable par mode de paiement, type de mouvement, date, personne, branche et sous-branches ;
- « en transit » seulement entre deux entités différentes ;
- taux du jour par un service gratuit, modifiable ;
- plafond de crédit dépassé : alerte sans blocage, gérant prévenu.

## Décision

**Argent**
- Un montant est un entier en FCFA (monnaie de référence, sans décimales). Un taux est un `Numeric(24,10)`, jamais un nombre à virgule flottante.
- Une saisie en devise garde le montant d'origine, le taux appliqué et la contre-valeur, arrondie une seule fois (arrondi bancaire). Le taux est figé sur le mouvement.
- Aucun solde n'est enregistré : tout se calcule à partir des mouvements (CAI-03).

**Caisses**
- La caisse d'une entité est l'ensemble de ses mouvements ; le mode de paiement est noté sur chacun. Le solde se lit en total et par mode.
- Une sortie ne dépasse jamais ce qu'il y a dans ce mode. La ligne de l'entité est verrouillée (`SELECT … FOR UPDATE`) le temps de l'écriture : deux sorties simultanées ne peuvent pas vider deux fois la caisse.
- Entre deux entités (boutique mère, sous-entité ou entité voisine) : le mouvement est « envoyé », l'argent quitte la caisse de départ, il est « en transit » des deux côtés, puis le destinataire confirme et l'argent entre dans sa caisse. L'émetteur peut annuler un envoi pas encore reçu. Total consolidé = caisses + transit.
- Changement de mode dans la même caisse (espèces → Wave) : immédiat, sans transit.

**Rien ne s'efface (AUD-03)**
- `cash_movement`, `credit_op`, `person_op` et `exchange_rate` sont en ajout seul : un déclencheur refuse UPDATE et DELETE, et le rôle applicatif n'a que SELECT et INSERT.
- Une erreur se corrige par une opération d'annulation, motivée, liée à l'originale ; les deux restent visibles. Les heures d'écriture viennent de `clock_timestamp()` : l'ordre des opérations est exact même dans une transaction.

**Clients et crédits**
- « Donner » (vente à crédit) ne touche pas la caisse ; « Recevoir » y fait entrer l'argent.
- Un remboursement va d'abord sur la dette la plus ancienne. L'imputation se recalcule à chaque lecture en rejouant les opérations (rien à corriger après une annulation). L'écran de confirmation la montre avant d'enregistrer (`dry_run`).
- Statut calculé : soldé, à jour, échéance proche (3 jours), en retard (en jours), plafond dépassé. Ancienneté des créances par tranches 0–30, 31–60, 61–90, plus de 90 jours.
- Plafond dépassé : alerte à la saisie, opération permise, trace `credit.plafond_depasse` au journal d'audit pour le gérant (la notification arrivera avec le lot des messages).
- Un client appartient à l'organisation, avec un numéro unique. Les listes ne montrent que le périmètre de chacun ; une autre branche le retrouve par son numéro exact. Le détail par branche ne montre que les branches du périmètre.

**Particuliers** : je prête, j'emprunte, il me rembourse, je rembourse. Chaque opération passe par la caisse avec un mode. On ne reçoit pas plus que ce qui est dû, on ne rembourse pas plus que ce qu'on doit.

**Taux du jour**
- Services gratuits, au choix dans les paramètres : ExchangeRate-API en accès libre (par défaut, une fois par jour, attribution demandée) ou Frankfurter (BCE) ; ou aucun, saisie manuelle.
- Seules ces adresses fixes sont appelées ; délai de 10 secondes ; réponse limitée à 200 Ko ; chaque taux vérifié. En cas d'échec rien n'est enregistré, le dernier taux connu est proposé et signalé.
- Tâche planifiée `make taux` (toutes les heures) : chaque organisation est servie une fois par jour, à partir de l'heure choisie. Un taux saisi à la main remplace celui du service pour la journée. L'euro est en parité fixe (655,957 FCFA).

**Droits** : modules « caisses », « credits » et « parametres » de la grille (ADR 0008). Supprimer = annuler avec un motif. Confirmer une réception demande le droit Créer sur la caisse qui reçoit. L'émetteur annule son propre envoi ; sinon il faut le droit Supprimer.

## Conséquences

- Les soldes sont toujours justes, mais se recalculent à chaque lecture. Au-delà de quelques centaines de milliers de mouvements, un instantané par jour pourra être ajouté sans changer la règle.
- Les employés (EMP, souhaitable) suivront le modèle des particuliers, reliés à un compte utilisateur.
