"""3.20.0 : portes pour Racines (jeton dédié RACINES_CARNET_JETON, comme Bastide).

Racines (l'appli de l'arbre, sur Gramps Web) montre dans son « À traiter » les contacts pas encore dans l'arbre et les
dates qui diffèrent entre carnet et l'arbre (décision du 13/12/2026 : Racines seul juge ces désaccords ; carnet ne
les signale plus quand l'arbre est Gramps). Il lit ici les contacts, relie un contact à une fiche de l'arbre (ou retire
cette liaison quand le propriétaire annule l'ajout), et écrit dans iCloud la date tranchée. L'identifiant d'une fiche de
l'arbre est celui que carnet connaît (`GrampsArbre` : attribut de Gramps posé par la bascule, sinon poignée Gramps ; alias
« id fusionné » traduits par Carnet.liaisons).
"""
from __future__ import annotations

import re

from . import liaisons
from .carnet import Carnet, ErreurCarnet
from .normalisation import anniversaire
from .sorties import personnes_ha


def _deces_propres(c: Carnet) -> dict[str, str]:
    """uid → décès tel que carnet le sait LUI-MÊME : la carte iCloud, puis la case cochée à la main. Jamais ce que
    carnet a recopié de l'arbre (origine « arbre ») : Racines comparerait l'arbre à son propre écho."""
    res = {l["uid"]: l["date"] or "" for l in c.base.tous("SELECT uid, date FROM deces WHERE origine != 'arbre'")}
    for uid, f in c.fiches().items():
        if f.get("deces"):
            res[uid] = f["deces"]
    return res


def contacts(c: Carnet) -> dict:
    """Fiches de personnes (avec un prénom) : nom, naissance telle qu'iCloud la garde (« AAAA-MM-JJ » ou « --MM-JJ »),
    décès connu, lien à l'arbre (alias traduits), lien Immich, proche. Ni téléphone, ni adresse."""
    morts = _deces_propres(c)
    fiches = c.fiches()
    res = []
    for p in personnes_ha(c):
        f = fiches.get(p["carnet_id"]) or {}
        if not (f.get("prenom") or "").strip():
            continue
        res.append({"uid": p["carnet_id"], "nom": p["nom_carnet"], "prenom": f.get("prenom", ""),
                    "nom_famille": f.get("nom", ""), "naissance": anniversaire(f.get("anniversaire") or ""),
                    "decede": p["carnet_id"] in morts, "deces": morts.get(p["carnet_id"], ""),
                    "arbre": p["arbre_id"] or "", "immich_id": p["immich_id"] or "", "proche": p["proche"],
                    # 3.21 : groupes iCloud de la fiche (ceux que carnet lit sur les cartes de groupe), triés
                    "groupes": sorted(set(f.get("groupes") or []), key=str.casefold)})
    return {"contacts": res}


def groupes(c: Carnet) -> dict:
    """3.21 : les groupes iCloud connus de carnet (cartes de groupe, groupes d'origine, groupes lus sur les fiches) et,
    pour chacun, le nombre de fiches de personnes avec un prénom (les mêmes que `contacts`). Triés par nom.
    Racines s'en sert pour choisir les groupes montrés dans « Contacts carnet hors de l'arbre »."""
    from .groupes import _noms
    nombre = {n: 0 for n in _noms(c)}
    for f in c.fiches().values():
        if not (f.get("prenom") or "").strip() or f.get("foyer"):
            continue
        for g in set(f.get("groupes") or []):
            nombre[g] = nombre.get(g, 0) + 1
    return {"groupes": [{"nom": n, "nombre": nombre[n]} for n in sorted(nombre, key=str.casefold)]}


