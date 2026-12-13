"""Ce que carnet écrit tout seul depuis la 2.8 : la fête, et les dates de famille (mariage, décès) lues dans l'arbre.

Deux interrupteurs, éteints à la livraison : « fetes » et « famille ». Tant qu'un interrupteur est
éteint, rien n'est écrit et `apercu` dit ce qui le serait.

Dates de famille (3.23 : l'arbre, lu dans Gramps Web et géré par Racines, n'est plus jamais écrit par carnet) :
- une date de l'arbre absente de la carte iCloud d'une personne reliée y est copiée ; remplir, jamais écraser ;
- une date présente sur la carte et absente de l'arbre, ou différente, se corrige dans Racines (Racines seul juge
  ces désaccords) ;
- une date effacée d'un côté n'est jamais effacée de l'autre.
Le mariage vit sur le couple dans l'arbre, et sur la carte de chaque conjoint relié dans iCloud. Le divorce est
seulement lu. Chaque écriture automatique est inscrite avec la valeur d'avant (table `automatiques`) et peut être
défaite (dans iCloud).
"""
from __future__ import annotations

from . import attentes, fetes, icloud, traiter
from .carddav import ErreurICloud
from .carnet import Carnet, ErreurCarnet
from .fiches import date_lisible
from .garde import DANS_RACINES
from .liens import ErreurLien
from .modele import nom_affiche
from .temps import iso, maintenant

INTERRUPTEURS = {"fetes": "Écrire les fêtes dans iCloud",
                 "famille": "Écrire dans iCloud les mariages et décès de l'arbre (Racines)"}
REVUE = ("iphone_modifiee", "iphone_nouvelle", "conflit")


# ----------------------------------------------------------------- interrupteurs

def actif(c: Carnet, quoi: str) -> bool:
    return bool(c.base.lire(f"auto_{quoi}", False))


def regler(c: Carnet, quoi: str, oui: bool) -> dict:
    if quoi not in INTERRUPTEURS:
        raise ErreurCarnet("Interrupteur inconnu.")
    c.base.ecrire(f"auto_{quoi}", bool(oui))
    c.base.noter("automatique", f"« {INTERRUPTEURS[quoi]} » : {'allumé' if oui else 'éteint'}")
    c.oublier()
    return {"ok": True, "actif": bool(oui)}


# ----------------------------------------------------------------- lecture de l'arbre

def _complete(date: str) -> bool:
    return len(date or "") == 10


def _reliees(c: Carnet) -> dict[str, str]:
    """id dans l'arbre → uid de la fiche reliée."""
    return {v["arbre"]: u for u, v in c.liaisons().items() if v.get("arbre") and u in c.fiches()}


def couples(d: dict) -> list[dict]:
    """Couples de l'arbre : [{a, b, mariage, divorce}] avec a < b."""
    vus: dict[tuple[str, str], dict] = {}
    for r in d.get("relations", []):
        if r.get("type") != "SPOUSE_OF" or r["de"] == r["vers"]:
            continue
        a, b = sorted((r["de"], r["vers"]))
        x = vus.setdefault((a, b), {"a": a, "b": b, "mariage": "", "divorce": ""})
        x["mariage"] = x["mariage"] or r.get("mariage", "")
        x["divorce"] = x["divorce"] or r.get("divorce", "")
    return list(vus.values())


def _arbre_parle(d: dict | None) -> bool:
    """L'arbre a répondu en entier à la dernière lecture (sinon on garde le dernier état connu)."""
    if not d or not d.get("arbre"):
        return False
    # Seules les erreurs de l'arbre comptent : une panne d'Immich ne doit pas bloquer les dates de famille
    return d["arbre_ok"] if "arbre_ok" in d else not d.get("erreurs")


