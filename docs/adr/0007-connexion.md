# 0007. Connexion : mot de passe, code PIN sur appareil autorisé, sessions

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Exigences AUT du cahier des charges v2. Référence : OWASP ASVS 5.0, niveau L3 pour l'authentification. Les utilisateurs sont souvent peu à l'aise avec l'informatique ; les caissiers se reconnectent plusieurs fois par jour sur l'appareil de la boutique.

## Décision

**Identifiant et mot de passe**
- Identifiant : le numéro de téléphone, enregistré au format international (`+221771234567`). Un numéro saisi sans indicatif est sénégalais.
- Mot de passe : 8 à 128 caractères, sans règle de composition (ASVS V6.2). Refusés : les mots de passe très courants et ceux qui contiennent le numéro de téléphone.
- Empreinte Argon2id (argon2-cffi), recalculée à la connexion si les paramètres changent.
- Numéro inconnu et mot de passe faux donnent le même message et la même durée de réponse.
- Après 5 erreurs, le compte est bloqué ; seul un administrateur le débloque, avec un motif inscrit au journal d'audit.
- Un compte créé par l'administrateur reçoit un mot de passe provisoire lisible (`abcd-efgh-jkmn`), à changer avant tout autre usage.

**Code PIN (caissiers uniquement)**
- 4 chiffres ; les suites trop simples (0000, 1234, 9876…) sont refusées.
- Valable seulement sur un appareil autorisé : un cookie HttpOnly (`identifiant.secret`, 1 an, limité au chemin `/auth`) désigne l'appareil ; seule l'empreinte SHA-256 du secret est en base.
- Activé ou changé uniquement depuis une session ouverte par mot de passe.
- Après 5 erreurs, le PIN est bloqué sur cet appareil ; la caissière se reconnecte par mot de passe et choisit un nouveau PIN.
- L'administrateur peut retirer un appareil à distance (perte, vol) : le PIN n'y marche plus et ses sessions ferment.

**Sessions**
- Jeton aléatoire de 256 bits dans un cookie HttpOnly, SameSite=Lax, Secure hors développement (`__Host-hgm_session`). Seule son empreinte SHA-256 est en base.
- Fermeture après 15 minutes sans activité (réglable) et au bout de 12 heures au maximum. L'interface revient aussi d'elle-même à l'écran de connexion après la même durée d'inactivité.
- Changer son mot de passe ferme ses autres sessions ; une réinitialisation par l'administrateur les ferme toutes.

**Protection CSRF** : toute écriture (POST, PATCH, PUT, DELETE) doit porter l'en-tête `X-HGM-Client`. Un site tiers ne peut pas l'envoyer sans autorisation CORS, accordée aux seules origines de `HGM_CORS_ORIGINS`.

**Traçabilité**
- Table `login_event` en ajout seul (déclencheur) : chaque tentative, réussie ou non, avec la raison, l'adresse IP et le navigateur.
- Journal d'audit chaîné : blocage, déblocage, création de compte, changement et réinitialisation de mot de passe, autorisation et retrait d'appareil, blocage de PIN.

**Premier administrateur** : `make admin`, saisie masquée, aussi utilisable sur le serveur de production.

**Droits provisoires** : lecture pour toute personne connectée, écriture et gestion des comptes pour l'administrateur. La grille module × action (DRT) remplacera ce contrôle.

## Conséquences

- Pas encore de double authentification (TOTP) pour l'administrateur et l'auditeur : prévue avec le module des droits, avant la mise en production.
- Pas de limitation de débit par adresse IP dans l'application : elle sera faite par une règle Cloudflare (gratuite) devant l'API.
- Les messages d'erreur du serveur sont en français. Pour le wolof, ils recevront un code stable que l'interface traduira.
