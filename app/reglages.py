"""Réglages d'usage de carnet (2.26) et leur sauvegarde chez l'Anneau (contrat de sauvegarde 1).

Deux sortes de réglages, rendus ensemble en un seul dict :
- ceux qui venaient de la stack (heure de la nuit, carnet d'adresses Synology,
  vérification du certificat de Synology) : fichier `<state>/reglages.json` (maison.Reglages).
  Au premier démarrage, chacun reprend son ancienne variable si elle est posée, puis la variable
  n'est plus jamais lue : seul l'écran Réglages fait foi ;
- les interrupteurs déjà réglables dans l'appli (écritures de la nuit, service par service) :
  ils gardent leur stockage dans la table `kv` (`auto_fetes`, `auto_famille`, `nuit_<service>`).

Un réglage changé s'applique tout de suite : `c.cfg` est refait et la boucle de la nuit réveillée pour recalculer son
heure (aucun redémarrage). 3.26.0 : le réglage « Émojis → groupes » est retiré (décision du 21/12/2026) ; une valeur
`emoji_groupes` encore présente dans le fichier, dans une demande ou dans une sauvegarde de l'Anneau est ignorée sans erreur,
et aucun groupe d'iCloud n'est jamais supprimé pour autant.
"""
from __future__ import annotations

import dataclasses
import re

from . import historique, maison
from .garde import ErreurCarnet

ID_APPLI = "carnet"                     # nom du dépôt : identifiant chez l'Anneau

# Réglages sortis de la stack : clé → ancienne variable, reprise une seule fois (premier démarrage)
VARIABLES = {
    "veille_heure": "CARNET_VEILLE_HEURE",
    "synology_carnet": "CARNET_SYNOLOGY_CARNET",
    "synology_verifier_tls": "CARNET_SYNOLOGY_VERIFIER_TLS",
}

# 3.9 : réglages nés dans l'appli (aucune variable de la stack) : clé → valeur par défaut
APPLI = {
    "ma_fiche": "",          # uid de la fiche du propriétaire (point d'arrivée de l'ouverture de Douze points)
}

# Interrupteurs de la nuit déjà réglables dans l'appli (Connexion), gardés dans la table kv
INTERRUPTEURS = {
    "auto_fetes": ("famille", "fetes"),         # iCloud : écrire les fêtes
    "auto_famille": ("famille", "famille"),     # Racines : mariages et décès de l'arbre écrits dans iCloud
    "nuit_immich": ("connexion", "immich"),
    "nuit_synology": ("connexion", "synology"),
    "nuit_kit": ("connexion", "kit"),
    "nuit_contacts": ("connexion", "contacts"),     # 2.28 : coffre « Contacts »
}

# Clés qui ne sortent jamais de carnet, même si un jour elles entraient dans les réglages :
# adresses de la stack et forçage de lecture seule (ce sont des variables, pas des réglages d'usage).
RETIRES = ("emoji_groupes",)            # 3.26.0 : réglages disparus, ignorés sans erreur (valeur ancienne, sauvegarde ancienne)

LIBELLES = {"veille_heure": "Heure de la nuit", "synology_carnet": "Carnet d'adresses Synology",
            "synology_verifier_tls": "Vérification du certificat de Synology", "ma_fiche": "Ma fiche",
            "auto_fetes": "Écrire les fêtes", "auto_famille": "Écrire les mariages et décès de l'arbre",
            "nuit_immich": "Immich", "nuit_synology": "Synology Contacts", "nuit_kit": "Kit d'urgence",
            "nuit_contacts": "Coffre Contacts"}

# Aides montrées sous les champs (GET /api/reglages, clé « champs ») : une phrase, sans nom de variable
CHAMPS = {
    "synology_carnet": {"aide": "nom du carnet de Synology Contacts qui reçoit la copie ; plusieurs noms possibles, séparés par « | »", "maxi": 200},
    "ma_fiche": {"aide": "ta propre fiche : Douze points y fait converger les photos des invités", "maxi": 200},
}

