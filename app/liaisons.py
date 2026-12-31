"""Liaisons entre les fiches et les personnes d'Immich (visages) et de l'arbre (Gramps Web, géré par Racines).

- liaison sûre (faite seule la nuit) : même nom, unique des deux côtés, même date de naissance
  complète ; la personne de l'arbre suit si elle porte ce visage Immich dans l'arbre ;
- liaison approchante (nom proche ≥ 80 %) : proposée dans « À traiter » ;
- une personne d'Immich ou de l'arbre n'est liée qu'à une seule fiche ; « Pas lui » et « Délier »
  la refusent pour cette fiche, définitivement.
Les données d'Immich et de l'arbre sont gardées 26 h. carnet n'écrit jamais dans l'arbre (3.23).
"""
from __future__ import annotations

import logging
from collections import defaultdict

from rapidfuzz import fuzz

from . import historique
from .carnet import Carnet, ErreurCarnet
from .liens import ErreurLien, relations_de
from .modele import nom_affiche
from .normalisation import cle_texte
from .temps import iso, maintenant

log = logging.getLogger("carnet")
DUREE_CACHE = 26 * 3600
SEUIL_PROCHE = 80


def donnees(c: Carnet, rafraichir: bool = False) -> dict:
    """{immich: [...], arbre: [...], relations: [...], naissances_arbre: {id: date}, deces_arbre: {id: date},
    arbre_ok, erreur_arbre, erreurs: [...], le}."""
    if rafraichir:
        c.oublier("liens")

    def calcul():
        res = {"immich": [], "arbre": [], "relations": [], "naissances_arbre": {}, "deces_arbre": {}, "erreurs": [],
               "le": iso(maintenant())}
        if c.cfg.immich_cle:
            im = c.immich()
            try:
                res["immich"] = im.personnes()
            except ErreurLien as exc:
                res["erreurs"].append(str(exc))
            finally:
                im.fermer()
        if c.cfg.arbre_utilisateur:
            res["arbre_ok"] = True
            try:
                tm = c.arbre()
                res["arbre"] = tm.personnes()
                res["relations"] = tm.relations()
                lies = {l["ext_id"] for l in c.base.tous("SELECT ext_id FROM liaisons WHERE service = 'arbre'")}
                for p in res["arbre"]:
                    if p["id"] in lies:   # dates gardées seulement pour les personnes liées
                        try:
                            ev = tm.evenements(p["id"])
                            res["naissances_arbre"][p["id"]] = ev["naissance"]
                            if ev["deces"]:
                                res["deces_arbre"][p["id"]] = ev["deces"]
                        except ErreurLien as exc:
                            res["erreurs"].append(str(exc))
                            res["arbre_ok"], res["erreur_arbre"] = False, str(exc)
                            break
            except ErreurLien as exc:
                res["erreurs"].append(str(exc))
                res["arbre_ok"], res["erreur_arbre"] = False, str(exc)
            from . import famille
            famille.memoriser(c, res)   # dernier état connu des couples et des décès (2.8)
            from . import genres
            genres.memoriser(c, res)    # 2.22 : genre des personnes reliées
        return res
    return c.memo("liens", calcul, duree=DUREE_CACHE)


def _refus(c: Carnet) -> set[tuple[str, str, str]]:
    return {(l["uid"], l["service"], l["ext_id"]) for l in c.base.tous("SELECT * FROM refus")}


def _date_complete(texte: str) -> str:
    t = (texte or "")[:10]
    return t if len(t) == 10 and t[4] == "-" and not t.startswith("--") else ""


