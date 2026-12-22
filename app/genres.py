"""2.22 : le genre d'une personne (homme, femme, autre) et les liens familiaux accordés au genre.

Le genre n'est pas dans la carte iCloud (l'iPhone ne l'affiche pas) : il vit dans la base de carnet.
- arbre → carnet : à chaque lecture de l'arbre (Gramps Web, Racines), le genre des personnes reliées est repris,
  sauf si le propriétaire l'a choisi lui-même dans carnet (origine « main », jamais écrasée).
- carnet n'écrit jamais le genre dans l'arbre (3.15, retiré du code en 3.23) : un désaccord se corrige dans Racines ;
  la fiche dit ce que dit l'arbre quand il dit autre chose.

Le genre décide du libellé d'un lien : frère / sœur / « frère ou sœur », père / mère / parent.
Un lien déjà écrit qui ne s'accorde pas devient une ligne dans « À traiter » ; carnet ne corrige
rien tout seul.
"""
from __future__ import annotations

from .carnet import Carnet, ErreurCarnet
from .modele import nom_affiche
from .normalisation import cle_texte
from .temps import iso, maintenant

GENRES = {"femme": "Femme", "homme": "Homme", "autre": "Autre"}
DE_ARBRE = {"FEMALE": "femme", "MALE": "homme", "OTHER": "autre"}

FRATRIE_NEUTRE = "frère ou sœur"
FRATRIE = {"femme": "sœur", "homme": "frère", "autre": FRATRIE_NEUTRE}
PARENT = {"femme": "mère", "homme": "père", "autre": "parent"}


def accorde(type_: str, genre: str) -> str:
    """Le libellé qu'un lien doit porter pour une personne de ce genre (inchangé hors fratrie et parents)."""
    if genre not in GENRES:
        return type_
    if type_ in FRATRIE.values():
        return FRATRIE[genre]
    if type_ in PARENT.values():
        return PARENT[genre]
    return type_


# ----------------------------------------------------------------- lecture

def tous(c: Carnet) -> dict[str, dict]:
    """uid → {genre, origine} (« main » : choisi dans carnet ; « arbre » : lu dans l'arbre)."""
    return c.memo("genres", lambda: {l["uid"]: {"genre": l["genre"], "origine": l["origine"]}
                                     for l in c.base.tous("SELECT uid, genre, origine FROM genres")})


def de(c: Carnet, uid: str) -> str:
    return (tous(c).get(uid) or {}).get("genre", "")


def _reliees(c: Carnet) -> dict[str, str]:
    """id dans l'arbre → uid de la fiche reliée."""
    return {v["arbre"]: u for u, v in c.liaisons().items() if v.get("arbre") and u in c.fiches()}


def _arbre_parle(d: dict | None) -> bool:
    if not d or not d.get("arbre"):
        return False
    return d["arbre_ok"] if "arbre_ok" in d else not d.get("erreurs")


def memoriser(c: Carnet, d: dict | None) -> None:
    """Après une lecture complète de l'arbre : le genre des personnes reliées est repris. Un genre
    choisi dans carnet reste tel quel."""
    if not _arbre_parle(d):
        return
    reliees = _reliees(c)
    lus = {reliees[p["id"]]: DE_ARBRE[p["genre"]] for p in d["arbre"]
           if p["id"] in reliees and p.get("genre") in DE_ARBRE}
    le = iso(maintenant())
    with c.base.transaction() as cx:
        cx.execute("DELETE FROM genres WHERE origine = 'arbre'")
        for uid, genre in lus.items():
            cx.execute("INSERT OR IGNORE INTO genres(uid, genre, origine, le) VALUES (?,?,'arbre',?)", (uid, genre, le))
    c.oublier("genres")


def par_arbre(c: Carnet, d: dict) -> dict[str, str]:
    """id dans l'arbre → genre retenu par carnet (celui de la fiche reliée, sinon celui de l'arbre)."""
    connus, reliees = tous(c), _reliees(c)
    res = {}
    for p in d.get("arbre", []):
        uid = reliees.get(p["id"])
        res[p["id"]] = (connus.get(uid) or {}).get("genre") or DE_ARBRE.get(p.get("genre", ""), "")
    return res


def fiche(c: Carnet, uid: str) -> dict:
    """Pour l'écran de la fiche : le genre retenu, d'où il vient, et ce que dit l'arbre s'il dit autre chose."""
    from . import liaisons
    connu = tous(c).get(uid) or {}
    d = c.memo_present("liens", liaisons.DUREE_CACHE) or {}
    tid = c.liaison(uid).get("arbre")
    arbre = next((DE_ARBRE.get(p.get("genre", ""), "") for p in d.get("arbre", []) if p["id"] == tid), "")
    return {"valeur": connu.get("genre", ""), "origine": connu.get("origine", ""),
            "arbre": arbre if arbre and arbre != connu.get("genre") else "", "choix": GENRES}


# ----------------------------------------------------------------- noms associés → fiches

def cibles(c: Carnet, uid: str, f: dict, index: dict[str, set[str]] | None = None) -> list[str | None]:
    """Pour chaque nom associé de la fiche, la fiche qui porte ce nom, si une seule le porte (comparé
    sans accents ni casse, sur le nom affiché puis le surnom). Sinon None : le nom reste du texte."""
    index = index if index is not None else _index(c)
    res = []
    for n in f.get("noms_associes") or []:
        trouves = index.get(cle_texte(n.get("valeur", "")), set()) - {uid}
        res.append(next(iter(trouves)) if len(trouves) == 1 else None)
    return res


