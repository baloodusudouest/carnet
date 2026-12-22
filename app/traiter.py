"""Boîte « À traiter » : tout ce qui attend une décision du propriétaire, au même endroit.

Deux sortes de points :
- enregistrés au moment où ils arrivent (modifié / créé / supprimé sur l'iPhone, conflit
  d'écriture, changement LinkedIn, fiche importée) ;
- calculés à partir de l'état actuel (doublons, forme du nom ou des numéros, émoji sans son
  groupe, liaison proposée, date de naissance à trancher, nom à reporter dans Immich (celui de
  l'arbre se corrige dans Racines), liens familiaux).
Un point écarté (« Ignorer », « Pas lui », « Pas la même personne ») n'est plus reproposé.
"""
from __future__ import annotations

import hashlib
import json

from . import fiches as F, normalisation
from .modele import nom_affiche
from .temps import iso, maintenant

TITRES = {
    "iphone_modifiee": "Modifiée sur l'iPhone", "iphone_nouvelle": "Nouvelle sur l'iPhone",
    "iphone_supprimee": "Supprimée sur l'iPhone", "conflit": "Conflit d'écriture", "import": "Fiche importée",
    "linkedin": "Changement LinkedIn", "doublon": "Doublon possible", "forme": "Mise en forme",
    "liaison": "Liaison à confirmer", "date": "Date de naissance à trancher",
    "nom": "Nom à reporter", "relations": "Liens familiaux", "reseau": "Réseau à rattacher",
    "mariage": "Date de mariage manquante", "societe": "Société écrite de plusieurs façons",
    "portables": "Plusieurs portables : lequel est travail, lequel mobile ?",
    "genre": "Femme ou homme ?", "lien_genre": "Lien à accorder au genre",
    "proposition_invite": "Proposition d'un invité",              # 3.6 : arbre de Sillage
    "arbre_partage": "Deux contacts sur la même personne de l'arbre",   # 3.19 : après une fusion dans Racines
    "foyer": "Plusieurs personnes sur une fiche ?",                     # 3.27
}
ORDRE = list(TITRES)
# 3.23 : les désaccords qu'on ne tranchait qu'en écrivant dans l'arbre (dates de mariage ou de décès différentes,
# genre différent, conjoint manquant dans l'arbre ; cachés depuis la 3.15) n'existent plus : Racines les tranche.
ENREGISTRES = {"iphone_modifiee", "iphone_nouvelle", "iphone_supprimee", "conflit", "import", "linkedin", "reseau",
               "proposition_invite"}


# 2.9 : une tuile par type de chose à traiter. « incomplet » et « sans_groupe » ne sont pas des points
# mais des listes de fiches ; « sans_groupe » compte dans le chiffre de l'onglet, « incomplet » non.
TUILES = [
    ("icloud", "Changé sur l'iPhone", {"iphone_modifiee", "iphone_nouvelle", "iphone_supprimee", "conflit"}),
    ("sans_groupe", "Pas de groupe", set()),
    ("immich", "Immich non synchronisé", {"liaison"}),
    ("arbre", "Racines non synchronisé", {"relations", "mariage"}),
    ("doublons", "Doublons", {"doublon", "arbre_partage"}),
    ("societes", "Sociétés", {"societe"}),
    ("foyers", "Foyers possibles", {"foyer"}),                 # 3.27
    ("forme", "Mise en forme", {"forme", "portables"}),
    ("liens", "Liens à corriger", {"lien_genre"}),             # 2.22
    ("genre", "Genre à préciser", {"genre"}),                  # 2.22.3 : toutes les personnes sans genre, hors compteur
    ("reseaux", "Réseaux", {"reseau"}),
    ("imports", "Imports", {"import", "linkedin"}),
    ("incomplet", "Contact incomplet", set()),
    ("sans_anniversaire", "Sans anniversaire", set()),   # 2.21 : personnes des scans de Millésime sans date de naissance
    ("evenements", "Événements à rattacher", set()),     # 3.1 : personnes envoyées par une appli et non reconnues
    ("propositions", "Propositions d'invités", {"proposition_invite"}),   # 3.6 : arbre de Sillage
    ("lieux", "Lieux à préciser", set()),                # 3.24 : placés au centre de la commune ou introuvables
]


HORS_COMPTEUR = ("incomplet", "sans_anniversaire", "genre", "lieux")     # tuiles qui ne comptent pas dans le chiffre de l'onglet


PROPRES_A_UNE_PERSONNE = {"date", "nom", "relations", "liaison", "genre", "mariage", "lien_genre", "arbre_partage",
                          "reseau"}


def tuile_de(p: dict) -> str:
    """Tuile d'un point. Un nom à reporter va au service concerné (l'arbre s'il est en cause, sinon Immich) ; une date
    de naissance à trancher va à Immich (3.20 : Racines seul juge les dates de l'arbre)."""
    m, d = p["motif"], p.get("donnees") or {}
    if m == "nom":
        return "arbre" if d.get("service") == "arbre" else "immich"
    if m == "date":
        return "immich"
    return next((cle for cle, _, motifs in TUILES if m in motifs), "forme")