def sures(c: Carnet, d: dict | None = None) -> list[dict]:
    """Liaisons Immich exactes, pas encore faites : [{uid, immich, arbre|None}]."""
    d = d or donnees(c)
    fiches = c.fiches()
    liees = c.liaisons()
    pris_immich = {v["immich"] for v in liees.values() if v.get("immich")}
    refus = _refus(c)
    par_nom_fiche: dict[str, list[str]] = defaultdict(list)
    for uid, f in fiches.items():
        if not f.get("foyer"):                  # 3.27 : un foyer n'est pas une personne d'Immich ni de l'arbre
            par_nom_fiche[cle_texte(nom_affiche(f))].append(uid)
    par_nom_immich: dict[str, list[dict]] = defaultdict(list)
    for p in d["immich"]:
        par_nom_immich[cle_texte(p["nom"])].append(p)
    tree_par_immich = {p["immich"]: p for p in d["arbre"] if p.get("immich")}
    pris_tree = {v["arbre"] for v in liees.values() if v.get("arbre")}
    res = []
    for cle, personnes in par_nom_immich.items():
        uids = par_nom_fiche.get(cle, [])
        if len(personnes) != 1 or len(uids) != 1 or not cle:
            continue
        p, uid = personnes[0], uids[0]
        if liees.get(uid, {}).get("immich") or p["id"] in pris_immich or (uid, "immich", p["id"]) in refus:
            continue
        date_fiche, date_immich = _date_complete(fiches[uid].get("anniversaire", "")), _date_complete(p.get("naissance", ""))
        if not date_fiche or date_fiche != date_immich:
            continue
        t = tree_par_immich.get(p["id"])
        dans_arbre = t["id"] if t and t["id"] not in pris_tree and (uid, "arbre", t["id"]) not in refus \
            and not liees.get(uid, {}).get("arbre") else None
        res.append({"uid": uid, "immich": p["id"], "arbre": dans_arbre})
    return res


def lier(c: Carnet, uid: str, service: str, ext_id: str, statut: str = "confirmee") -> None:
    if service not in ("immich", "arbre"):
        raise ErreurCarnet("Service inconnu.")
    deja = c.base.un("SELECT uid FROM liaisons WHERE service = ? AND ext_id = ?", (service, ext_id))
    if deja and deja["uid"] != uid:
        nom = nom_affiche(c.fiches().get(deja["uid"], {})) if deja["uid"] in c.fiches() else "un autre contact"
        raise ErreurCarnet(f"Cette personne est déjà liée à {nom} : délie-la d'abord.")
    with c.base.transaction() as cx:
        cx.execute("INSERT OR REPLACE INTO liaisons(uid, service, ext_id, statut, le) VALUES (?,?,?,?,?)",
                   (uid, service, ext_id, statut, iso(maintenant())))
        cx.execute("DELETE FROM refus WHERE uid = ? AND service = ? AND ext_id = ?", (uid, service, ext_id))
        cx.execute("DELETE FROM a_traiter WHERE motif = 'liaison' AND uid = ?", (uid,))
    c.oublier()


def delier(c: Carnet, uid: str, service: str) -> None:
    """Défait une liaison ; la même personne n'est plus jamais proposée pour cette fiche."""
    ligne = c.base.un("SELECT ext_id, statut FROM liaisons WHERE uid = ? AND service = ?", (uid, service))
    if not ligne:
        return
    statut = ligne["statut"] or "confirmee"
    with c.base.transaction() as cx:
        cx.execute("DELETE FROM liaisons WHERE uid = ? AND service = ?", (uid, service))
        cx.execute("INSERT OR IGNORE INTO refus(uid, service, ext_id) VALUES (?,?,?)", (uid, service, ligne["ext_id"]))
    c.oublier()
    historique.noter_deliaison(c, uid, service, ligne["ext_id"], statut, annulable=service in ("immich", "arbre"))


def refuser(c: Carnet, uid: str, service: str, ext_id: str) -> None:
    c.base.executer("INSERT OR IGNORE INTO refus(uid, service, ext_id) VALUES (?,?,?)", (uid, service, ext_id))
    c.oublier()


def proches(c: Carnet, uid: str, d: dict | None = None) -> list[dict]:
    """Personnes d'Immich et de l'arbre au nom proche d'une fiche (pour « Lier » dans la fiche)."""
    d = d or donnees(c)
    f = c.fiches().get(uid)
    if not f or f.get("foyer"):
        return []
    nom = cle_texte(nom_affiche(f))
    liees = c.liaisons()
    pris = {(s, v[s]) for v in liees.values() for s in ("immich", "arbre") if v.get(s)}
    refus = _refus(c)
    res = []
    for service in ("immich", "arbre"):
        for p in d[service]:
            score = fuzz.token_sort_ratio(nom, cle_texte(p["nom"]))
            if score < SEUIL_PROCHE or (service, p["id"]) in pris or (uid, service, p["id"]) in refus:
                continue
            res.append({"service": service, "id": p["id"], "nom": p["nom"], "score": round(score),
                        "naissance": p.get("naissance") or d["naissances_arbre"].get(p["id"], "")})
    return sorted(res, key=lambda x: -x["score"])[:6]


