"""Fiches « Foyer » (3.27.0, demande du propriétaire).

Une carte iCloud comme « Prénom & Prénom NOM » (le fixe de la maison, l'adresse commune) représente plusieurs personnes.
carnet la marque comme FOYER et la relie à des fiches personnes. Le lien est gardé dans la base de carnet seulement
(tables `foyers` et `foyers_membres`, par identifiant maison : il suit les fusions) : rien n'est ajouté à la carte iCloud,
et « Noms associés » (X-ABRELATEDNAMES) n'est ni lu ni écrit pour cela.

Un foyer n'est pas une personne : ni genre, ni anniversaire, ni fête, ni invité. Il garde ce qui est commun (téléphone,
adresse, e-mail). Rien n'est automatique : « Foyers possibles » propose, le propriétaire confirme ou refuse.
"""
from __future__ import annotations

import re

from . import journal as j_commun
from . import historique, personnes
from .carnet import Carnet, ErreurCarnet
from .modele import fiche_vide, nom_affiche
from .normalisation import cle_texte
from .temps import iso, maintenant

# Groupes du foyer qui ne passent pas à un membre créé depuis lui (ils désignent une fiche précise)
GROUPES_NON_REPRIS = ("moi", "urgence")


# ---------------------------------------------------------------- lire

def carte(c: Carnet) -> dict[str, list[str]]:
    """uid d'un foyer → uid de ses membres qui ont encore une fiche (dans l'ordre d'ajout)."""
    def calcul():
        fiches = c.fiches()
        res: dict[str, list[str]] = {uid: [] for uid, f in fiches.items() if f.get("foyer")}
        for l in c.base.tous("SELECT p.uid AS foyer, y.personne FROM foyers_membres y "
                             "JOIN personnes p ON p.id = y.foyer ORDER BY y.le, y.rowid"):
            membre = personnes.uid_de(c, l["personne"])
            if l["foyer"] in res and membre in fiches and membre not in res and membre not in res[l["foyer"]]:
                res[l["foyer"]].append(membre)
        return res
    return c.memo("foyers", calcul)


def membre_de(c: Carnet, uid: str) -> list[str]:
    """uid des foyers dont cette fiche est membre."""
    return [foyer for foyer, membres in carte(c).items() if uid in membres]


def pour_api(c: Carnet, uid: str, ids: dict[str, str]) -> dict:
    """{foyer, membres} d'une fiche, pour les applis lectrices (identifiants maison)."""
    membres = carte(c).get(uid)
    return {"foyer": membres is not None, "membres": [ids[u] for u in membres or [] if u in ids]}


def _etat(c: Carnet, pid: str) -> list[str] | None:
    """Membres (identifiants) du foyer `pid`, dans l'ordre d'ajout ; None si ce n'est pas un foyer."""
    if not c.base.un("SELECT 1 FROM foyers WHERE foyer = ?", (pid,)):
        return None
    return [l["personne"] for l in c.base.tous("SELECT personne FROM foyers_membres WHERE foyer = ? ORDER BY le, rowid",
                                               (pid,))]


# ---------------------------------------------------------------- écrire (base de carnet)

def _appliquer(c: Carnet, pid: str, membres: list[str] | None) -> None:
    """Met le foyer `pid` dans l'état donné (None : plus un foyer)."""
    le = iso(maintenant())
    with c.base.transaction() as cx:
        if membres is None:
            cx.execute("DELETE FROM foyers_membres WHERE foyer = ?", (pid,))
            cx.execute("DELETE FROM foyers WHERE foyer = ?", (pid,))
        else:
            cx.execute("INSERT OR IGNORE INTO foyers(foyer, le) VALUES (?, ?)", (pid, le))
            presents = {r[0] for r in cx.execute("SELECT personne FROM foyers_membres WHERE foyer = ?", (pid,)).fetchall()}
            for p in presents - set(membres):
                cx.execute("DELETE FROM foyers_membres WHERE foyer = ? AND personne = ?", (pid, p))
            for p in membres:
                if p not in presents:
                    cx.execute("INSERT INTO foyers_membres(foyer, personne, le) VALUES (?, ?, ?)", (pid, p, le))
    c.oublier()


def _changer(c: Carnet, pid: str, membres: list[str] | None, phrase: str) -> None:
    """Change un foyer et l'écrit au Journal (annulable). L'annulation d'un ajout retire quelque chose : appui maintenu."""
    avant = _etat(c, pid)
    _appliquer(c, pid, membres)
    apres = _etat(c, pid)
    retire_en_annulant = apres is not None and (avant is None or bool(set(apres) - set(avant)))
    if historique.ecrire(c, "foyer", phrase, avant={"foyer": pid, "membres": avant}, apres={"membres": apres},
                         annulable=True, maintenir=retire_en_annulant) is None:
        c.base.noter("foyer", phrase)