def memoriser(c: Carnet, d: dict | None) -> None:
    """Garde le dernier état lu dans l'arbre : couples (mariage, divorce) et décès. Si l'arbre
    n'a pas répondu, rien ne bouge : un décès connu reste connu, les annonces ne reprennent pas."""
    if not _arbre_parle(d):
        return
    maintenant_ = iso(maintenant())
    reliees = _reliees(c)
    with c.base.transaction() as cx:
        for x in couples(d):
            cx.execute("INSERT INTO unions(a, b, mariage, divorce, lu_le) VALUES (?,?,?,?,?) "
                       "ON CONFLICT(a, b) DO UPDATE SET mariage = excluded.mariage, divorce = excluded.divorce, "
                       "lu_le = excluded.lu_le", (x["a"], x["b"], x["mariage"] or None, x["divorce"] or None, maintenant_))
        morts = {reliees[t]: date for t, date in d.get("deces_arbre", {}).items() if t in reliees}
        cx.execute("DELETE FROM deces WHERE origine = 'arbre'")
        for uid, date in morts.items():
            cx.execute("INSERT OR IGNORE INTO deces(uid, date, origine, le) VALUES (?,?,?,?)",
                       (uid, date if date != "inconnue" else None, "arbre", maintenant_))
    c.oublier("decedes")
    c.oublier("bilans")
    c.oublier("completude")
    c.oublier("contacts")


def divorces(c: Carnet) -> set[str]:
    """uid des fiches dont le couple est divorcé d'après le dernier état lu."""
    reliees = _reliees(c)
    res = set()
    for l in c.base.tous("SELECT a, b FROM unions WHERE divorce IS NOT NULL"):
        res |= {reliees[t] for t in (l["a"], l["b"]) if t in reliees}
    return res


def conjoints(c: Carnet) -> dict[str, str]:
    """uid → uid du conjoint, d'après le dernier état lu dans l'arbre (les deux ont une fiche reliée,
    couple non divorcé)."""
    reliees = _reliees(c)
    res: dict[str, str] = {}
    for l in c.base.tous("SELECT a, b FROM unions WHERE divorce IS NULL"):
        if l["a"] in reliees and l["b"] in reliees:
            res[reliees[l["a"]]] = reliees[l["b"]]
            res[reliees[l["b"]]] = reliees[l["a"]]
    return res


def marquer_decede(c: Carnet, uid: str, oui: bool) -> dict:
    """Case « décédé(e) » d'une fiche quand la date n'est pas connue. Reste dans carnet."""
    c.fiche(uid)
    if oui:
        c.base.executer("INSERT OR IGNORE INTO deces(uid, date, origine, le) VALUES (?, NULL, 'main', ?)",
                        (uid, iso(maintenant())))
    else:
        c.base.executer("DELETE FROM deces WHERE uid = ? AND origine = 'main'", (uid,))
    c.oublier()
    return {"ok": True, "decede": uid in attentes.decedes(c)}


# ----------------------------------------------------------------- ce qui serait écrit

def _action(sujet: str, uid: str, nom: str, avant: str, apres: str) -> dict:
    """Une écriture dans iCloud (3.23 : carnet n'écrit plus que là)."""
    quoi = {"fete": "Fête", "mariage": "Mariage", "deces": "Décès"}[sujet]
    return {"service": "icloud", "sujet": sujet, "cible": uid, "uid": uid, "nom": nom, "avant": avant, "apres": apres,
            "texte": f"{quoi} de {nom} : {date_lisible(apres)}, écrit dans iCloud"}


def fetes_a_ecrire(c: Carnet) -> list[dict]:
    """Fiches dont un groupe attend la fête, qui n'en ont pas sur leur carte et dont le prénom est
    au calendrier. Une fête écrite par carnet suit le prénom s'il est corrigé ; une fête saisie
    à la main ne bouge jamais."""
    tableau, morts = attentes.par_groupe(c), attentes.decedes(c)
    ecrites = {l["cible"]: l["apres"] for l in c.base.tous(
        "SELECT cible, apres FROM automatiques WHERE sujet = 'fete' AND service = 'icloud' AND defaite IS NULL ORDER BY id")}
    res = []
    for uid, f in c.fiches().items():
        if uid in morts or "fete" not in attentes.attendues(f, tableau):
            continue
        calendrier = fetes.pour(f.get("prenom") or "")
        actuelle = f.get("fete") or ""
        if not calendrier or actuelle == calendrier:
            continue
        if actuelle and ecrites.get(uid) != actuelle:
            continue                                   # saisie à la main : on n'y touche pas
        res.append(_action("fete", uid, nom_affiche(f), actuelle, calendrier))
    return sorted(res, key=lambda x: x["nom"].casefold())