def propositions(c: Carnet, d: dict | None = None) -> list[dict]:
    """Liaisons approchantes pour les fiches pas encore liées à Immich (une par fiche, la meilleure)."""
    d = d or donnees(c)
    if not d["immich"]:
        return []
    fiches = c.fiches()
    liees = c.liaisons()
    sures_uids = {s["uid"] for s in sures(c, d)}
    pris = {v["immich"] for v in liees.values() if v.get("immich")}
    refus = _refus(c)
    index: dict[str, list[dict]] = defaultdict(list)
    for p in d["immich"]:
        if p["id"] not in pris:
            for mot in cle_texte(p["nom"]).split():
                if len(mot) >= 3:
                    index[mot].append(p)
    res = []
    for uid, f in fiches.items():
        if liees.get(uid, {}).get("immich") or uid in sures_uids or f.get("foyer"):
            continue
        nom = cle_texte(nom_affiche(f))
        candidats = {p["id"]: p for mot in nom.split() for p in index.get(mot, [])}
        meilleur = None
        for p in candidats.values():
            if (uid, "immich", p["id"]) in refus:
                continue
            score = fuzz.token_sort_ratio(nom, cle_texte(p["nom"]))
            if score >= SEUIL_PROCHE and (not meilleur or score > meilleur["score"]):
                meilleur = {"id": p["id"], "nom": p["nom"], "score": round(score), "naissance": p.get("naissance", "")}
        if meilleur:
            res.append({"uid": uid, "immich": meilleur})
    return res


def dates(c: Carnet, d: dict | None = None) -> list[dict]:
    """Dates de naissance qui diffèrent entre la fiche et Immich (fiches liées). 3.20 : celles de l'arbre, Racines
    seul les juge."""
    d = d or donnees(c)
    im = {p["id"]: p for p in d["immich"]}
    res = []
    for uid, lien in c.liaisons().items():
        f = c.fiches().get(uid)
        if not f:
            continue
        valeurs = {"carnet": f.get("anniversaire", "")}
        if lien.get("immich") and lien["immich"] in im:
            valeurs["immich"] = (im[lien["immich"]].get("naissance") or "")[:10]
        connues = {v for v in valeurs.values() if v}
        if len(valeurs) < 2 or not connues:
            continue
        # Immich n'accepte qu'une date complète : sans aucune date complète (fiche
        # « --01-01 » et rien ailleurs), il n'y a rien à trancher ni à écrire ailleurs
        completes = {_date_complete(v) for v in connues} - {""}
        if not completes:
            continue
        # Fiche sans date et une seule valeur connue ailleurs : écrite seule la nuit
        if not valeurs["carnet"] and len(connues) == 1 and len(next(iter(connues))) == 10:
            continue
        if len(connues) > 1 or any(not v for v in valeurs.values()):
            res.append({"uid": uid, "valeurs": valeurs})
    return res


def dates_manquantes(c: Carnet, d: dict | None = None) -> list[dict]:
    """Fiches liées sans date de naissance, dont la date complète est connue sans conflit."""
    d = d or donnees(c)
    im = {p["id"]: p for p in d["immich"]}
    res = []
    for uid, lien in c.liaisons().items():
        f = c.fiches().get(uid)
        if not f or f.get("anniversaire") or f.get("foyer"):
            continue
        connues = set()
        if lien.get("immich") and lien["immich"] in im:
            connues.add(_date_complete(im[lien["immich"]].get("naissance", "")))
        if lien.get("arbre"):
            connues.add(_date_complete(d["naissances_arbre"].get(lien["arbre"], "")))
        connues.discard("")
        if len(connues) == 1:
            res.append({"uid": uid, "date": connues.pop()})
    return res


