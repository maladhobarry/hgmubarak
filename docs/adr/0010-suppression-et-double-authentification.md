# 0010. Suppression de compte en deux temps et double authentification

- Statut : acceptée
- Date : 2026-12-20

## Contexte

Demandes du porteur du projet. Pas de suppression directe d'un compte : une demande, puis une validation par un administrateur, qui anonymise ; une purge seulement après un délai, et seulement par un administrateur. Double authentification pour les comptes sensibles (OWASP ASVS 5.0 V6, niveau L3).

## Décision

**Suppression en trois étapes**
1. *Demande* : une personne qui a le droit « Utilisateurs : Supprimer » demande la suppression d'un compte de son périmètre, avec un motif. Rien n'est effacé. La demande peut être annulée (droit Modifier) ou refusée (super administrateur).
2. *Validation* : un super administrateur valide.
   - Règle des quatre yeux : celui qui a demandé ne valide pas lui-même, sauf s'il est le seul super administrateur actif.
   - Le compte est anonymisé : nom remplacé, numéro remplacé par un identifiant sans valeur (le vrai numéro redevient libre), mot de passe et double authentification effacés, sessions fermées, appareils retirés.
   - La fiche reste, pour que les opérations et le journal d'audit gardent un auteur.
3. *Purge* : après `HGM_PURGE_AFTER_DAYS` jours (365 par défaut), un super administrateur efface les traces techniques : historique de connexions, sessions, appareils.
   - Seule la fonction PostgreSQL `purge_user_traces` peut le faire. Elle n'agit que sur un compte supprimé de l'organisation en cours.
   - Le rôle applicatif n'a aucun droit DELETE direct.

Le journal d'audit n'est jamais modifié : il garde les noms et numéros enregistrés avant la suppression. C'est une obligation de traçabilité financière, qui prime sur l'effacement.

**Double authentification (TOTP, RFC 6238)**
- Fonctionne avec toute application d'authentification : Google Authenticator, Microsoft Authenticator, Aegis…
- Obligatoire pour les super administrateurs, les auditeurs et le compte plateforme (`HGM_MFA_ENFORCED`, vrai par défaut). Facultative pour les autres. Pas demandée lors d'une connexion par code PIN, qui associe déjà un appareil autorisé et un code.
- Activation : le code QR est à scanner, puis un premier code juste active le secret. 8 codes de secours sont affichés une seule fois.
- À la connexion par mot de passe, la session reste « en attente » tant que le code n'est pas donné : seules les routes de double authentification répondent.
- Secret chiffré en base (Fernet, clé dérivée de `HGM_SECRET_KEY`). Codes de secours gardés sous forme d'empreinte, chacun utilisable une fois. Un code à 6 chiffres déjà utilisé est refusé.
- 5 codes faux bloquent le compte, comme 5 mots de passe faux.
- Téléphone perdu : un administrateur réinitialise la double authentification de la personne, avec un motif. Elle la réactivera à sa prochaine connexion.

## Conséquences

- Changer `HGM_SECRET_KEY` rend les secrets enregistrés illisibles : chaque personne concernée devra réactiver sa double authentification. À faire seulement avec une procédure.
- Pour tester en local sans application d'authentification : `HGM_MFA_ENFORCED=false` dans `.env`. Jamais en production.