def _unions(c: Carnet) -> dict[tuple[str, str], dict]:
    return {(l["a"], l["b"]): dict(l) for l in c.base.tous("SELECT * FROM unions")}


def examiner(c: Carnet, d: dict | None) -> dict:
    """{actions, points} pour les dates de famille, d'après les fiches et la dernière lecture de l'arbre. Sans réponse
    complète de l'arbre : ni action ni point. 3.23 : les actions n'écrivent que dans iCloud (dates de l'arbre absentes
    de la carte) ; un désaccord, ou une date seulement sur la carte, se corrige dans Racines (aucun point ici)."""
    actions: list[dict] = []
    points: list[dict] = []
    if not _arbre_parle(d):
        return {"actions": actions, "points": points}
    fiches, reliees, memo = c.fiches(), _reliees(c), _unions(c)
    noms = {p["id"]: p["nom"] for p in d["arbre"]}
    for x in couples(d):
        uids = [reliees[t] for t in (x["a"], x["b"]) if t in reliees]
        if not uids:
            continue
        m = x["mariage"]
        if m and not _complete(m):
            continue                                   # date partielle dans l'arbre : on n'y touche pas
        cartes = {u: fiches[u].get("mariage") or "" for u in uids}
        valeurs = sorted({v for v in [m, *cartes.values()] if v})
        couple = " et ".join(noms.get(t, "?") for t in (x["a"], x["b"]))
        cle = f"{x['a']}|{x['b']}"
        if not valeurs:
            if not (memo.get((x["a"], x["b"])) or {}).get("sans") and not x["divorce"]:
                points.append({"motif": "mariage", "uid": uids[0], "cle": cle,
                               "donnees": {"a": x["a"], "b": x["b"], "couple": couple}})
        elif len(valeurs) == 1 and m:
            for u in uids:
                if not cartes[u]:
                    actions.append(_action("mariage", u, nom_affiche(fiches[u]), "", m))
    for t, uid in reliees.items():
        arbre = d.get("deces_arbre", {}).get(t, "")
        if _complete(arbre) and not fiches[uid].get("deces"):
            actions.append(_action("deces", uid, nom_affiche(fiches[uid]), "", arbre))
    return {"actions": actions, "points": points}


def _raisons_generales(c: Carnet, d: dict | None) -> list[str]:
    """Pourquoi aucune date de l'arbre n'est écrite dans iCloud, dit en clair (2.8.3). Une ligne par cause."""
    raisons = []
    if c.cfg.lecture_seule:
        raisons.append("carnet est en lecture seule (MAISON_LECTURE_SEULE ou CARNET_LECTURE_SEULE) : rien n'est écrit dans iCloud.")
    if not c.cfg.arbre_utilisateur:
        return raisons + ["L'arbre (Racines) n'est pas configuré : CARNET_GRAMPS_PASSWORD manque dans la stack."]
    if d is None:
        return raisons + ["L'arbre n'a pas encore été relu depuis le démarrage : appuie sur « Vérifier » dans Connexion › Racines, ou attends la nuit."]
    if not _arbre_parle(d):
        return raisons + ["L'arbre n'a pas répondu en entier à la dernière lecture"
                          + (f" ({d['erreur_arbre']})" if d.get("erreur_arbre") else "") + " : rien n'est accordé tant qu'il ne répond pas."]
    return raisons


def pourquoi_rien(c: Carnet, d: dict | None) -> list[str]:
    """Quand rien n'est écrit : la raison, dite en clair (2.8.3). 3.23 : une date sur la carte qui manque dans l'arbre
    n'y part plus (elle se corrige dans Racines) ; restent les causes générales et les fiches en relecture."""
    raisons = _raisons_generales(c, d)
    if d is None or not _arbre_parle(d) or not c.cfg.arbre_utilisateur:
        return raisons
    fiches = c.fiches()
    reliees = set(_reliees(c).values())
    for uid in sorted(_en_revue(c) & reliees, key=lambda u: nom_affiche(fiches[u]).casefold()):
        raisons.append(f"{nom_affiche(fiches[uid])} attend ta relecture dans « À traiter » (modifiée sur l'iPhone) : "
                       "carnet n'écrit pas sur sa carte en attendant.")
    return raisons[:12]


# ----------------------------------------------------------------- 3.5 : conjoint nommé sur la fiche

