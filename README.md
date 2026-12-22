# carnet

Gardien de tes contacts iCloud, auto-hébergé sur le NAS. iCloud reste la **source maître** (l'iPhone est l'usage réel) ; carnet relit, signale, propose, relie les fiches à **Immich** (visages), à l'**arbre** (Gramps Web, géré par l'appli **Racines**, lu sans jamais y écrire) et à **LinkedIn**, puis écrit dans iCloud — quand tu valides, ou la nuit pour ce qui est sûr. Il copie le résultat dans **Synology Contacts**, alimente le **kit d'urgence** et **Home Assistant**.

Accès en réseau local et par Tailscale uniquement, jamais exposé sur Internet.

## Les onglets

| Onglet | Rôle |
|---|---|
| **À traiter** | Tout ce qui attend une décision : fiche modifiée, créée ou supprimée sur l'iPhone, conflit d'écriture, doublon, mise en forme (« Prénom NOM », numéros), émoji sans son groupe, liaison à confirmer, date de naissance à trancher, nom à reporter dans Immich (celui de l'arbre se corrige dans Racines), liens familiaux, genre à préciser et liens à accorder au genre (frère, sœur, « frère ou sœur »), changement LinkedIn, réseau à rattacher, fiche importée. Un point écarté n'est plus reproposé. Sur une famille filtrée, actions groupées (Tout lier, Tout appliquer, Tout ignorer) plafonnées à 5 % des fiches écrites par lot. |
| **Contacts** | Liste avec recherche (nom, société, numéro), tri par prénom ou par nom (gardé sur l'appareil), menu des groupes et index des lettres (fin sur iPhone, à parcourir du pouce ; tranche de carnet sur PC, où la fiche s'ouvre à côté de la liste). La fiche : appeler, écrire, modifier (aperçu des changements avant d'écrire, « Annuler » 10 s), liaisons, photo et affiche depuis Immich, logo de la société, réunion avec une autre fiche. Import d'un .vcf, du Connections.csv de LinkedIn ou de l'export Instagram. Filtres de complétude, anneau de complétude autour de chaque avatar, pastilles des plateformes ; dans la fiche : Valider la fiche, profils réseaux à ajouter ou délier. |
| **État** | Lecture d'iCloud et nuit, sauvegardes (restauration, téléchargement) et export de tout le carnet en .vcf, Synology Contacts, kit d'urgence, LinkedIn (API), réseaux (Telegram, Instagram), complétude et analyse globale, services configurés, journal. |

## Complétude et validation

Quatre critères : **sans année de naissance**, **sans adresse**, **sans téléphone**, **sans moyen de contact** (ni téléphone ni courriel). « Valider la fiche » la déclare complète telle quelle : elle sort des filtres « Sans … ». Si l'année, une adresse, un téléphone ou un courriel change ensuite hors de carnet, la fiche passe **À revoir**. L'analyse globale (État › Complétude) recalcule tout sans rien écrire dans iCloud ; la remise à zéro des validations demande de taper REMETTRE.

## Réseaux

| Réseau | Comment | Ce qui est gardé |
|---|---|---|
| Telegram | État › Réseaux : numéro, code reçu dans Telegram, mot de passe de double vérification si besoin (`CARNET_TELEGRAM_API_ID` / `_HASH`) | Nom, numéro et pseudo des contacts. La session Telegram n'existe qu'en mémoire : carnet se déconnecte après l'import, rien n'est écrit sur disque ni sauvegardé. |
| Instagram | Export « Abonnés et abonnements » (JSON) déposé dans État › Réseaux ou Contacts › Importer | Les pseudos seulement ; l'archive n'est pas gardée. |
| Facebook | Export « Ami(e)s » en JSON (Compte Meta › Exporter vos informations › Contacts) déposé dans État › Réseaux ; ou adresse du profil collée sur la fiche | Les noms des amis (l'export n'a ni lien ni numéro) : « Lier » pose la pastille sans écrire dans iCloud. Le lien collé sur la fiche va dans la carte iCloud. |
| WhatsApp | Numéro choisi sur la fiche (ou profil WhatsApp déjà présent sur la carte) | Le lien wa.me, dans la carte iCloud. |

Chaque rapprochement (même numéro, pseudo formé du prénom et du nom, même nom unique) arrive dans « À traiter › Réseaux », 150 au plus par import. Lier écrit le profil dans la carte iCloud ; « Pas lui » et « Délier » empêchent de le reproposer. Les personnes lues mais jamais liées sont effacées au bout de 90 jours.

## Sur l'iPhone

Safari › Partager › « Sur l'écran d'accueil » : carnet s'ouvre en plein écran avec son icône. Aucune donnée n'est gardée hors ligne.

## Dates sans année

Une date saisie en **1900** (par exemple 14/03/1900) veut dire « année inconnue » : iCloud la reçoit sans année, comme une date entrée sans année sur l'iPhone, et carnet l'affiche « 14 mars ». Une carte iCloud déjà enregistrée en 1900 est proposée dans « À traiter › Mise en forme ».

## Les règles qui protègent tes contacts

- **Référence d'abord** : la première lecture complète d'iCloud sert de point de départ. Rien n'est signalé ni écrit avant.
- **L'iPhone a toujours raison, mais tu relis** : toute fiche modifiée, créée ou supprimée sur l'iPhone arrive dans « À traiter ». Une fiche supprimée n'est jamais recréée sans ton accord.
- **Jamais d'écrasement** : chaque écriture porte l'ETag de la dernière lecture (If-Match). Une carte changée sur l'iPhone entre-temps n'est pas touchée ; les deux versions t'attendent dans « À traiter ».
- **Coupe-circuit** : lecture incomplète, ou plus de 5 % des fiches disparues d'un coup → arrêt, rien n'est changé (« Relire quand même » dans État, après vérification).
- **Un seul écrivain** : un verrou commun couvre Valider, Annuler, Restaurer, la fusion et la nuit.
- **La nuit n'écrit que du sûr**, 20 fiches au plus, jamais de suppression : liaison exacte (même nom, unique des deux côtés, même date de naissance complète), photo d'une fiche liée qui n'en a pas, date de naissance manquante connue sans conflit, nouveau poste ou société LinkedIn quand la fiche portait encore l'ancien.
- **Rien n'est perdu à l'écriture** : carnet ne remplace que les champs qu'il gère ; tout le reste de la carte iCloud (champs propres à Apple, profils iMessage…) est gardé. Une carte de plus de 110 Ko est refusée (iCloud refuserait), la photo est réduite d'abord.
- **Sauvegardes** : copie complète avant la première écriture du jour et chaque nuit, gardée 30 jours puis une par mois pendant un an (2 Go au plus). État › Sauvegardes compare une copie à iCloud et remet les fiches choisies à l'identique.
- **Suppression** : seulement quand tu réunis deux fiches (la carte absorbée est retirée, ses liaisons, photo, affiche et relation LinkedIn passent sur la fiche gardée).

## La nuit (03:00 par défaut, heure dans Réglages)

1. Lecture complète d'iCloud (veille).
2. Relecture d'Immich et de l'arbre (Gramps Web), liaisons sûres.
3. Sauvegarde, puis les écritures sûres.
4. Copie dans Synology Contacts, kit d'urgence, notes du coffre Obsidian « Contacts » (2.28), purge des sauvegardes.

Si une autre opération tourne, la nuit réessaie toutes les 10 min pendant 3 h. Réglages › Réglages d'usage › « La nuit chaque jour » la désactive ; une nouvelle heure prend effet tout de suite, sans redémarrer.

## Réglages d'usage, sauvegarde et restauration (2.26)

Réglages › **Réglages d'usage** : heure de la nuit (ou nuit désactivée), émojis → groupes (« 🍕:Amis;🔧:Artisans et services »), nom du carnet d'adresses de Synology Contacts (plusieurs noms séparés par « | »), vérification du certificat HTTPS de Synology. Ils sont gardés dans `/state/reglages.json`. Avant la 2.26, ils venaient de la stack (`CARNET_VEILLE_HEURE`, `CARNET_EMOJI_GROUPES`, `CARNET_SYNOLOGY_CARNET`, `CARNET_SYNOLOGY_VERIFIER_TLS`) : au premier démarrage de la 2.26, chacun reprend sa variable si elle est posée (une ligne au journal), puis la variable n'est plus jamais lue.

Les interrupteurs « la nuit » de chaque service (Connexion) font aussi partie des réglages sauvegardés.

- `GET /externe/sauvegarde` : les réglages pour l'Anneau (collecte de nuit), ouverte seulement par le jeton commun `MAISON_JETON` (`Authorization: Bearer …`) ; jeton vide : 404. Ni variable, ni chemin, ni secret.
- Réglages › **Restaurer les réglages** : choisir une date parmi les sauvegardes de l'Anneau, voir les différences (avant → sauvegardé), confirmer. Seuls les réglages changent ; permis même en lecture seule. Anneau injoignable : un message, rien d'autre.

## Identifiant maison, alimentation et coffre Contacts (2.28)

- **Identifiant maison** : chaque fiche reçoit un identifiant propre à carnet (`personne_id`, « p- » + 10 caractères), créé une fois et jamais réutilisé. L'UID iCloud (`carnet_id`) n'en est qu'un attribut : il change quand une carte est fusionnée, supprimée puis recréée ; l'identifiant reste. Fiche retirée : l'identifiant et l'alimentation restent (`GET /api/personnes/sans-fiche`, `POST /api/personnes/{id}/rattacher` pour une carte recréée). Fusion : l'identifiant de la fiche gardée reste, celui de la fiche absorbée pointe vers lui.
- **Alimentation** (fiche › Alimentation) : allergies, intolérances, « aucune allergie ni intolérance connue », date de vérification, aliments non aimés, plaisirs coupables. Rangée dans la base de carnet seulement, par identifiant maison : jamais écrite dans iCloud, Synology Contacts ou le kit. Le journal ne porte jamais son contenu. `PUT /api/contacts/{uid}/alimentation`.
- **Statut** pour Home Assistant : `inconnu` (rien de dit : demander), `aucune`, `a_connaitre`. Une absence d'information n'est jamais « rien à signaler ».
- **Coffre Obsidian « Contacts »** (volume `/contacts`) : une note par personne (fiches avec un prénom ou un nom), créée dans `Personnes/`. Le bloc entre `<!-- carnet:debut … -->` et `<!-- carnet:fin -->` est réécrit à chaque synchronisation (fiche, famille et proches avec liens `[[…]]`, alimentation, notes iCloud, liens vers carnet, Immich et Sillage, identifiants) ; tout le reste de la note (zone « Mes notes », texte avant ou après le bloc, clés ajoutées à l'en-tête) n'est jamais touché. Une note est retrouvée par son `personne_id` même déplacée ou renommée ; carnet ne renomme, ne déplace ni ne supprime jamais une note. Note dont le bloc a été effacé : laissée telle quelle. Fiche retirée : `carnet: retirée` dans l'en-tête.
- **Garde-fou** : rien n'est écrit si le dossier `Personnes/` n'existe pas (à créer une fois dans Obsidian) : un dossier chiffré non monté ne reçoit jamais de copie en clair. Synchronisation chaque nuit (interrupteur dans Connexion › Coffre Contacts) et à la demande (« Synchroniser »). Respecte le mode lecture seule.
- **Base chiffrée** : `CARNET_DB_KEY` posée → `carnet2.db` est chiffrée par SQLCipher. Une base en clair est chiffrée au démarrage, après vérification (mêmes tables, mêmes nombres de lignes) ; la copie en clair `carnet2.db.clair-AAAAMMJJ` est gardée 14 jours pour revenir à la 2.27, puis effacée. Base chiffrée sans clé, ou mauvaise clé : carnet refuse de démarrer, rien n'est créé ni effacé.

## Home Assistant

Toutes les adresses `/ha/…` demandent `Authorization: Bearer <CARNET_HA_TOKEN>`, sont en lecture seule, et rien de personnel (nom, date) n'est écrit dans les journaux. `/status` ne donne que des compteurs, sans jeton ; sans session ni jeton de Home Assistant, le texte des erreurs y est remplacé par un message neutre (2.31.6).

| Adresse | Contenu |
|---|---|
| `/ha/contacts` | Toutes les fiches : `carnet_id` (UID iCloud), `personne_id` (identifiant maison, 2.28), `nom` (celui d'Immich si liée), `prenom`, `immich_id`, `arbre_id` (3.23), `groupes`, `proche`, `naissance`, `jour`, `mois`, `annee` (null si inconnue) |
| `/ha/personnes` | Fiches liées à Immich et proches (carte de réservation) — identique à la 1.3 |
| `/ha/anniversaires` | Calendrier des anniversaires — identique à la 1.3 |
| `/ha/invite?nom=` | Fiche d'un invité (« Nom (dates) » accepté) ; 404 inconnu, 409 plusieurs. 2.28 : aussi `personne_id`, `allergies` (statut) et `allergies_verifiees_le` |
| `/ha/allergies?personne_id=` ou `?nom=` | 2.28 : statut d'allergies seulement (`inconnu`, `aucune`, `a_connaitre`) et date de vérification ; l'identifiant suit les fusions ; identifiant inconnu : `inconnu` |
| `/ha/aliments?personne_id=` ou `?nom=` | 3.5 : listes complètes (allergies, intolérances, non aimés, plaisirs), note d'hôte, statut, date de vérification ; 404 inconnue, 409 plusieurs ; 3.27.1 : `foyer` et `membres` sur un foyer seulement |
| `/ha/aliments/annuaire` | 3.5 : toutes les personnes dont l'alimentation est renseignée (carte « Fiches invités ») |
| `POST /ha/aliments/modifier` | 3.5 : `{operation, personne_id, ajouts, retraits, note, aucune, verifiee, confirme}` ; retrait d'allergie seulement avec `confirme: true` ; opération déjà reçue : `deja: true`, rien n'est refait |
| `PUT` / `DELETE /ha/evenements/{clé}` | 3.5 : séjour d'une chambre (type `sejour`), appli `home-assistant` |
| `/ha/portraits/candidats?immich=` et `/ha/portrait?immich=` | Portraits pour les cadres ; en-tête `X-Visage` — identiques à la 1.3 |
| `/status` | Compteurs (mêmes champs que la 1.3 pour le paquet `homeassistant/carnet.yaml`, plus `a_traiter` et `par_motif`) |

Le paquet `homeassistant/carnet.yaml` de la 1.3 fonctionne sans changement.

## Sillage : arbre de famille (3.6)

Jeton commun (`Authorization: Bearer <MAISON_JETON>`), contrat 1.

| Adresse | Contenu |
|---|---|
| `GET /sillage/arbre` | `{contrat, ok, genere_le, personnes, liens}`. Personne : `id` (identifiant dans l'arbre), `nom`, `genre` (femme, homme, autre, vide), `immich`, `naissance` et `deces` (« AAAA », « AAAA-MM-JJ », `inconnue` pour un décès sans date, vide si inconnus : seules les personnes reliées à une fiche sont datées), `decede`, `fiche`, `carnet_uid`, `personne_id`, `masque_invites` (case « jamais aux invités » de la fiche). Lien : `{de, vers, type}` avec `parent` (de = parent, vers = enfant), `conjoint` (+ `divorce`) ou `fratrie`. Lecture seule. |
| `POST /sillage/propositions` | Proposition d'un invité : `{id, personne, nom, type (date, nom, lien, personne), champ (naissance, deces, mariage, prenom, nom), valeur, autre, autre_nom, lien, mot, invites, sejour: {du, au}}`. Devient un point « Proposition d'un invité » (tuile « Propositions d'invités ») ; même `id` reçu deux fois : `deja: true`. Au-delà de 300 propositions en attente : refus. |

3.23 : carnet n'écrit jamais dans l'arbre. Une proposition reste en file et se corrige dans Racines ; « C'est fait » la retire ensuite, « Rejeter » l'écarte.

## Racines : l'arbre (3.20, 3.23)

L'arbre est lu dans **Gramps Web** avec un compte en lecture (`CARNET_GRAMPS_URL`, défaut `http://grampsweb:5000` ; `CARNET_GRAMPS_UTILISATEUR`, défaut `carnet` ; `CARNET_GRAMPS_PASSWORD` : sans lui, l'arbre n'est pas lu). carnet n'y écrit jamais : Racines est seul à écrire l'arbre. Les mariages et décès de l'arbre absents d'une fiche reliée sont écrits dans iCloud (interrupteur « la nuit » de Connexion › Racines, ou « Synchroniser ») ; un désaccord se corrige dans Racines. La fiche et la note du coffre Contacts donnent « Ouvrir dans Racines » (adresse de la tuile « Racines » de l'annuaire de l'Anneau, puis `#/personne/<poignée Gramps>`).

Jeton dédié (`Authorization: Bearer <RACINES_CARNET_JETON>`) :

| Adresse | Contenu |
|---|---|
| `GET /racines/contacts` | `{contacts}` : `uid`, `nom`, `prenom`, `nom_famille`, `naissance`, `decede`, `deces`, `arbre` (3.23), `immich_id`, `proche`, `groupes` |
| `GET /racines/groupes` | `{groupes: [{nom, nombre}]}` |
| `POST /racines/liaison` et `/racines/deliaison` | `{uid, arbre}` (3.23) |
| `POST /racines/date` | `{uid, champ, date, attendu}` : la date tranchée, écrite dans iCloud |

## Bastide : contacts des intervenants (3.7)

Jeton dédié (`Authorization: Bearer <BASTIDE_CARNET_JETON>`, ou l'alias `CARNET_JETON_BASTIDE`) : le jeton commun `MAISON_JETON` n'ouvre pas cette porte ; jeton vide : porte fermée (401).

| Adresse | Contenu |
|---|---|
| `GET /bastide/contacts?groupe=Bastide` | `{genere_le, groupe, nombre, contacts}`. Seulement les fiches du groupe iCloud demandé (défaut « Bastide », casse ignorée) ; contact : `uid`, `nom` (nom affiché), `entreprise`, `emails`, `telephones`. Ni date de naissance, ni adresse postale, ni note, ni photo ; personnes décédées exclues. Groupe inconnu : liste vide. Lecture seule. |

## Installation (Portainer, stack homelab.yml)

Le service est décrit dans `docker-compose.yml` ; les variables sont dans `.env.example`. Variables communes de la maison : `MAISON_PASSWORD` (12 caractères au moins, sinon carnet ne démarre pas), `MAISON_JETON` (Sillage, Gazette, Douze points, Millésime, kit d'urgence, sauvegardes de l'Anneau), `MAISON_LECTURE_SEULE`. Volumes :

| Volume | Dossier du NAS | Contenu |
|---|---|---|
| `/data` | `/chemin/du/nas/carnet` | fichiers déposés à la main (`depot/`) |
| `/state` | dossier partagé chiffré (2.28 : par ex. un sous-dossier caché du coffre, `<dossier chiffré>/.carnet`) | `carnet2.db` (chiffrée si `CARNET_DB_KEY`), `sauvegardes/` |
| `/contacts` | dossier partagé chiffré du coffre Obsidian « Contacts » (2.28) | notes `Personnes/*.md` |
| `/kit-config` | `${KIT_DATA_DIR}/config` | `contacts-urgence.vcf` pour le kit |

`/state` n'est ni partagé ni synchronisé vers OneDrive : la base et les sauvegardes y restent. 2.28 : `/state` et `/contacts` sont montés avec `create_host_path: false` : si le dossier chiffré n'est pas monté sur le NAS, le conteneur ne démarre pas (Docker ne crée pas de dossier vide en clair). Après un redémarrage du NAS : monter le dossier chiffré, puis démarrer carnet.

### Mode lecture seule

`MAISON_LECTURE_SEULE=oui` (toutes les applis) ou `CARNET_LECTURE_SEULE=oui` (carnet seul, l'emporte sur la variable commune) dans les variables de la stack, puis Recreate : carnet lit iCloud, Immich et l'arbre, calcule les points à traiter et affiche tout, mais **n'écrit nulle part** hors de sa propre base (ni iCloud, ni Immich, Synology Contacts ou le kit d'urgence ; l'arbre, carnet ne l'écrit jamais). Un bandeau le rappelle en haut de chaque écran, et la nuit relit sans rien lier ni écrire. À utiliser pour essayer une nouvelle version ; retirer la variable pour écrire de nouveau.

### Revenir à une version précédente

Chaque version reste publiée : `CARNET_VERSION=2.6.4` (par exemple) dans les variables de la stack, puis Recreate. La base est la même d'une version à l'autre tant que le journal des versions ne dit pas le contraire.

La reprise des choix de la 1.3 a été retirée en 2.6.5. Depuis la 2.28, `CARNET_DB_KEY` sert de nouveau, au chiffrement de `carnet2.db` : pour revenir à la 2.27 après le chiffrement, remettre la copie `carnet2.db.clair-AAAAMMJJ` (gardée 14 jours) à la place de `carnet2.db`.

### Droits de la clé d'API Immich
`person.read`, `person.update` (liaisons, noms, dates) ; `asset.read`, `asset.view`, `asset.download`, `face.read` (portraits) ; `asset.upload`, `asset.delete`, `album.create`, `album.read`, `albumAsset.create` (affiches).

### LinkedIn
- **API de portabilité** (membres UE) : app LinkedIn Developers avec le produit « Member Data Portability API (Member) », adresse de retour `https://localhost/carnet-linkedin`. État › LinkedIn › « Se connecter », puis colle l'adresse de retour. Juste après la première autorisation, LinkedIn prépare les données environ 30 minutes : « Réessayer ».
- **Fichier** : Contacts › Importer › `Connections.csv`.
- Une relation est reconnue par l'adresse de son profil ; LinkedIn ne crée jamais de fiche ; une relation détachée reste détachée.

## Développement

- Back-end : FastAPI (Python 3.12), un module par sujet dans `app/` : `icloud.py` (lecture, écriture, sauvegardes), `traiter.py` (boîte À traiter), `actions.py` (décisions), `nuit.py`, `liaisons.py`, `photos.py`, `linkedin.py`, `sorties.py` (kit, Synology, HA), `reprise.py`, `base.py` (SQLite, schéma versionné).
- Interface : Svelte 5 et Tailwind 4 dans `frontend/`, compilée dans `app/static`.
- Tests : `python -m pytest -q tests` (faux iCloud, Immich, Gramps Web et Synology ; tests d'interface Playwright sur PC et iPhone si l'interface est compilée).
- Démo locale : `cd frontend && npm ci && npx vite build --outDir ../app/static --emptyOutDir`, puis `python -m tests.interface.serveur /tmp/demo 8097` (mot de passe `essai`).

Aucune donnée personnelle dans ce dépôt : les secrets vont dans les variables de la stack.