def annuleur(c: Carnet):
    def defaire(avant, apres) -> None:
        avant, apres = avant or {}, apres or {}
        pid = avant.get("foyer")
        if not pid or "membres" not in avant or "membres" not in apres:
            raise j_commun.PlusAnnulable("Cette ligne ne peut plus être annulée.")
        actuel, attendu = _etat(c, pid), apres["membres"]
        if (actuel is None) != (attendu is None) or set(actuel or []) != set(attendu or []):
            raise j_commun.PlusAnnulable("Ce foyer a changé depuis : rien n'est défait.")
        _appliquer(c, pid, avant["membres"])
    return defaire


def deja_porte(c: Carnet, uid: str) -> list[str]:
    """Ce que la fiche porte déjà et qui est propre à une personne : à dire avant d'en faire un foyer."""
    from . import alimentation, evenements, genres, journaux
    pid = personnes.de(c, uid)
    res = []
    a = alimentation.de_personne(c, pid)
    if a:
        sante = [*a["allergies"], *a["intolerances"]]
        res.append(f"Allergies ou intolérances : {', '.join(sante)}" if sante else "Des notes d'alimentation")
    n = len(evenements.de_personne(c, pid))
    if n:
        res.append(f"{n} séjour{'s' if n > 1 else ''} ou soirée{'s' if n > 1 else ''}")
    liens = c.liaisons().get(uid, {})
    res += [f"Une liaison avec {nom}" for service, nom in (("immich", "Immich"), ("arbre", "Racines")) if liens.get(service)]
    genre = genres.de(c, uid)
    if genre:
        res.append(f"Un genre : {genre}")
    n = len(journaux.pepites(c, pid))
    if n:
        res.append(f"{n} pépite{'s' if n > 1 else ''}")
    n = len(journaux.livre_or(c, pid))
    if n:
        res.append(f"{n} mot{'s' if n > 1 else ''} du livre d'or")
    return res


def marquer(c: Carnet, uid: str, confirme: bool = False) -> dict:
    """Marque la fiche comme foyer. Si elle porte déjà des informations de personne et que ce n'est pas confirmé, rien
    n'est fait : {"ok": False, "a_confirmer": [...]} les donne à l'écran."""
    f = c.fiche(uid)
    if f.get("foyer"):
        return {"ok": True, "message": "Cette fiche est déjà un foyer."}
    if membre_de(c, uid):
        raise ErreurCarnet("Cette fiche est membre d'un foyer : retire-la d'abord de ce foyer.")
    porte = deja_porte(c, uid)
    if porte and not confirme:
        return {"ok": False, "a_confirmer": porte, "message": "Cette fiche porte déjà des informations : confirme."}
    _changer(c, personnes.de(c, uid), [], f"« {nom_affiche(f)} » marqué comme foyer.")
    return {"ok": True, "message": "Fiche marquée comme foyer.", "a_confirmer": porte}


def _foyer(c: Carnet, uid: str) -> tuple[dict, str, list[str]]:
    f = c.fiche(uid)
    pid = personnes.de(c, uid)
    membres = _etat(c, pid)
    if membres is None:
        raise ErreurCarnet("Cette fiche n'est pas un foyer.")
    return f, pid, membres


def defaire(c: Carnet, uid: str) -> dict:
    f, pid, _ = _foyer(c, uid)
    _changer(c, pid, None, f"« {nom_affiche(f)} » n'est plus un foyer (les fiches ne changent pas).")
    return {"ok": True, "message": "Foyer défait. Les fiches ne changent pas."}


def ajouter(c: Carnet, uid: str, membre: str) -> dict:
    f, pid, membres = _foyer(c, uid)
    autre = c.fiche(membre)
    if membre == uid:
        raise ErreurCarnet("Un foyer ne peut pas être son propre membre.")
    if autre.get("foyer"):
        raise ErreurCarnet("Un foyer ne peut pas être membre d'un autre foyer.")
    if membre in carte(c).get(uid, []):
        raise ErreurCarnet("Cette personne est déjà dans le foyer.")
    _changer(c, pid, membres + [personnes.de(c, membre)],
             f"{nom_affiche(autre)} ajouté au foyer « {nom_affiche(f)} ».")
    return {"ok": True, "message": f"{nom_affiche(autre)} est dans le foyer."}