def renommages(c: Carnet, d: dict | None = None) -> list[dict]:
    """Personnes liées dont le nom, dans Immich ou dans l'arbre, n'est pas celui de la fiche : « Prénom NOM », et pour
    l'arbre le nom de naissance s'il est rempli. 3.28 : celui de l'arbre s'écrit aussi d'ici, par Racines (vers_racines)."""
    from . import vers_racines
    d = d or donnees(c)
    noms = {("immich", p["id"]): p["nom"] for p in d["immich"]}
    noms.update({("arbre", p["id"]): p["nom"] for p in d["arbre"]})
    gens = {p["id"]: p for p in d["arbre"]}
    res = []
    for uid, lien in c.liaisons().items():
        f = c.fiches().get(uid)
        if not f or not (f.get("prenom") or f.get("nom")):
            continue
        voulu = nom_affiche(f)
        for service in ("immich", "arbre"):
            actuel = noms.get((service, lien.get(service)))
            if not lien.get(service) or actuel is None:
                continue
            if service == "immich":
                if actuel != voulu:
                    res.append({"uid": uid, "service": service, "id": lien[service], "actuel": actuel, "voulu": voulu})
                continue
            pour_arbre = " ".join(x for x in vers_racines.nom_pour_arbre(f) if x)
            if actuel != pour_arbre:
                p = gens[lien[service]]
                res.append({"uid": uid, "service": service, "id": lien[service], "actuel": actuel, "voulu": pour_arbre,
                            "prenoms_arbre": p["prenoms"], "nom_arbre": p["nom_famille"],
                            "racines": vers_racines.ouvert(c), **vers_racines.examiner_nom(f, p)})
    return res


def relations(c: Carnet, d: dict | None = None) -> list[dict]:
    """Liens familiaux de l'arbre absents des noms associés de la fiche."""
    d = d or donnees(c)
    if not d["relations"]:
        return []
    from . import genres as G
    genres = G.par_arbre(c, d)      # 2.22 : le genre choisi dans carnet passe avant celui de l'arbre
    uid_par_tree = {v["arbre"]: u for u, v in c.liaisons().items() if v.get("arbre")}
    fiches = c.fiches()
    res = []
    for uid, lien in c.liaisons().items():
        tid = lien.get("arbre")
        f = fiches.get(uid)
        if not tid or not f:
            continue
        presents = {cle_texte(n["valeur"]) for n in f.get("noms_associes", [])}
        manquants = []
        for autre, type_ in relations_de(tid, d["relations"], genres):
            autre_uid = uid_par_tree.get(autre)
            if autre_uid and autre_uid in fiches:
                nom = nom_affiche(fiches[autre_uid])
                if cle_texte(nom) not in presents:
                    manquants.append({"valeur": nom, "type": type_})
        if manquants:
            res.append({"uid": uid, "ajouts": manquants})
    return res


def _maj_cache(c: Carnet, service: str, ext_id: str, **champs) -> None:
    """Après une écriture dans Immich : les données gardées en mémoire sont mises à jour sur place."""
    d = c.memo_present("liens", DUREE_CACHE)
    if not d:
        return
    for p in d[service]:
        if p["id"] == ext_id:
            p.update(champs)


def ecrire_partout(c: Carnet, uid: str, date: str) -> list[str]:
    """Date de naissance tranchée : écrite dans Immich (la fiche est écrite à part ; l'arbre, Racines l'écrit).
    Une date sans année n'y est pas écrite : Immich demande une date complète."""
    lien = c.liaison(uid)
    faits = []
    if date and not _date_complete(date):
        c.base.noter("liens", "Date sans année : gardée sur la fiche seulement (Immich demande l'année)",
                     {"uid": uid})
        return faits
    if lien.get("immich"):
        im = c.immich()
        try:
            im.maj_naissance(lien["immich"], date or None)
            faits.append("Immich")
            _maj_cache(c, "immich", lien["immich"], naissance=date)
        finally:
            im.fermer()
    c.base.noter("liens", f"Date de naissance écrite dans {', '.join(faits) or 'aucun service'}", {"uid": uid})
    return faits


def renommer(c: Carnet, uid: str, service: str) -> str:
    """Le nom de la fiche écrit dans Immich (3.23 : seulement Immich ; celui de l'arbre se corrige dans Racines)."""
    if service != "immich":
        raise ErreurCarnet("Seul le nom dans Immich s'écrit depuis carnet : celui de l'arbre se corrige dans Racines.")
    f = c.fiche(uid)
    lien = c.liaison(uid)
    if not lien.get(service):
        raise ErreurCarnet("Ce contact n'est pas lié à ce service.")
    voulu = nom_affiche(f)
    im = c.immich()
    try:
        im.renommer(lien["immich"], voulu)
    finally:
        im.fermer()
    _maj_cache(c, service, lien[service], nom=voulu)
    c.base.noter("liens", f"Nom écrit dans {service.capitalize()}", {"uid": uid})
    return voulu