def lier(c: Carnet, uid: str, tid: str) -> dict:
    c.exiger_ecriture("carnet")
    if uid not in c.fiches():
        raise ErreurCarnet("Contact inconnu de carnet.")
    if c.fiches()[uid].get("foyer"):
        raise ErreurCarnet("Cette fiche est un foyer, pas une personne : relie l'un de ses membres.")
    if not tid:
        raise ErreurCarnet("Identifiant de l'arbre manquant.")
    # Comparer APRÈS traduction des alias « id fusionné » : un contact relié par un ancien identifiant tient déjà
    # cette fiche, même si l'identifiant brut diffère.
    for autre, lien in c.liaisons().items():
        if autre != uid and lien.get("arbre") == tid:
            nom = c.fiches().get(autre, {})
            raise ErreurCarnet("Cette fiche de l'arbre est déjà liée à "
                               f"{(nom.get('prenom', '') + ' ' + nom.get('nom', '')).strip() or 'un autre contact'} : "
                               "délie-la d'abord.")
    liaisons.lier(c, uid, "arbre", tid)
    c.oublier("liens")                       # la nouvelle fiche doit être lue tout de suite, pas dans 26 h
    return {"ok": True}


def retirer(c: Carnet, uid: str, tid: str) -> dict:
    """Retire la liaison uid → tid si c'est bien elle (Annuler dans Racines). Rien n'est noté comme refusé."""
    c.exiger_ecriture("carnet")
    ligne = c.base.un("SELECT ext_id FROM liaisons WHERE uid = ? AND service = 'arbre'", (uid,))
    if not ligne or ligne["ext_id"] != tid:
        return {"ok": True, "retire": False}
    c.base.executer("DELETE FROM liaisons WHERE uid = ? AND service = 'arbre' AND ext_id = ?", (uid, tid))
    c.oublier()
    c.oublier("liens")
    return {"ok": True, "retire": True}


def _annee_perdue(date: str, propre: str) -> bool:
    """iCloud prend les années 1604 et avant, et 1900, pour « année inconnue » : une telle date perdrait son année."""
    return bool(re.match(r"^\d{4}-", date or "")) and propre.startswith("--")


def ecrire_date(c: Carnet, uid: str, champ: str, date: str, attendu: str | None = None) -> dict:
    """La date tranchée par le propriétaire dans Racines, écrite dans iCloud (l'arbre, Racines l'écrit lui-même).
    `attendu` : la valeur de carnet que le propriétaire avait sous les yeux ; si elle a changé depuis (modifiée sur
    l'iPhone), rien n'est écrit."""
    if uid not in c.fiches():
        raise ErreurCarnet("Contact inconnu de carnet.")
    if champ not in ("naissance", "deces"):
        raise ErreurCarnet("Champ inconnu (naissance ou deces).")
    if c.fiches()[uid].get("foyer"):
        raise ErreurCarnet("Cette fiche est un foyer, pas une personne.")
    propre = anniversaire(date or "")
    if not propre:
        raise ErreurCarnet("Date non reconnue.")
    if _annee_perdue(date, propre):
        raise ErreurCarnet("iCloud ne garde pas cette année (1900, ou 1604 et avant) : la date n'est pas écrite.")
    if attendu is not None:
        actuel = (anniversaire(c.fiche(uid).get("anniversaire") or "") if champ == "naissance"
                  else _deces_propres(c).get(uid, ""))
        if (actuel or "") != (attendu or ""):
            raise ErreurCarnet("La date a changé dans carnet depuis l'affichage : relis « À traiter » avant de trancher.")
    if champ == "naissance":
        c.exiger_ecriture("iCloud")
        from .actions import _etag, valider
        f = c.fiche(uid)
        if (f.get("anniversaire") or "") == propre:
            return {"ok": True, "date": propre, "ecrit": False}
        f["anniversaire"] = propre
        valider(c, uid, f, origine="Racines", motif="date de naissance", etag_vu=_etag(c, uid))
        return {"ok": True, "date": propre, "ecrit": True}
    from . import famille
    r = famille.ecrire_partout(c, "deces", date, [uid])
    return {"ok": True, "date": r.get("date", date), "ecrit": bool(r.get("fiches"))}