LIENS_CONJOINT = ("conjoint", "partenaire", "mari", "épouse")


def conjoint_nomme(c: Carnet, uid: str) -> str | None:
    """uid du conjoint nommé sur la fiche (nom associé de type conjoint, partenaire, mari ou épouse), quand ce nom est
    porté par une seule autre fiche ; None sinon."""
    from .normalisation import cle_texte
    fiches = c.fiches()
    f = fiches.get(uid) or {}
    noms = [n.get("valeur") or "" for n in f.get("noms_associes") or [] if (n.get("type") or "") in LIENS_CONJOINT]
    if not noms:
        return None
    par_nom: dict[str, list[str]] = {}
    for u, g in fiches.items():
        if u != uid:
            par_nom.setdefault(cle_texte(nom_affiche(g)), []).append(u)
    for n in noms:
        trouves = par_nom.get(cle_texte(n), [])
        if len(trouves) == 1:
            return trouves[0]
    return None


def _ajouter_nom_conjoint(c: Carnet, uid: str, autre_nom: str) -> bool:
    """Nom associé « conjoint » sur la carte iCloud de `uid`, s'il n'y est pas déjà. Vrai si la carte a été écrite."""
    from .normalisation import cle_texte
    f = c.fiche(uid)
    noms = list(f.get("noms_associes") or [])
    if any(cle_texte(n.get("valeur") or "") == cle_texte(autre_nom) for n in noms):
        return False
    fiche = {k: v for k, v in f.items() if k != "a_photo"}
    fiche["noms_associes"] = noms + [{"valeur": autre_nom, "type": "conjoint"}]
    icloud.ecrire(c, uid, fiche, origine="carnet", motif="conjoint")
    return True


def lier_conjoint(c: Carnet, uid: str, autre: str) -> dict:
    """Après une date de mariage saisie avec son conjoint (fiche › Modifier) : « conjoint » écrit sur les deux cartes
    iCloud s'il manque. Le couple de l'arbre se crée dans Racines (3.23 : carnet n'écrit pas l'arbre)."""
    fiches = c.fiches()
    if uid not in fiches or autre not in fiches or uid == autre:
        raise ErreurCarnet("Conjoint inconnu.")
    c.exiger_ecriture("iCloud")
    n1, n2 = nom_affiche(fiches[uid]), nom_affiche(fiches[autre])
    with c.ecriture(attendre=5):
        ecrites = int(_ajouter_nom_conjoint(c, uid, n2)) + int(_ajouter_nom_conjoint(c, autre, n1))
    c.oublier()
    debut = f"« conjoint » écrit sur {ecrites} carte(s) iCloud. " if ecrites else ""
    return {"ok": True, "message": f"{debut}Le couple de l'arbre {DANS_RACINES[0].lower()}{DANS_RACINES[1:]}"}


def apercu(c: Carnet) -> dict:
    """Pour l'écran Réglages : par interrupteur, s'il est allumé et ce que carnet écrirait."""
    from . import liaisons
    d = c.memo_present("liens", liaisons.DUREE_CACHE)
    etat = examiner(c, d)
    return {"fetes": {"nom": INTERRUPTEURS["fetes"], "actif": actif(c, "fetes"), "actions": fetes_a_ecrire(c)},
            "famille": {"nom": INTERRUPTEURS["famille"], "actif": actif(c, "famille"),
                        "actions": etat["actions"], "arbre": _arbre_parle(d), "raisons": pourquoi_rien(c, d),
                        "points": len(etat["points"])}}


# ----------------------------------------------------------------- vérification (2.8.5)

ETATS = {"identique": "Identiques", "vide": "Vides des deux côtés", "carnet_seul": "Dans carnet seulement",
         "arbre_seul": "Dans l'arbre seulement", "different": "Différentes", "incomplet": "Incomplètes d'un côté"}
SUJETS = {"naissance": "Naissance", "mariage": "Mariage", "deces": "Décès"}


