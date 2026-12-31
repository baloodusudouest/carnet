# Journal des versions

## 3.28.0 — 31 décembre 2026 (corriger l'arbre depuis « À traiter »)
Demande du propriétaire. **À installer avec Racines 0.13.0** (avant, carnet le dit et n'écrit rien). Aucune variable nouvelle.
- **Nom à reporter, dans l'arbre** : **Écrire dans Racines** met le nom de la fiche dans l'arbre ; **Garder le nom de l'arbre** corrige la fiche (iCloud, annulable juste après) ; Ignorer reste. carnet n'écrit toujours pas dans Gramps Web : il le demande à Racines, qui note le geste à son Journal et peut l'annuler.
- **Nom de naissance d'abord** : si « Nom de naissance » est rempli sur la fiche, c'est lui qui est comparé à l'arbre et écrit. Une fiche dont l'arbre a déjà le nom de naissance n'est donc plus signalée ; une fiche dont l'arbre a le nom d'usage l'est. Sinon, remplacer un autre nom de famille de l'arbre, ou lui faire perdre des prénoms, demande une confirmation. Un nom absent d'un côté n'efface jamais celui de l'autre.
- **Date de mariage manquante** : la date saisie est écrite dans l'arbre par Racines, puis sur la fiche iCloud de chaque conjoint relié. Si Racines refuse, rien n'est écrit ; si iCloud échoue ensuite, le message le dit.
- Serveur : `app/vers_racines.py` ; adresse `CARNET_RACINES_URL` (par défaut `http://racines:8126`), jeton dédié `RACINES_CARNET_JETON` déjà partagé. Sans jeton : « Se corrige dans Racines. », comme avant.
- Une date de mariage changée dans « Modifier la fiche » reste dans iCloud seulement.
- Tests : `tests/test_328.py`, test d'écran PC et iPhone ; essai des deux applis reliées, sur un faux Gramps.
- Jamais essayé sur la vraie installation.

## 3.27.1 — 22 décembre 2026 (un foyer se reconnaît dans les réponses d'alimentation)
- Remarque d'Ultron : `/registre/aliments` et `/ha/aliments` donnent `foyer: true` et `membres` (identifiants maison) quand la fiche demandée est un foyer (rien de plus pour une personne). L'appli lectrice peut ainsi ne pas proposer une modification que carnet refuse (409). Registre 0.14.0 s'en sert.
- Jamais essayé sur la vraie installation.

## 3.27.0 — 22 décembre 2026 (fiches « Foyer », charte commune 0.18.0)

### Fiches « Foyer »
- Une fiche qui représente plusieurs personnes (le fixe de la maison, l'adresse commune) se **marque comme foyer** et se relie à des fiches personnes : une fiche existante, ou une nouvelle créée depuis le foyer (écrite dans iCloud avec prénom, nom et les groupes du foyer, sauf « Moi » et « Urgence » ; ni téléphone ni adresse). La création est refusée en lecture seule ; le lien, gardé dans carnet seulement, reste possible. Rien n'est ajouté à la carte iCloud du foyer.
- Sur la fiche foyer : genre, fête et « décédé(e) » masqués ; allergies, anniversaire et fête de chaque membre, lus sur sa fiche ; les tuiles du dossier montrent les membres. Ce que la fiche du foyer portait déjà (allergies, mots du livre d'or) reste visible. La fiche d'un membre dit « Membre du foyer … ».
- **Défaire le foyer** et **Retirer** un membre (appui maintenu) sont au Journal et annulables.
- **À traiter › Foyers possibles** : noms avec « & », « et » et un nom de famille commun, « M. et Mme », « Mr & Mrs », ou deux prénoms dont les deux fiches existent. Une fiche avec une société est écartée, les parenthèses sont ignorées, « / » seul ne compte pas. Rien n'est automatique ; « Ce n'est pas un foyer » est retenu. « X & Fils » et « X et Cie » ne sont pas proposés.
- Un foyer n'est pas une personne : absent des personnes données à la carte de réservation, Gazette, Registre, Douze points, Sillage, Racines, aux anniversaires, fêtes et « invité » de Home Assistant et aux notes de personnes du coffre ; aucune fête, date ni genre proposé ou écrit sur lui ; pas de doublon entre un foyer et ses membres ; un foyer ne se « réunit » pas.
- API : `GET /api/contacts` et `/api/contacts/{uid}` donnent `foyer` et `membres` (et `membre_de`). `/ha/contacts` et `/bastide/contacts` ne donnent par défaut que des personnes (les foyers disparaissent de ces listes) ; `?foyers=1` les ajoute, avec `foyer` et `membres` (identifiants maison) sur eux seuls. Routes `POST /api/contacts/{uid}/foyer`, `…/foyer/defaire`, `…/foyer/membres`, `…/foyer/retirer`, `…/foyer/creer`. Base : schéma 16 (tables `foyers`, `foyers_membres`).
- **Allergies d'un foyer** : `/ha/aliments`, `/registre/aliments` et `/ha/allergies` donnent la réunion des membres (et ce qui est encore noté sur la fiche foyer) ; « aucune » seulement si chaque membre n'en a aucune connue, « inconnu » sans membre ou si l'un est inconnu. Une demande par le nom exact du foyer y mène aussi. `/ha/aliments/modifier` refuse un foyer (409). Le foyer sort de l'annuaire des aliments ; l'Accueil du coffre remplace un invité-foyer par ses membres.
- Avant de marquer un foyer, l'écran dit ce que la fiche porte déjà (allergies, séjours, liaisons, genre, pépites, livre d'or) et demande de confirmer.

### Charte commune 0.18.0
- Socle 0.18.1 : fichiers communs rediffusés (`maison.py`, `journal.py`, Services, bouton, appui maintenu, Journal).
- Boutons à bascule : choisi en couleur pleine, les autres en contour ; le genre (3.26.1) et les vignettes de Photos gardent leur rendu.
- Journal : annuler une écriture automatique qui **efface** une date (vide avant) demande l'appui maintenu, lignes déjà écrites comprises.

### Jamais essayé sur la vraie installation
La migration de la base chiffrée au schéma 16 ; un foyer sur de vraies fiches ; la création d'un membre dans le vrai iCloud ; les applis lectrices et Home Assistant avec un foyer ; l'affichage sur PC et iPhone réels.

## 3.26.2 — 22 décembre 2026 (copie de nuit réparée)
- **La copie de nuit des bases échouait depuis la 3.26.0** (vu sur la vraie installation le 22/12/2026, « copie des bases ratée » dans l'Anneau). Le socle copie aussi le Journal commun (`journal.db`), qui n'est pas chiffré ; carnet l'ouvrait avec `CARNET_DB_KEY` comme `carnet2.db`, d'où un refus, et toute la copie était annulée. La copie réussie d'avant restait en place.
- `main.ouvreur_copie` : la clé ne sert qu'à `carnet2.db` et à sa copie, qui reste chiffrée ; toute autre base s'ouvre en clair.
- Test `test_3262_copie_de_nuit_base_chiffree_et_journal_en_clair` (tour de nuit complet, base chiffrée et Journal en clair).
- Jamais essayé sur la vraie installation : la prochaine copie est à 01:00.

## 3.26.1 — 21 décembre 2026 (genre choisi bien visible)
- Remarque du propriétaire : sur la fiche, quand un genre est choisi, les deux autres passent en gris (pourtour neutre, texte atténué) ; le genre choisi garde sa couleur. Aucun genre choisi : les trois gardent leur couleur. Au survol, un genre gris s'éclaire. Rien d'autre ne change (`app.css`, règle sur le groupe « Genre »). Test d'écran PC et iPhone.
- Jamais essayé sur la vraie installation.

## 3.26.0 — 21 décembre 2026 (charte commune 0.17.0)
Passage à la charte commune 0.17.0 (socle 0.17.8), avec les décisions du propriétaire du 21/12/2026. Aucune écriture dans iCloud ne change, aucune règle de proposition ne change, aucune route lue par une autre appli ne change de forme (voir « Ce qui ne change pas »).

### Interface
- **Rail** à gauche (PC) et barre du bas (iPhone) : À traiter en premier (avec son chiffre : seulement ce qui attend une décision), Contacts, Groupes, Photos, puis Connexion et Réglages. La version est en bas du rail sur PC (elle ouvre les nouveautés, tirées de ce fichier) et en bas de Réglages sur iPhone. L'appli s'ouvre sur Contacts.
- **À traiter** ne montre plus que des décisions (« Rien à traiter. » sinon). Ce qui est information à compléter (contact incomplet, sans anniversaire, genre, lieux) est dans **À compléter** (`#/completer`), qu'on atteint depuis Contacts ; il ne compte pas dans le rail.
- **Connexion** : une seule fiche par service, sans doublon (iCloud, Immich, Racines, Synology Contacts, Home Assistant, Kit d'urgence, Millésime, Bastide, Coffre Contacts, Registre, Nominatim, LinkedIn, Telegram, Facebook, Instagram). « Arbre (Racines) » et « Racines » ne font plus qu'une fiche. Les gestes d'un service sont sur sa fiche : Synchroniser, et dessous Comparer, « Relire quand même », « Forcer la copie », l'état de Millésime, le dépôt de fichier et les personnes sans fiche des réseaux. L'interrupteur « la nuit » d'un service est sur sa fiche, avec son « Enregistrer ». L'ancien écran « Outils » disparaît.
- **Réglages** par blocs, un « Enregistrer » par bloc : La nuit (un seul interrupteur « La nuit chaque jour » et l'heure ; la nuit de chaque service est sur sa fiche), Ma fiche, Analyse globale (« Remettre les validations à zéro… » à part, en appui maintenu), Sauvegardes d'iCloud (copies, export), Importer un fichier, Attentes, Exceptions, puis Restaurer les réglages, le **Journal**, l'état, la version et la déconnexion.
- **« Émojis → groupes » est retiré** (réglage, code et tests). Une valeur `emoji_groupes` encore dans le fichier des réglages, dans une demande ou dans une sauvegarde de l'Anneau est ignorée sans erreur. Aucun groupe d'iCloud n'est supprimé. Conséquence assumée : carnet n'ajoute plus de groupe d'après un émoji à la mise en forme.
- **Journal commun** (Réglages) : « Écrit par carnet tout seul » et « Entrées du journal » n'en font plus qu'un ; « Annuler » reprend l'ancien « Défaire » (valeur d'avant remise, refusée si la fiche ou le réglage a changé depuis). L'ancien historique est repris sans perte (lignes « anciennes », non annulables).
- **Fiche d'un contact** : dans Plateformes, chaque icône ouvre un petit menu (reliée : « Ouvrir dans… » et « Délier » en appui maintenu ; grisée : « Relier »), à la place de la liste « Ajouter un profil… ». Liaisons n'affiche plus d'identifiant. Sillage a son icône, et « Jamais montrée aux invités dans l'arbre de Sillage » est dans son menu. La ligne LinkedIn est dans l'icône LinkedIn.
- Tout ce qui efface passe par le bouton à appui maintenu (fiche, groupe, mot du livre d'or, pépite, exception, liaison), plus aucun `confirm()` ; plus de `{@html}` ; boutons de la famille commune ; dates au format commun ; plus de liste qui défile dans une page de réglage.
- Couleur de l'appli : argent (`#b7c0cc`) inchangée ; icône de carnet dessinée (`/icone.svg`).

### Serveur
- Socle 0.17.7 (`maison.py`, `journal.py`, composants communs) ; `GET /api/changelog` ; `GET /api/etat` donne `donnees_ecriture` (le dossier de données accepte-t-il l'écriture, essai toutes les heures, tuile « Dossier de données » dans À traiter si non) ; `/health` donne `fichiers_communs`.
- Journal commun : `app/historique.py` (pont entre `base.noter` et le Journal commun, reprise de l'ancien historique par lots, clé d'idempotence par ligne, annulation « seulement si inchangé » avec empreinte). Retirés : la clé `journal` de `/api/automatique` et la route `/api/automatique/defaire/{id}`.
- Écritures de l'interface contrôlées (même origine) ; aucun secret dans une réponse (test sur toutes les routes GET) ; aucune adresse privée affichée.
- Fiches Connexion : `racines` (fusion de `arbre` et `racines`), `linkedin`, `telegram`, `facebook`, `instagram` ajoutées ; `reglages` (liens vers les réglages propres à un service).
- Corrections après revue : `/status` lit la date de la dernière sauvegarde d'iCloud dans `kv` (`derniere_sauvegarde`, reprise de l'ancienne table au premier démarrage) ; annuler une naissance écrite dans Immich relit la personne et refuse si la date n'est plus celle écrite (sous le verrou) ; « Délier » (Immich, Racines, réseaux, LinkedIn) écrit une ligne au Journal, annulable pour Immich et Racines (refusée si une liaison existe déjà, le refus est retiré à la remise) ; annuler une fête, un mariage ou un décès coupe l'interrupteur d'écriture AVANT d'écrire, sous le verrou (il revient si iCloud refuse), et la phrase de la ligne le dit ; après une reprise ou une restauration, les lignes dont l'écriture a disparu ou dont l'empreinte ne correspond plus ne s'annulent plus ; la purge de 400 jours retire aussi les lignes reprises de l'ancien historique ; une annulation refusée par iCloud (412) ne crée pas de conflit dans À traiter (« Le contact a changé dans iCloud depuis ») ; `noter(..., le=)` garde sa date dans le Journal ; `emoji_groupes` d'une ancienne sauvegarde n'est pas compté dans « N changement(s) » ; `famille.journal` retiré ; `--color-alerte` redevient le rouge destructif (allergie, champs invalides, erreurs), « à connaître » en orange `--relancer`.
- Tests : `tests/test_326.py` (secrets, fiches, réglage retiré, annulation, reprise, même origine), `tests/journal_aide.py` ; l'interface (PC et iPhone) est réécrite pour le rail, les fiches et les boutons communs. `tools/controle_boutons.py` et pyflakes sur `app/` dans la CI.

### Ce qui ne change pas
`/ha/…`, `/externe/…`, `/racines/…`, `/sillage/…`, `/registre/…`, `/bastide/…`, `/gazette/…`, `/douze-points/…`, `/evenements/…`, `/compteurs/…` gardent la même forme (preuve avant/après dans le rapport de session). Exceptions voulues : `/externe/sauvegarde` n'a plus la clé `emoji_groupes` ; `/api/maison/services` n'a plus la fiche `arbre` (fusionnée dans `racines`) et gagne quatre fiches.

**Jamais essayé sur la vraie installation** : la reprise de l'ancien historique sur la vraie base (nombre de lignes, durée), l'annulation d'une écriture iCloud depuis le Journal, la fiche `racines` fusionnée lue par l'Anneau, les fiches LinkedIn/Telegram/Facebook/Instagram avec de vrais fichiers, le dossier de données refusant l'écriture, le rendu sur PC et iPhone réels.

## 3.25.0 — 19 décembre 2026 (listes repliables)
Demande de Julien du 19/12/2026 : toute liste vit dans un bloc qu'on peut replier, pour moins faire défiler. Ouverte au départ jusqu'à 5 éléments, repliée au-delà ; aucune mémoire de l'état (toujours l'état de départ). Socle 0.15.0 (`Repliable.svelte`, copié dans `frontend/src/lib/components/` ; flèche en SVG et fusion de classes minimale à la place de lucide et de `cn`, absents de carnet ; jeton `--color-muted` ajouté dans `app.css`).
Listes passées dans `Repliable` (écran › liste) :
- À traiter › tuile Contact incomplet › « Ce qui manque » ; tuile Événements › « Personnes à rattacher » ; tuile Lieux à préciser › « Lieux à préciser » ; tuile Sans anniversaire › « Personnes sans anniversaire ».
- Fiche › « À traiter pour cette fiche », « Informations qui manquent », « Manques déclarés normaux », « Fiches proposées » (Réunir) ; fiche, dossier › « Mots du livre d'or », « Numéros parus », « Séjours et soirées », « Proches ».
- Connexion/Outils › « Mariages, couple par couple », « Écarts » (rapport de Vérifier), « Fiches différentes » (sauvegardes).
- Groupes › « Membres » ; Réglages › « Écritures » (écrit par carnet tout seul), « Exceptions déclarées », « Entrées du journal ».
Laissées telles quelles : navigation, grilles de tuiles, listes principales d'écran (Contacts, liste des groupes, Photos, points à traiter d'une tuile), listes de choix (cases, radios, `<select>`, propositions de photo), tableau des attentes, rubriques de pépites (déjà en accordéons), « Mots non rattachés » (déjà un `<details>`), petites listes inline.
Tests : `test_3250_liste_de_plus_de_5_elements_repliee_puis_ouverte_au_clic` (Groupes › Membres : 6 membres repliés, ouverts au clic, 5 membres ouverts ; PC et iPhone). **Jamais essayé sur la vraie installation** (affichage sur PC et iPhone réels).

## 3.24.2 — 18 décembre 2026 (adresse cliquable vers Google Maps)
Demande de Julien du 18/12/2026.
- Sur la fiche, chaque **adresse est un lien** qui ouvre **Google Maps sur cette adresse** (nouvel onglet ; sur iPhone, l'appli Google Maps si elle est installée). Même chose pour l'adresse de chaque fiche dans la tuile « Lieux à préciser ». Rien n'est envoyé à Google tant qu'on ne clique pas.
- `frontend/src/lib/maps.js` (`lienMaps`, `adresseSurUneLigne`). Test d'écran `test_3242_adresse_ouvre_google_maps` (PC et iPhone). **Jamais essayé sur la vraie installation.**

## 3.24.1 — 18 décembre 2026 (prêt pour Immich 4)
Rien ne change à l'écran. Marche avec Immich 3.4 (en service) et avec Immich 4.0.

**Changé**
- Prêt pour Immich 4 : la recherche des photos d'une personne (portraits) passe à la forme d'Immich 3.2 et après : un filtre (personne, images seulement, hors corbeille écrit explicitement), un tri par date de prise de vue décroissant, et la suite par curseur (`nextCursor`) au lieu des numéros de page. Plus aucun champ à plat (`page`, `personIds`, `type`, `order`, `createdAfter`) : Immich 4 les retirera et refuse déjà de les mélanger avec le curseur.
- Envois d'images (affiches) : carnet n'envoyait déjà aucun identifiant d'appareil (`deviceAssetId`, `deviceId`) ; un test le garde.

**Inchangé** : liste des personnes (`/people`, page par page), lecture des photos, visages, couverture.

Tests : `tests/test_3241.py` (pagination par curseur, aucun champ à plat, envoi sans identifiant d'appareil) ; le faux Immich des tests refuse (400) tout mélange comme le vrai. **Jamais essayé sur la vraie installation** (Immich 3.4.3 réel, ni Immich 4.0).

## 3.24.0 — 18 décembre 2026 (lieux à préciser à la main)
Demande de Julien du 18/12/2026, après le premier vrai calcul (66 lieux : 18 à la maison, 48 à la ville, 2 introuvables). Choix : ville + introuvables, coordonnées ou lien, gardé tant que l'adresse ne change pas, « La commune suffit », hors compteur.

**Ajouté**
- Tuile **« Lieux à préciser »** dans À traiter (hors compteur, comme « Sans anniversaire ») : les fiches placées au centre de leur commune ou à l'adresse introuvable, avec leur adresse, un bouton **« Ouvrir dans Google Maps »** (recherche de l'adresse, nouvel onglet) et un champ où coller **les coordonnées** (« 44.15, 0.61 », clic droit sur la maison) **ou le lien Google Maps** de la maison (repère `!3d…!4d…` d'abord, sinon `q=`, `query=`, `/search/`, puis le centre de la vue `@…`). Lien raccourci (`maps.app.goo.gl`) refusé avec une phrase : carnet ne l'ouvre pas.
- Le point donné à la main (statut `manuel`) vaut pour toutes les fiches à la même adresse ; Douze points le voit comme une **maison**. Plus de 50 km du centre de la commune : carnet demande confirmation (« Oui, l'enregistrer »).
- **« La commune suffit »** (statut `ville_ok`) : le centre de la commune est gardé, la fiche sort de la tuile.
- Ces deux statuts sont gardés au recalcul (nuit ou bouton) tant que l'adresse ne change pas ; une adresse changée est recalculée et la fiche revient dans la tuile si besoin.
- API : `GET /api/lieux/a-preciser`, `POST /api/lieux/{uid}/point` {texte, forcer}, `POST /api/lieux/{uid}/commune`. Essai de la fiche Nominatim : compte les points donnés à la main.

**Corrigé (tests)**
- La passe de nuit des tests appelait le vrai Nominatim (caché jusqu'en 3.23.0 par le User-Agent accentué) : `conftest.sans_nominatim` coupe le réseau de `lieux` dans tous les tests.

Tests : `tests/test_324.py`, `tests/interface` (`test_324_lieux_a_preciser_coller_un_point`, PC et iPhone). **Jamais essayé sur la vraie installation.**

## 3.23.1 — 18 décembre 2026 (les lieux se calculent enfin)
Vu sur la vraie installation le 18/12/2026 : Connexion › Nominatim › « Calculer les lieux » rendait « 71 erreur(s) de Nominatim » et aucun lieu ; Douze points posait donc tous les invités chez Julien.

**Corrigé**
- Cause : le User-Agent envoyé à Nominatim contenait un « é » (« auto-hébergés ») ; httpx n'accepte que l'ASCII dans un en-tête et levait `UnicodeEncodeError` (une `ValueError`) avant même d'envoyer la demande. Chaque adresse finissait en « erreur ». User-Agent désormais en ASCII (`carnet-maison/3.23 (contacts auto-heberges; une demande par adresse)`). Les tests n'appelaient jamais la vraie fonction d'appel (faux Nominatim) : `test_3231_user_agent_ascii_et_vraie_demande_construite` la fait tourner avec un transport simulé.
- « Calculer les lieux » (geste de Julien) redemande tout de suite les adresses en erreur (`lieux.calculer(…, reessayer=True)`) ; la nuit attend toujours six heures.

**Ajouté**
- Recherche en texte libre (l'adresse sur une ligne) quand la recherche par rue ne trouve pas le numéro, avant le repli sur la commune : un lieu-dit écrit dans la ligne de la rue empêchait de trouver la maison. Une demande de plus par adresse dans ce cas seulement.
- Bilan : la cause de la dernière erreur (`cause` : type, ou « HTTP 403 ») dans le message, jamais l'adresse ni l'URL.

## 3.23.0 — 13 décembre 2026 (Racines au lieu de Treemich, partout, code compris)
Décisions de Julien du 13/12/2026 : l'arbre ne vit plus que dans Gramps Web, géré par Racines ; carnet ne fait que le lire.

**Retiré**
- La classe `liens.Treemich`, l'interrupteur `CARNET_ARBRE` (`Config.arbre`), `CARNET_TREEMICH_URL`, `CARNET_TREEMICH_EMAIL`, `CARNET_TREEMICH_PASSWORD`, `CARNET_ARBRE_ECRITURE` (`Config.arbre_ecriture`), `Carnet.arbre_ecrit()`, `Carnet.exiger_arbre()`, `liens.ArbreFerme`, `garde.ArbreEnLecture` / `ARBRE_EN_LECTURE`, l'attribut `arbre_ferme`, l'export GEDCOM (`exporter_gedcom`, jamais appelé).
- Tout le code qui écrivait dans l'arbre (coupé depuis la 3.15) : genre (`genres._vers_treemich`, `en_attente`, `vers_treemich_maintenant`, `garder`, `synchroniser`, kv `genre_treemich_coupe`) ; dates de famille vers l'arbre (`famille.examiner` n'a plus d'action vers l'arbre, `appliquer` et `ecrire_partout` n'écrivent plus que dans iCloud, `creer_couple`, partie arbre de `lier_conjoint` et de `defaire`, `raisons_de`, `_raisons_fiche`, `_points_conjoint`) ; visage repris par l'arbre (`photos.vignette_treemich`, `ATTENTE_IMMICH`, reprise en fin de lot dans `galerie.poser_choix`) ; propositions d'invités écrites dans l'arbre (`arbre.accepter`) ; naissance écrite dans l'arbre (`connexion._naissances_vers` devient `_naissances_immich`, `liaisons.ecrire_partout`) ; nom écrit dans l'arbre (`liaisons.renommer` : Immich seulement) ; motifs `mariage_different`, `deces_different`, `genre_treemich`, `conjoint_treemich` (`traiter.ARBRE_SEUL`) ; partie D de la sonde 2.8 (`sonde28.sonder_treemich`).
- Écran : bouton « Créer le couple dans Treemich », champs et boutons « Écrire dans Treemich » des propositions d'invités, « Garder / Prendre » du genre, choix des dates différentes, raisons « ne part pas vers Treemich » sous la date de mariage.
- Un geste resté d'avant répond « Se corrige dans Racines. » au lieu d'une erreur : `accepter` d'une proposition d'invité (elle reste en file, « C'est fait » la retire), `renommer` d'un nom à reporter dans l'arbre (le point reste, « Ignorer » possible), « Défaire » d'une écriture faite dans l'arbre avant la 3.15 (`defaisable: false` dans le journal, le bouton n'est plus montré).

**Gardé (lecture)** : personnes, relations, naissances, décès, alias des fusions, arbre de Sillage, propositions des invités en file pour Racines, liaisons contact ↔ personne de l'arbre, mariages et décès de l'arbre écrits dans iCloud (interrupteur « la nuit » de Connexion › Racines, ou Synchroniser), liens familiaux de l'arbre à ajouter aux fiches, noms qui diffèrent (montrés), `arbre_partage`, portes `/racines/` (3.18 à 3.21).

**Configuration** : l'arbre n'est lu que dans Gramps Web : `CARNET_GRAMPS_URL` (défaut `http://grampsweb:5000`), `CARNET_GRAMPS_UTILISATEUR` (défaut `carnet`), `CARNET_GRAMPS_PASSWORD` (sans lui : arbre non configuré). Champs `Config.arbre_url`, `arbre_utilisateur`, `arbre_password`. `Carnet.arbre()` (avant `treemich()`), clé de transport `arbre`. Les données de Gramps ne changent pas : l'attribut « treemich » posé par la bascule de Racines (identifiant d'une personne pour carnet) et « genre treemich » restent ces chaînes (`GrampsArbre.ATTRIBUT_ANCIEN_ID`, `ATTRIBUT_ANCIEN_GENRE`). `GrampsArbre.personnes()` donne aussi `poignee` (handle Gramps).

**Base (schéma 15, `Base._migrer_arbre`, idempotente, même voie que les migrations existantes, base chiffrée comprise)** : « treemich » → « arbre » dans `liaisons.service`, `refus.service`, `automatiques.service`, `deces.origine`, `genres.origine`, `attentes.info`, `exceptions.info`, et dans la clé des « Ignorer » des noms à reporter (`uid|arbre|nom`) ; colonne `arbre_masques.treemich` renommée `arbre` ; « Ignorer » des quatre motifs retirés et kv `genre_treemich_coupe` effacés.

**Échanges (renommés sans compatibilité ; Racines et le Bac à sable sont mis à jour le même soir)**
- `GET /ha/contacts` : `contacts[].treemich_id` → `contacts[].arbre_id`.
- `GET /ha/invite` : `treemich_id` → `arbre_id`.
- `GET /racines/contacts` : `contacts[].treemich` → `contacts[].arbre`.
- `POST /racines/liaison` : corps `{uid, treemich}` → `{uid, arbre}`.
- `POST /racines/deliaison` : corps `{uid, treemich}` → `{uid, arbre}`.
- `GET /api/maison/a-traiter` (Anneau, contrat 4) : tuile `id` `treemich` → `arbre`, `nom` « Treemich non synchronisé » → « Racines non synchronisé » (lien `#/a-traiter?tuile=arbre`).
- `GET /api/maison/services` (Anneau, contrat 3) : fiche `id` `treemich` → `arbre`, `nom` « Treemich » → « Arbre (Racines) » (pour la distinguer de la fiche `racines`, Racines qui lit carnet) ; « Coffre Contacts » écrit « … (Nexlore) ».
- Rien ne change pour `/sillage/`, `/gazette/`, `/registre/`, `/douze-points/`, `/bastide/` (aucun champ de ce nom).
- Écran de carnet (API interne) : `GET /api/contacts` champ `treemich` → `arbre` ; `GET /api/contacts/{uid}` `liaisons.treemich` → `liaisons.arbre`, `genre.treemich` → `genre.arbre`, `arbre: {treemich, masque}` → `arbre: {id, masque, racines}`, `famille.raisons` retiré ; `PUT /api/contacts/{uid}` sans `raisons` ; `PUT /api/arbre/masques/{id}` rend `{arbre, masque}` ; `/api/connexion/treemich/…` → `/api/connexion/arbre/…` ; `GET /api/etat` `services.treemich` / `sante.treemich` → `arbre` ; plateforme de complétude `treemich` → `arbre` ; `/api/logo-reseau/treemich` → `/api/logo-reseau/arbre` ; vérification de l'arbre : `treemich` → `arbre` (réponse, écarts, couples), `treemich_seul` → `arbre_seul` ; journal des écritures automatiques : `defaisable`.

**Textes** : « Treemich » → « Racines » (ou « l'arbre ») dans les écrans, messages, journal, À traiter, Connexion, Réglages, et les notes du coffre Contacts. Fiche Connexion clé `arbre`, titre « Arbre (Racines) » (`FICHE_DE_CLE` et `CLES` d'App.svelte). « Ouvrir dans Racines » : dans la note Arbre du coffre Contacts (avant « Arbre dans Treemich ») et, nouveau, dans le bloc Liaisons de la fiche ; adresse = tuile « Racines » de l'annuaire de l'Anneau + `#/personne/<poignée Gramps>` (route de l'écran Fiche de Racines), l'accueil de Racines si la poignée n'est pas connue, pas de lien si l'annuaire ne connaît pas Racines. Pastille de plateforme « Ra ». « Écrire les notes du coffre Contacts (Nexlore) ».

**Tests** : `tests/faux_services.FauxGramps` (lecture seule, mêmes personnes inventées) remplace `FauxTreemich` ; `tests/test_315.py` supprimé ; tests qui ne vérifiaient qu'une écriture dans l'arbre supprimés, les autres adaptés ; `tests/test_323.py` (migration d'une base 3.22 en clair et chiffrée, échanges, adresse Racines, aucune écriture). 328 tests (338 avant) ; interface adaptée.

## 3.22.0 — 13 décembre 2026 (page Accueil du coffre Contacts, pour Nexlore)
- Nexlore n'exécute pas les requêtes de SilverBullet : carnet écrit lui-même `Accueil.md` à la racine du coffre Contacts, à chaque passage du coffre (nuit et bouton), **seulement si elle change** (aucune date du jour dans la page). Quatre sections, dans un bloc carnet (« ## Mes notes » libre en dessous ; page sans bloc laissée telle quelle, `accueil: sans_bloc`) :
  - **Anniversaires** du mois en cours, plus le mois suivant à partir du 20 : naissances (âge atteint, jamais négatif, année suivante en décembre → janvier) et mariages (couple, conjoints non décédés ni divorcés), sans décédés ; noms de carnet, ordre par jour puis par nom.
  - **Prochains séjours** de Registre sur 60 jours (ni annulés, ni terminés, ni `test`) ; un séjour Registre par lit regroupé par dates et chambre ; invités liés, identifiants d'avant une fusion ramenés à l'actuel ; allergies des invités en ⚠.
  - **Allergies à connaître** : seulement les invités à venir (choix de Julien), statut « à connaître » ou « à demander ».
  - **Derniers événements** : les 10 plus récents qui ont une note, sans événements datés dans le futur ni `test`.
- Textes venus d'ailleurs (titres, chambre, notes d'allergie) mis sur une ligne, sans `<!--`, `-->`, `[[`, `]]` ni `|`, pour ne jamais casser le bloc ni créer de lien.
- Bilan du coffre : clé `accueil` (cree, mis_a_jour, inchange, sans_bloc, erreur).
- `tests/test_322.py` (personnes inventées).

## 3.21.0 — 13 décembre 2026 (contrat 4 : nombres « À traiter » lus par l'Anneau ; groupes pour Racines)
- Contrat 4 : nombres « À traiter » lus par l'Anneau ; maison.py 0.12.0 (socle 0.14.0). `GET /api/maison/a-traiter` (clé de l'Anneau) rend une entrée par tuile qui attend une décision, avec le **même calcul** que l'écran (`traiter.tuiles`) : « Changé sur l'iPhone » (`icloud`), « Pas de groupe » (`sans-groupe`), « Immich non synchronisé » (`immich`), « Treemich non synchronisé » (`treemich`), « Doublons » (`doublons`), « Sociétés » (`societes`), « Mise en forme » (`forme`), « Liens à corriger » (`liens`), « Réseaux » (`reseaux`), « Imports » (`imports`), « Événements à rattacher » (`evenements`), « Propositions d'invités » (`propositions`). Pas publiées (informations, hors chiffre de l'onglet) : « Genre à préciser », « Contact incomplet », « Sans anniversaire ».
- Écran : chaque tuile de la grille porte `id` (clé, « _ » devenu « - »), `AllerALaTuile` y défile depuis `#/a-traiter?tuile=<id>` ; le routeur ignore ce qui suit « ? ». Toute écriture sous `/api/` (POST/PUT/DELETE/PATCH) oublie le calcul gardé (`A_TRAITER.oublier()`, middleware).
- Racines : chaque contact de `GET /racines/contacts` porte `groupes` (noms des groupes iCloud de la fiche, triés, liste vide si aucun) ; nouvelle route `GET /racines/groupes` (même jeton dédié `RACINES_CARNET_JETON`) : `{"groupes": [{"nom", "nombre"}]}` triés par nom, `nombre` = fiches de personnes avec un prénom dans le groupe. Racines s'en sert pour choisir les groupes montrés dans « Contacts carnet hors de l'arbre ».
- `tests/test_321.py`, test d'écran dans `tests/interface/test_interface.py`.

## 3.20.0 — 13 décembre 2026 (Racines 0.7.0 : portes de Racines)
- Routes `/racines/` pour Racines, avec un **jeton dédié** `RACINES_CARNET_JETON` (vide : fermé ; le jeton commun ne les ouvre pas) : `GET /racines/contacts` (contacts qui ont un prénom : nom, naissance, décès de la carte ou coché à la main — jamais celui recopié de l'arbre —, liens vers l'arbre et Immich, proche ; ni téléphone ni adresse), `POST /racines/liaison` (relier un contact à une fiche, refusé si la fiche est déjà tenue par un autre contact, alias « id fusionné » compris), `POST /racines/deliaison` (Annuler d'un ajout dans Racines, sans refus noté), `POST /racines/date` (date tranchée écrite dans iCloud ; refus si la date de carnet a changé depuis l'affichage, ou si iCloud perdrait l'année : 1900, 1604 et avant).
- Choix de Julien : quand l'arbre est Gramps, **Racines seul** juge les dates arbre ↔ carnet ; carnet ne signale plus ces désaccords (naissance et décès) dans son À traiter.
- Connexion : tuile **Racines**. `app/racines.py`, `tests/test_320.py`.

## 3.19.0 — 13 décembre 2026 (deux contacts sur la même personne de l'arbre)
- Choix de Julien (revue d'Ultron de Racines 0.5.0) : une fusion de deux fiches dans Racines passe même si chacune était reliée à un contact différent ; carnet le **signale** dans À traiter › Doublons : « Deux contacts sur la même personne de l'arbre » (« Comparer et réunir », ou « Garder les deux »).
- `traiter.calcules` (motif `arbre_partage`), `Point.svelte`. `tests/test_318.py`.

## 3.18.0 — 13 décembre 2026 (Racines 0.5.0 : fusion de deux fiches)
- Une fiche fusionnée dans Racines garde, en attribut « id fusionné », l'identifiant que carnet connaissait pour l'autre fiche. `GrampsArbre.alias()` les lit ; `Carnet.liaison` et `Carnet.liaisons` traduisent une liaison à l'arbre qui porte un ancien identifiant vers la fiche gardée : aucun lien de contact n'est perdu (lecture seule, la base n'est pas réécrite).
- `tests/test_318.py`.

## 3.17.0 — 13 décembre 2026 (Racines 0.3.2 : demi-frères et sœurs)
- `GrampsArbre` transmet aussi comme `SIBLING_OF` les **demi-frères et sœurs** : enfants de deux familles qui ont un parent en commun (choix de Julien : les montrer d'eux-mêmes, sans rien écrire dans Gramps). Sillage les voit comme frères et sœurs.
- `tests/test_317.py`.

## 3.16.0 — 13 décembre 2026 (Racines : l'arbre lu dans Gramps Web)
- `liens.GrampsArbre` : l'arbre lu dans Gramps Web (compte « carnet », lecture), sous la **même forme** que `Treemich` (`personnes`, `relations`, `naissance`, `evenements`) ; toutes les écritures refusées (`ArbreFerme`) : Racines est seul à écrire l'arbre.
- **Aucune migration de la base** : la bascule de Racines pose sur chaque personne l'attribut « treemich » (ancien identifiant) ; `GrampsArbre` le rend comme identifiant. Liaisons, refus, masques de l'arbre, propositions des invités restent valables. Une personne créée ensuite dans Gramps a pour identifiant sa poignée.
- Familles de Gramps redonnées deux à deux, dans les deux sens : SPOUSE_OF (famille « Married », dates de mariage et de divorce), PARENT_OF / CHILD_OF, SIBLING_OF entre enfants d'une même famille (dont les familles « fratrie » sans parents de la bascule).
- Une seule lecture complète (personnes, familles, événements) par passage (`personnes()` relit, le reste sert 120 s) ; jeton renouvelé une fois sur 401.
- Interrupteur `CARNET_ARBRE` : absent = Treemich (jusqu'à la bascule) ; `gramps` = Gramps Web avec `CARNET_GRAMPS_URL` (défaut http://grampsweb:5000), `CARNET_GRAMPS_UTILISATEUR` (défaut `carnet`), `CARNET_GRAMPS_PASSWORD` (vide : arbre non lu). Fiche Connexion « Treemich » : en mode Gramps, l'essai connecte le compte « carnet ».
- Vérifié hors dépôt sur l'arbre réel (instantané du 12/12/2026 traduit par Racines 0.1.2) : mêmes 281 personnes et identifiants, mêmes noms, genres, liens Immich, dates de naissance, de décès et de mariage ; 0 lien perdu ; 2 paires de frères et sœurs en plus (déduites par Gramps).
- Tests : `tests/test_316.py` (arbre inventé).

## 3.15.0 — 12 décembre 2026 (Racines : carnet ne fait plus que lire l'arbre)
- Décision du 12/12/2026 (Racines, Conseil, point B) : Gramps Web remplacera Treemich, et **Racines sera seul à écrire l'arbre**. Cette version coupe toute écriture de carnet dans Treemich **avant** la bascule ; la lecture (personnes, liens, dates, genre) ne change pas.
- Interrupteur `Config.arbre_ecriture` ← `CARNET_ARBRE_ECRITURE` (absente : faux). `oui` rallume l'ancien comportement (retour arrière seulement). `Carnet.arbre_ecrit()`, `Carnet.exiger_arbre()` (lève `ArbreEnLecture`, message `garde.ARBRE_EN_LECTURE`).
- Garde de dernier recours dans le client : `Treemich.arbre_ferme` (posé par `Carnet.treemich()`) refuse tout appel autre que GET (`liens.ArbreFerme`, sous-classe d'`ErreurLien`).
- Plus rien d'écrit dans l'arbre : naissance (`liaisons.ecrire_partout`, recopie de Connexion), nom (`liaisons.renommer` refusé), genre (`genres._vers_treemich`, `en_attente` vide, « garder carnet » refusé), dates de famille de nuit (`famille.accorder…`), date choisie dans À traiter (iCloud seulement), couple (`creer_couple` refusé, `lier_conjoint` n'écrit que les noms associés), défaire une écriture de l'arbre (refusé), visage repris par Treemich (`photos.vignette_treemich` → « arbre en lecture »).
- **Propositions des invités de Sillage** : gardées en file ; « Accepter » répond que Racines les reprendra (le point reste).
- **À traiter** : les désaccords qu'on ne tranchait qu'en écrivant dans l'arbre (`traiter.ARBRE_SEUL` : mariage_different, deces_different, genre_treemich, conjoint_treemich) ne sont plus montrés.
- Fiche Connexion « Treemich » : « Ce qui est écrit » dit « Rien depuis la 3.15 ».
- Tests : `tests/test_315.py` (comportement par défaut) ; les tests existants gardent l'ancien comportement (`arbre_ecriture=True` dans `_config`).

## 3.14.0 — 12 décembre 2026 (ranger le livre d'or depuis Registre 0.8.0)
- Dossier « Ranger le livre d'or » v0.1 et son annexe d'arbitrages (l'annexe l'emporte). Le livre d'or reste chez carnet ; Registre envoie la demande.
- **`/health`** : `"capacites": ["repris", "test", "livre-or-rangement"]`.
- **Un mot affiché = un groupe** de lignes `livre_or` de même (`le`, `chambre`, `message`) : `{cle (plus petite clé du groupe), cles, message, signataires: [{personne_id, nom}] (identité actuelle, fusions suivies), chambre, le, place: "main"|"auto", motif: ""|"sejour_annule"}`. Compatibilité : les anciens champs de la 3.13.0 (`id`, `signataire`, `personne_id`, mêmes sens) restent dans les deux `GET`, remplis depuis la ligne de référence (plus petite clé), pour que Registre 0.7.1 lise encore le nouveau format (carnet 3.14.0 passe avant Registre 0.8.0) ; un élément par mot. Test `test_314_format_313_toujours_lisible`.
- **`GET /registre/sejours/{id}/livre-or`** : d'abord les groupes placés à la main sur ce séjour, puis les automatiques (règle 3.13 inchangée), sans ceux placés ailleurs ou mis hors séjour à la main. Annulé ou inconnu : 404.
- **`GET /registre/livre-or?sans_sejour=1`** : groupes sans séjour automatique ni choix à la main, plus ceux placés à la main sur un séjour annulé ou inconnu (motif `sejour_annule`). Les « hors séjour » à la main n'y sont pas.
- **`PUT /registre/livre-or/{cle}/sejour`** `{sejour_id | null, auteur, cles_attendues?}` : tout le groupe ; `null` = hors séjour choisi à la main. 404 mot inconnu, 422 séjour inconnu de carnet (ou annulé) ou valeur invalide, 409 si `cles_attendues` ne correspond plus. **`DELETE …/{cle}/sejour`** : efface le choix (retour à la règle ; rejoué sans erreur).
- **`PUT /registre/livre-or/{cle}/signataire`** `{ancien_personne_id, personne_id, auteur}` : par identité actuelle ; si la nouvelle personne a déjà le mot, la ligne en double est supprimée, sa clé gardée dans les mots supprimés, son choix de séjour passe à la ligne gardée. 422 personne inconnue, 409 si l'ancien signataire n'est plus sur le mot. `journaux.rattacher_livre` (« C'est cette personne » de l'écran) suit la même logique (plus de doublon).
- **`DELETE /registre/livre-or/{cle}`** : tout le groupe via `journaux.supprimer_livre(…, groupe=True)` ; `{supprimes, message}` (message existant : le mot reste dans `todo.livre_or` de HA). Efface les lignes `livre_or_sejour` dans la même transaction. 404 si inconnu.
- **Lecture seule** (`CARNET_LECTURE_SEULE`) : les quatre écritures répondent 409 ; les lectures restent permises. La suppression de l'écran de carnet (`DELETE /api/livre-or/{id}`, une seule ligne) reste permise comme avant. Jeton commun, jeton vide = porte fermée (garde de `/registre/`, inchangée).
- **Base (schéma 14, migration au démarrage)** : table `livre_or_sejour` (`cle` UNIQUE, `sejour_id` — vide = hors séjour à la main —, `auteur`, `le`) ; table `livre_or_supprimes` (`cle`, `le`) : **plus de plafond de 500**, les clés de kv `livre_or_supprimes` y sont reprises puis la clé kv est retirée. Un mot supprimé ne revient ni par `POST /ha/livre-or` ni par le renvoi complet de HA.
- **Journal des écritures** : type `registre`, « Livre d'or rangé depuis Registre : placé / hors séjour / retour à la règle automatique / signataire changé / supprimé » (clé, nombre de lignes, auteur, séjour ; jamais le texte du mot).
- **Après Ultron** : `DELETE …/{cle}?cles=c1,c2&auteur=maitre|hote` (409 « le mot a changé », rien supprimé, si `cles` ne correspond plus exactement au groupe ; sans `cles` : comme avant) ; `auteur` aussi sur `DELETE …/sejour`, noté au journal (autre valeur : 422). `PUT …/signataire` accepte `ancienne_cle` (UNE ligne, même sans fiche ; 409 si elle n'est plus dans le groupe) ; `ancien_personne_id` vide sans `ancienne_cle` : 422 (fini « toutes les lignes sans fiche ») ; chaque élément de `signataires` porte sa `cle`. 404 d'un mot inconnu : `detail` = « mot inconnu ». La liste kv `livre_or_supprimes` est gardée à la migration et tenue à jour (500 clés) : retour arrière à la 3.13 sans retour des mots supprimés (à retirer en 3.15). « Séjour annulé » seulement si `registre_versions` dit `annule` (ou séjour inconnu) ; un séjour connu sans dates n'est pas annulé. Groupe = (le, chambre, message) et réception à moins d'une minute de la première ligne : deux « Merci ! » de deux envois restent deux mots.
- Code : `app/rangement.py` (nouveau) ; `evenements.livre_or_*` déplacées là ; `journaux.supprimer_livre_cles`, `groupe_de`, `changer_signataire_ligne`. Tests : `tests/test_314.py` (22) ; `test_313` suit le nouveau format ; `test_fiche_journaux` attend le schéma 14. Base SQLCipher et comportements existants inchangés.
- **Jamais essayé sur la vraie installation** : ni sur les vrais mots du livre d'or (groupes, clés), ni sur la vraie base chiffrée (migration du schéma 14 et des clés supprimées), ni avec Registre 0.8.0. Aucun écran touché.

## 3.13.0 — 12 décembre 2026 (séjours passés de Registre 0.7.0 : repris, test, livre d'or par séjour)
- Contrat d'échange Registre 0.7.0 ↔ abonnés (§ 1 à 3 et 6) et dossier « Séjours passés » v0.2 (critère 7, points 3, 14, 17).
- **`/health`** : `"capacites": ["repris", "test"]` (Registre n'envoie un séjour `repris` ou `test` qu'à un abonné qui annonce les deux).
- **`PUT /registre/sejours/{id}`** : lit `repris` et `test` (booléens, faux par défaut ; autre type : 400), recopiés dans chaque version.
  - `repris` : aucun événement, aucune fiche ni journal ; l'identifiant est rangé (kv `registre_versions`, avec chambre, dates, invités reconnus) et relié aux séjours déjà reçus de Home Assistant (`evenements.relier_a_ha` : même personne, même arrivée, fin = départ ou départ + 1 jour). Pas de second séjour.
  - `test` : le séjour reste, marqué (`test` dans `evenements.tous` / `de_personne`) ; pour un séjour repris, ce sont les séjours de HA reliés qui sont marqués. Barré et « test » dans « Séjours et soirées » de la fiche (`Dossier.svelte`). Rien n'est supprimé ; peut revenir à faux.
  - Rejouée (version <= connue) : sans effet. Un séjour repris est relié de nouveau à chaque nouvelle version (un séjour de HA arrivé entre-temps est trouvé).
- **Convention de dates** (test `test_313_convention_de_dates`) : Registre = départ inclus ; un séjour de HA (date de fin lue dans son résumé « Du JJ/MM/AAAA au JJ/MM/AAAA ») est le même si sa fin vaut le départ (inclus) ou le lendemain (exclusive) ; un jour de moins ou de plus, ou une autre arrivée : pas le même.
- **`GET /registre/sejours/{id}/livre-or`** : `[{id, message, signataire, personne_id, chambre, le}]` (du plus ancien au plus récent) ; signataire = invité du séjour, `le` de l'arrivée au lendemain du départ, chambre du mot vide (acceptée) ou égale à la chambre du séjour (identifiant ou nom, accents et casse ignorés) sinon écarté. Séjour inconnu ou annulé : 404.
- **`GET /registre/livre-or?sans_sejour=1`** : mêmes champs, mots qu'aucun séjour connu ne retient (autre valeur ou absence de `sans_sejour` : 400). Jeton commun, jeton vide = porte fermée (garde de `/registre/`, inchangée).
- Tests : `tests/test_313.py` (9) ; `test_externe_sauvegarde` attend `capacites` dans `/health`. Base chiffrée et règles existantes inchangées.
- **Jamais essayé sur la vraie installation** : ni sur de vrais séjours de HA (format exact du résumé et fin des séjours raccourcis par « carnet_sejour_fin »), ni sur les vrais mots du livre d'or (chambre, date), ni avec Registre 0.7.0. Le rendu barré de la fiche n'a pas été construit (pas de build du front ici).

## 3.12.0 — 12 décembre 2026 (erreurs sous le champ, échelle du socle, adresses inconnues : 404)
- **Audit « 20 signes » du 12/12/2026** (socle 0.12.5 et 0.13.0).
- **Date illisible écrite sous son champ** : `ValeurInvalide` et `ErreurCarnet` portent `champ` (« anniversaire », « fete », « mariage », « deces », « dates_autres.N ») ; la réponse 400 ajoute `"champ"` ; `api.js` (`ErreurApi.champ`) ; la fiche (`verifier`) écrit le message sous le champ en cause (`Editeur`, prop `erreurs`), `aria-invalid`, curseur posé dessus ; retaper efface le message. Les autres erreurs restent dans le bandeau. Tests `test_312_erreur_de_date_nomme_son_champ`, `test_312_date_illisible_ecrite_sous_son_champ`, `test_312_date_libre_illisible_sous_sa_ligne`.
- **Échelle du socle 0.13.0** : les 30 tailles de texte écrites au jugé (0,6 à 2,6 rem) deviennent les huit tailles nommées (`--text-mini` … `--text-affiche`, `app.css`) ; 263 marges, retraits et écarts arrondis au multiple de 4 px (0,35 → 0,25 rem, 0,6 → 0,5 rem…). Fichiers communs signés (`lib/services/`) non touchés. Captures avant/après comparées sur PC et iPhone : rendu quasi identique, un peu plus d'air.
- **Garde du socle 0.12.5** : une adresse de programme inconnue (`/api`, `/ha`, `/externe`, et les portes propres à carnet : `/registre`, `/gazette`, `/sillage`, `/douze-points`, `/bastide`, `/evenements`, `/compteurs`, `/status`) répond 404 en JSON au lieu de la page d'accueil. Test `tests/test_adresses_inconnues.py`.
- **Version** : `app/__init__.py` et `package.json` disaient encore 3.10.1 après la 3.11.0 (écart corrigé ici).
- **Jamais essayé sur la vraie installation.**

## 3.11.0 — 11 décembre 2026 (séjours envoyés par Registre)

- **`PUT /registre/sejours/{id}`** (jeton commun) : chaque séjour annoncé par Registre (un lit) est rangé comme événement « Séjour » de l'appli « registre » pour chacun de ses invités (chambre et dates dans ses données), avec accusé de réception (`version_recue`). Une version déjà reçue ne change rien ; un séjour annulé est retiré et ne se rouvre jamais. Les séjours envoyés par Home Assistant (`/ha/evenements`) restent acceptés jusqu'à la bascule de HA.
- **Jamais essayé sur la vraie installation.**

## 3.10.1 — 11 décembre 2026 (le bouton « Calculer les lieux » répond)

- **Correction** : sur la fiche Connexion › Nominatim (OpenStreetMap), le bouton « Calculer les lieux » affichait « Ce service n'a pas de geste dans carnet. » sans rien demander au serveur. L'écran ne reliait pas cette fiche à sa route (`nominatim` → `lieux` manquait dans `App.svelte`). Le calcul côté serveur était déjà en place ; seule la nuit pouvait le lancer.
- Nouveau test : toute fiche Connexion qui porte un geste doit être reliée à sa route dans l'écran, avec la même clé que côté serveur.
- **Jamais essayé sur la vraie installation.**

## 3.10.0 — 11 décembre 2026 (Registre lit les personnes et l'alimentation)

- **Nouvelles adresses pour Registre**, ouvertes par le jeton commun `MAISON_JETON` seulement (choix de Julien du 11/12/2026, comme Gazette, Sillage et Douze points) : `GET /registre/personnes` (même liste que la carte de réservation de Home Assistant, sans les personnes décédées : identifiant maison, nom, prénom, personne d'Immich), `GET /registre/aliments?personne_id=` (allergies, intolérances, non aimés, plaisirs, note d'hôte, statut), `POST /registre/aliments/modifier` (ajouts et retraits, identifiant d'opération, renvoi sans doublon, retrait d'une allergie ou d'une intolérance seulement avec confirmation). Le jeton de Home Assistant n'ouvre pas `/registre/`, et le jeton commun n'ouvre pas `/ha/`.
- Le journal note « Alimentation modifiée depuis Registre », jamais le contenu.
- Écran Connexion : une fiche « Registre ».
- **Jamais essayé sur la vraie installation.**

## 3.9.0 — 11 décembre 2026 (lieux des fiches pour l'ouverture de Douze points)

- **carnet place chaque fiche sur la carte, sans jamais donner l'adresse.** Pour l'ouverture de Douze points 1.21 (faisceaux et zooms jusqu'à la maison des invités, choix de Julien du 11/12/2026), carnet calcule un point (latitude, longitude) à partir de l'adresse « domicile » de chaque fiche, sinon de sa première adresse. Il le demande au service public d'OpenStreetMap (**Nominatim**) : une seule fois par adresse, une demande par seconde au plus, avec un User-Agent identifié. Le point est gardé en base (table `lieux`, schéma 13) et n'est refait que si l'adresse change.
- **Maison ou ville** : le point « maison » n'est retenu que si Nominatim trouve le numéro ou le bâtiment ; sinon carnet prend le point de la commune (`precision: ville`), pour ne jamais zoomer sur la mauvaise maison devant tout le monde.
- **Même adresse, même point** : plusieurs fiches à la même adresse (casse et espaces ignorés) partagent un seul point et une seule demande ; Douze points en fait un seul faisceau avec toutes leurs photos.
- **Réglages › Ma fiche** : la fiche de Julien, point d'arrivée des photos dans Douze points.
- `GET /douze-points/personnes` donne en plus `lieu` (`{lat, lon, precision}` ou `null`) et `moi`. Toujours ni adresse, ni date, ni téléphone.
- Calcul pendant la nuit et à la demande : nouvelle fiche **Connexion › Nominatim (OpenStreetMap)**, avec le geste « Calculer les lieux ». Son essai ne fait aucun appel réseau : il compte les fiches placées. Une panne de Nominatim n'arrête pas la nuit ; l'adresse est réessayée au bout de six heures. Variable facultative `CARNET_NOMINATIM_URL`.
- Le journal ne garde ni adresse ni point, seulement des nombres.
- Tests : `tests/test_39.py` (faux Nominatim, aucun réseau), contrats de `/douze-points/personnes`, des réglages et des fiches Connexion mis à jour, « Ma fiche » dans le test d'écran des réglages.
- **Jamais essayé sur la vraie installation** : appel de Nominatim depuis le NAS, qualité des points sur les vraies adresses.

## 3.8.2 — 5 décembre 2026 (en-tête et bande vide sur iPhone)

- **L'en-tête des contacts se colle de nouveau au ras du haut.** Capture de Julien sur la 3.8.1 : la liste passait au-dessus de l'en-tête (titre, recherche, filtres) et l'en-tête restait accroché environ 110 pt plus bas. Cause : depuis la 3.8.1, c'est `main.contenu` qui défile, et Safari compte le padding du haut de ce conteneur (`0.75rem + safe-area`) dans l'accroche des éléments collants, qui s'ajoutait à leur propre `top: env(safe-area-inset-top)`. La marge du haut devient un élément (`.contenu::before`), le padding du haut passe à 0.
- **Bande vide sous la barre après la recherche** (même capture) : en appli d'écran d'accueil, iOS garde la hauteur réduite par le clavier (`innerHeight` et `100dvh` restent bas). À la fermeture du clavier, si la hauteur est restée plus basse que la plus grande vue, la coquille est cachée puis remontrée pour forcer WebKit à remesurer ; la position de la liste est gardée (contournement décrit par cederhook sur dev.to).
- Test `test_381_…` complété : padding du haut de la zone qui défile à 0, en-tête collé au ras du haut après défilement.
- **Jamais essayé sur un vrai iPhone** : ni l'accroche de Safari ni la hauteur figée par le clavier ne se reproduisent dans Chromium.

## 3.8.1 — 5 décembre 2026 (barre du bas sur iPhone, deuxième correctif)

- **La barre d'onglets ne flotte plus au milieu de l'écran sur iPhone.** Capture de Julien du 05/12 : barre remontée d'environ un tiers, la liste visible dessous. Cause : Safari d'iOS 26 décale les éléments fixés au bord bas (`position: fixed; bottom: 0`) quand sa barre d'adresse se replie, et surtout après la fermeture du clavier (`visualViewport.offsetTop` jamais remis à zéro ; bug connu de WebKit). La 3.3.2 avait seulement élargi la barre, sans toucher à la cause.
- **Coquille d'appli sur téléphone** (`App.svelte`, sous 900 px) : le document ne défile plus (`html`/`body` à 100 %, sans débordement) ; `.cadre` est une colonne de `100dvh`, seul `main.contenu` défile, et la barre est son dernier élément (plus de position fixe). Le PC (rail à gauche) ne change pas.
- Clavier refermé : si iOS a laissé la page décalée, elle est remise en haut (`onfocusout` sur la fenêtre).
- Changer d'onglet remet aussi la zone qui défile en haut (`lib/etat.svelte.js`) ; la barre d'enregistrement de la fiche se colle au bas de la zone qui défile (`Fiche.svelte`, `bottom: 0.5rem`).
- Test : `test_381_barre_collee_en_bas_apres_defilement_et_clavier` (document jamais défilé, barre au bord bas après saisie et défilement, aucun débordement horizontal de la zone qui défile). Il échoue sur la 3.8.0 et passe sur la 3.8.1.
- **Jamais essayé sur un vrai iPhone** : le bug de Safari ne se reproduit pas dans Chromium ; seul l'essai sur ton téléphone dira si c'est réglé.

## 3.8.0 — 5 décembre 2026 (portrait des invités de Douze points)

- **`GET /douze-points/personnes`** rend en plus `immich_id` : la personne d'Immich liée à la fiche (vide sinon), comme `/gazette/personnes` depuis la 2.27. Douze points 1.16.0 s'en sert pour montrer le portrait de l'invité sur sa carte d'arrivée (écran du QR code) ; il le lit chez Immich avec sa propre clé. Rien d'autre n'est ajouté (ni date, ni téléphone, ni adresse).
- Test : `tests/test_carnet.py` (contrat de la porte Douze points : cinq champs exactement).
- Jamais essayé sur la vraie installation.

## 3.7.0 — 2 décembre 2026 (Bastide lit les contacts de ses intervenants)

- **`GET /bastide/contacts`** (paramètre `groupe`, défaut « Bastide », casse ignorée) : pour la nouvelle appli Bastide (agence, syndic, assureurs, artisans, locataire). Ne renvoie que les fiches du groupe iCloud demandé : `uid`, `nom` (nom affiché), `entreprise`, `emails`, `telephones`. Ni date de naissance, ni adresse postale, ni note, ni photo ; personnes décédées exclues. Format `{genere_le, groupe, nombre, contacts}`, celui que lit `app/connecteurs/carnet.py` de Bastide (vérifié avec son client, aucune correction nécessaire de son côté). La liste vient de la mémoire de carnet (dernière lecture d'iCloud).
- **Jeton dédié `BASTIDE_CARNET_JETON`** (alias `CARNET_JETON_BASTIDE`), comparé en temps constant ; vide : porte fermée. Écart avec les autres portes : Sillage, Gazette et Douze points passent par `MAISON_JETON` depuis la 2.26, mais le groupe « Bastide » contient des coordonnées d'artisans et de locataire (décision A8 de Bastide : jeton dédié) ; le jeton commun n'ouvre donc pas `/bastide/`, et le jeton de Bastide n'ouvre aucune autre porte. Variable ajoutée à `docker-compose.yml` et `.env.example`.
- **Fiche Connexion « Bastide »** (genre maison) : « Bastide vient lire les contacts du groupe iCloud « Bastide »… », « carnet n'y écrit rien », réglage `BASTIDE_CARNET_JETON`.
- Tests : `tests/test_37.py` (porte fermée, jetons refusés, groupe et casse, champs exclus, décédés, format du connecteur, alias, fiche Connexion) ; `IDS` de `test_fiches_connexion.py` augmenté de `bastide`.
- Jamais essayé sur la vraie installation (jeton posé dans la stack et chez Bastide, groupe « Bastide » créé dans iCloud, lecture réelle par Bastide).

## 3.6.2 — 29 novembre 2026 (auth.py du socle)

- **carnet reprend `app/auth.py` du socle**, comme les autres applis maison (audit du 29/11/2026, « simplifier sans casser »). L'ancienne forme écrivait le nom du cookie et la clé de signature en dur (`COOKIE = "carnet_session"`, sel « carnet2-session| ») ; le socle les tire du nom de l'appli (`Sessions("carnet", …)`, `s.cookie`). `app/main.py` : constructeur et `set_cookie` / `delete_cookie` par `s.cookie`.
- **Effet visible, une seule fois** (choix de Julien du 29/11/2026) : la clé de signature devient « carnet-session| ». Les navigateurs connectés à carnet par son propre cookie doivent redonner le mot de passe une fois. Le cookie commun posé par l'Anneau n'est pas touché : ouvert depuis l'Anneau, carnet reste ouvert. Le nom du cookie (`carnet_session`) ne change pas.
- Tests : `tests/test_auth_socle.py` (nom du cookie, cookie émis et relu, ancien cookie refusé, cookie commun accepté, copie non retouchée) ; `test_connexion_commune.py` avec `Sessions("carnet", …)`. 246 tests (hors écran).
- Jamais essayé sur la vraie installation.

## 3.6.1 — 27 novembre 2026 (portraits : photos disparues d'Immich)

- **Constaté le 27/11/2026** (carte de réservation de Home Assistant, étape « Photo du cadre de porte ») : les simulations du cadre de porte restaient vides. Les candidats « Photos HD » gardés par carnet pointaient vers des photos **supprimées d'Immich** depuis (Immich répond 400) : `/ha/portrait` ne trouvait pas l'image.
- **`/ha/portraits/candidats`** vérifie que chaque photo proposée est encore dans Immich (vérification gardée une heure par photo ; Immich muet : rien n'est retiré) ; une photo disparue est retirée des candidats dans la base. Le portrait actuel n'est plus annoncé s'il a disparu.
- **`/ha/portrait`** : un échec n'est plus gardé un jour en mémoire ; une photo disparue est retirée des candidats.
- `liens.Immich.existe`. Test `test_portraits_photo_disparue_d_immich`. Si une personne n'a plus aucun candidat, relancer « Photos HD » pour elle (onglet Photos). Jamais essayé sur la vraie installation.

## 3.6.0 — 27 novembre 2026 (arbre de famille pour Sillage, propositions des invités)

- **`GET /sillage/arbre`** (jeton commun, contrat 1) : toutes les personnes de Treemich et leurs liens (parent, conjoint avec divorce, fratrie), tels que carnet les garde déjà en mémoire ; liens en double retirés. Dates seulement pour les personnes reliées à une fiche (choix du conseil du 27/11/2026 : rien de plus n'est lu dans Treemich). Pour la vue 3D de Sillage (constellation et hélice).
- **Case « Jamais montrée aux invités dans l'arbre de Sillage »** sur la fiche (bloc Liaisons, fiches reliées à Treemich) ; table `arbre_masques` (schéma 12).
- **`POST /sillage/propositions`** : une correction proposée par un invité depuis l'arbre de Sillage (date, nom, lien, personne manquante, avec un mot) devient un point d'« À traiter » (nouvelle tuile « Propositions d'invités »), signé des prénoms et des dates du séjour. Idempotent, 300 propositions en attente au plus.
- **Traitement** (arbitrage de Julien du 27/11/2026) : une date (naissance, décès, mariage d'un couple existant) ou un nom s'écrit dans Treemich après accord, valeur modifiable, relue juste après (un écart garde le point) ; une personne ou un lien ne s'écrit jamais : « C'est fait » après l'avoir créé à la main dans Treemich. Mode lecture seule respecté.
- Tests : `tests/test_36.py`, `test_36_propositions_d_invites` (écran). Jamais essayé sur la vraie installation.

## 3.5.1 — 23 novembre 2026 (listes déroulantes lisibles en sombre)

- **Listes déroulantes illisibles sur PC** (constaté par Julien dans Dîme, 23/11/2026) : la liste ouverte d'un `<select>` gardait un fond blanc tout en reprenant le texte crème de l'appli. `frontend/src/app.css` reprend le bloc du socle 0.12.2 (« Listes déroulantes (socle 0.12.2) ») : choix aux couleurs des menus, titres de groupe en gras, choix désactivés en gris.
- Jamais essayé sur la vraie installation.

## 3.5.0 — 23 novembre 2026 (alimentation vers Home Assistant, conjoint et couple dans Treemich, livre d'or)
- **Mariage et conjoint** (demande de Julien : « les mariages que je mets dans carnet ne se synchronisent pas avec Treemich ») : sous la date de mariage, la fiche propose de choisir le **conjoint** parmi les fiches du carnet. À l'écriture, « conjoint » est écrit sur les deux cartes iCloud s'il manque, puis, si les deux fiches sont reliées à Treemich, le **couple est créé dans Treemich** (relu juste après) et la date y part. carnet ne crée jamais de personne dans Treemich.
- **La raison d'un blocage est dite sur la fiche** (sous « Mariage ») et tout de suite après l'écriture : pas de conjoint dans l'arbre, conjoint non relié, date sans année, date différente déjà dans Treemich, fiche en relecture, accord éteint.
- **À traiter › Treemich : point « Conjoint manquant dans Treemich »** pour une fiche reliée avec une date de mariage complète et sans couple dans l'arbre ; bouton « Créer le couple dans Treemich » quand le conjoint choisi est relié, sinon ce qu'il faut faire dans Treemich.
- **Alimentation vers Home Assistant** (plan du 17/11/2026, étapes 3 et 4 ; choix du 23/11) : `/ha/aliments` (listes complètes, note d'hôte, statut, par identifiant maison ou par nom), `/ha/aliments/annuaire` (carte « Fiches invités »), `POST /ha/aliments/modifier` (ajouts et retraits ; retrait d'allergie ou d'intolérance seulement avec `confirme` ; une opération déjà reçue n'est pas appliquée deux fois). Paquet `homeassistant/carnet.yaml` 3.5 (copie par place, file d'attente, séjours) et cartes `aliments-invites-chambre-card` 2.0 (une zone par invité) et `aliments-invites-card` 5.0 (annuaire lu dans carnet), livrées à part.
- **Note d'hôte** dans fiche › Alimentation (500 caractères), envoyée à Home Assistant comme les plaisirs (jamais montrée aux invités).
- **Séjours envoyés par Home Assistant** : `PUT`/`DELETE /ha/evenements/{clé}` (jeton de Home Assistant, type « séjour » seulement), rangés comme les événements des autres applis (fiche « Séjours », frise du coffre Contacts).
- **Livre d'or : supprimer un mot** (fiche › Livre d'or, deux touchers) ; il disparaît de la fiche, de ce que lit Gazette et du coffre Contacts (la note d'événement dit « retiré »), et un renvoi de Home Assistant ne le fait pas revenir.
- Base : schéma 11 (colonne `alimentation.note`, table `alimentation_operations`), ajoutés au démarrage sans rien perdre.
- Tests : 309 (dont `tests/test_35.py` et `test_35_supprimer_un_mot_note_d_hote_et_conjoint`). **Jamais essayé sur la vraie installation**, en particulier la création d'un couple dans Treemich (forme de l'appel supposée) et le paquet Home Assistant.

## 3.4.0 — 22 novembre 2026 (arbre du coffre : points d'union)
- **Arbre d'une personne dans le coffre Contacts** (demande de Julien : « les enfants des 2 parents liés ensemble ») : un **point d'union** relie les deux parents, d'où partent la personne et ses frères et sœurs ; un autre relie la personne à son conjoint, d'où partent les enfants du couple (un point par conjoint).
- **Demi-frères, demi-sœurs, enfants d'une autre union** : carnet lit dans Treemich les parents de chaque enfant et de chaque frère ou sœur. Enfant des deux : depuis le point d'union ; d'un seul : depuis ce parent seul ; parents inconnus dans Treemich : sous le couple, comme avant.
- La liste des relations sous le schéma ne change pas. Les notes « Arbre » sont réécrites à la synchronisation suivante (nuit, ou Connexion › Coffre Contacts › Synchroniser).
- Choix de Julien : point d'union, en haut aussi, d'après Treemich, sans Conseil. Tests : 296 (rendu vérifié avec Mermaid 11 sur une famille inventée). **Jamais essayé sur la vraie installation.**

## 3.3.2 — 22 novembre 2026 (barre d'onglets collée en bas, index des lettres)
- **iPhone : barre d'onglets collée au bord bas**, sur toute la largeur, au lieu de la pilule flottante (demande de Julien, 22/11/2026, pour toutes les applis maison ; socle 0.12.1). Le rail des PC ne change pas.
- **Index des lettres** : il commençait trop haut et passait sur les filtres « Sans téléphone… ». Il commence maintenant sous l'en-tête et sous le haut de la liste, recalculé au défilement, et s'arrête au-dessus de la barre du bas. Les lettres se resserrent sur un petit écran.
- Tests d'écran iPhone : barre collée en bas, index entre les filtres et la barre.
- **Jamais essayé sur la vraie installation.**

## 3.3.1 — 20 novembre 2026 (socle 0.11.1)
- Copies communes du socle 0.11.1 : sur une fiche « Connexion », le titre devient « Pour le relier » quand le réglage se fait dans Réglages de l'appli (et non dans la stack).
- **Jamais essayé sur la vraie installation.**

## 3.3.0 — 20 novembre 2026 (fiches « Connexion » communes, contrat 3)
- **Fiches communes** (socle 0.11.0, contrat 3 ; décision de Julien du 20/11/2026, dossier « fiches Connexion ») : `app/maison.py`, `frontend/src/lib/services/FicheService.svelte` et `Services.svelte` recopiés du socle tels quels (empreintes contrôlées par les tests). Nouvelles routes `GET /api/maison/services` et `POST /api/maison/services/{id}/verifier` (session de carnet, ou `ANNEAU_CLE` pour la fiche « État » de l'Anneau ; `MAISON_JETON` ne les ouvre pas).
- **Huit fiches**, en tuiles à voyant (plus de 3 services) en tête de l'écran Connexion : iCloud, Immich, Treemich, Synology Contacts, Home Assistant, Kit d'urgence, Millésime, Coffre Contacts. Chacune dit ce que carnet y lit et y écrit (textes repris de l'écran d'avant), la variable qui la relie quand elle ne l'est pas, et l'âge du dernier essai.
- **« Vérifier » de la fiche est léger** : une lecture courte, rien d'écrit. iCloud et Synology : le carnet d'adresses est interrogé une fois (PROPFIND de profondeur 0, aucune carte lue) ; Immich : une personne demandée (clé essayée) et sa version ; Treemich : son adresse jointe **sans connexion** (Treemich limite les connexions) ; Kit : dossier monté et `/health` ; Millésime : son état relu ; Coffre Contacts : dossier monté et dossier `Personnes` présent. Home Assistant n'a pas d'essai : c'est lui qui vient lire carnet (la fiche reste « Relié »). Au plus un essai par service toutes les 30 s.
- **Le geste qui écrit est sur la fiche** (seul bouton plein) et passe par la route existante `POST /api/connexion/{clé}/synchroniser` : **Synchroniser** (iCloud, Immich, Treemich, Coffre Contacts), **Copier maintenant** (Synology Contacts), **Envoyer au kit**. Un geste réussi sert d'essai à la fiche. Refusé en lecture seule, comme avant.
- **L'ancien écran devient « Outils »**, sous les fiches : son « Vérifier » (relire et comparer fiche par fiche, sans rien écrire) s'appelle désormais **Comparer** ; interrupteurs de nuit, différences dans À traiter, état de Millésime, « Relire quand même », « Forcer la copie », Sauvegardes, Import, LinkedIn, Telegram, Facebook, Instagram et Attentes n'ont pas changé. Les boutons Synchroniser / Copier maintenant / Envoyer au kit y sont remplacés par un renvoi vers la fiche.
- LinkedIn et Telegram (imports à la main, avec un code ou une autorisation à chaque fois) ne sont pas des fiches : ils restent dans les Outils, comme Facebook, Instagram, Import, Sauvegardes et Attentes.
- `ANNEAU_CLE` ajoutée (facultative) dans `docker-compose.yml` et `.env.example` ; vide, l'Anneau ne lit pas les fiches.
- Interface : jetons des fichiers communs (`card`, `border`, `muted-foreground`, `primary`, `destructive`, `input`…) en alias des couleurs de carnet dans `app.css`, classe `.etiquette`, alias `$lib` dans `vite.config.js`.
- **À retirer à la version suivante** : dans `GET /api/connexion` (qui reste pour les Outils), la partie « services » qui fait doublon avec les fiches : `voyant` et `message` de chaque ligne ; dans `GET /api/etat`, les clés `services` et `sante` ne sont plus lues que par Réglages (heure de la nuit) : à réduire alors à ce qui sert.
- Tests : `tests/test_fiches_connexion.py` (forme du contrat 3, accès session ou `ANNEAU_CLE`, Vérifier d'un service pas relié, empreintes, gestes et essais sans écriture, geste réussi noté) ; `test_sante_taches.py` passe à `VERSION_SOCLE == "0.11.0"` ; tests d'écran adaptés (Outils, Comparer) et `test_33_fiches_connexion_communes`.
- **Jamais essayé sur la vraie installation.**

## 3.2.0 — 19 novembre 2026 (visualisations du coffre Contacts : étiquettes, arbre et frise Mermaid)
- **Étiquettes dans l'en-tête des notes** (choix de Julien du 19/11/2026 : Graphview + Mermaid) : `tags` vaut `contact`, `fiche` ou `evenement` selon la sorte de note, pour que le graphe de Graphview colore la note Contact, ses fiches liées et les notes d'événement de trois couleurs. Les étiquettes ajoutées à la main sont gardées (toutes les formes : `tags: a`, `tags: [a, b]`, liste en tirets), après celle de carnet. Au premier passage, toutes les notes du coffre sont réécrites une fois (en-tête seulement).
- **Arbre en schéma** : la fiche liée « Arbre » commence par un bloc ```mermaid : la personne (en couleur), ses parents au-dessus, sa fratrie, son conjoint, ses enfants ; la liste des liens reste dessous.
- **Frise** : la note Contact a une section « Frise » (bloc ```mermaid `timeline`) avec ses séjours, soirées Eurovision et numéros des journaux, année par année (8 au plus par année, puis « et N autres »), seulement s'il y en a.
- Couleurs du coffre dans chaque bloc (cases brunes, texte crème, la personne en terre cuite), lisibles que le cadre soit sombre ou clair. Les blocs sont dessinés par le plug officiel Mermaid de SilverBullet (qui télécharge la bibliothèque Mermaid sur jsDelivr ; les données restent chez toi). Essayé dans SilverBullet 2.12.1 avec les plugs Mermaid et Graphview sur la machine de Claude (personnes inventées) : arbre et frise dessinés, graphe local coloré par étiquette ; jamais sur la vraie installation.

## 3.1.0 — 19 novembre 2026 (dossier complet d'une personne, adresse commune des événements, fiche en tuiles)
- **Adresse commune des événements** (décision de Julien du 19/11/2026, dossier « coffre Contacts » v2) : `PUT /evenements/{appli}/{cle}` et `DELETE` (jeton commun `MAISON_JETON`). Corps : type (`sejour`, `gazette`, `recidive`, `douze_points`, `livre_or`, `autre`), date, titre, résumé, lien vers la page de l'appli, personnes `[{personne_id | immich_id | nom, role, donnees}]`. Une personne est reconnue par son identifiant maison (fusions suivies), sinon par sa personne d'Immich, sinon par un nom porté par une seule fiche ; sinon elle est gardée sans fiche et apparaît dans **À traiter › Événements à rattacher** (envoi partiel accepté, rien n'est créé ni deviné). Un rattachement fait à la main reste quand l'appli renvoie l'événement.
- **Compteurs par personne** : `PUT /compteurs/{appli}/{nom}` (jeton commun), ex. `gazette/photos_scandale` ; `complet: true` remet à zéro les personnes absentes de la liste.
- Base : schéma 10, tables `evenements`, `evenements_personnes`, `compteurs` ; une base existante, chiffrée ou non, est complétée sans rien perdre.
- **`/ha/personnes` donne aussi `personne_id` et `immich_id`** : la carte de réservation de Home Assistant les écrit dans la description de l'événement du calendrier, pour que Gazette et carnet relient le séjour sans passer par le nom.
- **Numéros parus** : le lien vers la page du numéro dans Gazette (`lien`) est gardé.
- **Coffre Contacts — dossier complet** : la note Contact garde les informations iCloud, la famille, le **statut** des allergies et la liste de ses fiches ; à côté, une **fiche liée par sujet**, seulement s'il y a du contenu : Allergies (le détail), Pépites, Récidives, Gazette (avec le nombre de photos scandale), Livre d'or, Douze points (note et classement de chaque soirée), Séjours, Sillage (étapes du chemin de vie, nom et année), Arbre (relations de Treemich). Notes d'événement dans `Événements/Récidives`, `Gazette`, `Livre d'or`, `Douze points`, `Séjours`, avec le lien « Ouvrir dans … ».
- **Rangement unique des notes de la 3.0** : « Pour les journaux » → « Pépites », « Journaux parus » → « Récidives », `Événements/La Récidive` et `La Gazette` → `Récidives` et `Gazette` ; zones « Mes notes » gardées.
- Sillage lu au plus une fois par jour et par personne (`/externe/personnes/{immich_id}/etapes`, jeton commun, adresse par l'annuaire de l'Anneau) ; injoignable : la fiche liée n'est pas touchée. Arbre : sans relations de Treemich en mémoire, pas touchée non plus.
- **Copie des notes du coffre avant l'écriture de nuit** (`<state>/copies-coffre/AAAA-MM-JJ.tar.gz`, 7 jours gardés) ; chaque note est relue juste avant d'être écrite.
- **Remarques des soirées Eurovision** : la fiche complète lue par Gazette (`/gazette/personnes/{id}/fiche`) porte `eurovision` (3 dernières soirées de Douze points avec remarques : pays, points de 12 à 0, note, commentaire), pour les brèves de La Récidive ; la note de la soirée dans le coffre les cite.
- **Fiche en tuiles** (maquette A choisie par Julien) : en-tête comme la fiche de l'iPhone (photo ronde avec l'anneau de complétude, nom, badges allergie et intolérance), boutons Appeler, Message, Courriel, puis six grosses tuiles — Alimentation, Pépites, Livre d'or, Gazette (photos scandale, numéros parus, séjours et soirées), Famille, Photos — dont le contenu s'affiche dessous. Toucher la photo ouvre la tuile Photos (choix de la photo du contact et de l'affiche).

## 3.0.1 — 18 novembre 2026 (accueil et réglages de SilverBullet hors du coffre)
- carnet n'écrit plus `Accueil.md` ni `CONFIG.md` dans le coffre Contacts : le coffre ne contient que les notes des personnes et des événements (informations confidentielles, dans le dossier partagé chiffré). L'accueil et les réglages de SilverBullet vivent dans son dossier docker, avec ses sessions (choix de Julien du 18/11/2026).

## 3.0.0 — 18 novembre 2026 (coffre Contacts : nouvelle forme pour SilverBullet)
- **Le coffre Contacts se lit dans SilverBullet** (décision du 18/11/2026 : SilverBullet remplace Obsidian ; coffre Contacts en lecture seule côté carnet, livraison 2). carnet écrit toujours à sens unique ; rien de ce que Julien écrit dans les notes n'est relu.
- **Une note Contact par personne dans son dossier** : `Personnes/<Nom>/<Nom>.md` (fiche, famille et proches avec liens, alimentation en détail, notes iCloud, liens). En-tête : `type: contact`, `allergies` (`inconnu`, `aucune`, `a_connaitre`) en plus des clés de la 2.28, pour les requêtes de SilverBullet.
- **Notes d'index par type**, à côté de la note Contact, seulement s'il y a quelque chose : « Pour les journaux » (la fiche complète : rubriques, pépites, sujets interdits), « Journaux parus », « Livre d'or ». La note Contact y renvoie (« Dans le coffre »).
- **Notes d'événement partagées** dans `Événements/<type>/<date> — <titre>.md` : un numéro de La Récidive ou de La Gazette (toutes les personnes du numéro, photos et textes imprimés de chacune), les mots d'un séjour dans le livre d'or (par chambre ; signataires non rattachés nommés à part). Retrouvées par `evenement_id`, même déplacées.
- **Rangement unique des notes 2.28** : `Personnes/<Nom>.md` est déplacée dans `Personnes/<Nom>/<Nom>.md`, zone « Mes notes » gardée. **Changement de nom** : le dossier et ses notes sont renommés (seulement à leur place d'origine et si le nouveau nom est libre). Une note rangée ailleurs par Julien n'est jamais déplacée.
- **Jamais de point dans un nom de fichier** (SilverBullet n'ouvre pas une note dont le nom contient un point) : « J. Dupont » → « J Dupont » ; le vrai nom reste dans `nom`.
- **Pages de SilverBullet posées une seule fois** à la racine du coffre (jamais réécrites) : `Accueil.md` (anniversaires du mois, allergies à connaître, derniers événements, par requêtes) et `CONFIG.md` (habillage « Répertoire chaud », mode sombre forcé). Elles contiennent du code exécuté par SilverBullet dans le navigateur (blocs `space-lua`, `space-style`, requêtes).
- Le bilan de synchronisation compte aussi les notes rangées, renommées, les index et les événements créés.

## 2.33.0 — 18 novembre 2026 (fiche complète pour les journaux)
- **« Fiche complète » d'une personne pour la Gazette et La Récidive** : le texte libre « Pour les journaux » devient une liste de **pépites** (un détail court, 200 caractères au plus) rangées dans des rubriques (vie et entourage, goûts et passions, caractère et manies, histoires, pour les journaux, à trier) et une section à part **« Sujets interdits »**. Les rubriques sont dans `app/rubriques_journaux.json`, recopié à l'identique dans Gazette.
- Base : schéma 9, table `journaux_pepites` (id, personne, rubrique, texte, interdit, source, parue_le, le, par) ; une base existante, chiffrée ou non, est complétée sans rien perdre.
- **Ancien texte libre versé une seule fois** à la première lecture de la fiche : chaque ligne (ou phrase si la ligne est longue) devient une pépite « À trier » (source carnet). La colonne reste en base mais n'est plus affichée ni écrite ; une ancienne Gazette qui écrit encore le texte ajoute des pépites « À trier ».
- **Écriture pépite par pépite** (ajouter, modifier, déplacer, effacer), avec le `le` lu : refus 409 si la pépite a changé entre-temps (écriture depuis l'autre appli), 404 si elle a été effacée. Une pépite identique dans la même rubrique n'entre pas deux fois.
- Routes carnet (session) : `GET /api/contacts/{uid}/fiche-journaux`, `POST …/fiche-journaux/pepites`, `PUT` et `DELETE …/pepites/{id}` (corps avec `le`). Routes Gazette (jeton commun) : `GET /gazette/personnes/{personne_id}/fiche`, `POST`, `PUT`, `DELETE /gazette/personnes/{personne_id}/fiche/pepites[/{id}]`, `POST /gazette/personnes/{personne_id}/fiche/parues` ({ids, date} : `parue_le` posé à l'approbation d'un numéro). La réponse donne aussi la jauge, `connu` (métier, conjoint, enfants, animaux, alimentation, identifiant Immich lu dans la fiche carnet) et des suggestions à valider (carnet, anciens numéros de La Récidive) : rien n'est recopié sans « Ajouter ».
- Ligne « vrac » : sans rubrique (ou rubrique `vrac`), la pépite est rangée par mots-clés (sans IA), « À trier » sinon ; modifiable juste après.
- Écran de la fiche : l'encart « Pour les journaux » montre la fiche complète — familles et rubriques repliables, suggestions à toucher, propositions grisées « Ajouter », jauge en nombre de pépites (5 « de quoi rire », 15 « bien fournie », 30 « inépuisable »), sujets interdits masqués (« Afficher »). Lisible sur iPhone, mode sombre.
- Coffre « Contacts » : la section « Pour les journaux (Gazette) » devient la fiche complète (rubriques, pépites, « Sujets interdits »).

## 2.32.0 — 18 novembre 2026 (santé des tâches de fond)
- **Tâches suivies dans `/health`** (module commun `maison.py` du socle 0.9.1) : `/health` garde `ok` et `version`, et ajoute `version_socle`, `taches` et `copie_base`. Les messages d'erreur des tâches n'y paraissent qu'avec le jeton commun `MAISON_JETON` ou une session.
  - `nuit` : tâche régulière de 24 h (86400 s) ; chaque essai de la nuit (y compris les nouveaux essais toutes les 10 minutes) est un tour ; une nuit dont le bilan porte une erreur compte comme ratée. Nuit désactivée dans Réglages : la tâche devient « à la demande » (pas d'alerte sans raison). La nuit lancée à la main compte aussi.
  - À la demande (jamais d'orange dans l'Anneau) : `analyse`, `liens`, `photos`, `synchro`, `relecture`, `synology` (opérations lancées depuis l'écran) et `import` (fichier Facebook, Instagram, LinkedIn, vcf).
- **Copie cohérente de la base chaque nuit à 01:00, heure de Paris** (`copie-des-bases`, 24 h) : `carnet2.db` copiée par l'API de sauvegarde de SQLite et vérifiée vers `/state/copies/carnet2-derniere.db` (écrasée chaque nuit ; Hyper Backup tient l'historique). Une base chiffrée par `CARNET_DB_KEY` (SQLCipher) est copiée avec la même clé (socle 0.9.1, ouverture passée par carnet) : la copie reste chiffrée et ne s'ouvre qu'avec `base.connecter(chemin, cle)`.
- Rien d'autre ne change : les erreurs sont traitées comme avant.

## 2.31.6 — 18 novembre 2026 (constats moyens de l'audit)
- **M12** : les dates de mariage et de décès partent vers Treemich une par une ; chacune est relue tout de suite, et carnet s'arrête (interrupteur coupé) dès la première que Treemich ne garde pas ; 20 dates au plus par passage, le reste attend le suivant.
- **M13** : déposer un logo et importer un fichier (Facebook, Instagram, LinkedIn, vcf) se font dans un fil à part : le reste de l'appli continue de répondre pendant le téléchargement, le décodage de l'image ou l'écriture en base.
- **M14** : `/status` lu sans session ni jeton de Home Assistant garde tous ses champs, mais remplace le texte des erreurs d'iCloud, de Synology et de la tâche en cours par « Erreur : le détail est dans carnet. » ; avec le jeton de Home Assistant ou une session, rien ne change. Le jeton de Home Assistant était déjà comparé en temps constant (2.31.1).
- **M15** : une image déposée ou trouvée sur le site d'une société est refusée au-delà de 25 millions de pixels, avant d'être décodée (« Image trop grande… Réduis-la avant de la déposer. »).
- Paquet Home Assistant : `/status` est lu avec le jeton (`carnet_ha_auth`, déjà dans secrets.yaml), pour que les notifications gardent le détail des erreurs.
- `maison.py` du socle 0.8.2 (réglages secrets reconnus par mots, champ `ecartes` dans la sauvegarde).

## 2.31.5 — 18 novembre 2026 (gender-guesser retiré)
- **Plus de genre proposé d'après le prénom** (décision du 18/11/2026, Q5 de l'audit) : la dépendance `gender-guesser` (GPLv3, dépôt public) est retirée avec `app/prenoms.py` ; la question « femme ou homme ? » d'À traiter reste, à répondre à la main ; le lot « Enregistrer les genres proposés » et l'action `proposer` disparaissent. Les genres déjà enregistrés ne bougent pas.

## 2.31.4 — 18 novembre 2026 (cookies Secure)
- **Cookies `Secure` en https** (audit du 17/11/2026, même correctif dans toutes les applis maison) : ouverte en https (directement, derrière Tailscale Serve qui le dit par `X-Forwarded-Proto`, ou d'après l'origine de la page), l'appli pose ses cookies de session avec l'attribut `Secure` : ils ne partent jamais en clair. En http (adresse locale), rien ne change.
- `entrypoint.sh` refuse de lancer l'appli en root quand `/data` appartient à root (dossier créé par Docker) et dit le remède ; dépannage seulement : `MAISON_ROOT_ACCEPTE=oui`.

## 2.31.3 — 18 novembre 2026 (révocation du cookie commun)
- **« Se déconnecter » dans l'Anneau ferme vraiment la connexion commune** (audit du 17/11/2026, même correctif dans toutes les applis maison) : le cookie commun `maison_session` porte maintenant la génération tenue par l'Anneau (« génération.expiration.signature ») ; « Se déconnecter » l'augmente, et chaque appli la lit dans l'annuaire de l'Anneau (`/externe/services`, au plus une minute de retard) : un cookie commun d'avant la déconnexion ne vaut plus nulle part. Si l'Anneau ne répond pas, le cookie reste accepté comme avant (rien ne se bloque). **Toutes les applis doivent être à jour ensemble** ; une seule reconnexion est demandée après la mise à jour.
- Module commun `maison.py` (socle 0.8.0) : `generation_commune()`, `definir_generation_commune()` ; l'annuaire lit aussi `generation_commune` (une ancienne réponse de l'Anneau, liste seule, reste lue).

## 2.31.2 — 17 novembre 2026 (corrections de l'audit, suite)
- Nuit : une lecture d'iCloud en échec (panne passagère à 03:00) est réessayée toutes les 10 minutes pendant 3 heures, comme quand carnet est occupé ; avant, la copie Synology, le kit et le coffre sautaient jusqu'au lendemain.
- La copie en clair d'avant le chiffrement (`carnet2.db.clair-*`) est effacée chaque nuit une fois ses 14 jours passés, et plus seulement au redémarrage du conteneur.

## 2.31.1 — 17 novembre 2026 (connexion plus sûre)
- **Connexion plus sûre** (audit du 17/11/2026, même correctif dans toutes les applis maison) :
  - un cookie portant un caractère non ASCII donnait une erreur 500 sur toute l'API ; il est maintenant simplement refusé ;
  - les clés qui signent les cookies (celui de l'appli et le cookie commun `maison_session` posé par l'Anneau) sont tirées du mot de passe par PBKDF2 : un cookie capté sur le réseau local ne permet plus de chercher le mot de passe à grande vitesse. **Toutes les applis doivent être à jour ensemble** ; une seule reconnexion est demandée après la mise à jour ;
  - des essais de mot de passe lancés en parallèle ne contournent plus le délai : au-delà de 30 essais en 5 minutes, tout est refusé sans comparer.
- Module commun `maison.py` (socle 0.7.0) : l'annuaire de l'Anneau est relu 30 s après un échec (avant : 10 min sans adresses après un redémarrage de la stack) ; un réglage `nan` ou infini est refusé ; un `reglages.json` abîmé est mis de côté (`.corrompu`) au lieu d'être écrasé.
- Le jeton de Home Assistant (`/ha/`) est comparé en temps constant.

## 2.31.0 — 17 novembre 2026
- **Livre d'or** (fiche › Pour les journaux) : les mots que les invités laissent dans le livre d'or de leur chambre (carte de Home Assistant) arrivent sur leur fiche. Home Assistant envoie chaque signature à `POST /ha/livre-or` (jeton Home Assistant), avec le ou les signataires choisis sur la carte ; l'existant peut être renvoyé une fois (script `livre_dor_renvoyer_carnet`). Chaque signataire reconnu par son nom reçoit le mot ; un nom inconnu ou porté par plusieurs fiches attend sous « Mots non rattachés », à rattacher depuis la bonne fiche (« C'est cette personne »). Un mot renvoyé n'entre pas deux fois. Jamais dans iCloud.
- **Gazette** : `GET /gazette/personnes` donne `livre_or` (les 10 derniers mots) pour les rumeurs, le courrier des lecteurs et le droit de réponse de La Récidive (Gazette 0.19).
- **Coffre « Contacts »** : section « Livre d'or ». Schéma 8 (table `livre_or`).
## 2.30.0 — 17 novembre 2026
- **« Journaux parus »** (fiche › Pour les journaux) : chaque numéro de La Récidive approuvé dans Gazette (0.16) est rangé sur la fiche — date du séjour, N°, gros titre, événement du séjour, indices, descriptions des photos écrites pour l'IA, textes imprimés. Choix de Julien du 17/11 : tout centraliser sur la fiche contact. Un numéro réapprouvé remplace le précédent. Jamais dans iCloud, Synology Contacts ou le kit.
- **Gazette** : `PUT /gazette/personnes/{personne_id}/parus/{cle}` (jeton commun, clé « recidive-AAAA-MM-JJ ») ; `GET /gazette/personnes` donne `parus` (les 10 derniers numéros).
- **Coffre « Contacts »** : section « Journaux parus (Gazette) » dans le bloc écrit par carnet.
- Schéma 7 (table `journaux_parus`) : la 2.29 rouvre la base sans rien perdre.

## 2.29.0 — 17 novembre 2026
- **« Pour les journaux »** (fiche › Pour les journaux) : ce qu'on sait d'une personne (passions, manies, petites histoires), pour les rumeurs loufoques de La Récidive (Gazette 0.10). Rangé par identifiant maison dans la base de carnet seulement, jamais dans iCloud, Synology Contacts ou le kit ; le journal de carnet ne porte jamais le texte. Permis en lecture seule.
- **Gazette** : `GET /gazette/personnes` donne `journaux` ; nouvelle adresse `PUT /gazette/personnes/{personne_id}/journaux` (jeton commun) pour que Gazette garde ici ce que Julien a écrit dans l'édition.
- **Coffre « Contacts »** : section « Pour les journaux (Gazette) » dans le bloc écrit par carnet.
- Schéma 6 (table `journaux`) : la 2.28 rouvre la base sans rien perdre.

## 2.28.0 — 17 novembre 2026
- **Identifiant maison stable.** Chaque fiche reçoit un identifiant propre à carnet (`personne_id`, « p- » + 10 caractères), créé une fois et jamais réutilisé. L'UID iCloud n'en est plus qu'un attribut. Une fiche supprimée garde son identifiant (et son alimentation) ; « Annuler » le remet ; une carte recréée peut le reprendre (`POST /api/personnes/{id}/rattacher`). Une fusion garde l'identifiant de la fiche gardée ; celui de la fiche absorbée pointe vers lui. `personne_id` est ajouté à `/ha/contacts`, `/ha/invite`, `/sillage/personnes`, `/gazette/personnes`, `/douze-points/personnes` (rien d'autre ne change dans ces réponses).
- **Alimentation** (fiche › Alimentation) : allergies, intolérances, « aucune allergie ni intolérance connue », vérifiée le, aliments non aimés, plaisirs coupables. Dans la base de carnet seulement : jamais écrite dans iCloud, Synology Contacts ou le kit. Le journal ne porte jamais son contenu.
- **Home Assistant** : `/ha/invite` donne aussi `allergies` (statut : `inconnu`, `aucune`, `a_connaitre`) et `allergies_verifiees_le` ; nouvelle adresse `/ha/allergies?personne_id=` (ou `?nom=`), statut et date seulement, jamais la liste. Absence d'information = « inconnu », jamais « rien à signaler ».
- **Coffre Obsidian « Contacts »** (volume `/contacts`) : une note par personne dans `Personnes/`, avec un bloc écrit par carnet (fiche, famille et proches reliés par `[[…]]`, alimentation, notes iCloud, liens, identifiants) et une zone « Mes notes » jamais touchée. Les clés ajoutées à la main dans l'en-tête sont gardées ; une note déplacée ou renommée est retrouvée par son `personne_id` ; aucune note n'est renommée, déplacée ni supprimée ; une note sans bloc carnet est laissée telle quelle ; une fiche retirée donne `carnet: retirée`. Garde-fou : rien n'est écrit sans le dossier `Personnes/`. Chaque nuit (interrupteur Connexion › Coffre Contacts, sauvegardé avec les réglages) et à la demande.
- **Base chiffrée** (SQLCipher 4, `CARNET_DB_KEY`) : une base en clair est chiffrée au démarrage après vérification ; la copie en clair est gardée 14 jours pour revenir à la 2.27, puis effacée. Base chiffrée sans clé ou mauvaise clé : carnet ne démarre pas. Les sondes lisent aussi une copie chiffrée.
- Stack : `CARNET_DB_KEY`, volume `/contacts`, `/state` et `/contacts` montés avec `create_host_path: false` (dossiers partagés chiffrés).
- Tests : 18 nouveaux (identifiant, fusion, suppression, rattachement, alimentation, Home Assistant, chiffrement, coffre) ; 165 du serveur et 75 de l'interface au vert.
## 2.27.0 — 17 novembre 2026
- **Genre pour Gazette.** `GET /gazette/personnes` donne aussi `genre` (« femme », « homme », « autre », vide si inconnu), le genre choisi dans carnet ou repris de Treemich. Gazette 0.9.0 s'en sert pour accorder le titre de son journal à scandale (« Elle est revenue » / « Il est revenu »). Elle donne aussi `immich_id` (la personne d'Immich liée à la fiche, vide sinon), pour que Gazette cherche les photos de l'invité entre deux séjours. Rien d'autre ne change ; toujours ouvert seulement par `MAISON_JETON`.
- Tests : `genre` vide sans genre, suit un genre défini ; `immich_id` d'une fiche liée.

## 2.26.0 — 16 novembre 2026
- **Réglages dans l'appli.** L'heure de la nuit (ou nuit désactivée), les émojis → groupes, le nom du carnet d'adresses de Synology Contacts et la vérification de son certificat se changent dans Réglages › « Réglages d'usage », plus dans la stack. Ils sont gardés dans `/state/reglages.json`. Une nouvelle heure de nuit prend effet tout de suite, sans redémarrer.
  - Au premier démarrage de la 2.26, chaque réglage reprend son ancienne variable si elle est encore dans la stack (`CARNET_VEILLE_HEURE`, `CARNET_EMOJI_GROUPES`, `CARNET_SYNOLOGY_CARNET`, `CARNET_SYNOLOGY_VERIFIER_TLS`), avec une ligne au journal ; ensuite la variable n'est plus jamais lue.
  - Une valeur de mauvais type ou une heure impossible est refusée avec un message clair, rien n'est changé.
- **Sauvegarde pour l'Anneau.** Nouvelle adresse `/externe/sauvegarde`, ouverte seulement par le jeton commun `MAISON_JETON` (fermée s'il est vide) : les réglages d'usage et les interrupteurs « la nuit » de chaque service, la version de carnet, rien d'autre (ni variable, ni chemin, ni secret).
- **Restaurer les réglages.** Dans Réglages : choisir une date parmi les sauvegardes de l'Anneau, voir ce qui changerait (avant → sauvegardé), confirmer. Seuls les réglages changent, une ligne au journal ; permis même en lecture seule. Anneau injoignable : un message, rien d'autre.
- **Anciens noms retirés.** carnet ne lit plus :
  - `CARNET_PASSWORD` : seulement `MAISON_PASSWORD`, 12 caractères au moins, sinon carnet ne démarre pas ;
  - `CARNET_JETON_SILLAGE`, `CARNET_JETON_GAZETTE`, `CARNET_JETON_DOUZE_POINTS` : `/sillage/`, `/gazette/` et `/douze-points/` ne s'ouvrent plus qu'avec `MAISON_JETON` ;
  - `CARNET_MILLESIME_JETON` et `KIT_API_TOKEN` : carnet envoie `MAISON_JETON` à Millésime et au kit d'urgence (kit 2.4.0) ;
  - `CARNET_SILLAGE_URL` : le lien « Sillage » de la fiche vient seulement de l'annuaire de l'Anneau.
- `CARNET_LECTURE_SEULE` reste (forçage de carnet seul), comme `CARNET_HA_TOKEN` (Home Assistant).
- Tests : 147 du serveur (réglages, reprise une seule fois, mauvais types, nuit réveillée, sauvegarde, restauration, anciens jetons refusés) et l'écran Réglages sur PC et iPhone.
## 2.25.0 — 16 novembre 2026
- **Variables communes de la maison** (module `app/maison.py` du socle 0.5.0, copié tel quel) :
  - mot de passe : `MAISON_PASSWORD`, repli sur `CARNET_PASSWORD` ;
  - lecture seule : `MAISON_LECTURE_SEULE` pour toute la maison ; `CARNET_LECTURE_SEULE`, si elle dit oui ou non, l'emporte ;
  - jeton commun `MAISON_JETON` (et `MAISON_JETON_ANCIEN` pendant un changement) accepté sur `/sillage/`, `/gazette/` et `/douze-points/`, en plus des jetons propres actuels ; `/ha/` garde son jeton de Home Assistant ;
  - jetons envoyés au kit d'urgence et à Millésime : l'ancien jeton de la paire tant qu'il est dans la stack, puis `MAISON_JETON` ;
  - lien « Sillage » de la fiche : adresse lue dans l'Anneau (`/externe/services`, Anneau 0.7.0 ; adresse privée quand carnet est ouvert par Tailscale), repli sur `CARNET_SILLAGE_URL`.
- Rien ne change tant que la stack n'a pas les nouvelles variables : chaque ancien nom reste lu.
- Tests : jeton commun sur les trois portes (pas sur `/ha/`), variables communes et replis, copie du module non retouchée.

## 2.24.2 — 15 novembre 2026
- **Genre synchronisé avec Treemich.**
  - Les genres validés par lot (« Enregistrer les genres proposés ») partent **tout de suite** dans Treemich pour les personnes reliées dont l'arbre ne connaît pas le genre (avant : à la nuit suivante). La nuit et « Synchroniser » rattrapent ce qui a échoué. Rien n'est écrasé dans l'arbre.
  - **« Autre »** s'écrit aussi dans l'arbre (`OTHER`), et un « Autre » de l'arbre est repris dans carnet.
  - **Désaccord** : quand le genre choisi dans carnet n'est pas celui de l'arbre, un point « Genre différent dans Treemich » arrive dans À traiter › Liens. « Garder … (carnet) » l'écrit dans l'arbre (seul cas où carnet y écrase un genre), « Prendre … (Treemich) » remplace le choix fait dans carnet, « Laisser comme ça » ne repose plus la question.
- Tests : 140 du serveur.

## 2.24.1 — 15 novembre 2026
- **Sillage reçoit la date de décès.** L'adresse `/sillage/personnes` donne maintenant, pour chaque fiche liée à Immich, la date de décès que carnet connaît (`deces` : carte iCloud, Treemich ou saisie dans carnet ; vide sinon). Sillage 0.14 y arrête le chemin de la personne. Rien d'autre ne change ; lecture seule, comme avant.
- Tests : 137 du serveur.

## 2.24.0 — 15 novembre 2026
Tous les champs de la fiche de contact de l'iPhone, d'après la sonde 2.22.4 passée sur une vraie carte (iOS 27). Le numéro 2.23 reste réservé au dossier Paperless.
- **Champs de nom** : titre, second prénom, suffixe, nom de naissance, prénom / second prénom / nom de famille / société phonétiques, prononciation du prénom et du nom. Le nom affiché reste « Prénom NOM » partout (carnet, Immich, Treemich, Home Assistant). Le second prénom a maintenant son champ : il n'est plus collé au prénom.
- **Libellés corrigés** : ce que carnet appelait « Prononciation du prénom / du nom » depuis la 2.8 est en réalité le prénom et le nom *phonétiques* de l'iPhone ; ils portent maintenant ce nom, et la vraie « prononciation » de l'iPhone a ses deux champs.
- **Dates libres** : toute date de la fiche avec son libellé (celui d'Apple ou un libellé écrit à la main, « Diplôme »), en plus de Fête, Mariage et Décès.
- **Messageries instantanées** : Skype, MSN, GoogleTalk, Facebook, AIM, Yahoo, ICQ, Jabber, écrites comme le fait l'iPhone.
- **Types gardés** : numéros « école », Apple Watch, fax domicile, fax travail, pager (ils devenaient « autre ») ; courriels et adresses « école », « autre » ou à libellé écrit à la main ; URL domicile, travail, école ; profils Flickr, Myspace, Sina Weibo ; noms associés fils, fille, mari, épouse (ils devenaient « enfant » et « autre »). Ces numéros particuliers ne sont touchés par aucune règle de groupe et ne comptent pas comme « second portable ».
- **Sonnerie et son SMS** : montrés sur la fiche, en lecture seule (ils se règlent sur l'iPhone).
- **Éditeur comme l'iPhone** : les champs courants sont toujours là ; les autres s'ajoutent par « Ajouter un champ » et restent visibles dès qu'ils sont remplis, dans l'ordre de l'iPhone.
- **Rien n'est perdu à l'écriture** : comme avant, seules les lignes du champ modifié sont réécrites ; le reste de la carte iCloud reste tel que l'iPhone l'a écrit.
- Au premier démarrage, les cartes déjà lues sont relues une fois avec la nouvelle lecture, sans rien signaler ni écrire dans iCloud.
- **Ce que carnet ne fait pas** : les pronoms (iCloud les donne chiffrés par Apple : ni lus ni écrits, gardés tels quels) ; le code de validation (absent de la carte) ; QQ et Gadu-Gadu (gardés dans la carte, pas montrés) ; le libellé « iPhone » d'un numéro (reste « mobile ») ; un libellé écrit à la main sur un numéro (comme avant) ; créer dans carnet un nouveau libellé libre pour un courriel ou une adresse (ceux de l'iPhone sont gardés).
- Jamais essayé sur la vraie installation. À regarder au premier essai : la copie vers Synology Contacts avec les nouveaux champs.
- Tests : 209 réussis (serveur et écrans PC et iPhone).

## 2.22.4 — 15 novembre 2026
- **Sonde des champs de la fiche iPhone** (`python -m app.sonde_champs "Essai Champs"`), avant d'ajouter à carnet tous les champs de l'iPhone. Lecture seule, sur une copie de la base : iCloud n'est pas contacté. Elle liste les propriétés des cartes (noms, paramètres, nombre de cartes, sans aucune valeur ni nom) et montre en entier la seule fiche d'essai demandée, sans sa photo. Rapport dans le dossier de données (`rapport-sonde-champs.md`). Aucun changement dans l'appli elle-même.

## 2.22.3 — 15 novembre 2026
- **Le genre pour tous les contacts.** Toute fiche qui a un prénom ou un nom et pas encore de genre a sa question « Femme ou homme ? » (une entreprise seule n'en a pas). Elles sont dans une tuile à part d'À traiter, « Genre à préciser », qui ne compte pas dans le chiffre de l'onglet ; la tuile des liens s'appelle « Liens à corriger ». La question n'est pas répétée en tête de fiche : le champ Genre y est déjà.
- **Genre proposé d'après le prénom, validé par lot.** Chaque question dit le genre que le prénom laisse supposer, quand il est sans ambiguïté (Camille, Dominique, Claude, Stéphane… n'ont pas de proposition). « Enregistrer les genres proposés » les enregistre tous d'un coup, après annonce ; rien n'est enregistré sans cette validation. Le lot n'écrit ni dans iCloud ni dans Treemich : l'arbre reçoit les genres qui lui manquent à « Synchroniser » ou la nuit.
- Nouvelle dépendance : `gender-guesser` 0.4.0 (liste de prénoms par pays ; licence GPLv3, données sous GNU FDL), installée à côté de carnet, rien n'en est copié dans le dépôt. Sans elle, carnet ne propose rien et le reste marche.
- Les listes d'À traiter s'affichent par tranches de 30 (« Afficher la suite »).
- Tests : 202 réussis (serveur et écrans PC et iPhone).

## 2.22.2 — 15 novembre 2026
- **« Femme ou homme ? » : trois boutons de couleur.** Dans À traiter › Liens et genre, chaque question porte Femme en rose, Homme en bleu et Autre en violet, puis Ignorer. Les mêmes couleurs marquent le genre choisi sur la fiche.

## 2.22.1 — 15 novembre 2026
- **Douze points lit les prénoms et les noms.** Nouvelle adresse `/douze-points/personnes`, ouverte par son propre jeton (`CARNET_JETON_DOUZE_POINTS` ; dans la stack : `DOUZE_POINTS_CARNET_JETON`, la même valeur des deux côtés) ; vide : adresse fermée. Elle ne donne que le prénom et le nom des fiches (ni date, ni téléphone, ni groupe), sans les fiches d'entreprise ni les personnes décédées. Sert à choisir les invités d'une soirée en tapant leur nom. carnet n'écrit rien. Jamais essayée sur la vraie installation.

## 2.22.0 — 15 novembre 2026
- **Une sœur n'est plus notée « frère ».** Quand Treemich ne connaît pas le genre d'une personne, carnet proposait « frère » pour toute la fratrie. Il propose maintenant « frère ou sœur », comme il proposait déjà « parent » faute de savoir père ou mère. « frère ou sœur » est un nouveau type de nom associé ; Apple n'a pas de libellé neutre pour la fratrie, il est donc écrit dans iCloud comme libellé personnalisé, que l'iPhone affiche tel quel.
- **Champ genre sur la fiche** : Femme, Homme, Autre, sous les informations ; toucher le genre choisi le retire. Le genre reste dans la base de carnet (l'iPhone n'a pas ce champ, rien n'est écrit dans iCloud). Il décide du libellé des liens : sœur ou frère, mère ou père ; « Autre » donne « frère ou sœur » et « parent ».
- **Treemich dans les deux sens, sans rien écraser.** Le genre des personnes reliées est repris de l'arbre à chaque lecture (« d'après Treemich »). Un genre choisi dans carnet passe avant, et il est écrit dans Treemich seulement si l'arbre ne le connaît pas : tout de suite, sinon à « Synchroniser » de Connexion › Treemich, ou la nuit si la nuit de Treemich est allumée. Si l'arbre dit autre chose, la fiche le signale et rien n'y est écrit. « Autre » n'est pas écrit dans Treemich. **L'écriture du genre dans Treemich n'a jamais été essayée sur la vraie installation** (forme supposée : `PATCH /people/<id>` avec `gender`) : carnet relit l'arbre juste après, et s'il n'y retrouve pas le genre, il arrête d'en écrire et le note au journal.
- **Les liens déjà écrits se corrigent dans À traiter**, nouvelle tuile « Liens et genre ». D'abord « Femme ou homme ? » pour chaque personne notée « frère » (ou « frère ou sœur ») dont le genre est inconnu : une seule question par personne, même si elle est notée sur plusieurs fiches. Ensuite une ligne par lien à accorder (frère → sœur, parent → mère…), avec « Corriger », ou « Corriger tous les liens » par lot (plafond d'écritures habituel). carnet ne corrige rien tout seul. Seuls les noms associés portés par une seule fiche sont concernés.
- Base : table `genres` (schéma 4, un ajout : la 2.21 rouvre la base).
- Tests : 199 réussis (serveur et écrans PC et iPhone).

## 2.21.0 — 15 novembre 2026
- **Millésime dans carnet.** Connexion a une icône Millésime : photos à dater, à trancher, groupes à nommer, visages à analyser sur le PC, et le message « allume le PC » quand des visages attendent. carnet lit `GET /api/etat` de Millésime toutes les 10 minutes au plus, avec le jeton `CARNET_MILLESIME_JETON` (dans la stack : `MILLESIME_JETON_CARNET`, la même valeur des deux côtés) ; vide : Millésime n'est pas lu. carnet n'écrit rien dans Millésime.
- **Tuile « Sans anniversaire » dans À traiter** : les personnes nommées sur les scans à dater qui n'ont pas de date de naissance dans Immich, avec le nombre de scans où elles apparaissent. Une personne reliée ouvre sa fiche (la date saisie part dans Immich par Connexion › Immich ou la nuit) ; une personne sans fiche est signalée. Comme « Contact incomplet », la tuile ne compte pas dans le chiffre de l'onglet.
- Tests : 187 réussis (serveur et écrans PC et iPhone).

## 2.20.0 — 14 novembre 2026
- **Gazette lit les dates de naissance.** Nouvelle adresse `/gazette/personnes`, fermée tant que `CARNET_JETON_GAZETTE` est vide (dans la stack : `GAZETTE_CARNET_JETON`, la même valeur des deux côtés). Pour chaque fiche : le nom annoncé par Home Assistant (celui d'Immich si la fiche est liée), le nom de la fiche, le prénom, et la date de naissance complète seulement si jour, mois et année sont connus. Les personnes décédées ne sont pas données. Lecture seule : Gazette n'écrit rien dans carnet.



## 2.19.0 — 14 novembre 2026
- **Les proches s'ouvrent d'un clic.** Sur une fiche, chaque nom associé (conjoint, mère, père, frère, sœur, enfant…) devient un lien vers la fiche de cette personne quand une seule fiche porte ce nom (comparé sans accents ni majuscules, sur le nom affiché puis le surnom). Deux fiches au même nom, ou aucune : le nom reste du texte, rien n'est deviné.
## 2.18.2 — 14 novembre 2026
- **carnet passe en argent** (`#b7c0cc`, l'ocre avant). L'or est gardé pour l'Anneau, qui montre toutes les applis côte à côte : carnet, Sillage et l'Anneau avaient trois ors voisins qu'on ne distinguait plus. Boutons pleins, onglet actif, compteurs, anneau de progression et icône (onglet du navigateur, écran d'accueil) changent ; rien d'autre.

## 2.18.1 — 14 novembre 2026
- **Deux portables : une icône par type.** Dans À traiter › Mise en forme, chaque portable de la fiche est affiché sur sa ligne, avec deux boutons à icône : une mallette « Travail » et un téléphone « Mobile ». Le type actuel est déjà allumé ; un toucher change le choix, puis « Écrire dans iCloud ». La question devient « lequel est travail, lequel mobile ? ».

## 2.18.0 — 14 novembre 2026
- **Plusieurs portables sur une fiche : à traiter.** Quand une fiche a deux portables ou plus et qu'aucun n'est noté « travail » à côté d'un « mobile », elle arrive dans À traiter (tuile Mise en forme) : pour chaque numéro, Pro (écrit « travail ») ou Perso (écrit « mobile »), puis « Écrire dans iCloud ». Le choix est gardé contre les règles de groupe. « Laisser comme ça » ne repose plus la question pour ces numéros.

## 2.17.5 — 13 novembre 2026
- **Le type d'un téléphone changé à la main est gardé.** Dans une fiche d'un groupe « travail » (Collègues, Clients, Artisans et services) ou « proches » (Famille, Amis…), la règle du groupe remettait en silence le type imposé : passer un portable de « travail » à « mobile » donnait « Aucun changement », et « Écrire dans iCloud » restait grisé. Désormais, à l'enregistrement d'une fiche, un numéro déjà présent garde le type affiché dans l'éditeur ; les règles de groupe ne s'appliquent qu'aux numéros nouveaux, et restent proposées dans À traiter.

## 2.17.4 — 13 novembre 2026
- **« Voir les changements » explique un « Aucun changement ».** Un courriel sans « @ » (ou un site non reconnu) était écarté sans un mot, et une saisie qui revient au même une fois mise en forme (le même numéro écrit autrement) ne disait rien : le bouton « Écrire dans iCloud » restait grisé sans raison visible. L'aperçu le dit maintenant, en orange sous les changements.

## 2.17.3 — 13 novembre 2026
- **Les photos en lien vers iCloud ne bloquent plus la copie Synology.** Une photo de contact servie par iCloud est un lien signé qui change à chaque lecture de la carte : carnet croyait que 176 photos avaient changé (seule différence pour 172 fiches). Le lien ne compte plus ; une vraie nouvelle photo se voit toujours à ses autres champs (X-IMAGEHASH…).

## 2.17.2 — 13 novembre 2026
- **La copie Synology n'est plus bloquée par ce que Synology réécrit.** Vu le 13/11 avec Vérifier : Synology Contacts réunit les types répétés (« TYPE=CELL;TYPE=VOICE;TYPE=PREF » devient « TYPE=CELL,VOICE,PREF »), retire le « ; » vide de fin des sociétés et ne garde pas les champs Apple « X-AB… » (dates et libellés personnalisés). carnet croyait donc que 504 fiches avaient changé de téléphone, et la copie de la nuit restait bloquée. Ces réécritures ne comptent plus comme des différences ; un vrai changement de numéro, de photo ou de société compte toujours.

## 2.17.1 — 13 novembre 2026
- **Vérifier Synology montre la forme des différences**, valeurs masquées (chiffres → 9, lettres → a), pour la propriété qui diffère le plus : on voit si c'est le format d'un numéro, un type, une photo… sans aucune donnée. Vu le 13/11 : TEL diffère sur 504 fiches sur 573 (seule différence pour 106).

## 2.17.0 — 13 novembre 2026
- **Synology Contacts se vérifie** (Connexion › Synology › Vérifier) : carnet relit Synology et dit, sans rien écrire, combien de cartes la copie créerait, modifierait ou retirerait, et quelles propriétés diffèrent (PHOTO, NOTE, X-…), avec le nombre de fiches pour chacune. De quoi décider avant « Forcer la copie » quand elle est bloquée. Aucun nom ni valeur dans le rapport.
- Vu le 13/11 : la copie de la nuit est bloquée (524 fiches sur 573 changeraient d'un coup).

## 2.16.1 — 13 novembre 2026
- **Toujours sombre.** Le thème clair est retiré : l'appli est sombre partout, ouverte seule comme dans l'Anneau, quel que soit le réglage du téléphone.

## 2.16.0 — 13 novembre 2026
- **Photos : les propositions qui ne s'affichent plus.** Quand l'image d'une proposition ne se charge pas (la photo n'est plus dans Immich : remplacée par une migration, ou supprimée), la personne est retirée de la liste de Portraits ou d'Affiches. Un message dit combien de personnes sont touchées et propose la solution : « Refaire la recherche pour ces N personnes », qui relit Immich pour elles seules. Rien n'est posé ; une photo déjà en place n'est pas touchée. « Les afficher quand même » les remet dans la liste ; une proposition cassée ne peut pas être posée tant qu'elle est cachée.
- Tests : 114 du back, 35 d'interface.

## 2.15.0 — 13 novembre 2026
- **Sillage lit la liste des personnes dans carnet.** Nouvelle adresse `/sillage/personnes`, fermée tant que `CARNET_JETON_SILLAGE` n'est pas réglé, ouverte avec ce seul jeton (pas celui de Home Assistant). Elle rend les fiches liées à une personne d'Immich : identifiant de la fiche, nom, identifiant Immich, groupes, proche ou non, décédée ou non. Ni téléphone, ni adresse, ni date.
- **Fiche : « Ouvrir dans Sillage »**, dans le bloc Liaisons, quand la fiche est liée à Immich et que `CARNET_SILLAGE_URL` (l'adresse de Sillage dans le navigateur) est réglée.
- Tests : 114 du back.

## 2.14.0 — 13 novembre 2026
- **Connexion commune.** Connecté à l'Anneau, on n'a plus à se connecter ici : l'appli accepte le cookie « maison_session » que l'Anneau pose, quand elle est servie par la même adresse que lui. Le cookie est signé avec le mot de passe commun : une appli qui a un autre mot de passe continue de demander le sien. Il vaut trente jours, ou jusqu'au changement du mot de passe ; « Se déconnecter » le retire du navigateur.

## 2.13.0 — 13 novembre 2026
- **Photos : « Cocher tous ceux que carnet propose (N) »**, dans Portraits et dans Affiches. Un geste coche tous les contacts de la liste pour qui carnet a une proposition, y compris ceux qui ne sont pas encore affichés (au-delà des 20 premiers) et ceux qui ont déjà une photo. Le filtre de groupe et « Seulement sans photo » restreignent la sélection. Rien n'est posé : la pose reste par lots de 20, les suivants restent cochés. Pendant que carnet lit les propositions des contacts cochés plus bas, il l'indique (« Lecture des propositions : encore 12… »).
- Tests : 113 du back, 34 d'interface.

## 2.12.0 — 12 novembre 2026
- **Photos : « Relancer la recherche pour tous »**, dans Portraits et dans Affiches. Carnet relit Immich pour tous les contacts reliés, d'une traite, et refait son choix de photo et d'affiche pour chacun. Une confirmation précède ; l'avancement s'affiche (« 12 sur 240 »). Rien n'est posé ni changé dans iCloud ou Immich.
- **Les choix faits se replient** : un contact dont tu viens de choisir la photo (ou l'affiche) dans Photos disparaît de la liste des propositions. Le bouton à l'œil, « Afficher les N déjà choisis », les remontre. Une nouvelle recherche, pour lui ou pour tous, le fait revenir. Les photos posées avant cette version ne sont pas repliées.
- Treemich a son icône : un arbre, à la place des lettres « Tr » (fiches, liste, Connexion).
- Tests : 113 du back, 33 d'interface.

## 2.11.2 — 12 novembre 2026
- **Nom associé** : pendant la saisie, carnet propose les noms des contacts du carnet (sauf la fiche elle-même). On peut toujours écrire à la main le nom de quelqu'un qui n'y est pas.
- Tests : 112 du back, 32 d'interface.

## 2.11.1 — 12 novembre 2026
- **Treemich reprend le visage** : après qu'une photo posée a changé le visage de la personne dans Immich, carnet demande à Treemich de le recopier (Treemich garde sa propre copie, qui ne suit pas toute seule). Par lot, la reprise se fait une fois le lot posé. Si Immich a refusé, Treemich n'est pas sollicité.
- Immich refait sa vignette en tâche de fond : carnet lui laisse trois secondes. Si Treemich montre encore l'ancien visage, « Importer depuis Immich » dans Treemich le corrige.
- Tests : 112 du back, 31 d'interface.

## 2.11.0 — 11 novembre 2026
- **Photos : les tuiles « Portraits » et « Affiches » montrent tous les contacts** qui peuvent en recevoir une (reliés à Immich, ou d'une société dont le logo est gardé), y compris ceux qui ont déjà une photo. Le nombre de la tuile compte ce qui manque. « Affiches » remplace « Affiches à préparer ».
  - Chaque contact montre jusqu'à 5 propositions, telles qu'elles seraient posées. **La première est le choix de carnet** : visage entier (déjà exigé), grand, la personne seule sur la photo si possible, et plutôt au centre ; pour un contact de société, le logo.
  - Toucher une autre proposition la retient et coche le contact. « Poser les photos cochées » ou « Préparer les affiches cochées » traite le lot (20 à la fois).
  - **Rien n'est coché d'office pour un contact qui a déjà une photo** : « Cocher ce qui manque ici » ne coche que les contacts sans photo. Un remplacement est annoncé à côté du bouton.
  - Les contacts reliés avant cette version doivent être relus une fois dans Immich : cocher, puis « Chercher les propositions ». Cette recherche n'écrit rien.
- **La photo posée devient le visage de la personne dans Immich** (depuis l'onglet Photos, depuis la fiche, et la nuit). Si Immich refuse (clé sans le droit de modifier les personnes), la photo de la fiche reste posée et le refus est dit.
- Non fait : la photo de profil dans Treemich (son API n'a pas pu être vérifiée) ; le kit d'urgence n'a pas de photos dans son livre des contacts, il n'y a donc rien à lui renvoyer.
- Tests : 111 du back, 31 d'interface.

## 2.10.0 — 11 novembre 2026
- **Toucher la photo d'une fiche en modification ouvre une fenêtre de propositions** : jusqu'à 5 pour la photo du contact, jusqu'à 5 pour son affiche.
  - Contact relié à Immich : ses meilleurs visages, montrés tels qu'ils seraient posés (photo carrée, affiche cadrée). « Chercher d'autres photos dans Immich » relance la recherche. carnet garde maintenant 12 visages par personne au lieu de 6.
  - Contact non relié, avec une société : le logo de la société (gardé, déposé dans la fenêtre, ou trouvé sur son site) pour la photo, et 5 affiches de ce logo sur 5 couleurs.
  - Toucher une photo la pose dans iCloud (« Annuler » pendant 10 secondes) ; toucher une affiche la range dans l'album Immich « Affiches de contacts ».
- **Nouvelle affiche à partir du logo** : la page est à la couleur de la société (la couleur la plus présente du logo, hors blanc, gris et noir), le logo est en haut sur une plaque, le nom de la société est écrit dessous, puis le nom de la personne quand la fiche en a un. Quatre autres couleurs sont proposées : plus sombre, seconde couleur du logo ou version claire, blanc cassé, anthracite.
- **Affiches par lot** (Photos, file « Affiches à préparer ») : les contacts sans portrait possible dont la société a un logo gardé y entrent, et reçoivent l'affiche du logo à la couleur de la société.
- Tests : 107 du back, 29 d'interface.

## 2.9.2 — 11 novembre 2026
Pour Home Assistant (annonces des mariages et des fêtes).
- **Mariages par couple** : `/ha/anniversaires` renvoie, dans `mariages`, une entrée par couple (« Prénom NOM et Prénom NOM ») quand le conjoint est connu par l'arbre et a une fiche ; sinon une entrée au nom de la personne. Champs ajoutés : `noms` et `couple`. Un couple divorcé ou dont l'un est décédé n'est pas annoncé.
- Rien d'autre ne change. Tests : 106 du back, 28 d'interface.

## 2.9.1 — 11 novembre 2026
Après le retour de Julien : la date de mariage était bien dans Treemich, mais introuvable — Treemich la range sur le lien du couple, pas dans les évènements de la personne.
- **Connexion › Treemich, « Vérifier »** affiche maintenant chaque couple avec la date côté carnet et la date côté Treemich, et dit où la trouver dans Treemich (Profile › Relatives › crayon du conjoint › Marriage anniversary).
- Pendant la vérification de Treemich, carnet prévient qu'il relit l'arbre personne par personne et qu'il faut compter une minute.
- Messages corrigés : ils ne renvoient plus vers « État » ni vers l'ancien interrupteur de Réglages ; après un redémarrage, carnet dit d'appuyer sur « Vérifier » dans Connexion › Treemich.
- Rien ne change dans ce que carnet écrit. Tests : 106 du back, 28 d'interface.

## 2.9.0 — 11 novembre 2026
carnet est réorganisé autour de son rôle : faire le lien entre iCloud, Immich, Treemich et les autres outils. Les bases ne changent pas (mêmes règles d'écriture, même base, mêmes adresses pour Home Assistant).
- **Six onglets** : À traiter, Contacts, Groupes, Photos, Connexion, Réglages. « État » disparaît (son ancienne adresse ouvre Connexion). Sur iPhone, six icônes sans nom ; sur PC, le rail garde les noms.
- **À traiter s'ouvre sur une grille de tuiles**, une par type : Changé sur l'iPhone, Pas de groupe, Immich non synchronisé, Treemich non synchronisé, Doublons, Sociétés, Mise en forme, Réseaux, Imports, Contact incomplet. Seules les tuiles qui ont quelque chose s'affichent ; toucher une tuile ouvre sa liste. Le chiffre de l'onglet compte maintenant aussi les fiches sans groupe ; « Contact incomplet » n'y compte pas.
- **Connexion : une icône par service** — iCloud, Immich, Treemich, Copies (Synology), Sauvegardes, Import, LinkedIn, Telegram, Facebook, Instagram, Home Assistant, Kit d'urgence — avec son voyant et le nombre de différences qui attendent dans « À traiter ». Une icône « Attentes » ouvre le tableau de ce que chaque groupe doit avoir.
  - **Vérifier** relit le service et compare sans rien écrire : Immich (nom, date de naissance, photo de la fiche, personnes nommées sans fiche reliée), Treemich (nom, naissance, mariage, décès, liens familiaux), iCloud (relecture).
  - **Synchroniser** écrit ce qui est sûr — remplir un côté vide, jamais écraser — et envoie le reste dans « À traiter ». 20 fiches au plus par appui.
  - **Interrupteur « la nuit » par service** : la nuit ne fait que les services allumés. Celui de Treemich est l'ancien « dates de famille », celui d'iCloud l'ancien « fêtes » : leur état est repris tel quel. Les autres (Immich, Copies, Kit) sont allumés, comme avant.
- **Groupes** : la liste des groupes et leurs membres ; ajouter un contact par la recherche, retirer par lot (20 au plus) ; créer, renommer, supprimer un groupe. Supprimer demande toujours confirmation, ne supprime aucune fiche et peut s'annuler pendant 10 secondes. Les groupes d'origine de carnet ne se renomment pas et ne se suppriment pas.
- **Réglages** garde ce qui n'est pas un service : la nuit (heure, dernière nuit, lancer maintenant), l'analyse globale, ce que carnet a écrit tout seul (avec « Défaire »), les exceptions, le journal, la déconnexion.
- Corrigé en route : le rapport de vérification n'annonce plus « Aucun écart » quand rien n'est relié.
- Sécurité, vu par un test avant la livraison : la nouvelle adresse qui donne l'état des services partageait le chemin de l'envoi du mot de passe et aurait répondu sans session. Elle exige une session comme le reste.
- Tests : 106 du back, 28 d'interface (sur PC et sur iPhone).

## 2.8.5 — 11 novembre 2026
- **Vérifier l'accord avec Treemich** (Réglages) : un bouton relit Treemich et compare, date par date, les naissances, les mariages et les décès des fiches reliées à l'arbre. Un tableau donne, par sorte de date, le nombre de dates vues, égales, vides et en écart ; chaque écart est listé avec les deux valeurs et ce qui va se passer (écriture prévue, point dans « À traiter », accord éteint, date à compléter à la main).
- La vérification n'écrit rien. Si Treemich ne répond pas, elle le dit au lieu d'annoncer que tout est accordé. Les personnes de l'arbre sans fiche reliée sont comptées à part : elles ne sont pas comparées.
- Tests : 102 du back, 25 d'interface.

## 2.8.4 — 11 novembre 2026
Les restes de la 2.8. Rien ne change dans ce que carnet écrit.
- **Réseaux quitte État pour Réglages** : bilan par réseau, connexions LinkedIn et Telegram, dépôts d'archives, personnes sans fiche. État garde six tuiles.
- **Dossier « tel que construit » remis à jour** pour la 2.8 (`docs/dossier.md`).
- **Tests sur GitHub** : si les serveurs de paquets d'Ubuntu ne répondent pas, le navigateur de test est installé seul et les tests d'écran tournent quand même.
- Tests : 101 du back, 25 d'interface.

## 2.8.3 — 11 novembre 2026
Après le retour de Julien : une date de mariage saisie sur une fiche n'apparaissait pas dans Treemich, sans que carnet dise pourquoi.
- **La date part tout de suite** : quand l'accord avec Treemich est allumé, une date de mariage ou de décès saisie sur une fiche dans carnet est accordée une douzaine de secondes après l'écriture (le temps laissé à « Annuler »), sans attendre la nuit. Avant, seule la nuit le faisait ; « Relire iCloud » et « Relire Immich et Treemich » n'écrivent rien.
- **Bouton « Accorder maintenant »** dans Réglages, sous l'interrupteur, avec le bilan en retour.
- **carnet dit ce qui bloque** : Réglages affiche, en clair, pourquoi une date ne part pas — lecture seule, Treemich pas relu ou en erreur, fiche non reliée à une personne de l'arbre, pas de conjoint dans l'arbre (le mariage s'y range sur le couple), date sans année, fiche en attente de relecture. Le message après l'écriture d'une fiche le dit aussi quand l'accord est éteint.
- **Jamais écraser, vérifié au dernier moment** : avant d'écrire dans Treemich, carnet relit la valeur ; si une autre date s'y trouve déjà, il renonce et le dit.
- Une erreur d'Immich ne bloque plus l'accord avec Treemich.
- Tests : 101 du back, 25 d'interface.

## 2.8.2 — 11 novembre 2026
- **Sociétés écrites de plusieurs façons** : « aquitaineenergie », « aquitaineÉnergie », « AQUITAINEENERGIE », « Aquitaine Énergie SA »… carnet les rapproche et ajoute un point dans « À traiter » (famille Sociétés). Tu choisis l'écriture à garder, ou tu en tapes une autre ; le bouton dit combien de fiches changeront, puis carnet l'écrit dans iCloud, 20 fiches au plus par réponse (le point revient s'il en reste). Seul le nom de la société change : le service et le reste de la carte ne bougent pas.
- Le rapprochement ignore majuscules, accents, espaces, traits d'union, points et formes juridiques en fin de nom (SA, SAS, SARL…). Quand les écritures diffèrent par plus que les majuscules et les accents, le point demande de vérifier que c'est bien la même société. « Pas la même société » ne repose plus la question.
- Rien n'est écrit sans ta réponse. Tests : 100 du back, 25 d'interface.

## 2.8.1 — 11 novembre 2026
- **Logo par société** : dans Photos, la file Logos montre une ligne par société, avec le nombre de fiches sans photo. Le logo choisi (glissé, collé, ou trouvé sur le site) est posé sur **toutes les fiches sans photo de la société**, par lots de 20, et gardé : une fiche de la même société créée plus tard le retrouve, prêt à poser sans nouveau dépôt.
- **Une photo n'est jamais remplacée par un logo** : une fiche qui a déjà une photo, ou qui est reliée à Immich (elle aura un portrait), n'entre pas dans la file.
- Un logo posé depuis une fiche devient lui aussi celui de sa société.
- Base : table `logos_societes` ajoutée (la 2.7 rouvre toujours la base). Tests : 99 du back, 24 d'interface.

## 2.8.0 — 11 novembre 2026
Parcours et complétude. Dossier : `docs/2.8-dossier.md` ; conseil : `docs/2.8-conseil.md` ; essai : `docs/essai-2.8.md`. La base passe au schéma 3 (ajouts seulement : la 2.7 la rouvre).
- **Attentes par groupe** : un tableau (onglet Réglages) dit quelles informations chaque groupe doit avoir. Prérempli au premier démarrage ; un groupe hors du tableau de départ reçoit les attentes d'Amis, « Moi » aucune. Les attentes de plusieurs groupes s'additionnent. Chaque case annonce son effet avant d'être enregistrée.
- **Manques** : dans « À traiter », une ligne par information manquante avec son nombre de fiches ; elle ouvre la liste. Les manques ne comptent pas dans le compteur de l'onglet. Filtres de Contacts refaits sur les mêmes informations, plus « Sans groupe », « Sans union déclarée », « Décédés ».
- **Exceptions** : sur une fiche, « Normal pour ce contact » fait taire un manque précis ; la liste est dans Réglages, où on peut la reprendre. La jauge autour de l'avatar montre la part des attentes remplies.
- **Onglet Photos** : quatre files (logos, portraits, affiches à préparer, affiches à poser), traitées par lots de 20. **Logo déposé** : glissé depuis une autre fenêtre, collé, ou choisi comme fichier ; un bouton ouvre la recherche Google Images. Une adresse d'image n'est téléchargée que si elle est publique (jamais le réseau local), 3 Mo au plus.
- **Import unique** : un seul bouton « Importer » ; carnet dit ce qu'il a reconnu et ce qu'il fera avant d'importer, avec le mode opératoire de chaque type de fichier.
- **Champs nouveaux** : service, prononciation du prénom et du nom, fête, mariage, décès. Les trois dates sont des dates supplémentaires de la carte, aux libellés « Fête », « Mariage », « Décès » (le libellé natif d'Apple s'affiche « fête » en français : il n'est pas utilisé). L'an 1604 veut dire « sans année ». Écrire un de ces champs ne touche à rien d'autre dans la carte.
- **Fête** : d'après un calendrier embarqué (`app/fetes.py`, établi pour carnet, à corriger sur la fiche si besoin). Home Assistant la lit sur `/ha/fetes` dans tous les cas.
- **Dates de famille** : mariage et décès accordés avec Treemich — carnet remplit le côté vide, n'écrase jamais, ne propage jamais un effacement ; deux dates différentes deviennent un point. Divorce et décès lus dans Treemich : plus d'annonce (`/ha/anniversaires` porte aussi les mariages). Une croix (†) précède le nom d'une personne décédée ; une case « décédée, date inconnue » existe sur la fiche.
- **Deux interrupteurs, éteints à la livraison** (Réglages) : « écrire les fêtes », « accorder mariages et décès avec Treemich ». Éteints, carnet montre ce qu'il écrirait. Chaque écriture automatique est journalisée avec la valeur d'avant et peut être défaite ; après une écriture dans Treemich, carnet relit et coupe l'interrupteur si la valeur n'est pas revenue.
- **Supprimer une fiche** : depuis la modification d'une fiche, « Supprimer cette fiche… », toujours suivi d'une confirmation qui dit ce qui sera retiré. La carte quitte iCloud (donc l'iPhone) ; rien n'est supprimé dans Immich ni Treemich. « Annuler » la remet pendant 10 secondes, avec ses liaisons ; ensuite, la sauvegarde du jour.
- Cinq onglets : À traiter, Contacts, Photos, État, Réglages. « Se déconnecter » est aussi dans Réglages.
- **Écarts avec le dossier** : la section Réseaux reste dans État (non déplacée) ; le journal « écrit par carnet tout seul » est dans Réglages et non dans une tuile d'État ; pas de shadcn-svelte (fenêtre et cases natives).
- Au premier démarrage, les cartes déjà en base sont relues une fois pour connaître les champs nouveaux qu'elles portent déjà (rien n'est signalé ni écrit).
- Tests : 98 du back, 24 d'interface (PC et iPhone). Retour à la 2.7.2 par `CARNET_VERSION=2.7.2`.

## 2.7.2 — 11 novembre 2026
- **Essai avant la 2.8.0** (`python -m app.essai28`, mode opératoire dans `docs/essai-2.8.md`) : un programme à part qui crée **une** carte d'essai dans iCloud (« Carnet Essai », données inventées), la relit, et mesure la recherche de logos sur 30 sociétés sans photo. Relancé après une modification sur l'iPhone, il dit ce qui a changé. Aucune fiche existante n'est touchée ; le rapport ne contient ni nom ni site. carnet lui-même ne change pas.
- Dossier de la 2.8.0 (`docs/2.8-dossier.md`) et compte rendu du conseil (`docs/2.8-conseil.md`).

## 2.7.1 — 11 novembre 2026
- **Sonde avant la 2.8.0** (`python -m app.sonde28`) : un programme à part, en lecture seule, qui compte ce dont la conception de la 2.8.0 dépend (propriétés déjà présentes dans les cartes, taille de la future famille « Manques », mariages dans Treemich). Il travaille sur une copie de la base, ne contacte pas iCloud, ne fait que lire Treemich, et son rapport ne contient aucun nom de personne. carnet lui-même ne change pas.

## 2.7.0 — 11 novembre 2026
Nouvel habillage, seul. Deuxième des trois livraisons (voir `docs/dossier.md`). Mêmes écrans, mêmes textes, même navigation ; aucune route de l'API ni la base ne changent.
- **Habillage du socle, réchauffé** : fonds neutres teintés vers l'ocre, filets fins, titres en caractères sans empattements (grands et fins pour les écrans, fermes pour les noms). Le thème « cuir » disparaît ; l'ocre reste la couleur de carnet et porte l'action attendue, le filtre actif et ce qui demande l'attention.
- **Mode clair** quand l'appareil le demande ; sombre sinon. Pas de bouton dans l'appli.
- **État en tuiles bento** : « iCloud et la nuit » occupe deux colonnes, les six autres sections se rangent autour.
- **Gardés et reteintés** : l'anneau de progression des boutons, la jauge de complétude autour de l'avatar, l'index alphabétique en tranche.
- Polices : Inter remplace Spectral et Instrument Sans. Couleurs écrites en dur remplacées par des rôles.
- Les classes de carnet (`.bouton`, `.pastille`, `.feuille`) portent l'habillage ; les composants shadcn-svelte ne sont pas introduits dans cette version (aucun écran n'en a besoin et le rendu est le même).
- Tests : aucun test d'interface réécrit. Retour à la 2.6.5 par `CARNET_VERSION=2.6.5`.

## 2.6.5 — 11 novembre 2026
Ménage, sans changement d'apparence. Première des trois livraisons décidées après le passage au conseil (voir `docs/dossier.md`).
- **Mode lecture seule** (`CARNET_LECTURE_SEULE=oui`) : carnet lit et calcule tout, mais n'écrit ni dans iCloud, ni dans Immich, Treemich, Synology Contacts ou le kit d'urgence. Le refus est posé deux fois : à l'entrée de chaque opération, et dans les accès réseau eux-mêmes. Un bandeau le rappelle ; la nuit relit sans rien lier ni écrire.
- **Annonce avant un traitement par lot** : avant « Confirmer », carnet dit combien de fiches seront modifiées dans iCloud, combien attendront le lot suivant, ou que rien n'est écrit (« Tout ignorer »).
- **Restes de la 1.3 retirés** : module de reprise, dépendance SQLCipher et variable `CARNET_DB_KEY`. Si l'ancienne base est présente et n'a jamais été reprise, le journal le signale une fois.
- **Versions exactes** des dépendances de l'interface.
- Tests : 83 pour le back (3 tests de la reprise retirés avec elle, 6 ajoutés), 20 pour l'interface (1 ajouté, aucun réécrit).
- Base inchangée : le retour à la 2.6.4 se fait par `CARNET_VERSION=2.6.4`.

## 2.6.4 — 11 novembre 2026
- **Refus d'identifiants iCloud (401)** : carnet ne réessaie plus et marque une pause de 15 minutes sans aucune requête vers iCloud (nuit et boutons compris), pour ne pas faire verrouiller le compte Apple par des refus répétés. Le message explique qu'un changement du mot de passe du compte Apple annule les mots de passe d'application. Un nouveau mot de passe dans la stack suivi d'un Recreate lève la pause.

## 2.6.3 — 10 novembre 2026
- **Moins de requêtes vers iCloud** : l'adresse du carnet d'adresses est retenue une heure. Chaque écriture faisait quatre requêtes de découverte avant son envoi ; une série de validations n'en fait plus qu'une fois par heure, ce qui ménage iCloud (le 500 du 10 novembre est arrivé après une série d'écritures). Si iCloud déplace le carnet (404), la découverte est refaite.

## 2.6.2 — 10 novembre 2026
- **Ratés passagers d'iCloud** (et de Synology) : une lecture qui reçoit 429, 500, 502, 503 ou 504, ou dont la connexion coupe, est réessayée seule après 2, 6 puis 15 secondes avant d'abandonner. Les écritures ne sont jamais rejouées. Le message final précise « panne passagère du serveur, réessaie dans quelques minutes ».

## 2.6.1 — 10 novembre 2026
- **Dates sans année et Immich** : une fiche qui n'a qu'un jour et un mois (« --01-01 ») ne crée plus de point « Date de naissance à trancher » quand aucune date complète n'existe ailleurs. « Écrire partout » n'envoie jamais une date sans année à Immich ni à Treemich (ils exigent l'année ; Immich répondait « 500 ») : elle reste sur la fiche seulement.
- Les dates proposées s'affichent en clair (« 1er janvier », « 14 mars 1985 ») avec la mention « sans année : fiche seulement ».

## 2.6.0 — 10 novembre 2026 — réseaux : navigation et importés sans fiche
- **Bilan des réseaux cliquable** : un clic sur LinkedIn, Telegram, Instagram, Facebook, X ou WhatsApp amène à sa partie, brièvement surlignée.
- **Listes repliables** (Développer / Réduire, fermées par défaut) :
  - LinkedIn : relations sans fiche ;
  - Telegram, Facebook, Instagram : personnes importées liées à aucune fiche, avec le repère « proposé dans À traiter » quand une proposition est ouverte.
- Chaque liste a un filtre (nom, société, pseudo) et s'affiche par 30. « Rattacher… » ouvre une recherche de fiche pré-remplie avec le nom de famille, au lieu d'un menu de toutes les fiches sur chaque ligne (plus léger avec 500 relations).

## 2.5.0 — 10 novembre 2026 — copie Synology suivie, X (Twitter)
- **Copie vers Synology Contacts** (« Copier maintenant » et « Forcer la copie ») : tâche de fond avec bouton à anneau. L'anneau suit la lecture de Synology puis chaque fiche copiée (« 120 / 519 »), passe au vert avec le bilan ou au rouge avec la raison (coupe-circuit des 5 % compris). « Forcer la copie » est un bouton à anneau rouge. Le bandeau d'État et la tuile Copies montrent la roue pendant la copie.
- **X (Twitter)** rejoint les réseaux : pseudo (@…) ou adresse x.com/twitter.com collé sur la fiche (écrit dans la carte iCloud), pastille et logo, « Délier ». Les profils Twitter déjà présents sur les cartes sont reconnus. L'archive de X ne donne que des numéros de compte : pas d'import.
- Bilan des réseaux : compte toutes les fiches qui portent la plateforme (liaison, profil collé ou déjà sur la carte).

## 2.4.0 — 10 novembre 2026 — voyants, logos des réseaux, LinkedIn dans Réseaux
- **Voyants** :
  - en haut d'État, un bandeau : roue qui tourne et nom de l'opération en cours (lecture d'iCloud, nuit, analyse globale, Immich et Treemich) ; sinon « Tout fonctionne » avec une coche ; sinon une croix et les sections à voir ;
  - sur chaque tuile d'État : roue, coche ou croix ;
  - dans Services, un voyant par service (iCloud, Immich, Treemich, Synology, kit, Home Assistant, LinkedIn, Telegram), avec le message d'erreur ;
  - sur l'onglet État de la barre, une petite roue pendant une opération.
- **Logos des réseaux** : l'icône officielle de chaque plateforme est reprise sur son site (ou sur ton serveur pour Immich et Treemich), une seule fois, puis gardée par carnet. Elle remplace les deux lettres dans les pastilles, sur la fiche et dans État › Réseaux. Si un site ne répond pas, les deux lettres restent et carnet réessaie le lendemain.
- **LinkedIn rejoint État › Réseaux** (la tuile LinkedIn disparaît) : relations importées et liées dans le bilan, dépôt de Connections.csv par bouton ou glisser-déposer, connexion à l'API, relations sans fiche.

## 2.3.2 — 10 novembre 2026
- Instagram : un export « Contacts » (synced_contacts.json, ton carnet d'adresses synchronisé, sans pseudo) est reconnu et explique quel export demander à la place (« Abonnés et abonnements », JSON).

## 2.3.1 — 10 novembre 2026 — glisser-déposer et exports reconnus
- **Glisser-déposer** (PC) : sur « Déposer l'export Facebook », « Déposer l'export Instagram » et « Importer ». Dès qu'un fichier est tiré au-dessus de carnet, les cibles s'entourent de pointillés dorés. Un fichier lâché à côté n'ouvre plus le fichier dans le navigateur.
- Chaque bouton annonce son réseau : un export déposé sur « Instagram » est lu comme Instagram même si son contenu n'est pas reconnu d'emblée (corrige « Fichier non reconnu »).
- Instagram : nouvelles variantes de l'export JSON (« relationships_followers », pseudo dans le lien) et export au format HTML.
- Facebook : seul your_friends.json (ou le .zip) est lu. Suggestions, demandes d'amis, amis retirés et audiences sont refusés avec un message clair. Un export Facebook en HTML demande à refaire l'export en JSON.

## 2.3.0 — 10 novembre 2026 — import des amis Facebook
- **Export Facebook** (Compte Meta › Exporter vos informations › Contacts › Ami(e)s, format JSON) déposé dans État › Réseaux ou Contacts › Importer, en .zip ou your_friends.json. Seuls les fichiers d'amis et de followers sont ouverts ; l'archive est lue en mémoire puis oubliée.
- Facebook ne donne que les noms (pas de lien de profil ni de numéro). Les accents mal encodés de l'export (« Ã© ») sont réparés. Un ami est proposé dans « À traiter › Réseaux » quand son nom désigne une seule fiche, même avec les mots dans un autre ordre.
- « Lier » pose la pastille Facebook sans rien écrire dans iCloud ; pour écrire le lien du profil, colle son adresse sur la fiche. « Délier » retire la pastille.
- Une seule proposition ouverte par fiche et par réseau (tous réseaux).

## 2.2.0 — 10 novembre 2026 — barre pilule et boutons à anneau
- **iPhone** : la barre d'onglets devient une pilule sombre qui flotte en bas. Les onglets montrent leur icône seule ; l'onglet ouvert s'élargit en pastille claire avec son nom. Le nombre de points à traiter reste sur l'icône.
- **PC** : le rail de gauche reste, avec la même pastille claire pour l'onglet ouvert et des icônes.
- **Boutons à anneau** : l'anneau du bouton se remplit pendant l'opération (pourcentage quand il est connu, sinon un arc qui tourne), devient vert avec une coche en cas de réussite, et rouge avec le message d'erreur en cas d'échec. Sur :
  - Relire iCloud, Lancer la nuit (avec ses étapes), Relire Immich et Treemich, Relancer l'analyse globale ;
  - Copier vers Synology Contacts, Envoyer au kit ;
  - Importer (Contacts) et Déposer l'export Instagram, avec l'avancement de l'envoi ;
  - deux nouveaux téléchargements dans État › Sauvegardes : **Télécharger cette sauvegarde** et **Exporter tout le carnet (.vcf)** (cartes iCloud telles qu'à la dernière lecture, photos comprises).

## 2.1.0 — 3 novembre 2026 — carnet devient un hub
- **Complétude** : quatre critères par fiche (sans année de naissance, sans adresse, sans téléphone, sans moyen de contact). Dans Contacts, des filtres « Sans … », « À revoir » et « Validées » avec leur nombre ; un anneau autour de chaque avatar montre la complétude (vert si validée, rouge si à revoir).
- **Valider une fiche** : la fiche entière est déclarée complète telle quelle et sort des filtres. Si elle change ensuite ailleurs (iPhone, autre appareil) sur l'année, l'adresse, un téléphone ou un courriel, elle passe « À revoir ». Une écriture faite par carnet garde la validation.
- **Plateformes** : pastilles par réseau (Immich, Treemich, LinkedIn, Facebook, Instagram, WhatsApp, Telegram) sur chaque ligne et dans la fiche.
- **Réseaux** :
  - Telegram : import ponctuel depuis État > Réseaux (numéro, code reçu, mot de passe de double vérification si besoin). La session n'existe qu'en mémoire et carnet se déconnecte aussitôt.
  - Instagram : dépôt de l'export .zip ou .json. Seuls les pseudos sont lus et l'archive n'est pas gardée.
  - Facebook : adresse du profil collée sur la fiche.
  - WhatsApp : numéro choisi parmi ceux de la fiche.
  - Chaque rapprochement (même numéro, pseudo prénom+nom, même nom unique) arrive dans « À traiter » > Réseaux, 150 au plus par import : Lier, Lier et ajouter le numéro, Pas lui (plus jamais proposé).
  - « Délier » retire le profil de la carte iCloud et ne le propose plus.
  - Les personnes lues mais jamais liées sont effacées au bout de 90 jours.
- **Actions groupées** dans « À traiter » (Tout lier, Tout appliquer, Tout ignorer) sur une famille filtrée, avec confirmation. Les écritures sont plafonnées à 5 % des fiches (3 au moins) par lot.
- **Analyse globale** (État > Complétude) : relit Immich et Treemich, recalcule doublons, complétude et rapprochements, sans rien écrire dans iCloud. La remise à zéro des validations se confirme deux fois (bouton, puis REMETTRE à taper).
- **Application iPhone** : « Sur l'écran d'accueil » depuis Safari ouvre carnet en plein écran avec son icône (aucune donnée gardée hors ligne).
- Nouvelles variables facultatives : `CARNET_TELEGRAM_API_ID`, `CARNET_TELEGRAM_API_HASH`.

### Garde-fous ajoutés après une relecture indépendante
- **Sites et profils comparés un par un** à l'écriture : un profil Twitter avec ses paramètres, un site à étiquette personnalisée, un profil Flickr ou une page Facebook d'entreprise restent exactement tels qu'iCloud les a. Seul le site ajouté ou retiré change (vaut aussi pour l'éditeur de la fiche).
- **Délier** ne retire que l'adresse de profil écrite par carnet (ou l'unique profil de ce réseau), après une confirmation qui montre l'adresse concernée. Seuls les quatre réseaux sont acceptés.
- Une action automatique, un réseau ou une action groupée n'efface plus jamais un point « Modifiée sur l'iPhone » ou « Conflit ». Seule une modification faite par toi dans l'éditeur, depuis la version affichée, le règle.
- Validation, ajout de profil et Délier partent avec la version affichée : si la fiche a changé entre-temps, rien n'est fait.
- **Import** : le fichier est lu en mémoire, jamais écrit sur le disque, 100 Mo au plus. Le dossier temporaire du conteneur est en mémoire (tmpfs). L'archive Instagram est lue avec des plafonds (20 Mo par fichier, 60 fichiers), et une archive abîmée donne un message clair.
- **Telegram** : une seule connexion à la fois. La déconnexion a lieu même si la lecture échoue. La connexion commencée est fermée au bout de 10 min, même sans nouvel appel.
- **Purge** : les propositions « Réseau à rattacher » sont effacées avec les personnes. La purge a lieu au démarrage, une fois par jour, à chaque import et à l'analyse globale, même la nuit désactivée. Un nouvel import remplace la liste du réseau.
- Une réunion de fiches garde aussi les liaisons Telegram et Instagram. Une carte refusée par iCloud n'arrête plus une action groupée.

## 2.0.3 — 3 novembre 2026
- **État** : une grille de six sections avec icône (iCloud et la nuit, Sauvegardes, Copies, LinkedIn, Services, Journal), chacune avec un résumé d'une ligne et une pastille rouge en cas de problème ; un toucher affiche la section, un seul à la fois.
- **Dates sans année** : une année 1900 veut dire « année inconnue ». Saisie en 14/03/1900, la date part dans iCloud sans année (jour et mois, comme sur l'iPhone) ; la fiche l'affiche « 14 mars ». Une carte iCloud déjà enregistrée en 1900 est proposée en « Mise en forme » pour être réécrite sans année. Home Assistant ne calcule plus d'âge pour ces dates.

## 2.0.2 — 3 novembre 2026
- Fiche : un stylo en haut à droite ouvre la modification des informations (à la place du bouton « Modifier » en bas du bloc).

## 2.0.1 — 3 novembre 2026
- **iPhone** : plus rien ne passe sous l'heure et la batterie. En-tête des contacts fixé en haut (recherche, tri, groupes). Groupes dans un menu au lieu de la rangée qui débordait. Index fin des lettres sur le bord droit, à parcourir du pouce comme dans Contacts. Le titre de chaque lettre reste en haut jusqu'à la suivante.
- **PC** : liste et fiche côte à côte dans Contacts (la liste garde sa place) ; dans « À traiter », la liste à gauche et le point choisi à droite, le suivant s'affiche après chaque décision.
- **Tri** par prénom ou par nom (prénom par défaut), gardé sur chaque appareil ; les noms restent affichés « Prénom NOM ».

## 2.0.0 — 3 novembre 2026 — réécriture simplifiée

carnet n'est plus un outil de migration : le grand ménage est fini, **iCloud est la source maître** et carnet en est le gardien. Mêmes services rendus, beaucoup moins de mécanique.

### Ce qui change pour toi
- **3 onglets**, identiques sur PC et iPhone : **À traiter** (toutes les décisions au même endroit), **Contacts** (photo, affiche et logo dans la fiche), **État**.
- **Valider écrit tout de suite** dans iCloud, après un aperçu des champs qui changent, avec « Annuler » pendant 10 s.
- **La nuit** n'écrit que ce qui est sûr : liaison exacte, photo d'une fiche liée qui n'en a pas, date de naissance manquante connue sans conflit, nouveau poste ou société LinkedIn quand la fiche portait l'ancien. 20 fiches au plus, jamais de suppression, une carte changée sur l'iPhone n'est jamais écrasée.
- Toute fiche **modifiée, créée ou supprimée sur l'iPhone** arrive dans « À traiter » : Garder, Revenir à avant (carte remise à l'identique), Remettre la fiche.
- **Sauvegardes** : copie complète d'iCloud avant la première écriture du jour et chaque nuit, dans `/state/sauvegardes` (hors OneDrive), 30 jours puis une par mois pendant un an, 2 Go au plus. Bouton pour **remettre une ou plusieurs fiches** comme dans une sauvegarde.
- **Portraits** : recadrés à partir des visages déjà repérés par Immich ; tu choisis parmi les 6 plus grands.
- **Home Assistant** : nouvelle adresse `/ha/contacts` (avec `carnet_id` stable). Les adresses de la 1.3 (`/ha/personnes`, `/ha/anniversaires`, `/ha/invite`, `/ha/portraits/candidats`, `/ha/portrait`) et les champs de `/status` lus par le paquet restent identiques : **rien à changer dans HA**.
- **LinkedIn** : CSV ou API de portabilité, comme avant ; seuls les changements remontent.

### Garde-fous ajoutés après une relecture indépendante
- Une écriture ne remplace que les propriétés des champs qui changent : titre et suffixe du nom, service, boîte postale, étiquettes personnalisées, IMPP, notes… restent tels qu'iCloud les a.
- Une page restée ouverte n'écrase jamais une modification faite sur l'iPhone entre-temps : l'interface renvoie la version qu'elle a affichée ; si elle a changé, rien n'est écrit et les deux versions vont en conflit.
- La nuit ne touche jamais une fiche qui attend ta relecture, et revérifie le poste LinkedIn au moment d'écrire.
- Une carte annoncée par iCloud mais non fournie est relue seule ; s'il en manque encore, la lecture est refusée (plus jamais prise pour une suppression).
- Photo par lien : le mot de passe iCloud ne part que vers iCloud.
- La base suit iCloud aussitôt la carte écrite, même si un groupe échoue ensuite ; fusion : la carte est supprimée avant de toucher aux groupes ; « Remettre la fiche » et la restauration remettent aussi les groupes ; deux groupes du même nom sont gérés.
- Jamais d'écriture ni de suppression sans ETag ; reprise retentée tant qu'elle n'a pas réussi ; plus de journal d'accès (les adresses HA contiennent des noms).

### Reprise de la 1.3
Au premier démarrage : lecture complète d'iCloud (elle sert de référence, rien n'est signalé ni écrit), puis reprise unique depuis l'ancienne base (`/state/carnet.db`, clé `CARNET_DB_KEY` déjà présente) : liaisons et refus, photos choisies, affiches et leur pose, relations LinkedIn. L'ancienne base n'est jamais modifiée. La copie Synology faite par la 1.3 (identifiants « carnet-… ») est remplacée par un miroir exact d'iCloud.

### Retiré
Lecteurs Gmail et Outlook (un import .vcf générique reste), SQLCipher pour la nouvelle base (`carnet2.db` en SQLite simple, dossier protégé), test de restauration de base et clé Enpass, OpenCV et le modèle YuNet, simulation manuelle d'écriture, plafonds réglables, période à blanc, table `etat` à 38 clés. Serveur : 8 100 → 6 000 lignes (aucun fichier au-delà de 600), 88 → 54 adresses, 34 → 21 variables ; interface : 5 200 → 1 500 lignes.

### Retour arrière
`CARNET_VERSION=1.3.1` et `CARNET_VEILLE_HEURE=off` (la nuit de la 1.3 ne démarre pas : sinon elle réécrirait des fiches devenues périmées), puis Recreate. L'ancienne base est restée intacte.

## 1.3.1 — 3 novembre 2026
- Photos : bouton ↻ en haut de la page, « Chercher les manquants » ou « Tout régénérer », qui enchaîne photos HD, affiches et logos pour tous les contacts, avec une barre de progression par étape (aussi visible si la recherche a été lancée ailleurs). Tes choix ne sont jamais changés.
- État › « Changements pour iCloud » : tout ce qui partirait dans iCloud, sur une seule liste à jour (relue en ouvrant la page ou avec ↻) — modifications champ par champ (avant → après), créations, suppressions, groupes. Un toucher ouvre la liste ; pour chaque fiche, **Valider** (écrite dans iCloud tout de suite) ou **Revoir** (repasse en Révision, rien n'est écrit), puis « Appliquer » ; « Tout valider » en un geste. Les suppressions s'y confirment aussi.
- Affiches pour tous les contacts liés à Immich : plus de choix par groupe (la nuit aussi). Les logos gardent leurs groupes.

## 1.3.0 — 3 novembre 2026

### Lot 1 · Filet de sécurité
- Une seule opération longue à la fois, tenue jusqu'à la fin du travail entier (la tâche de nuit ne laisse plus passer une écriture iCloud entre deux étapes). Si une opération tourne à l'heure de la nuit, la tâche réessaie toutes les 10 min pendant 3 h au lieu de sauter la nuit.
- La nuit commence par une copie chiffrée de la base, avant toute écriture ; chaque étape est isolée (une veille en erreur n'empêche plus la sauvegarde).
- Écritures « d'un seul tenant » dans `etat` : une recherche de photos HD ou d'affiches ne peut plus effacer un choix manuel ni une coche « posée » faits pendant qu'elle tournait. Les liaisons relisent la fiche juste avant de l'écrire.
- Un contact remis en révision garde son affiche et sa coche « posée ».
- Version du schéma de la base (`PRAGMA user_version`), migrations numérotées, copie `carnet.db.avant-vN` avant chaque migration.
- Images Docker étiquetées `latest`, `1.3.0` et `sha-<commit>` : retour à une image précédente possible dans Portainer.
- Liste, statut et bilan gardés en mémoire tant que la base ne change pas ; un seul appel au bilan au chargement.

### Lot 2 · L'iPhone ne perd plus rien
- La veille de nuit remet toujours en Révision ce qui a changé sur l'iPhone (le mode « journal » disparaît) : fiche modifiée, vérifiée ou pas encore, fiche nouvelle, fiche supprimée.
- Une fiche supprimée sur l'iPhone n'est plus recréée en silence : le contact repasse en Révision (« Valider » la recrée, « Mettre de côté » la laisse supprimée).
- Avant d'écrire, carnet compare l'ETag de chaque carte à la dernière lecture : une carte changée sur l'iPhone entre-temps n'est pas écrasée, elle part en Révision avec sa nouvelle version.
- Une carte créée par carnet (UID « carnet-… ») et modifiée sur l'iPhone revient à son contact par l'UID au lieu de devenir un nouveau contact.
- Fusion : liaisons Immich/Treemich, photo HD, affiche et fiche iCloud du contact absorbé passent au contact gardé ; sa carte iCloud en double est proposée au retrait.

### Lot 4 · Liaisons sûres et LinkedIn incrémental
- Chaque nuit, après relecture d'Immich et Treemich, les correspondances sûres sont liées seules : même nom, une seule personne Immich et un seul contact de ce nom, même date de naissance complète des deux côtés ; la personne Treemich suit si elle est reliée à ce visage dans Treemich. Journal « liaisons_auto » ; « Annuler » délie et ne repropose plus.
- Une personne Immich ou Treemich ne peut plus être liée à deux contacts (validation refusée).
- LinkedIn : la relation est reconnue par l'adresse de son profil. Un réimport identique ne change rien ; un nouveau poste, une nouvelle société ou un nouveau courriel remplace l'ancienne ligne et, si la fiche portait encore l'ancienne valeur, va dans son brouillon avec le motif « LinkedIn · Poste : X → Y ». Si tu avais retenu autre chose, rien ne te dérange.
- Migration 3 : les lignes LinkedIn déjà importées reçoivent leur identifiant de profil et les doublons laissés par les réimports passés sont retirés (copie de la base faite avant).

### Lot 5 · Synchro iCloud autonome
- Chaque nuit, après la veille et les liaisons, carnet écrit dans iCloud les fiches validées qui ont changé. Les deux premières semaines sont « à blanc » : le plan est noté au journal, rien n'est écrit (passage anticipé possible).
- Garde-fous : aucune suppression la nuit (contacts mis de côté, doublons, groupes : elles attendent ton accord dans la page iCloud) ; au plus max(10, 5 %) créations et max(20, 10 %) modifications par nuit, sinon rien n'est écrit et une alerte est notée ; rien d'écrit si la veille de la nuit est en erreur ; interrupteur pour couper.
- « Synchroniser maintenant » : même plan, mêmes garde-fous, écriture réelle.
- `/status` (Home Assistant) expose la dernière synchro : mode, compteurs, alerte.
- Sauvegardes d'iCloud avant écriture : toutes celles des 14 derniers jours, puis une par mois pendant un an.

### Lot 3 · Au pouce
- Même navigation sur PC et iPhone : **À traiter** (boîte unique : fiches à relire classées par motif, liaisons à confirmer en un toucher, liaisons faites seules la nuit à annuler, points à compléter, photos), **Contacts** (recherche, groupes, import), **Photos** (photo HD, affiche, logos), **État** (synchro iCloud, veille, sauvegardes, test de restauration, archives). Badges : nombre à traiter, pastille rouge sur État en cas de souci.
- Révision sur iPhone : fiche retenue en haut, une carte par champ à trancher (choix de 48 px), champs sans choix repliés, téléphones/courriels/adresses cochables et modifiables, groupes, noms proches, barre Passer · De côté · Valider fixée en bas. La fiche suivante est chargée d'avance.
- Révision sur PC : colonne « Fiche retenue » sombre (mode sombre respecté), valeur choisie en fond plein, en-tête et boutons qui restent visibles, photo illisible signalée au lieu d'une image cassée.
- Photos : groupes des affiches et recherches lancées depuis l'onglet (plus besoin du PC) ; états vides qui disent quoi faire.
- Ergonomie : champs en 16 px sur écran tactile (plus de zoom Safari), cibles de 44 px, bord des champs contrasté (3,4:1), boutons désactivés reconnaissables, « À compléter » sans sections vides, messages qui s'effacent au changement de page et proposent « Rouvrir » après une validation.
- La fiche contact sur iPhone ouvre la Révision (« Modifier la fiche »).

### Corrections après relecture indépendante
- Une relation LinkedIn détachée (« pas la même personne ») reste détachée au réimport.
- Coupe-circuit : si plus de 5 % des fiches vues la dernière fois manquent d'un coup dans iCloud, ou si la lecture est incomplète, rien n'est remis en révision ni écrit ; « Relire quand même » dans État quand les suppressions sont voulues.
- ETag relu quand iCloud ne le renvoie pas après une écriture (plus de faux conflits ni de boucle révision ↔ écriture).
- Les UID des cartes d'avant une fusion sont gardés à part (`icloud_anciens`) : la carte en double reste proposée au retrait même après une écriture.
- Écriture et veille ne réécrivent plus tout le suivi iCloud : un choix fait pendant qu'elles tournent reste.
- « Délier » refuse désormais la personne pour ce contact (pas de liaison automatique la nuit suivante) ; une liaison faite seule ne remplace jamais une photo existante.
- Veille : des cartes illisibles ne bloquent plus les nuits suivantes ; une carte reconnue par son contenu revient à son contact.
- Paquet Home Assistant : capteur `sensor.carnet_synchro_icloud`, alerte `binary_sensor.carnet_synchro_en_echec`.
