"""3.28.0 : corriger l'arbre depuis « À traiter » (décision du 31/12/2026).

carnet n'écrit toujours pas dans Gramps Web : il demande à Racines (`POST /externe/carnet/…`, Racines 0.13.0 ou plus), qui
écrit, note le geste à son Journal et sait l'annuler. Même jeton DÉDIÉ que dans l'autre sens, RACINES_CARNET_JETON ; vide :
rien n'est proposé, l'écran dit « Se corrige dans Racines. » comme avant.

L'arbre garde le nom de naissance, la fiche le nom porté aujourd'hui : le nom demandé à l'arbre est « Nom de naissance » de la
fiche s'il est rempli, sinon son nom, et dans ce cas remplacer un autre nom de famille se confirme.
"""
from __future__ import annotations

from collections import Counter

import httpx

from .carnet import Carnet, ErreurCarnet
from .normalisation import cle_texte


def ouvert(c: Carnet) -> bool:
    return bool(c.cfg.racines_jeton)


def _demander(c: Carnet, chemin: str, corps: dict) -> dict:
    c.exiger_ecriture("Racines")
    try:
        with httpx.Client(timeout=45, follow_redirects=False, transport=c.transports.get("racines")) as client:
            r = client.post(c.cfg.racines_url + "/externe/carnet/" + chemin, json=corps,
                            headers={"Authorization": f"Bearer {c.cfg.racines_jeton}"})
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise ErreurCarnet("Racines est injoignable : rien n'a été écrit.") from exc
    except httpx.HTTPError as exc:         # la demande est partie : le geste a pu être fait
        raise ErreurCarnet("Racines n'a pas répondu à temps. Regarde dans Racines si c'est écrit avant de recommencer.") from exc
    if r.status_code == 401:
        raise ErreurCarnet("Racines refuse le jeton : RACINES_CARNET_JETON doit être le même pour carnet et Racines.")
    if r.status_code in (404, 405):
        raise ErreurCarnet("Racines ne sait pas encore écrire à la demande de carnet : il faut Racines 0.13.0 ou plus, "
                           "avec RACINES_CARNET_JETON.")
    try:
        reponse = r.json()
    except ValueError:
        reponse = {}
    if r.status_code >= 400 or not isinstance(reponse, dict) or not reponse.get("ok"):
        motif = reponse.get("detail") if isinstance(reponse, dict) else ""
        raise ErreurCarnet(f"Racines a refusé : {motif}" if isinstance(motif, str) and motif
                           else f"Racines a répondu {r.status_code} : regarde dans Racines avant de recommencer.")
    return reponse


# ---------------------------------------------------------------- noms

def nom_pour_arbre(f: dict) -> tuple[str, str]:
    """(prénom, nom) que l'arbre devrait porter pour cette fiche : le nom de naissance d'abord."""
    return (f.get("prenom") or "").strip(), (f.get("nom_naissance") or "").strip() or (f.get("nom") or "").strip()


def _mots(texte: str) -> Counter:
    return Counter(cle_texte(texte).split())


def examiner_nom(f: dict, personne: dict) -> dict:
    """Ce que l'écran peut proposer pour un nom qui diffère : écrire dans l'arbre, ou garder celui de l'arbre ; et ce qui se
    confirme avant (rien n'est perdu en silence)."""
    prenom, nom = nom_pour_arbre(f)
    a_prenoms, a_nom = (personne.get("prenoms") or "").strip(), (personne.get("nom_famille") or "").strip()
    naissance = bool((f.get("nom_naissance") or "").strip())
    vers_arbre, vers_fiche = [], []
    if a_nom and cle_texte(a_nom) != cle_texte(nom) and not naissance:
        vers_arbre.append(f"Le nom de famille de l'arbre, « {a_nom} », sera remplacé par « {nom} ». Si « {a_nom} » est son nom de "
                          "naissance, mets-le plutôt dans « Nom de naissance » de la fiche : l'arbre le gardera.")
    # sans nom de famille dans l'arbre, le nom entier est souvent dans le prénom : il se compare alors au nom entier
    dans_arbre, garde = _mots(a_prenoms), _mots(prenom if a_nom else f"{prenom} {nom}")
    if sum(dans_arbre.values()) > sum(garde.values()) and dans_arbre - garde:
        vers_arbre.append(f"L'arbre a plus de prénoms (« {a_prenoms} ») : il ne gardera que « {prenom} ».")
    if a_nom and nom and cle_texte(a_nom) != cle_texte(nom):
        champ = "Le nom de naissance" if naissance else "Le nom"
        vers_fiche.append(f"{champ} de la fiche, « {nom} », sera remplacé par « {a_nom} » dans carnet et sur l'iPhone.")
    return {"naissance": naissance, "ecrivable": bool(prenom and nom),
            # sans nom de famille dans l'arbre, plusieurs mots dans le prénom : on ne sait pas où couper
            "gardable": bool(a_prenoms and (a_nom or len(a_prenoms.split()) == 1)),
            "confirmer_arbre": vers_arbre, "confirmer_fiche": vers_fiche}