def _comparer(carnet: str, arbre: str) -> str:
    """État d'une date entre la fiche et l'arbre. « incomplet » : les deux côtés se recoupent mais
    l'un n'a pas tout (fiche sans année, ou arbre qui n'a que l'année ou le mois) : rien ne se
    contredit, rien n'est à écrire d'office."""
    if arbre == "inconnue":                    # décès enregistré sans date dans l'arbre
        return "incomplet" if carnet else "arbre_seul"
    if not carnet and not arbre:
        return "vide"
    if not arbre:
        return "carnet_seul"
    if not carnet:
        return "arbre_seul"
    if carnet == arbre:
        return "identique"
    if carnet.startswith("--") and len(arbre) == 10 and arbre[5:] == carnet[2:]:
        return "incomplet"
    if len(arbre) < 10 and len(carnet) == 10 and carnet.startswith(arbre):
        return "incomplet"
    return "different"


def verifier(c: Carnet, rafraichir: bool = True) -> dict:
    """Compare, date par date, les fiches reliées à l'arbre et l'arbre lui-même : naissance et
    décès par personne, mariage par couple. L'arbre est relu à l'instant (rafraichir). Rien n'est
    écrit. Chaque écart dit ce qui va se passer : écriture prévue dans iCloud, point dans « À traiter »,
    correction dans Racines, ou interrupteur éteint."""
    from . import liaisons
    d = liaisons.donnees(c, rafraichir=rafraichir)
    if not _arbre_parle(d):
        return {"arbre": False, "raison": d.get("erreur_arbre") or (d.get("erreurs") or ["L'arbre n'a pas répondu."])[0],
                "le": d.get("le")}
    fiches, reliees = c.fiches(), _reliees(c)
    allume = actif(c, "famille")
    a_traiter = {(p["motif"], p["uid"]) for p in traiter.liste(c)}
    bilan = {s: {e: 0 for e in ETATS} for s in SUJETS}
    ecarts: list[dict] = []

    def suite(sujet: str, etat: str, uid: str) -> str:
        if etat == "incomplet":
            return "Rien n'est fait d'office : complète la date du côté où elle manque."
        if sujet == "naissance":
            if ("date", uid) in a_traiter:
                return "Un point t'attend dans « À traiter »."
            return "La fiche sera complétée la nuit." if etat == "arbre_seul" else DANS_RACINES
        if etat in ("different", "carnet_seul"):
            return DANS_RACINES                   # 3.23 : carnet n'écrit plus l'arbre ; Racines tranche
        if not allume:
            return "L'écriture des dates de l'arbre dans iCloud est éteinte : rien ne sera écrit tant que tu ne l'allumes pas."
        return "Sera écrit dans iCloud."

    def noter(sujet, etat, uid, nom, carnet, arbre):
        bilan[sujet][etat] += 1
        if etat not in ("identique", "vide"):
            ecarts.append({"sujet": sujet, "libelle": SUJETS[sujet], "etat": etat, "etat_libelle": ETATS[etat], "uid": uid, "nom": nom,
                           "carnet": date_lisible(carnet) if carnet else "", "arbre": "sans date" if arbre == "inconnue"
                           else (date_lisible(arbre) if len(arbre) in (7, 10) and "-" in arbre[:3] or len(arbre) == 10 else arbre),
                           "suite": suite(sujet, etat, uid)})

    for t, uid in sorted(reliees.items(), key=lambda x: nom_affiche(fiches[x[1]]).casefold()):
        f, nom = fiches[uid], nom_affiche(fiches[uid])
        noter("naissance", _comparer(f.get("anniversaire") or "", d["naissances_arbre"].get(t, "")), uid, nom,
              f.get("anniversaire") or "", d["naissances_arbre"].get(t, ""))
        noter("deces", _comparer(f.get("deces") or "", d.get("deces_arbre", {}).get(t, "")), uid, nom,
              f.get("deces") or "", d.get("deces_arbre", {}).get(t, ""))
    noms = {p["id"]: p["nom"] for p in d["arbre"]}
    nb_couples = 0
    liste_couples: list[dict] = []     # 2.9.1 : chaque couple, avec la date de chaque côté
    for x in couples(d):
        uids = [reliees[t] for t in (x["a"], x["b"]) if t in reliees]
        if not uids:
            continue
        nb_couples += 1
        couple = " et ".join(noms.get(t, "?") for t in (x["a"], x["b"]))
        cartes = sorted({fiches[u].get("mariage") or "" for u in uids})
        if len([v for v in cartes if v]) > 1:
            etat, carnet = "different", " / ".join(date_lisible(v) for v in cartes if v)
            bilan["mariage"][etat] += 1
            ecarts.append({"sujet": "mariage", "libelle": "Mariage", "etat": etat, "etat_libelle": "Différentes entre les deux fiches",
                           "uid": uids[0], "nom": couple, "carnet": carnet, "arbre": date_lisible(x["mariage"]) if x["mariage"] else "",
                           "suite": suite("mariage", etat, uids[0])})
            liste_couples.append({"couple": couple, "uid": uids[0], "carnet": carnet,
                                  "arbre": date_lisible(x["mariage"]) if x["mariage"] else "", "etat": "Différentes entre les deux fiches"})
            continue
        carnet = next((v for v in cartes if v), "")
        etat = _comparer(carnet, x["mariage"])
        if etat == "identique" and "" in cartes and len(uids) > 1:
            etat = "arbre_seul"                # l'un des deux conjoints n'a pas encore la date sur sa fiche
        if etat == "vide" and (x["divorce"] or (_unions(c).get((x["a"], x["b"])) or {}).get("sans")):
            etat = "identique"                    # pas de mariage ni PACS déclaré, ou couple divorcé sans date : rien d'attendu
        noter("mariage", etat, uids[0], couple, carnet, x["mariage"])
        sans = (_unions(c).get((x["a"], x["b"])) or {}).get("sans")
        liste_couples.append({"couple": couple, "uid": uids[0], "carnet": date_lisible(carnet) if carnet else "",
                              "arbre": date_lisible(x["mariage"]) if _complete(x["mariage"]) else (x["mariage"] or ""),
                              "etat": "Pas de mariage ni PACS" if sans and not carnet and not x["mariage"]
                              else "Divorcés" if x["divorce"] and not carnet and not x["mariage"]
                              else "Date à saisir (À traiter)" if etat == "vide" else ETATS[etat]})
    return {"arbre": True, "le": d.get("le"), "personnes": len(reliees), "couples": nb_couples, "actif": allume,
            "bilan": [{"sujet": s, "libelle": SUJETS[s], "sur": len(reliees) if s != "mariage" else nb_couples,
                       "identiques": bilan[s]["identique"], "vides": bilan[s]["vide"],
                       "ecarts": sum(n for e, n in bilan[s].items() if e not in ("identique", "vide"))} for s in SUJETS],
            "ecarts": sorted(ecarts, key=lambda e: (list(SUJETS).index(e["sujet"]), e["nom"].casefold())),
            "sans_fiche": len(d["arbre"]) - len(reliees),
            "liste_couples": sorted(liste_couples, key=lambda x: x["couple"].casefold())}