EXCLUS = ("icloud_url", "synology_url", "immich_url", "arbre_url", "kit_url", "millesime_url",
          "linkedin_redirect", "lecture_seule")

HEURE = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
ARRET = ("", "off", "non", "0")


def _defauts(cfg) -> dict:
    return {k: getattr(cfg, k) for k in (*VARIABLES, *APPLI)}


def _verifier_un(k: str, v):
    """Valeur propre ou ErreurCarnet (400) avec un message clair."""
    if k in INTERRUPTEURS or k == "synology_verifier_tls":
        if not isinstance(v, bool):
            raise ErreurCarnet(f"Réglage « {k} » : oui ou non attendu (true ou false).")
        return v
    if not isinstance(v, str):
        raise ErreurCarnet(f"Réglage « {k} » : texte attendu.")
    v = v.strip()
    if k == "veille_heure":
        if v.lower() in ARRET:
            return "off"
        if not HEURE.match(v):
            raise ErreurCarnet("Heure de la nuit : « HH:MM » attendu (par exemple 03:00), ou « off » pour la désactiver.")
        h, m = v.split(":")
        return f"{int(h):02d}:{m}"
    if k == "ma_fiche" and len(v) > 200:
        raise ErreurCarnet("Ma fiche : identifiant de fiche trop long.")
    return v                                # synology_carnet : un ou plusieurs noms séparés par |


def verifier(valeurs) -> dict:
    if not isinstance(valeurs, dict):
        raise ErreurCarnet("Réglages : un objet {clé: valeur} est attendu.")
    propres = {}
    for k, v in valeurs.items():
        if k in RETIRES:
            continue                          # 3.26.0 : réglage retiré, ignoré sans erreur
        if k not in VARIABLES and k not in INTERRUPTEURS and k not in APPLI:
            raise ErreurCarnet(f"Réglage inconnu : « {k} ».")
        propres[k] = _verifier_un(k, v)
    return propres


def _appliquer(c) -> None:
    """Recopie les réglages du fichier dans c.cfg ; réveille la nuit."""
    valeurs = c.reglages_fichier.tout()
    c.cfg = dataclasses.replace(c.cfg, **valeurs)
    c.reveil.set()


def ouvrir(c) -> None:
    """Au démarrage de carnet : fichier des réglages, reprise des anciennes variables (une fois)."""
    defauts = _defauts(c.cfg)
    fichier = maison.Reglages(c.cfg.state / "reglages.json", defauts, VARIABLES)
    c.reglages_fichier = fichier
    for k in fichier.repris:
        c.base.noter("reglages", f"Réglage « {k} » repris de la variable {VARIABLES[k]} (premier démarrage) : "
                                 "il se change désormais dans Réglages.")
    # Une valeur reprise ou écrite à la main qui ne tient pas (heure impossible…) : défaut, et on le dit
    for k, v in fichier.tout().items():
        try:
            propre = _verifier_un(k, v)
        except ErreurCarnet as exc:
            fichier.changer({k: defauts[k]})
            c.base.noter("reglages", f"{exc} Valeur par défaut remise.")
            continue
        if propre != v:
            fichier.changer({k: propre})
    _appliquer(c)


def _interrupteur(c, k: str) -> bool:
    from . import connexion, famille
    module, quoi = INTERRUPTEURS[k]
    return famille.actif(c, quoi) if module == "famille" else connexion.nuit_active(c, quoi)


def tout(c) -> dict:
    return {**c.reglages_fichier.tout(), **{k: _interrupteur(c, k) for k in INTERRUPTEURS}}


def _dit(k: str, v) -> str:
    """Une valeur de réglage en mots (jamais un identifiant de fiche)."""
    if isinstance(v, bool):
        return "oui" if v else "non"
    if k == "ma_fiche":
        return "choisie" if v else "aucune"
    if k == "veille_heure":
        return "désactivée" if v == "off" else f"{v}"
    return f"« {v} »" if v else "vide"


