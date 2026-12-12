"""3.14 : ranger le livre d'or depuis Registre 0.8.0.

Le livre d'or reste chez carnet. Un « mot » affiché est un GROUPE de lignes `livre_or` de même (le, chambre, message) :
une ligne par signataire, une seule fois à l'écran. Sa référence est la plus petite clé du groupe ; rattacher, détacher,
déplacer et supprimer valent pour tout le groupe. Un choix fait à la main (table livre_or_sejour, une ligne par clé du
groupe) l'emporte toujours sur la règle automatique de la 3.13 (signataire invité + `le`, de l'arrivée au lendemain du
départ + chambre) : il ne bouge plus quand les dates du séjour changent. Les gestes sont inscrits au journal des
écritures de carnet (type « registre »), sans le texte du mot.
"""
from __future__ import annotations

from . import evenements, journaux, personnes
from .carnet import Carnet, ErreurCarnet
from .evenements import SejourInconnu, _Index, _mot_dans, _sejours_registre
from .temps import iso, maintenant

AUTEURS = ("maitre", "hote")


class MotInconnu(LookupError):
    """404 : mot du livre d'or inconnu."""


class Refus(ValueError):
    """Demande refusée : `code` 409 (le mot a changé) ou 422 (valeur inconnue ou invalide)."""

    def __init__(self, code: int, texte: str):
        super().__init__(texte)
        self.code = code


# ---------------------------------------------------------------- lecture

def _groupes(c: Carnet) -> list[dict]:
    """Groupes de lignes (journaux.grouper), du plus ancien au plus récent : {cle, cles, lignes, le, chambre, message}."""
    res = []
    for lignes in journaux.grouper([dict(l) for l in c.base.tous("SELECT * FROM livre_or")]):
        cles = [l["cle"] for l in lignes]
        res.append({"le": lignes[0]["le"], "chambre": lignes[0]["chambre"], "message": lignes[0]["message"],
                    "lignes": lignes, "cles": cles, "cle": cles[0]})
    return sorted(res, key=lambda g: (g["le"], g["cle"]))


def _choix(c: Carnet) -> dict[str, dict]:
    return {l["cle"]: dict(l) for l in c.base.tous("SELECT * FROM livre_or_sejour")}


def _choix_du_groupe(g: dict, choix: dict[str, dict]) -> dict | None:
    """Choix à la main du groupe : celui de la plus petite clé qui en a un (une clé arrivée plus tard n'en a pas)."""
    return next((choix[k] for k in g["cles"] if k in choix), None)


def _noms(c: Carnet) -> dict[str, str]:
    from .sorties import contacts_ha
    return {p["personne_id"]: p["nom"] for p in contacts_ha(c) if p.get("personne_id")}


def _mot(g: dict, idx: _Index, noms: dict[str, str], place: str, motif: str = "") -> dict:
    signataires, vus = [], set()
    for l in sorted(g["lignes"], key=lambda x: x["cle"]):
        pid = (idx.actuel(l["personne"]) or l["personne"]) if l["personne"] else ""
        if pid and pid in vus:
            continue
        vus.add(pid)
        signataires.append({"personne_id": pid, "nom": noms.get(pid) or l["nom"], "cle": l["cle"]})
    ref = min(g["lignes"], key=lambda x: x["cle"])
    # Anciens champs de la 3.13.0, gardés (ligne de référence = plus petite clé) : Registre 0.7.1 lit encore ce format
    return {"id": ref["id"], "signataire": ref["nom"], "personne_id": ref["personne"],
            "cle": g["cle"], "cles": g["cles"], "message": g["message"], "signataires": signataires,
            "chambre": g["chambre"], "le": g["le"], "place": place, "motif": motif}


def _dans(s: dict, g: dict, idx: _Index) -> bool:
    actuel = lambda i: idx.actuel(i) or i  # noqa: E731
    return any(_mot_dans(s, l, actuel) for l in g["lignes"])