# ----------------------------------------------------------------- écritures

def _noter(c: Carnet, a: dict) -> None:
    c.base.executer("INSERT INTO automatiques(le, service, sujet, cible, avant, apres) VALUES (?,?,?,?,?,?)",
                    (iso(maintenant()), a["service"], a["sujet"], a["cible"], a["avant"] or None, a["apres"]))


def _en_revue(c: Carnet) -> set[str]:
    return {l["uid"] for l in c.base.tous(f"SELECT uid FROM a_traiter WHERE motif IN {REVUE}")}


def _ecrire_cartes(c: Carnet, actions: list[dict], bilan: dict, plafond: int, motif: str) -> None:
    """Une seule écriture par fiche (fête, mariage et décès réunis), sous le plafond de la nuit."""
    par_uid: dict[str, list[dict]] = {}
    for a in actions:
        par_uid.setdefault(a["uid"], []).append(a)
    en_revue = _en_revue(c)
    for uid, lot in sorted(par_uid.items()):
        if uid in en_revue:
            continue                                   # fiche en attente de relecture : jamais touchée
        if bilan["ecrites"] >= plafond:
            bilan["reportees"] += 1
            continue
        f = c.fiches().get(uid)
        if not f:
            continue
        fiche = {k: v for k, v in f.items() if k != "a_photo"}
        faites = []
        for a in lot:
            if (fiche.get(a["sujet"]) or "") == a["avant"]:      # revérifié au moment d'écrire
                fiche[a["sujet"]] = a["apres"]
                faites.append(a)
        if not faites:
            continue
        try:
            icloud.ecrire(c, uid, fiche, origine="nuit", motif=motif)
            bilan["ecrites"] += 1
            for a in faites:
                _noter(c, a)
        except (ErreurCarnet, ErreurICloud) as exc:
            bilan["details"].append(str(exc))