def retirer(c: Carnet, uid: str, membre: str) -> dict:
    f, pid, membres = _foyer(c, uid)
    sortants = [p for p in membres if personnes.uid_de(c, p) == membre]
    if not sortants:
        raise ErreurCarnet("Cette personne n'est pas dans le foyer.")
    nom = nom_affiche(c.fiche(membre))
    _changer(c, pid, [p for p in membres if p not in sortants], f"{nom} retiré du foyer « {nom_affiche(f)} ».")
    return {"ok": True, "message": f"{nom} n'est plus dans le foyer. Sa fiche reste."}


def creer_membre(c: Carnet, uid: str, prenom: str, nom: str) -> dict:
    """Nouvelle fiche dans iCloud (prénom, nom, groupes du foyer ; ni téléphone ni adresse), ajoutée au foyer."""
    from . import icloud
    f, _, _ = _foyer(c, uid)
    c.exiger_ecriture("iCloud")
    prenom, nom = " ".join(str(prenom or "").split())[:80], " ".join(str(nom or "").split())[:80]
    if not prenom:
        raise ErreurCarnet("Indique le prénom de la personne.", champ="prenom")
    voulu = cle_texte(" ".join(p for p in (prenom, nom) if p))
    fiche = fiche_vide()
    fiche.update(prenom=prenom, nom=nom,
                 groupes=[g for g in f.get("groupes") or [] if cle_texte(g) not in GROUPES_NON_REPRIS])
    with c.ecriture(attendre=5):          # vérifié sous le verrou : deux envois ne créent pas deux fiches
        c.oublier()
        if any(cle_texte(nom_affiche(x)) == voulu for x in c.fiches().values()):
            raise ErreurCarnet("Une fiche porte déjà ce nom : ajoute-la plutôt au foyer.", champ="prenom")
        res = icloud.creer(c, fiche, origine="foyer")
    c.oublier()
    try:
        ajouter(c, uid, res["uid"])
    except Exception as exc:  # noqa: BLE001 — la fiche existe déjà dans iCloud : le dire, avec son identifiant
        raise ErreurCarnet(f"La fiche est créée dans iCloud (identifiant {res['uid']}) mais n'est pas entrée dans le foyer : "
                           f"ajoute-la comme fiche existante. Cause : {exc}") from exc
    return {"ok": True, "uid": res["uid"], "message": "Fiche créée dans iCloud et ajoutée au foyer."}


# ---------------------------------------------------------------- « Foyers possibles »

_M = r"(?:m\.?|mr\.?|monsieur)"
_MME = r"(?:mme\.?|mrs\.?|madame)"
_ET = r"(?:&|\+|\bet\b|\band\b)"
TITRE_COUPLE = re.compile(rf"^\s*(?:{_M}\s*{_ET}\s*{_MME}|{_MME}\s*{_ET}\s*{_M}(?![\w]))\.?(?=\s|$)", re.IGNORECASE)
SEPARATEUR = re.compile(rf"\s*{_ET}\s*", re.IGNORECASE)
# « X & Fils », « X et Cie » : une entreprise, pas un foyer
ENTREPRISE = {"fils", "fille", "filles", "frere", "freres", "soeur", "soeurs", "cie", "co", "compagnie", "associe",
              "associes", "sarl", "sas", "sasu", "eurl", "sa", "scop", "ets", "enfants"}


def _sans_parentheses(texte: str) -> str:
    return " ".join(re.sub(r"\([^)]*\)?", " ", texte).split())


def noms_du_foyer(f: dict) -> tuple[list[tuple[str, str]], str] | None:
    """(personnes devinées [(prénom, nom)], nom de famille) si le nom de la fiche en désigne plusieurs ; None sinon."""
    if (f.get("societe") or "").strip():               # une organisation n'est pas un foyer
        return None
    entier = _sans_parentheses(" ".join(p for p in (f.get("prenom", ""), f.get("nom", "")) if p))
    if not entier or ENTREPRISE & set(re.findall(r"\w+", cle_texte(entier))):
        return None
    titre = TITRE_COUPLE.match(entier)
    if titre:
        reste = entier[titre.end():].strip(" .")
        if not SEPARATEUR.search(reste):
            mots = reste.split()
            if len(mots) >= 2:
                return [(mots[0], " ".join(mots[1:]))], " ".join(mots[1:])
            return [], reste
        entier = reste
    parts = [p.strip() for p in SEPARATEUR.split(entier)]
    if len(parts) < 2 or not all(p and any(ch.isalpha() for ch in p) for p in parts):
        return None
    mots = [p.split() for p in parts]
    champ = _sans_parentheses(f.get("nom") or "")
    k = len(champ.split())
    if k and not SEPARATEUR.search(champ) and len(mots[-1]) > k and mots[-1][-k:] == champ.split():
        famille = champ                                     # nom de famille en plusieurs mots (« Le Goff »)
        mots[-1] = [mots[-1][0]]
    else:
        famille = " ".join(mots[-1][1:])
        mots[-1] = mots[-1][:1]
    if not famille:                                        # « Moët & Chandon » : aucun nom de famille commun
        return None
    return [(_prenom(m[0]), " ".join(m[1:]) or famille) for m in mots], famille