def tuiles(c) -> list[dict]:
    """[{cle, nom, nombre, compte}] : ce que montre la grille d'« À traiter » (types vides compris,
    l'interface ne montre que ceux qui ont quelque chose)."""
    from . import attentes
    par: dict[str, int] = {}
    for p in liste(c):
        par[p["tuile"]] = par.get(p["tuile"], 0) + 1
    par["sans_groupe"] = next((l["nombre"] for l in attentes.lignes(c) if l["cle"] == attentes.SANS_GROUPE), 0)
    par["incomplet"] = attentes.total(c)["incompletes"]
    from . import millesime
    par["sans_anniversaire"] = len(millesime.sans_anniversaire(c))
    from . import evenements
    par["evenements"] = len(evenements.a_rattacher(c))
    from . import lieux
    par["lieux"] = len(lieux.a_preciser(c))
    return [{"cle": cle, "nom": nom, "nombre": par.get(cle, 0), "compte": cle not in HORS_COMPTEUR}
            for cle, nom, _ in TUILES]


def empreinte(objet) -> str:
    return hashlib.sha1(json.dumps(objet, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def ajouter(cx, motif: str, uid: str | None, cle: str, donnees: dict, remplacer: bool = False) -> bool:
    """Ajoute un point (dans une transaction ouverte). Faux si déjà écarté ou déjà présent."""
    if cx.execute("SELECT 1 FROM ignores WHERE motif = ? AND cle = ?", (motif, cle)).fetchone():
        return False
    sql = "INSERT OR REPLACE" if remplacer else "INSERT OR IGNORE"
    cx.execute(f"{sql} INTO a_traiter(uid, motif, cle, donnees, cree_le) VALUES (?,?,?,?,?)",
               (uid, motif, cle, json.dumps(donnees, ensure_ascii=False), iso(maintenant())))
    return True


def _ignores(c) -> set[tuple[str, str]]:
    return {(l["motif"], l["cle"]) for l in c.base.tous("SELECT motif, cle FROM ignores")}


def calcules(c) -> list[dict]:
    """Points calculés, d'après les fiches et les données d'Immich et de l'arbre déjà en mémoire."""
    from . import liaisons
    fiches = c.fiches()
    ignores = _ignores(c)
    res = []

    def point(motif, uid, cle, donnees):
        # 3.27 : rien de ce qui est propre à une personne n'est demandé sur un foyer
        if motif in PROPRES_A_UNE_PERSONNE and fiches.get(uid, {}).get("foyer"):
            return
        if (motif, cle) not in ignores:
            res.append({"motif": motif, "uid": uid, "cle": cle, "donnees": donnees})

    distincts = {tuple(k.split("|", 1)) for m, k in ignores if m == "doublon"}
    from . import foyers
    du_foyer = {frozenset((f, m)) for f, membres in foyers.carte(c).items() for m in membres}
    for p in c.memo("doublons", lambda: F.paires_doublons(fiches, distincts)):
        if frozenset((p["a"], p["b"])) in du_foyer:     # 3.27 : un foyer partage le fixe et l'adresse de ses membres
            continue
        point("doublon", p["a"], F.cle_paire(p["a"], p["b"]), p)
    textes = {l["uid"]: l["texte"] for l in c.base.tous("SELECT uid, texte FROM fiches")}
    for uid, f in fiches.items():
        ecarts = F.ecarts_de_forme(textes.get(uid, ""), f)
        if ecarts:
            point("forme", uid, f"{uid}|{empreinte(ecarts)}", {"ecarts": ecarts})
        # 2.18 : plusieurs portables sans « travail » ET « mobile » parmi eux : lequel est le pro, lequel le perso ?
        # 2.24 : une Apple Watch, un fax ou un pager ne sont pas « l'autre portable » de la personne
        portables = [t for t in f.get("telephones") or [] if t.get("valide") and
                     t.get("type") not in ("apple watch", "pager", "fax domicile", "fax travail") and
                     (t.get("nature_choisie") or normalisation.nature(t.get("valeur", ""))) == "mobile"]
        if len(portables) >= 2 and not {"travail", "mobile"} <= {t.get("type") for t in portables}:
            point("portables", uid, f"{uid}|{empreinte(sorted(t['valeur'] for t in portables))}",
                  {"numeros": [{"valeur": t["valeur"], "affichage": t.get("affichage") or t["valeur"],
                                "type": t.get("type") or "autre"} for t in portables]})
    # 3.19 (choix du propriétaire, 13/12/2026) : une fusion de deux fiches dans Racines peut relier deux contacts à la même
    # personne de l'arbre (liaisons traduites par l'alias « id fusionné ») : carnet le signale.
    par_arbre: dict[str, list[str]] = {}
    for uid, l in c.liaisons().items():
        if l.get("arbre") and uid in fiches:
            par_arbre.setdefault(l["arbre"], []).append(uid)
    for tid, uids in par_arbre.items():
        if len(uids) < 2:
            continue
        uids = sorted(uids)
        point("arbre_partage", uids[0], f"{tid}|{'|'.join(uids)}",
              {"arbre": tid, "a": uids[0], "b": uids[1],
               "noms": [nom_affiche(fiches[u]) for u in uids]})
    for p in foyers.possibles(c):
        point("foyer", p["uid"], p["uid"], {"personnes": p["personnes"]})
    from . import genres
    for p in genres.points(c):
        point(p["motif"], p["uid"], p["cle"], p["donnees"])
    from . import societes
    for p in societes.points(c):
        point(p["motif"], p["uid"], p["cle"], p["donnees"])
    d = c.memo_present("liens", liaisons.DUREE_CACHE)
    if d:
        for p in liaisons.propositions(c, d):
            point("liaison", p["uid"], f"{p['uid']}|{p['immich']['id']}", p)
        for p in liaisons.dates(c, d):
            point("date", p["uid"], f"{p['uid']}|{empreinte(p['valeurs'])}", p)
        for p in liaisons.renommages(c, d):
            point("nom", p["uid"], f"{p['uid']}|{p['service']}|{p['actuel']}", p)
        for p in liaisons.relations(c, d):
            point("relations", p["uid"], f"{p['uid']}|{empreinte(p['ajouts'])}", p)
        from . import famille
        for p in famille.examiner(c, d)["points"]:
            point(p["motif"], p["uid"], p["cle"], p["donnees"])
    return res


def liste(c) -> list[dict]:
    fiches = c.fiches()
    points = [{"motif": l["motif"], "uid": l["uid"], "cle": l["cle"], "donnees": json.loads(l["donnees"]),
               "cree_le": l["cree_le"]} for l in c.base.tous("SELECT * FROM a_traiter ORDER BY id")]
    points += calcules(c)
    for p in points:
        f = fiches.get(p["uid"]) if p["uid"] else None
        if p["motif"] == "iphone_supprimee":
            f = p["donnees"].get("fiche")
        elif p["motif"] == "import":
            f = p["donnees"].get("fiche")
        p["nom"] = nom_affiche(f) if f else "(contact inconnu)"
        if p["motif"] == "societe":
            p["nom"] = p["donnees"]["variantes"][0]["nom"]     # le point porte le nom de la société, pas d'une fiche
        if p["motif"] == "proposition_invite" and not f:
            p["nom"] = p["donnees"].get("nom") or "(personne de l'arbre)"     # 3.6 : personne de l'arbre sans fiche
        p["titre"] = TITRES.get(p["motif"], p["motif"])
        p["id"] = f"{p['motif']}:{p['cle']}"
        p["tuile"] = tuile_de(p)
        if p["motif"] == "doublon":
            autre = fiches.get(p["donnees"]["b"])
            p["autre"] = nom_affiche(autre) if autre else ""
    return sorted(points, key=lambda p: (ORDRE.index(p["motif"]) if p["motif"] in ORDRE else 99, p["nom"].casefold()))


def compte(c) -> dict:
    tous = liste(c)
    par = {}
    for p in tous:
        par[p["motif"]] = par.get(p["motif"], 0) + 1
    from . import attentes
    sans_groupe = next((l["nombre"] for l in attentes.lignes(c) if l["cle"] == attentes.SANS_GROUPE), 0)
    # 2.9 : une fiche sans groupe est une décision à prendre ; elle compte dans le chiffre de l'onglet
    # 2.22.3 : le genre à préciser (une question par personne) ne compte pas : il gonflerait le chiffre de plusieurs centaines
    points = sum(1 for p in tous if p["tuile"] not in HORS_COMPTEUR)
    from . import evenements
    a_rattacher = len(evenements.a_rattacher(c))    # 3.1 : une décision à prendre, compte dans le chiffre
    return {"total": points + sans_groupe + a_rattacher, "points": points, "sans_groupe": sans_groupe,
            "evenements": a_rattacher, "par_motif": par}


def trouver(c, ident: str) -> dict:
    from .carnet import ErreurCarnet
    for p in liste(c):
        if p["id"] == ident:
            return p
    raise ErreurCarnet("Ce point a déjà été traité.")


def retirer(c, motif: str, cle: str) -> None:
    c.base.executer("DELETE FROM a_traiter WHERE motif = ? AND cle = ?", (motif, cle))
    c.oublier()


def ignorer(c, motif: str, cle: str) -> None:
    with c.base.transaction() as cx:
        cx.execute("INSERT OR IGNORE INTO ignores(motif, cle, le) VALUES (?,?,?)", (motif, cle, iso(maintenant())))
        cx.execute("DELETE FROM a_traiter WHERE motif = ? AND cle = ?", (motif, cle))
    c.oublier()