def accorder_maintenant(c: Carnet, forcer: bool = False) -> dict:
    """Dates de famille de l'arbre écrites dans iCloud tout de suite, sans attendre la nuit (2.8.3) : depuis le
    bouton de Réglages ou « Synchroniser » (Connexion › Racines). Ne fait rien si l'interrupteur est éteint. L'arbre
    est relu juste avant."""
    from . import liaisons
    from .nuit import PLAFOND
    bilan = {"ecrites": 0, "reportees": 0, "details": []}
    if not forcer and not actif(c, "famille"):
        return {**bilan, "message": "L'écriture des dates de l'arbre dans iCloud est éteinte (Connexion › Racines, "
                                    "interrupteur « la nuit ») : rien n'a été écrit."}
    c.exiger_ecriture("iCloud")
    with c.ecriture(attendre=5):
        d = liaisons.donnees(c, rafraichir=True)
        appliquer(c, d, bilan, PLAFOND, fetes_aussi=False, forcer=forcer)
    c.oublier()
    message = f"Dates de famille : {bilan['ecrites']} fiche(s) écrite(s) dans iCloud"
    if bilan["details"]:
        message += " ; " + " ; ".join(bilan["details"][:2])
    elif not bilan["ecrites"]:
        raisons = pourquoi_rien(c, d)
        message += " ; " + (raisons[0] if raisons else "rien à accorder")
    return {**bilan, "message": message + ("" if message.endswith(".") else ".")}


def appliquer(c: Carnet, d: dict | None, bilan: dict, plafond: int, fetes_aussi: bool = True, forcer: bool = False) -> None:
    """La nuit, après les écritures sûres : fêtes puis dates de famille de l'arbre, si leur interrupteur est
    allumé. Verrou d'écriture déjà pris. 3.23 : iCloud seulement (l'arbre n'est jamais écrit par carnet)."""
    memoriser(c, d)
    if fetes_aussi and actif(c, "fetes"):
        _ecrire_cartes(c, fetes_a_ecrire(c), bilan, plafond, "fête")
    if not (forcer or actif(c, "famille")) or not _arbre_parle(d):
        return
    _ecrire_cartes(c, examiner(c, d)["actions"], bilan, plafond, "date de famille")


# ----------------------------------------------------------------- réponses de Julien (À traiter)

def ecrire_partout(c: Carnet, sujet: str, date: str, uids: list[str]) -> dict:
    """Une date choisie par Julien (ou tranchée dans Racines), écrite sur les cartes iCloud (elle remplace ce qui s'y
    trouve). 3.23 : jamais dans l'arbre (Racines l'écrit lui-même)."""
    from .normalisation import anniversaire
    propre = anniversaire(date or "")
    if not _complete(propre):
        raise ErreurCarnet("Date non reconnue : écris par exemple 15/03/1985.")
    c.exiger_ecriture("iCloud")
    ecrites = 0
    with c.ecriture(attendre=5):
        for uid in uids:
            f = c.fiche(uid)
            if (f.get(sujet) or "") == propre:
                continue
            fiche = {k: v for k, v in f.items() if k != "a_photo"}
            fiche[sujet] = propre
            icloud.ecrire(c, uid, fiche, origine="À traiter", motif="date de mariage" if sujet == "mariage" else "date de décès")
            ecrites += 1
    c.oublier()
    return {"ok": True, "date": propre, "fiches": ecrites}


def sans_union(c: Carnet, a: str, b: str, oui: bool = True) -> dict:
    """« Pas de mariage ni PACS » : la question n'est plus posée pour ce couple."""
    c.base.executer("INSERT INTO unions(a, b, sans, lu_le) VALUES (?,?,?,?) "
                    "ON CONFLICT(a, b) DO UPDATE SET sans = excluded.sans", (a, b, 1 if oui else 0, iso(maintenant())))
    c.oublier()
    return {"ok": True}


def sans_union_declaree(c: Carnet) -> set[str]:
    """uid des fiches d'un couple pour lequel Julien a répondu « pas de mariage ni PACS »."""
    reliees = _reliees(c)
    res = set()
    for l in c.base.tous("SELECT a, b FROM unions WHERE sans = 1"):
        res |= {reliees[t] for t in (l["a"], l["b"]) if t in reliees}
    return res