def _prenom(mot: str) -> str:
    """Un prénom lu dans le champ « nom » peut arriver en capitales (« & PRÉNOM NOM ») : « Prénom »."""
    return mot.title() if len(mot) > 1 and mot.isupper() else mot


def _deux_prenoms(f: dict, par_nom: dict[str, list[str]]) -> tuple[list[tuple[str, str]], str] | None:
    """« Prénom Prénom NOM » sans « & » : retenu seulement si les DEUX personnes ont déjà leur fiche (un prénom composé
    ne doit pas passer pour un foyer)."""
    if (f.get("societe") or "").strip():
        return None
    mots, famille = _sans_parentheses(f.get("prenom") or "").split(), _sans_parentheses(f.get("nom") or "")
    if len(mots) != 2 or not famille or not all(cle_texte(f"{m} {famille}") in par_nom for m in mots):
        return None
    return [(m, famille) for m in mots], famille


def _index(c: Carnet) -> dict[str, list[str]]:
    res: dict[str, list[str]] = {}
    for u, f in c.fiches().items():
        if not f.get("foyer"):
            res.setdefault(cle_texte(nom_affiche(f)), []).append(u)
    return res


def _proposees(c: Carnet, uid: str, trouve, par_nom) -> list[dict]:
    """Les personnes devinées, chacune avec sa fiche si une seule porte ce nom."""
    res = []
    for prenom, nom in trouve[0]:
        nom_entier = " ".join(p for p in (prenom, nom) if p)
        uids = [u for u in par_nom.get(cle_texte(nom_entier), []) if u != uid]
        res.append({"prenom": prenom, "nom": nom, "uid": uids[0] if len(uids) == 1 else None, "nom_fiche": nom_entier})
    return res


def devines(c: Carnet, uid: str) -> list[dict]:
    """Pour la fiche d'un foyer : les personnes que son nom désigne et qui ne sont pas encore membres."""
    f, par_nom = c.fiches().get(uid) or {}, _index(c)
    trouve = noms_du_foyer(f) or _deux_prenoms(f, par_nom)
    if not trouve:
        return []
    membres = carte(c).get(uid, [])
    deja = {cle_texte(nom_affiche(c.fiches()[u])) for u in membres}
    return [p for p in _proposees(c, uid, trouve, par_nom)
            if p["uid"] not in membres and cle_texte(p["nom_fiche"]) not in deja]


def possibles(c: Carnet) -> list[dict]:
    """[{uid, personnes}] : fiches dont le nom désigne plusieurs personnes et qui ne sont pas encore des foyers."""
    def calcul():
        par_nom = _index(c)
        dans_un_foyer = {u for membres in carte(c).values() for u in membres}
        res = []
        for uid, f in c.fiches().items():
            if f.get("foyer") or uid in dans_un_foyer:
                continue
            trouve = noms_du_foyer(f) or _deux_prenoms(f, par_nom)
            if trouve:
                res.append({"uid": uid, "personnes": _proposees(c, uid, trouve, par_nom)})
        return res
    return c.memo("foyers_possibles", calcul)


# ---------------------------------------------------------------- écran de la fiche

def fiche(c: Carnet, uid: str) -> dict:
    """{foyer, membres: [...], membre_de: [...], proposes: [...]} pour l'écran d'une fiche. Ce que montrent les membres
    est LU sur leurs fiches à chaque fois, jamais recopié sur le foyer."""
    from . import alimentation, attentes, evenements, journaux
    fiches, membres = c.fiches(), carte(c).get(uid)
    res = {"foyer": membres is not None, "membres": [], "proposes": [],
           "membre_de": [{"uid": u, "nom": nom_affiche(fiches[u])} for u in membre_de(c, uid)]}
    if membres is None:
        return res
    morts = attentes.decedes(c)
    for u in membres:
        f, pid = fiches[u], personnes.de(c, u)
        res["membres"].append({
            "uid": u, "personne_id": pid, "nom": nom_affiche(f), "a_photo": f.get("a_photo", False),
            "anniversaire": f.get("anniversaire", ""), "fete": attentes.fete_de(f)[0], "decede": u in morts,
            "alimentation": alimentation.fiche(c, u), "evenements": evenements.de_personne(c, pid),
            "pepites": len(journaux.pepites(c, pid)), "livre_or": len(journaux.livre_or(c, pid)),
            "immich": bool(c.liaisons().get(u, {}).get("immich"))})
    res["proposes"] = devines(c, uid)
    return res