def changer(c, valeurs, origine: str = "", journal: bool = True) -> dict:
    """Change les réglages donnés (ErreurCarnet si une valeur ne va pas : rien n'est changé). Les réglages du fichier
    changés entrent au Journal commun en UNE ligne annulable seulement si rien n'a changé depuis ; un interrupteur de la
    nuit a sa propre ligne (famille.regler, connexion.regler_nuit), jamais annulable d'ici : il se remet avec son interrupteur."""
    from . import connexion, famille
    propres = verifier(valeurs)
    avant = tout(c)
    fichier = {k: v for k, v in propres.items() if k in VARIABLES or k in APPLI}
    modifs = {k: v for k, v in fichier.items() if avant[k] != v}
    if fichier:
        c.reglages_fichier.changer(fichier)
        _appliquer(c)
    for k, v in propres.items():
        if k in INTERRUPTEURS and avant[k] != v:
            module, quoi = INTERRUPTEURS[k]
            (famille.regler if module == "famille" else connexion.regler_nuit)(c, quoi, v)
    if modifs and journal:
        if len(modifs) == 1:
            [(k, v)] = modifs.items()
            phrase = f"Réglage « {LIBELLES[k]} » : {_dit(k, avant[k])} → {_dit(k, v)}."
        else:
            phrase = "Réglages modifiés : " + ", ".join(LIBELLES[k] for k in modifs) + "."
        historique.noter_reglage(c, (origine + " : " if origine else "") + phrase,
                                 {k: avant[k] for k in modifs}, dict(modifs))
    return tout(c)


# ---------------------------------------------------------------- sauvegarde et restauration

def sauvegarde(c, version: str) -> dict:
    return maison.sauvegarde(ID_APPLI, version, tout(c), exclus=EXCLUS)


def differences(c, sauves: dict) -> list[dict]:
    # 3.26.0 : un réglage disparu (emoji_groupes) d'une ancienne sauvegarde ne compte pas dans « N changement(s) »
    return maison.differences(tout(c), {k: v for k, v in (sauves or {}).items() if k not in RETIRES}, EXCLUS)


def restaurer(c, sauvegarde_: dict) -> dict:
    """Applique les différences d'une sauvegarde (réglages seulement ; permis en lecture seule)."""
    diff = differences(c, sauvegarde_.get("reglages") or {})
    valeurs = {}
    for d in diff:
        try:
            if d["cle"] in RETIRES:
                continue
            valeurs[d["cle"]] = _verifier_un(d["cle"], d["sauve"])
        except ErreurCarnet:
            continue                          # valeur d'une ancienne version qui ne tient plus : ignorée
    if valeurs:
        avant = tout(c)
        changer(c, valeurs, journal=False)
        # une seule ligne, annulable seulement pour les réglages du fichier (jamais pour un interrupteur de la nuit)
        fichier = {k: v for k, v in valeurs.items() if (k in VARIABLES or k in APPLI) and avant[k] != v}
        phrase = f"Réglages restaurés depuis la sauvegarde du {sauvegarde_.get('le', '?')} : {len(valeurs)} changement(s)."
        if fichier:
            if historique.ecrire(c, "restauration", phrase, avant={k: avant[k] for k in fichier}, apres=fichier,
                                 annulable=True, detail="Type « reglages »") is None:
                c.base.noter("reglages", phrase)
        else:
            c.base.noter("reglages", phrase)
    else:
        c.base.noter("reglages", f"Réglages restaurés depuis la sauvegarde du {sauvegarde_.get('le', '?')} : aucun changement.")
    j = getattr(c.base, "journal_commun", None)
    if j is not None:
        historique.verifier_lignes(c, j)      # 3.26.0 : après une restauration, les lignes qui ne tiennent plus ne s'annulent plus
    return {"reglages": tout(c), "changes": sorted(valeurs)}
