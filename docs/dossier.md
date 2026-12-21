# Dossier de carnet — tel que construit (version 2.11.0)

Rédigé le 11/11/2026 pour la 2.6.4 à partir du code ; remis à jour le même jour pour la 2.8.4, puis pour la 2.9.0 (réorganisation en six onglets, codée sans dossier préalable à la demande de Julien). Six sections, puis les écarts par rapport au socle commun (`baloodusudouest/socle`).

Ce dossier décrit ce qui existe. Le détail de conception de la 2.8 est dans `docs/2.8-dossier.md`, l'avis du conseil dans `docs/2.8-conseil.md`, l'essai sur le vrai iCloud dans `docs/essai-2.8.md`.

---

## 1. Besoin

**À quoi sert carnet.** Garder des fiches de contacts propres et uniformes dans iCloud, qui reste la seule source : carnet relit iCloud, propose des corrections, relie chaque personne à Immich, à l'arbre (Gramps Web, géré par Racines, lu sans jamais y écrire) et aux réseaux, puis écrit dans iCloud ce que Julien a validé.

**Pour qui.** Un seul utilisateur, sur iPhone et sur PC, par le réseau local ou Tailscale.

**Ce que fait la version 2.8.4.**

| Fonction | Ce qu'elle fait |
|---|---|
| Lecture d'iCloud | Lit toutes les cartes et les groupes par CardDAV ; garde la carte d'origine pour réécrire sans rien perdre |
| À traiter | Boîte unique des points à trancher : fiche modifiée, créée ou supprimée sur l'iPhone, conflit, doublon, forme à uniformiser, émoji sans groupe, liaison Immich proposée, date différente selon les services, nom différent, rapprochement réseau, liens familiaux, genre à préciser et lien à accorder au genre (2.22), import |
| Modification | Édition d'une fiche avec aperçu de « ce qui part dans iCloud » avant écriture ; annulation possible pendant 10 secondes |
| Fusion | Réunir deux fiches en une ; liaisons, photo, affiche et relation LinkedIn suivent |
| Attentes et manques | Un tableau dit quelles informations chaque groupe doit avoir ; les manques s'affichent par ligne dans À traiter ; exception possible par fiche ; validation d'une fiche entière |
| Champs de la carte | Tous ceux de la fiche de l'iPhone (2.24) : titre, prénom, second prénom, nom, suffixe, nom de naissance, surnom, phonétiques et prononciations, société, service, fonction, numéros, courriels, URL, adresses, anniversaire, fête, mariage, décès, dates libres à libellé, noms associés, profils sociaux, messageries instantanées, notes, listes ; sonnerie et son SMS en lecture seule. Pas les pronoms (chiffrés par Apple) |
| Genre (2.22) | Femme, homme ou autre, gardé dans carnet ; repris de l'arbre s'il n'est pas choisi dans carnet (3.23 : jamais écrit dans l'arbre) ; décide de frère / sœur / « frère ou sœur » et de père / mère / parent |
| Fête et dates de famille | Fête d'après un calendrier embarqué ; mariage et décès de l'arbre écrits dans iCloud (remplir, jamais écraser ; 3.23 : jamais dans l'arbre) ; deux interrupteurs, journal et « Défaire » |
| Sociétés | Logo choisi une fois par société ; noms de société écrits de plusieurs façons proposés à l'harmonisation |
| Suppression | Une fiche se supprime depuis sa modification, toujours après confirmation, annulable 10 secondes |
| Liaisons | Une personne Immich et une personne de l'arbre par contact ; liaisons sûres faites seules la nuit |
| Réseaux | LinkedIn (API ou fichier), Telegram (import ponctuel), Facebook et Instagram (archives), X et WhatsApp (saisie sur la fiche) |
| Photos | Portrait recadré depuis les visages Immich, affiche plein écran pour l'iPhone, logo de société ; onglet Photos pour les traiter par lots, logo glissé ou collé |
| Nuit | Chaque nuit : sauvegarde, relecture d'iCloud, écritures sûres, liaisons sûres, copie Synology Contacts |
| Sauvegardes | Copie d'iCloud avant la première écriture du jour et chaque nuit ; comparaison et restauration fiche par fiche ; export `.vcf` |
| Sorties | Copie vers Synology Contacts, contacts d'urgence vers le kit d'urgence, routes `/ha/…` pour Home Assistant (contacts, anniversaires et mariages, fêtes, invité, portraits) |

**Non-objectifs constatés.** Pas de multi-utilisateur. Pas d'import Gmail ni Outlook (retirés en 2.0). Pas d'écriture automatique d'une modification faite sur l'iPhone : tout repasse par « À traiter ». Aucune suppression automatique : une fiche n'est supprimée que sur demande confirmée.

---

## 2. Technique

| Élément | Choix |
|---|---|
| Back | Python 3.12, FastAPI, Uvicorn ; 39 fichiers dans `app/`, environ 9 800 lignes |
| Front | Svelte 5, Vite 6, Tailwind 4, JavaScript ; 8 écrans et 13 composants, environ 3 500 lignes ; composants et styles faits main, fenêtre et cases natives du navigateur |
| Base | SQLite, fichier `carnet2.db` dans `/state` |
| Image | Dockerfile en 3 étapes, publiée sur `ghcr.io/baloodusudouest/carnet` avec les étiquettes `latest`, version et commit |
| Déploiement | Service `carnet` de `homelab.yml`, port 8096, Watchtower désactivé (carnet écrit dans iCloud) |
| Tests | 101 tests du back sur des contacts fictifs, 25 tests d'interface dans un vrai navigateur (PC et iPhone), lancés par GitHub Actions |

**Services externes.**

| Service | Protocole | Sens | Réglage |
|---|---|---|---|
| iCloud Contacts | CardDAV | lecture et écriture | `CARNET_ICLOUD_USER`, `CARNET_ICLOUD_PASSWORD` (mot de passe d'application) |
| Immich | API REST | lecture, écriture des noms et dates de naissance, album d'affiches | `CARNET_IMMICH_CLE` |
| Arbre (Gramps Web, Racines) | Gramps Web API, jeton (`/api/token/`), une lecture complète par passage | lecture seule (3.23 : aucune écriture) | `CARNET_GRAMPS_URL`, `CARNET_GRAMPS_UTILISATEUR`, `CARNET_GRAMPS_PASSWORD` |
| Synology Contacts | CardDAV | écriture (copie) | `CARNET_SYNOLOGY_URL`, `CARNET_SYNOLOGY_PASSWORD` |
| LinkedIn | API de portabilité (OAuth) ou fichier | lecture | `CARNET_LINKEDIN_CLIENT_ID`, `CARNET_LINKEDIN_CLIENT_SECRET` |
| Telegram | Telethon, session en mémoire | lecture ponctuelle | `CARNET_TELEGRAM_API_ID`, `CARNET_TELEGRAM_API_HASH` |
| Kit d'urgence | fichier partagé + appel HTTP | écriture | `KIT_URL`, `MAISON_JETON` (2.26) |
| Home Assistant | carnet est interrogé, jeton porteur | lecture par HA | `CARNET_HA_TOKEN` |

**Connexion.** Un mot de passe (`MAISON_PASSWORD` depuis la 2.26, commun aux applis, 12 caractères au moins), cookie de session signé valable 30 jours ; « Se déconnecter » invalide tous les cookies. Délai de 1 seconde par essai, 5 secondes après 5 échecs. Les routes `/ha/…` demandent un jeton distinct.

**Garde-fous d'écriture.** Verrou tenu pendant toute une opération. Contrôle de version de la carte (ETag) avant et après écriture. Coupe-circuit si la lecture d'iCloud est partielle ou si plus de 5 % des fiches disparaissent. Pause de 15 minutes après un refus d'identifiants iCloud. Plafonds de créations et de modifications la nuit. Mode lecture seule (`MAISON_LECTURE_SEULE`, ou `CARNET_LECTURE_SEULE` pour carnet seul). Écritures automatiques de la 2.8 derrière deux interrupteurs, journalisées avec la valeur d'avant ; l'arbre relu juste avant (3.23 : seules les cartes iCloud sont écrites).

---

## 3. Parcours des clics et des écrans

Adresses de la forme `#/page/…`. Largeur de 900 px et plus : mode PC (liste et détail côte à côte). En dessous : mode iPhone (un écran à la fois).

### Vue d'ensemble

```mermaid
flowchart TD
  C[Connexion] -->|mot de passe juste| T[À traiter]
  T <-->|onglets| L[Contacts]
  L <-->|onglets| G[Groupes]
  G <-->|onglets| P[Photos]
  P <-->|onglets| X[Connexion : les services]
  X <-->|onglets| R[Réglages]
  T -->|tuile| TL[Liste de la tuile]
  T -->|tuile Pas de groupe| L
  X -->|différences| T
  T -->|nom du contact| F[Fiche]
  T -->|ligne de manque| L
  T -->|Comparer et réunir| U[Fusion]
  L -->|ligne d'un contact| F
  L -->|Importer| I[Fenêtre d'import]
  F -->|Réunir avec une autre fiche| U
  F -->|Supprimer, après confirmation| L
  U -->|Réunir en une fiche / Abandonner| T
  R -->|Se déconnecter| C
```

**Navigation permanente.** Depuis la 3.26.0 (charte commune 0.17.0), un rail : À traiter (chiffre : seulement ce qui attend une décision), Contacts, Groupes, Photos, Connexion, Réglages. L'appli s'ouvre sur **Contacts** (écran principal). Les informations à compléter (contact incomplet, sans anniversaire, genre, lieux) sont dans « À compléter » (`#/completer`). Sur iPhone : barre du bas, six icônes sans nom, version en bas de Réglages. Sur PC : rail à gauche avec les noms, version en bas du rail. Connexion : une fiche par service (l'ancien écran Outils est fondu dedans) ; Réglages par blocs avec le Journal commun.

**Message bref.** Après chaque écriture, un message apparaît en bas 4 secondes ; il porte un bouton « Annuler » pendant 10 secondes quand l'écriture est réversible ; une erreur reste 8 secondes.

### Mot de passe (écran d'entrée)

| Geste | Effet | Écran suivant |
|---|---|---|
| Saisir le mot de passe, valider | Session ouverte | À traiter |
| Mot de passe faux | Message d'erreur après le délai | Connexion |

### À traiter (`#/a-traiter`, écran d'ouverture)

| Geste | Effet | Écran suivant |
|---|---|---|
| Tuile (une par type, affichée seulement si elle a quelque chose) | Ouvre la liste de ce type | Liste de la tuile |
| Tuile « Pas de groupe » | Ouvre Contacts, filtré sur les fiches sans groupe | Contacts |
| « ‹ Toutes les tuiles » | Revient à la grille | À traiter |
| Bouton de lot, dans une tuile qui le permet (Réseaux, Mise en forme, Immich, Imports) | Annonce l'effet, puis traite tous les points visibles | À traiter |
| PC : clic sur un point du sommaire | Affiche le point à droite | À traiter |
| Nom du contact dans un point | Ouvre la fiche | Fiche |
| Bouton plein d'un point | Applique la réponse attendue (voir tableau suivant) | À traiter, point retiré |
| Second bouton d'un point | Applique l'autre réponse | À traiter, point retiré |

**Réponses par motif.** Le bouton plein est cité en premier.

| Motif | Boutons |
|---|---|
| Fiche modifiée sur l'iPhone | Garder ; Revenir à avant |
| Fiche créée sur l'iPhone | Garder ; Corriger (ouvre la fiche) |
| Fiche supprimée sur l'iPhone | Confirmer la suppression ; Remettre la fiche |
| Conflit | Garder l'iPhone ; Écrire ma version |
| Import | Créer dans iCloud ; Ignorer |
| Doublon | Comparer et réunir (ouvre Fusion) ; Pas la même personne |
| Liaison Immich | Lier ; Pas lui |
| Date différente | Écrire partout (après choix d'une date) ; Ignorer |
| Nom différent | Renommer dans le service ; Ignorer |
| Rapprochement réseau | Lier ; Lier et ajouter le numéro ; Pas lui |
| Liens familiaux | Ajouter à la fiche ; Ignorer |
| Femme ou homme ? (2.22) | Femme ; Homme ; Autre ; Ignorer ; par lot : Enregistrer les genres proposés (2.22.3) |
| Lien à accorder au genre (2.22) | Corriger ; Laisser comme ça |
| Forme, émoji, LinkedIn | Appliquer ; Ignorer |
| Date de mariage manquante | Écrire la date (des deux côtés) ; Pas de mariage ni PACS |
| Dates de mariage ou de décès différentes | Écrire partout (après choix) ; Ignorer |
| Société écrite de plusieurs façons | Écrire sur N fiches (après choix de l'écriture) ; Pas la même société |

**Tuiles (2.9.0).** Changé sur l'iPhone (modifiée, nouvelle, supprimée, conflit) ; Pas de groupe ; Immich non synchronisé (liaison à confirmer, nom ou naissance qui diffère d'Immich) ; Racines non synchronisé (3.23, clé `arbre` : liens familiaux, mariage manquant, nom qui diffère de l'arbre) ; Doublons ; Sociétés ; Mise en forme ; Liens à corriger (2.22 : lien à accorder au genre) ; Genre à préciser (2.22.3 : toute personne sans genre, hors compteur, genre proposé d'après le prénom et validé par lot) ; Réseaux ; Imports ; Contact incomplet.

**Contact incomplet.** La tuile montre une ligne par information manquante avec son nombre de fiches ; une ligne ouvre Contacts filtré. Elle ne compte pas dans le compteur de l'onglet ; « Pas de groupe » y compte.

### Contacts (`#/contacts`)

| Geste | Effet | Écran suivant |
|---|---|---|
| Champ de recherche | Filtre par nom, société, numéro | Contacts |
| Prénom / Nom | Change le tri, retenu sur l'appareil | Contacts |
| Menu Groupes | Filtre par groupe | Contacts |
| Filtres de manque | Un par information du tableau des attentes, plus « Sans groupe », « Sans union déclarée », « Décédés », « À revoir », « Validées » | Contacts |
| Importer | Ouvre la fenêtre d'import : dépôt du fichier, annonce de ce qui est reconnu, puis « Importer » ; mode opératoire par type de fichier | Contacts |
| Lettre de l'index (tranche sur PC, index au pouce sur iPhone) | Saute à la lettre | Contacts |
| Ligne d'un contact | iPhone : ouvre la fiche. PC : l'affiche à droite | Fiche |

### Fiche (`#/contacts/<identifiant>`)

Six blocs empilés : points à traiter de cette fiche, informations, complétude, plateformes, liaisons, photo et affiche, réunir. Une croix (†) précède le nom d'une personne décédée.

| Geste | Effet | Écran suivant |
|---|---|---|
| « Contacts » (iPhone) | Retour à la liste | Contacts |
| Stylo | Passe en modification | Fiche (édition) |
| En modification : « Ajouter un champ » (2.24) | Fait apparaître un champ rare (titre, second prénom, suffixe, nom de naissance, phonétiques…), comme sur l'iPhone | Fiche (édition) |
| Voir les changements | Affiche « Ce qui part dans iCloud » | Fiche (aperçu) |
| Écrire dans iCloud | Écrit, message avec Annuler | Fiche |
| Continuer à modifier / Abandonner | Retour à l'édition / à la lecture | Fiche |
| Numéro, courriel | Lance l'appel ou le courriel | hors appli |
| Valider la fiche / Revalider / Retirer la validation | Change le statut de complétude | Fiche |
| Normal pour ce contact / Signaler de nouveau | Pose ou retire une exception sur un manque | Fiche |
| Case « Personne décédée, date inconnue » | Marque propre à carnet : plus d'annonce, plus de manques | Fiche |
| En modification : Supprimer cette fiche…, puis Supprimer définitivement | Retire la carte d'iCloud ; « Annuler » 10 secondes | Contacts |
| Ajouter un profil (choix du réseau, saisie, Ajouter) | Écrit le profil dans la carte iCloud | Fiche |
| Délier un réseau, puis confirmer | Retire le profil de la carte | Fiche |
| Chercher dans Immich et l'arbre, puis Lier | Crée la liaison | Fiche |
| Délier une liaison | Retire la liaison | Fiche |
| Bloc Photo et affiche | Choisir un portrait, préparer l'affiche, chercher un logo, ou le glisser, le coller, le choisir comme fichier | Fiche |
| Réunir : saisir un nom, choisir la fiche | Ouvre la fusion | Fusion |

**Portraits et affiches pour tous (2.11.0).** Dans Photos, les tuiles « Portraits » et « Affiches » listent tous les contacts reliés à Immich ou dont la société a un logo gardé, avec jusqu'à 5 propositions chacun. La première est le choix de carnet (visage entier, grand, personne seule et centrée si possible, sinon le logo). On coche, on touche une autre proposition si on préfère, on pose par lot. Un contact qui a déjà une photo n'est jamais coché d'office. La photo posée devient aussi le visage de la personne dans Immich.

**Photo et affiche (2.10.0).** En modification, toucher la photo ouvre une fenêtre : jusqu'à 5 propositions de photo et 5 d'affiche. Contact relié à Immich : ses visages. Sinon : le logo de sa société et 5 couleurs de page tirées du logo (la première est la couleur de la société). Toucher une photo la pose dans iCloud ; toucher une affiche la range dans l'album Immich des affiches.

### Fusion (`#/fusion/<a>/<b>`)

| Geste | Effet | Écran suivant |
|---|---|---|
| Choisir la carte gardée | L'autre sera retirée d'iCloud | Fusion |
| Modifier les champs réunis | Prépare la fiche finale | Fusion |
| Réunir en une fiche | Écrit, message avec Annuler | À traiter |
| Abandonner | Rien n'est écrit | À traiter |

### Photos (`#/photos`)

Quatre tuiles, une par file ; la file choisie s'affiche dessous, avec un filtre par groupe.

| File | Gestes |
|---|---|
| Logos | Une ligne par société : glisser, coller ou choisir un logo ; « Chercher sur Google Images » ; pour celles qui ont un site, cocher puis « Chercher les logos » ; « Poser les logos » le pose sur toutes les fiches sans photo de la société |
| Portraits | Cocher (20 au plus), « Poser les portraits » |
| Affiches à préparer | Cocher, « Préparer les affiches » |
| Affiches à poser | Cocher, « Marquer comme posées » |

### Groupes (`#/groupes`)

Liste des groupes avec leur nombre de fiches ; sur PC le groupe choisi s'affiche à droite, sur iPhone il remplace la liste.

| Geste | Effet |
|---|---|
| Nom d'un groupe | Affiche ses membres |
| « Nouveau groupe », Créer | Crée le groupe dans iCloud et l'ouvre |
| Recherche « Ajouter un contact », puis un nom | Ajoute la fiche au groupe |
| Cocher (20 au plus), « Retirer du groupe » | Retire les fiches cochées ; aucune fiche n'est supprimée |
| Renommer | Renomme le groupe dans iCloud ; ses attentes le suivent |
| Supprimer ce groupe…, puis confirmer | Retire le groupe ; les fiches restent ; « Annuler » pendant 10 secondes |

Les groupes d'origine de carnet ne se renomment pas et ne se suppriment pas.

### Connexion (`#/connexion`, les services)

Une tuile par service, avec son voyant, un résumé et le nombre de différences qui attendent dans « À traiter ». Toucher une tuile ouvre le service dessous.

| Service | Vérifier (n'écrit rien) | Synchroniser (écrit le sûr) | La nuit |
|---|---|---|---|
| iCloud | Relit iCloud, dit ce qui a changé | Relecture, puis fêtes des fiches dont le groupe l'attend | Fêtes (interrupteur) |
| Immich | Nom, naissance, photo de la fiche, personnes nommées sans fiche | Liaisons sûres, naissances d'un côté vers l'autre, portraits manquants | Interrupteur |
| Racines (arbre) | Nom, naissance, mariage, décès, liens familiaux | Mariages et décès de l'arbre écrits dans iCloud (remplir, jamais écraser) ; rien dans l'arbre | Interrupteur (éteint à la livraison) |
| Copies | — | Copier vers Synology (et Forcer la copie) | Interrupteur |
| Kit d'urgence | — | Envoyer le groupe Urgence au kit | Interrupteur |
| Sauvegardes | Choisir une sauvegarde, la télécharger, remettre des fiches ; Exporter tout le carnet | | |
| Import | Fenêtre d'import unique (carte, LinkedIn, Facebook, Instagram) | | |
| LinkedIn, Telegram, Facebook, Instagram | Connexion ou dépôt d'archive ; rattacher les personnes sans fiche | | |
| Home Assistant | Ce que Home Assistant lit dans carnet (contacts, anniversaires, mariages, fêtes) | | |
| Attentes | Tableau « ce que chaque groupe doit avoir » : cocher, lire l'annonce, Enregistrer | | |

Ce que « Synchroniser » ne peut pas trancher (deux valeurs différentes, liaison douteuse) devient un point dans « À traiter ».

### Réglages (`#/reglages`)

| Section | Gestes |
|---|---|
| La nuit | Heure, bilan de la dernière nuit ; Lancer la nuit maintenant |
| Analyse globale | Relancer l'analyse ; Remettre les validations à zéro (en tapant REMETTRE) |
| Écrit par carnet tout seul | Journal des écritures automatiques, avec « Défaire » |
| Exceptions | Retirer une exception |
| Journal | Lecture seule |
| Pied de page | Version ; Se déconnecter |

### Points de friction

Relevés sur la 2.6.4 et traités depuis : les deux entrées d'import (une seule depuis la 2.8.0), la section Réseaux logée dans État (dans Réglages depuis la 2.8.4), « Se déconnecter » introuvable (dans Réglages et dans État), le lot d'À traiter sans annonce (annoncé depuis la 2.6.5).

Reste : **la fiche empile toujours six blocs** ; sur iPhone, les liaisons et la photo sont loin sous les informations.

---

## 4. Design

**Depuis la 2.7.0.** Minimalisme chaleureux, base du socle commun : fonds neutres teintés vers l'ocre (anthracite chaud en sombre, blanc cassé en clair), filets fins, peu de surfaces pleines. Texte en Inter ; titres d'écran grands et fins, noms plus fermes. Sombre par défaut, clair quand l'appareil le demande.

**L'ocre** est la couleur de carnet. Il porte l'action attendue (un seul bouton plein par bloc), le filtre actif, le compteur d'À traiter, le motif d'un point et la valeur modifiée.

**Éléments propres à carnet, gardés :** l'anneau de progression des boutons, la jauge de complétude autour de l'avatar, l'index alphabétique en tranche sur PC.

**Tuiles (2.9.0)** : À traiter, Photos et Connexion s'ouvrent sur une grille de tuiles (deux colonnes sur iPhone, quatre sur PC) : une icône, un chiffre ou un voyant, un nom. La tuile qui ne compte pas dans le chiffre de l'onglet est plus claire.

**Animation.** Transitions courtes sur la barre d'onglets et les boutons ; tout est coupé si l'appareil demande de réduire les animations.

**Avant la 2.7.0** : un carnet d'adresses en cuir sombre, titres en Spectral, sombre uniquement.

---

## 5. Schéma de données

Base SQLite `carnet2.db`, version de schéma 4 (ajouts seulement depuis la 2 : une 2.7 rouvre la base), une seule connexion sous verrou.

| Table | Clé | Contenu |
|---|---|---|
| `fiches` | `uid` | Carte lue dans iCloud : adresse, version (ETag), texte d'origine, forme lisible, présence d'une photo, date de lecture |
| `groupes` | `uid` | Carte de groupe iCloud et ses membres |
| `a_traiter` | `id` ; unique sur (motif, clé) | Points à trancher, avec leurs données |
| `ignores` | (motif, clé) | Propositions écartées, à ne plus reproposer |
| `liaisons` | (uid, service) ; unique sur (service, identifiant externe) | Lien contact vers Immich ou l'arbre (service `immich` ou `arbre`, schéma 15), statut `auto` ou `confirmee` |
| `refus` | (uid, service, identifiant externe) | Liaisons refusées |
| `portraits` | `uid` | Candidats Immich et portrait choisi |
| `affiches` | `uid` | Affiche dans l'album Immich et date de pose sur l'iPhone |
| `linkedin` | adresse du profil | Relation LinkedIn, fiche rattachée ou détachée |
| `en_attente` | (uid, motif) | Écritures sûres à faire la nuit |
| `validations` | `uid` | Empreinte de la fiche au moment de sa validation |
| `personnes_externes` | (service, identifiant externe) | Personnes lues dans Telegram, Facebook ou Instagram, purgées à 90 jours |
| `journal` | `id` | Évènements datés |
| `kv` | `cle` | Valeurs isolées : référence iCloud, dernière nuit, génération de session, interrupteurs de la 2.8 |
| `attentes` | (groupe, information) | Une ligne par case cochée du tableau des attentes |
| `exceptions` | (uid, information) | « Normal pour ce contact » |
| `unions` | couple de l'arbre | Dernier état lu (mariage, divorce), réponse « pas de mariage ni PACS » |
| `deces` | `uid` | Décès connus hors de la carte : lus dans l'arbre (origine `arbre`), ou case cochée |
| `automatiques` | `id` | Écritures faites par carnet tout seul, avec la valeur d'avant |
| `logos_cherches` | `uid` | Dernière recherche de logo par fiche |
| `logos_societes` | nom de société | Logo retenu pour une société |
| `genres` | `uid` | Genre de la personne (femme, homme, autre), choisi dans carnet ou lu dans l'arbre (2.22) |

**Relations.** Tout se rattache à `fiches.uid`. Aucune clé étrangère déclarée : la cohérence est tenue par le code (fusion, suppression).

**Fichiers.** `/state` : la base, les sauvegardes d'iCloud, l'ancienne base 1.3. `/data` : fichiers déposés à la main. `/kit-config` : contacts d'urgence écrits pour le kit.

---

## 6. Plan d'implémentation

Trois livraisons, décidées le 11/11/2026 après le passage au conseil. Chacune remplace la précédente dans Portainer et se vérifie seule.

### 2.6.5 — ménage, sans toucher l'apparence

Étapes 1 à 4 faites le 11/11/2026. Reste l'étape 5, côté NAS.

| # | Étape | Vérification |
|---|---|---|
| 1 | Retirer les restes de la 1.3 : `sqlcipher3-wheels`, `app/reprise.py`, `CARNET_DB_KEY` | 80 tests du back verts ; l'appli démarre sur la base actuelle |
| 2 | Versions exactes dans `frontend/package.json` | Interface compilée identique |
| 3 | Annonce avant un traitement par lot : ce qui sera écrit, pour combien de fiches | Test d'interface ajouté (ajout, pas réécriture) |
| 4 | Mode lecture seule (`CARNET_LECTURE_SEULE=oui`) : aucune écriture vers iCloud, Immich ni Synology (l'arbre n'est jamais écrit) | Test du back : toute écriture est refusée et signalée |
| 5 | Mise en service, puis essai réel du retour à la 2.6.4 par `CARNET_VERSION` | L'appli revient et relit la même base |

### 2.7.0 — nouvel habillage seul

Étapes 1 à 6 faites le 11/11/2026 ; l'étape 2 s'est faite sans shadcn-svelte (les classes de carnet portent l'habillage). Reste l'étape 7, côté NAS.

Règles : mêmes textes, même navigation, mêmes rôles d'accessibilité ; les 19 tests d'interface ne sont pas réécrits ; les noms internes dont ils dépendent sont conservés ; deux reprises au plus par écran. L'anneau de progression, la jauge autour de l'avatar et l'index en tranche sont gardés et reteintés.

| # | Étape | Vérification |
|---|---|---|
| 1 | Un écran réel (À traiter) dans le nouvel habillage, en sombre et en clair, sur PC et iPhone | Validé par Julien avant de continuer |
| 2 | Thème et composants de base (bouton, pastille, carte, champ) pour toute l'appli | 19 tests verts ; aucun écran dégradé |
| 3 | Navigation et connexion | Pastille de compte, roue et point rouge visibles |
| 4 | À traiter, point, fusion | Un point de chaque motif affiché sur données fictives |
| 5 | Contacts et fiche | Aperçu « ce qui part dans iCloud » inchangé |
| 6 | État en tuiles bento | Chaque action d'État se lance encore |
| 7 | Mise en service à la place de l'habillage actuel, en lecture seule le premier jour | Essai sur iPhone : clavier, défilement, fenêtres |

### 2.8 — parcours et complétude

Faite le 11/11/2026, en cinq versions : 2.8.0 (le dossier `docs/2.8-dossier.md`), 2.8.1 (logo par société), 2.8.2 (noms de société), 2.8.3 (accord immédiat des dates de famille, raisons affichées), 2.8.4 (Réseaux dans Réglages). Détail dans `CHANGELOG.md`.

### 2.9.0 — carnet comme lien entre les outils

Faite le 11/11/2026 en une livraison, sans dossier ni conseil préalables (choix de Julien) : six onglets, À traiter en tuiles, Groupes, Connexion avec une icône par service (Vérifier, Synchroniser, interrupteur de nuit), Réglages allégés. Aucune table nouvelle ; les interrupteurs de nuit sont des clés de la table `kv`. Détail dans `CHANGELOG.md`.

Reste à voir à l'usage : le calendrier des fêtes, le logo glissé depuis un vrai navigateur.

**Retour arrière.** L'image de chaque version reste publiée : `CARNET_VERSION` dans Portainer suffit à revenir. Copie de `/state` avant chaque mise en service. Côté iCloud, carnet garde déjà une copie complète avant la première écriture de chaque jour et sait remettre une fiche comme dans la sauvegarde.

---

## Écarts par rapport au socle

| # | Écart | Constat | Gravité | Proposition |
|---|---|---|---|---|
| 1 | Habillage | Thème cuir propre à carnet, composants faits main, pas de shadcn-svelte | Voulu | **Fait en 2.7.0** (habillage porté par les classes de carnet ; shadcn-svelte non introduit) |
| 2 | Thème clair | Sombre uniquement (`color-scheme: dark`) | Moyen | **Fait en 2.7.0** |
| 3 | Mot de passe | `CARNET_PASSWORD` propre à carnet, sans longueur minimale ; le socle prévoit `APPS_PASSWORD` commun, 12 caractères au moins | Moyen | **Laissé tel quel** (décision du 11/11/2026) : à revoir avec la connexion unique, quand toutes les applis seront prêtes pour l'Anneau unique |
| 4 | Reste de la 1.3 | `sqlcipher3-wheels`, `app/reprise.py` et `CARNET_DB_KEY` toujours présents alors que la reprise est faite | Faible | **Fait en 2.6.5** |
| 5 | Versions du front | 7 dépendances avec `^` dans `package.json` (le fichier de verrouillage les fige quand même) | Faible | **Fait en 2.6.5** |
| 6 | Fichier de reprise | Absent | Faible | Ajouté avec ce dossier |
| 7 | Langage du front | JavaScript ; les composants shadcn-svelte sont en TypeScript | Faible | Ajouter TypeScript au seul usage des composants ; ne pas convertir l'existant |
| 8 | Poids de l'interface | Non mesuré ; la bibliothèque de graphiques du socle pèse lourd | À surveiller | Ne pas embarquer de graphique dans carnet tant qu'aucun écran n'en a besoin |
| 9 | Friction de parcours | Cinq points relevés en section 3 | Moyen | **Fait**, sauf la fiche en six blocs |
| 10 | Composants | shadcn-svelte non introduit ; fenêtre et cases natives du navigateur | Voulu | Décision du conseil de la 2.8 ; à revoir quand le document du socle sera écrit |

**Conforme au socle, à garder tel quel :** FastAPI et image en 3 étapes, session par cookie signé (le socle la reprend de carnet), `/health` public, versions du back épinglées, étiquettes d'image permettant le retour arrière, sauvegarde avec restauration, tests du back et de l'interface, aucune donnée personnelle dans le dépôt.