def du_sejour(c: Carnet, rid: str) -> list[dict]:
    """GET /registre/sejours/{id}/livre-or : d'abord les mots placés à la main sur ce séjour, puis les automatiques (sauf
    ceux placés ailleurs ou mis hors séjour à la main). Séjour inconnu ou annulé : SejourInconnu."""
    cle = str(rid or "").strip().lower()[:80]
    s = _sejours_registre(c).get(cle)
    if s is None:
        raise SejourInconnu("Séjour inconnu.")
    idx, noms, choix = _Index(c), _noms(c), _choix(c)
    main, auto = [], []
    for g in _groupes(c):
        ch = _choix_du_groupe(g, choix)
        if ch is not None:
            if ch["sejour_id"] == cle:
                main.append(_mot(g, idx, noms, "main"))
        elif _dans(s, g, idx):
            auto.append(_mot(g, idx, noms, "auto"))
    return main + auto


def _annule_ou_inconnu(connus: dict, sid: str) -> bool:
    """Motif « séjour annulé » : l'état `annule` dans registre_versions, ou un séjour inconnu de carnet. Un séjour connu mais sans
    dates (reçu avant la 3.13) n'est pas annulé."""
    v = connus.get(sid)
    return v is None or v.get("etat") == "annule"


def sans_sejour(c: Carnet) -> list[dict]:
    """GET /registre/livre-or?sans_sejour=1 : mots sans séjour automatique ni choix à la main, et mots placés à la main sur un
    séjour annulé ou inconnu (motif « sejour_annule »). Les « hors séjour » choisis à la main n'y sont pas."""
    sejours = _sejours_registre(c)
    connus = c.base.lire("registre_versions", {}) or {}
    idx, noms, choix = _Index(c), _noms(c), _choix(c)
    res = []
    for g in _groupes(c):
        ch = _choix_du_groupe(g, choix)
        if ch is None:
            if not any(_dans(s, g, idx) for s in sejours.values()):
                res.append(_mot(g, idx, noms, "auto"))
        elif ch["sejour_id"] and ch["sejour_id"] not in sejours and _annule_ou_inconnu(connus, ch["sejour_id"]):
            res.append(_mot(g, idx, noms, "main", "sejour_annule"))
    return res


# ---------------------------------------------------------------- gestes

def _groupe_de(c: Carnet, cle: str) -> dict:
    cle = str(cle or "").strip().lower()[:40]
    ligne = c.base.un("SELECT * FROM livre_or WHERE cle = ?", (cle,))
    if not ligne:
        raise MotInconnu("mot inconnu")
    return next(g for g in _groupes(c) if cle in g["cles"])


def _auteur(auteur) -> str:
    if auteur not in AUTEURS:
        raise Refus(422, "auteur : « maitre » ou « hote ».")
    return auteur


def _journal(c: Carnet, geste: str, g: dict, auteur: str, **plus) -> None:
    c.base.noter("registre", f"Livre d'or rangé depuis Registre : {geste}",
                 {"cle": g["cle"], "mots": len(g["cles"]), "auteur": auteur, **plus})


def placer(c: Carnet, cle: str, sejour_id, auteur, cles_attendues=None) -> dict:
    """PUT /registre/livre-or/{cle}/sejour : tout le groupe. `sejour_id` None : hors séjour, choisi à la main."""
    auteur = _auteur(auteur)
    g = _groupe_de(c, cle)
    if sejour_id is None:
        sid = ""
    elif isinstance(sejour_id, str) and sejour_id.strip():
        sid = sejour_id.strip().lower()[:80]
        v = (c.base.lire("registre_versions", {}) or {}).get(sid)
        if v is None:
            raise Refus(422, "Séjour inconnu de carnet.")
        if v.get("etat") == "annule":
            raise Refus(422, "Séjour annulé : un mot ne peut pas y être rangé.")
    else:
        raise Refus(422, "sejour_id : un identifiant de séjour, ou null.")
    if cles_attendues is not None:
        if not isinstance(cles_attendues, list) or sorted(str(k) for k in cles_attendues) != g["cles"]:
            raise Refus(409, "Le mot a changé depuis son affichage : recharge la liste.")
    le = iso(maintenant())
    with c.base.transaction() as cx:
        for k in g["cles"]:
            cx.execute("INSERT INTO livre_or_sejour(cle, sejour_id, auteur, le) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT(cle) DO UPDATE SET sejour_id = excluded.sejour_id, auteur = excluded.auteur, "
                       "le = excluded.le", (k, sid, auteur, le))
    c.oublier()
    _journal(c, "hors séjour" if not sid else "placé", g, auteur, sejour_id=sid or None)
    return {"ok": True, "cle": g["cle"], "cles": g["cles"], "sejour_id": sid or None}