# ----------------------------------------------------------------- écrit par carnet tout seul

def journal(c: Carnet, limite: int = 200) -> list[dict]:
    fiches = c.fiches()
    res = []
    for l in c.base.tous("SELECT * FROM automatiques ORDER BY id DESC LIMIT ?", (limite,)):
        f = fiches.get(l["cible"])
        quoi = {"fete": "Fête", "mariage": "Mariage", "deces": "Décès", "naissance": "Naissance"}.get(l["sujet"], l["sujet"])
        if not f and l["sujet"] == "naissance":       # écrite dans Immich (ou l'arbre, avant la 3.15) : retrouver la fiche reliée
            uid = next((u for u, v in c.liaisons().items() if v.get(l["service"]) == l["cible"]), None)
            f = fiches.get(uid) if uid else None
        res.append({"id": l["id"], "le": l["le"], "service": l["service"], "sujet": l["sujet"],
                    "nom": nom_affiche(f) if f else ("un couple de l'arbre" if "|" in l["cible"] else "une personne de l'arbre"),
                    "uid": l["cible"] if f else None, "avant": l["avant"] or "", "apres": l["apres"] or "",
                    "texte": f"{quoi} : {date_lisible(l['apres'] or '')}"
                             + (f" (avant : {date_lisible(l['avant'])})" if l["avant"] else ""),
                    "defaite": l["defaite"],
                    # 3.23 : une écriture faite dans l'arbre avant la 3.15 ne se défait plus ici (Racines)
                    "defaisable": l["service"] in ("icloud", "immich") and not l["defaite"]})
    return res


def defaire(c: Carnet, ident: int) -> dict:
    """Remet la valeur d'avant. Refusé si la valeur a changé depuis : carnet ne défait que ce
    qu'il a lui-même écrit."""
    l = c.base.un("SELECT * FROM automatiques WHERE id = ?", (ident,))
    if not l or l["defaite"]:
        raise ErreurCarnet("Cette écriture a déjà été défaite.")
    sujet, avant, apres = l["sujet"], l["avant"] or "", l["apres"] or ""
    if l["service"] not in ("icloud", "immich"):
        # 3.23 : écriture faite dans l'arbre avant la 3.15 : carnet n'écrit plus l'arbre
        return {"ok": True, "defaite": False, "message": DANS_RACINES}
    if sujet == "naissance":
        # Naissance écrite dans Immich par « Synchroniser » : la date y est retirée
        from . import liaisons
        c.exiger_ecriture("Immich")
        try:
            im = c.immich()
            try:
                im.maj_naissance(l["cible"], None)
            finally:
                im.fermer()
        except ErreurLien as exc:
            raise ErreurCarnet(str(exc))
        liaisons._maj_cache(c, "immich", l["cible"], naissance="")
        c.base.executer("UPDATE automatiques SET defaite = ? WHERE id = ?", (iso(maintenant()), ident))
        c.oublier()
        return {"ok": True}
    with c.ecriture(attendre=5):
        f = c.fiche(l["cible"])
        if (f.get(sujet) or "") != apres:
            raise ErreurCarnet("Cette date a changé depuis : rien n'est défait. Corrige-la sur la fiche.")
        fiche = {k: v for k, v in f.items() if k != "a_photo"}
        fiche[sujet] = avant
        icloud.ecrire(c, l["cible"], fiche, origine="État", motif="écriture automatique défaite")
    c.base.executer("UPDATE automatiques SET defaite = ? WHERE id = ?", (iso(maintenant()), ident))
    # Défaire une fête ou une date de famille coupe son interrupteur : sinon la nuit la réécrirait
    regler(c, "fetes" if sujet == "fete" else "famille", False)
    c.oublier()
    return {"ok": True}


__all__ = ["INTERRUPTEURS", "actif", "regler", "apercu", "appliquer", "examiner", "memoriser", "fetes_a_ecrire",
           "conjoint_nomme", "lier_conjoint",
           "ecrire_partout", "verifier", "sans_union", "sans_union_declaree", "divorces", "marquer_decede", "journal", "defaire"]