def _index(c: Carnet) -> dict[str, set[str]]:
    """Nom (sans accents ni casse) → uid des fiches qui le portent."""
    index: dict[str, set[str]] = {}
    for u, x in c.fiches().items():
        for t in {cle_texte(nom_affiche(x)), cle_texte(x.get("surnom") or "")} - {""}:
            index.setdefault(t, set()).add(u)
    return index


# ----------------------------------------------------------------- À traiter

def points(c: Carnet) -> list[dict]:
    """Deux sortes de points :
    - « lien_genre » : un lien de fratrie ou de parent qui ne s'accorde pas au genre connu de la
      personne (frère → sœur, « frère ou sœur » → frère, parent → mère…) ;
    - « genre » : toute personne (fiche avec un prénom ou un nom ; pas une entreprise seule) dont
      le genre est inconnu (2.22.3 ; avant : seulement celles notées « frère »). Le point dit sur
      quelles fiches elle est notée « frère », et le genre que son prénom laisse supposer."""
    return c.memo("genres_points", lambda: _points(c))


def _points(c: Carnet) -> list[dict]:
    connus, fiches, index = tous(c), c.fiches(), _index(c)
    res: list[dict] = []
    a_preciser: dict[str, list[dict]] = {}
    for uid, f in fiches.items():
        if f.get("foyer") or not f.get("noms_associes"):
            continue
        for n, cible in zip(f["noms_associes"], cibles(c, uid, f, index)):
            type_ = n.get("type") or ""
            if not cible or (type_ not in FRATRIE.values() and type_ not in PARENT.values()):
                continue
            genre = (connus.get(cible) or {}).get("genre", "")
            voulu = accorde(type_, genre)
            if voulu != type_:
                res.append({"motif": "lien_genre", "uid": uid, "cle": f"{uid}|{cle_texte(n['valeur'])}|{type_}|{voulu}",
                            "donnees": {"valeur": n["valeur"], "de": type_, "vers": voulu, "cible": cible, "genre": genre}})
            elif not genre and type_ in ("frère", FRATRIE_NEUTRE):
                a_preciser.setdefault(cible, []).append({"fiche": nom_affiche(f), "type": type_})
    # 2.31.5 : plus de genre proposé d'après le prénom (gender-guesser, GPLv3, retiré) : le propriétaire choisit à la main
    for uid, f in fiches.items():
        if uid in connus or f.get("foyer") or not (f.get("prenom") or f.get("nom")):
            continue
        res.append({"motif": "genre", "uid": uid, "cle": uid,
                    "donnees": {"notes": sorted(a_preciser.get(uid, []), key=lambda x: x["fiche"].casefold())}})
    return res


def definir_lot(c: Carnet, choix: dict[str, str]) -> int:
    """Plusieurs genres d'un coup (propositions validées par lot), dans la base de carnet."""
    le = iso(maintenant())
    fiches = c.fiches()
    faits = 0
    with c.base.transaction() as cx:
        for uid, genre in choix.items():
            if uid in fiches and genre in GENRES:
                cx.execute("INSERT INTO genres(uid, genre, origine, le) VALUES (?,?,'main',?) ON CONFLICT(uid) DO UPDATE "
                           "SET genre = excluded.genre, origine = 'main', le = excluded.le", (uid, genre, le))
                faits += 1
    c.oublier()
    return faits


# ----------------------------------------------------------------- choix du propriétaire (dans carnet seulement)

def definir(c: Carnet, uid: str, genre: str) -> dict:
    """Genre choisi par le propriétaire (« » : retirer son choix). Reste dans carnet (l'arbre se corrige dans Racines)."""
    c.fiche(uid)
    genre = (genre or "").strip().lower()
    if genre and genre not in GENRES:
        raise ErreurCarnet("Genre inconnu : femme, homme ou autre.")
    if genre:
        c.base.executer("INSERT INTO genres(uid, genre, origine, le) VALUES (?,?,'main',?) ON CONFLICT(uid) DO UPDATE "
                        "SET genre = excluded.genre, origine = 'main', le = excluded.le", (uid, genre, iso(maintenant())))
    else:
        c.base.executer("DELETE FROM genres WHERE uid = ? AND origine = 'main'", (uid,))
        from . import liaisons
        memoriser(c, c.memo_present("liens", liaisons.DUREE_CACHE))      # le genre de l'arbre reprend sa place
    c.oublier()
    return {"ok": True, "genre": fiche(c, uid), "message": "Genre enregistré." if genre else "Genre retiré."}


def corriger_lien(c: Carnet, uid: str, d: dict) -> dict:
    """La fiche avec le lien accordé (frère → sœur…), prête à être validée."""
    f = c.fiche(uid)
    trouve = False
    liens = []
    for n in f.get("noms_associes") or []:
        if not trouve and cle_texte(n.get("valeur", "")) == cle_texte(d["valeur"]) and n.get("type") == d["de"]:
            n, trouve = {**n, "type": d["vers"]}, True
        liens.append(n)
    if not trouve:
        raise ErreurCarnet("Ce lien n'est plus sur la fiche.")
    f["noms_associes"] = liens
    return f