def _verifier_vu(p: dict, valeur) -> bool:
    """`valeur` = {vu, confirme} : le nom affiché au moment du clic, et la confirmation. Rend la confirmation."""
    valeur = valeur if isinstance(valeur, dict) else {}
    if valeur.get("vu") != p["voulu"]:
        raise ErreurCarnet("La fiche a changé depuis l'affichage : recharge « À traiter ».")
    return valeur.get("confirme") is True


def ecrire_nom(c: Carnet, p: dict, valeur) -> dict:
    """Le nom de la fiche, écrit dans l'arbre par Racines."""
    confirme = _verifier_vu(p, valeur)
    if not p["ecrivable"]:
        raise ErreurCarnet("Il faut un prénom et un nom sur la fiche pour corriger l'arbre.")
    if p["confirmer_arbre"] and not confirme:
        return {"ok": False, "a_confirmer": p["confirmer_arbre"]}
    prenom, nom = nom_pour_arbre(c.fiche(p["uid"]))
    _demander(c, "nom", {"personne": p["id"], "attendu": p["actuel"], "prenoms": prenom, "nom": nom})
    from . import liaisons
    liaisons._maj_cache(c, "arbre", p["id"], nom=f"{prenom} {nom}", prenoms=prenom, nom_famille=nom)
    c.oublier()
    c.base.noter("liens", "Nom écrit dans l'arbre par Racines", {"uid": p["uid"]})
    return {"ok": True, "message": "Nom écrit dans Racines (Annuler : Journal de Racines)."}


def garder_nom(c: Carnet, p: dict, valeur) -> dict:
    """Le nom de l'arbre, écrit sur la fiche (iCloud). Un nom absent de l'arbre n'efface jamais celui de la fiche."""
    confirme = _verifier_vu(p, valeur)
    if not p["gardable"]:
        raise ErreurCarnet("Le prénom et le nom ne sont pas séparés dans l'arbre : corrige-les dans Racines.")
    if p["confirmer_fiche"] and not confirme:
        return {"ok": False, "a_confirmer": p["confirmer_fiche"]}
    from .actions import _etag, valider
    f = c.fiche(p["uid"])
    f["prenom"] = p["prenoms_arbre"]
    if p["nom_arbre"]:
        f["nom_naissance" if p["naissance"] else "nom"] = p["nom_arbre"]
    res = valider(c, p["uid"], f, origine="À traiter", motif="nom de l'arbre", etag_vu=_etag(c, p["uid"]))
    return {**res, "message": "Nom de l'arbre écrit sur la fiche." if p["nom_arbre"] else
            "Prénom de l'arbre écrit sur la fiche ; le nom de famille manque encore dans l'arbre."}


# ---------------------------------------------------------------- mariage

def ecrire_mariage(c: Carnet, a: str, b: str, date: str, uids: list[str]) -> dict:
    """La date saisie pour un couple sans date : dans l'arbre d'abord (Racines peut refuser : rien n'est alors écrit), puis sur
    la carte iCloud de chaque conjoint relié."""
    from . import famille, liaisons
    from .carddav import ErreurICloud
    from .normalisation import anniversaire
    propre = anniversaire(date or "")
    if not famille._complete(propre):
        raise ErreurCarnet("Date non reconnue : écris par exemple 15/03/1985.")
    c.exiger_ecriture("iCloud")
    annee, mois, jour = propre.split("-")
    _demander(c, "mariage", {"a": a, "b": b, "date": f"{jour}/{mois}/{annee}"})
    d = c.memo_present("liens", liaisons.DUREE_CACHE)
    if d:
        for r in d["relations"]:
            if r.get("type") == "SPOUSE_OF" and {r["de"], r["vers"]} == {a, b}:
                r["mariage"] = propre
        famille.memoriser(c, d)
    c.oublier()
    c.base.noter("liens", "Date de mariage écrite dans l'arbre par Racines", {"uids": uids})
    try:
        res = famille.ecrire_partout(c, "mariage", propre, uids)
    except (ErreurCarnet, ErreurICloud) as exc:
        raise ErreurCarnet(f"Date écrite dans Racines, mais pas sur toutes les fiches ({exc}). « Synchroniser » dans "
                           "Connexion › Racines la recopiera.") from exc
    return {**res, "message": "Date de mariage écrite dans Racines et dans iCloud."}