def _auteur_facultatif(auteur) -> str:
    """DELETE : `auteur` n'est pas obligatoire, mais s'il est donné ce doit être « maitre » ou « hote »."""
    return "" if auteur in (None, "") else _auteur(auteur)


def effacer_choix(c: Carnet, cle: str, auteur=None) -> dict:
    """DELETE /registre/livre-or/{cle}/sejour : retour à la règle automatique."""
    auteur = _auteur_facultatif(auteur)
    g = _groupe_de(c, cle)
    with c.base.transaction() as cx:
        for k in g["cles"]:
            cx.execute("DELETE FROM livre_or_sejour WHERE cle = ?", (k,))
    c.oublier()
    _journal(c, "retour à la règle automatique", g, auteur)
    return {"ok": True, "cle": g["cle"], "cles": g["cles"]}


def changer_signataire(c: Carnet, cle: str, ancien, nouveau, auteur, ancienne_cle=None) -> dict:
    """PUT /registre/livre-or/{cle}/signataire : un signataire du groupe passe sur une autre personne (identités actuelles,
    fusions suivies) ; si elle a déjà ce mot, la ligne en double est supprimée. Le signataire visé : `ancienne_cle` (UNE seule
    ligne, même sans fiche) ou, à défaut, `ancien_personne_id` (non vide : les lignes de cette personne). Jamais « toutes les
    lignes sans fiche »."""
    auteur = _auteur(auteur)
    if not isinstance(nouveau, str) or not nouveau.strip():
        raise Refus(422, "personne_id : un identifiant de personne.")
    if ancienne_cle is None and not (isinstance(ancien, str) and ancien.strip()):
        raise Refus(422, "ancienne_cle ou ancien_personne_id : le signataire à changer.")
    if ancienne_cle is not None and not isinstance(ancienne_cle, str):
        raise Refus(422, "ancienne_cle : une clé de mot.")
    g = _groupe_de(c, cle)
    uid_n = personnes.uid_de(c, nouveau.strip())
    if not uid_n:
        raise Refus(422, "Personne inconnue de carnet.")
    ident_n = personnes.ids(c)[uid_n]
    uid = lambda l: personnes.uid_de(c, l["personne"]) if l["personne"] else None  # noqa: E731
    if ancienne_cle is not None:
        cibles = [l for l in g["lignes"] if l["cle"] == ancienne_cle.strip().lower()]
    else:
        uid_a = personnes.uid_de(c, ancien.strip())
        cibles = [l for l in g["lignes"] if uid_a and uid(l) == uid_a]
    if not cibles:
        raise Refus(409, "Ce signataire n'est plus sur ce mot : recharge la liste.")
    cibles = [l for l in cibles if uid(l) != uid_n]
    fusionne = False
    for l in cibles:
        fusionne = journaux.changer_signataire_ligne(c, l, ident_n) or fusionne
    if cibles:
        _journal(c, "signataire changé", g, auteur, fusionne=fusionne)
    reste = [x for x in _groupes(c) if set(x["cles"]) & set(g["cles"])]
    return {"ok": True, "cle": reste[0]["cle"] if reste else g["cle"], "fusionne": fusionne}


def supprimer(c: Carnet, cle: str, auteur=None, cles=None) -> dict:
    """DELETE /registre/livre-or/{cle} : tout le groupe, comme la suppression de carnet (3.5), sans retour par un renvoi de HA.
    `cles` (facultatif) : les clés vues par l'écran ; si le groupe a changé, 409 et rien n'est supprimé."""
    auteur = _auteur_facultatif(auteur)
    g = _groupe_de(c, cle)
    if cles is not None and sorted(set(cles)) != g["cles"]:
        raise Refus(409, "Le mot a changé depuis son affichage : recharge la liste.")
    res = journaux.supprimer_livre(c, g["lignes"][0]["id"], groupe=True)     # même geste que la suppression de carnet (3.5)
    _journal(c, "supprimé", g, auteur)
    return {"supprimes": res["supprimes"], "message": res["message"]}
