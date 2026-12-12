"""Événements envoyés par les applis de la maison (3.1) : une seule adresse commune.

Décision de Julien du 19/11/2026 (dossier « coffre Contacts » v2, § 7) : chaque appli (Gazette, Douze points, plus
tard Capsule, Comptoir, les albums d'Immich…) envoie ses événements à carnet sous la même forme, et carnet les range
pour les fiches et le coffre Contacts.

    PUT    /evenements/{appli}/{cle}     (jeton commun MAISON_JETON)
    DELETE /evenements/{appli}/{cle}
    PUT    /compteurs/{appli}/{nom}      (ex. gazette / photos_scandale)

Corps d'un événement :
    {"type": "sejour" | "gazette" | "recidive" | "douze_points" | "livre_or" | "autre",
     "date": "AAAA-MM-JJ", "titre": "…", "resume": "…", "lien": "https://…",
     "personnes": [{"personne_id": "p-…" | "immich_id": "…" | "nom": "…", "role": "…", "donnees": {…}}]}

Une personne est reconnue par son identifiant maison (fusions suivies), sinon par sa personne d'Immich, sinon par un
nom porté par une seule fiche. Une personne non reconnue est gardée, sans fiche, et apparaît dans À traiter
(« Événements à rattacher ») : rien n'est créé ni deviné (envoi partiel accepté). Reste dans carnet : permis en
lecture seule (rien ne sort vers iCloud).
"""
from __future__ import annotations

import json
import re
from datetime import date as _date, timedelta

from . import personnes
from .carnet import Carnet, ErreurCarnet
from .normalisation import cle_texte
from .temps import iso, maintenant

TYPES = {"sejour": "Séjour", "gazette": "La Gazette", "recidive": "La Récidive", "douze_points": "Douze points",
         "livre_or": "Livre d'or", "autre": "Événement"}
APPLI = re.compile(r"^[a-z][a-z0-9-]{1,29}$")
CLE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,79}$")
NOM_COMPTEUR = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_PERSONNES = 80
MAX_DONNEES = 2000

# Tables : voir app/base.py (schéma 10).


def _texte(v, maxi: int) -> str:
    return " ".join(str(v or "").split())[:maxi]


def _lien(v) -> str:
    v = str(v or "").strip()
    if not v:
        return ""
    if not re.match(r"^https?://", v) or len(v) > 400 or any(ch.isspace() for ch in v):
        raise ErreurCarnet("Lien invalide (adresse http ou https attendue).")
    return v


def _verifier_ids(appli: str, cle: str) -> None:
    if not APPLI.fullmatch(appli or ""):
        raise ErreurCarnet("Nom d'appli invalide (minuscules, chiffres et tirets).")
    if not CLE.fullmatch(cle or ""):
        raise ErreurCarnet("Clé d'événement invalide (minuscules, chiffres, « - », « _ » et « . »).")


# ---------------------------------------------------------------- reconnaissance d'une personne

class _Index:
    """Tables de reconnaissance, faites une fois par envoi."""

    def __init__(self, c: Carnet):
        from .sorties import contacts_ha
        self.c = c
        self.ids = personnes.ids(c)
        self.par_immich = {lien["immich"]: self.ids[uid] for uid, lien in c.liaisons().items()
                           if lien.get("immich") and uid in self.ids}
        noms: dict[str, set[str]] = {}
        for p in contacts_ha(c):
            if not p.get("personne_id"):
                continue
            for n in {p["nom"], p["nom_carnet"]}:
                if n:
                    noms.setdefault(cle_texte(n), set()).add(p["personne_id"])
        self.par_nom = noms

    def actuel(self, ident: str) -> str:
        uid = personnes.uid_de(self.c, ident) if ident else None
        return self.ids.get(uid, "") if uid else ""

    def resoudre(self, ref: dict) -> str:
        """Identifiant maison, ou "" si la personne n'est pas reconnue sans doute possible."""
        if (pid := str(ref.get("personne_id") or "")) and (ident := self.actuel(pid)):
            return ident
        if (imm := str(ref.get("immich_id") or "")) and imm in self.par_immich:
            return self.par_immich[imm]
        nom = _texte(ref.get("nom"), 120)
        trouves = self.par_nom.get(cle_texte(nom), set()) if nom else set()
        return next(iter(trouves)) if len(trouves) == 1 else ""


# ---------------------------------------------------------------- réception

def recevoir(c: Carnet, appli: str, cle: str, corps: dict) -> dict:
    """Crée ou remplace un événement. Renvoie {appli, cle, reconnues, a_rattacher}."""
    _verifier_ids(appli, cle)
    if not isinstance(corps, dict):
        raise ErreurCarnet("Un objet est attendu.")
    type_ = str(corps.get("type") or "")
    if type_ not in TYPES:
        raise ErreurCarnet(f"Type d'événement inconnu (attendu : {', '.join(TYPES)}).")
    date = str(corps.get("date") or "")[:10]
    if not DATE.fullmatch(date):
        raise ErreurCarnet("Date invalide (AAAA-MM-JJ).")
    titre, resume_ = _texte(corps.get("titre"), 160), _texte(corps.get("resume"), 800)
    lien = _lien(corps.get("lien"))
    gens = corps.get("personnes") or []
    if not isinstance(gens, list) or len(gens) > MAX_PERSONNES:
        raise ErreurCarnet(f"« personnes » : une liste de {MAX_PERSONNES} personnes au plus est attendue.")
    idx = _Index(c)
    lignes, vus, reconnues, a_rattacher = [], set(), 0, []
    for ref in gens:
        if not isinstance(ref, dict):
            raise ErreurCarnet("Chaque personne est un objet.")
        donnees = ref.get("donnees") or {}
        if not isinstance(donnees, dict):
            raise ErreurCarnet("« donnees » d'une personne : un objet est attendu.")
        brut = json.dumps(donnees, ensure_ascii=False)
        if len(brut) > MAX_DONNEES:
            raise ErreurCarnet("« donnees » d'une personne trop longues.")
        ident = idx.resoudre(ref)
        nom = _texte(ref.get("nom"), 120)
        if ident:
            if ident in vus:
                continue
            vus.add(ident)
            reconnues += 1
        elif not nom and not ref.get("immich_id") and not ref.get("personne_id"):
            raise ErreurCarnet("Une personne sans identifiant ni nom.")
        else:
            a_rattacher.append(nom or str(ref.get("immich_id") or ref.get("personne_id")))
        lignes.append((ident, nom, _texte(ref.get("immich_id"), 80), _texte(ref.get("role"), 60), brut))
    le = iso(maintenant())
    with c.base.transaction() as cx:
        # les rattachements faits à la main restent : un nom déjà rattaché garde sa personne
        mains = {(l["nom"], l["immich"]): l["personne"] for l in cx.execute(
            "SELECT nom, immich, personne FROM evenements_personnes WHERE appli = ? AND cle = ? AND personne != ''",
            (appli, cle)).fetchall()}
        cx.execute("INSERT INTO evenements(appli, cle, type, date, titre, resume, lien, maj) VALUES (?,?,?,?,?,?,?,?) "
                   "ON CONFLICT(appli, cle) DO UPDATE SET type = excluded.type, date = excluded.date, titre = excluded.titre, "
                   "resume = excluded.resume, lien = excluded.lien, maj = excluded.maj",
                   (appli, cle, type_, date, titre, resume_, lien, le))
        cx.execute("DELETE FROM evenements_personnes WHERE appli = ? AND cle = ?", (appli, cle))
        for ident, nom, imm, role, brut in lignes:
            if not ident and (nom, imm) in mains and mains[(nom, imm)] not in vus:
                ident = mains[(nom, imm)]
                vus.add(ident)
                a_rattacher.remove(nom or imm)
                reconnues += 1
            cx.execute("INSERT INTO evenements_personnes(appli, cle, personne, nom, immich, role, donnees) "
                       "VALUES (?,?,?,?,?,?,?)", (appli, cle, ident, nom, imm, role, brut))
    c.base.noter("evenements", f"Événement reçu de {appli}",
                 {"cle": cle, "type": type_, "reconnues": reconnues, "a_rattacher": len(a_rattacher)})
    return {"appli": appli, "cle": cle, "reconnues": reconnues, "a_rattacher": a_rattacher}


def retirer(c: Carnet, appli: str, cle: str) -> dict:
    _verifier_ids(appli, cle)
    with c.base.transaction() as cx:
        n = cx.execute("DELETE FROM evenements WHERE appli = ? AND cle = ?", (appli, cle)).rowcount
        cx.execute("DELETE FROM evenements_personnes WHERE appli = ? AND cle = ?", (appli, cle))
    return {"retire": bool(n)}


ETATS_REGISTRE = ("reserve", "en_cours", "termine", "annule")
HA = "home-assistant"
_RESUME_HA = re.compile(r"Du (\d{2})/(\d{2})/(\d{4}) au (\d{2})/(\d{2})/(\d{4})")


def _booleen(v, nom: str) -> bool:
    if v is None:
        return False
    if not isinstance(v, bool):
        raise ErreurCarnet(f"« {nom} » : vrai ou faux est attendu.")
    return v


def _fin_ha(resume_: str) -> str:
    """Date de fin lue dans « Du JJ/MM/AAAA au JJ/MM/AAAA » (résumé des séjours de Home Assistant), ou ""."""
    m = _RESUME_HA.search(resume_ or "")
    return f"{m.group(6)}-{m.group(5)}-{m.group(4)}" if m else ""


def _lendemain(jour: str) -> str:
    return (_date.fromisoformat(jour) + timedelta(days=1)).isoformat()


def relier_a_ha(c: Carnet, arrivee: str, depart: str, idents: set[str]) -> list[list[str]]:
    """3.13 : séjours déjà reçus de Home Assistant (appli « home-assistant », type « sejour ») qui sont ce séjour de
    Registre : même personne, même arrivée, et fin = départ (Registre : départ inclus) ou départ + 1 jour (calendrier de
    Home Assistant : fin exclusive). Convention fixée par `test_313_convention_de_dates`. Rend [[appli, clé], …]."""
    if not idents:
        return []
    fins = {depart, _lendemain(depart)}
    res = []
    for e in tous(c):
        if e["appli"] != HA or e["type"] != "sejour" or e["date"] != arrivee or _fin_ha(e["resume"]) not in fins:
            continue
        if any(p["personne"] in idents for p in e["personnes"]):
            res.append([e["appli"], e["cle"]])
    return res


def recevoir_registre(c: Carnet, rid: str, corps: dict) -> dict:
    """3.11 : un séjour annoncé par Registre (un lit) : {version, chambre, lit, arrivee, depart, etat, invites:[{nom,
    personne_id, immich_id}]}. Rangé comme événement « sejour » de l'appli « registre » (clé : identifiant du séjour en
    minuscules), avec la chambre et les dates pour chaque invité. Annulé : l'événement est retiré. Une version déjà reçue
    ne change rien ; un séjour annulé ou terminé ne se rouvre jamais. Rend {"version_recue": n}.

    3.13 (contrat Registre 0.7.0, § 1 à 3 et 6) : `repris` (vrai) = séjour repris des calendriers de Home Assistant :
    aucun événement, aucune fiche ni journal créé ; l'identifiant est rangé (kv `registre_versions`) et relié aux séjours
    déjà reçus de Home Assistant (`relier_a_ha`), sans second séjour. `test` (vrai) = séjour marqué « test » : il reste
    (jamais supprimé), marqué sur la fiche. Les deux sont recopiés dans chaque version et peuvent changer."""
    if not isinstance(corps, dict):
        raise ErreurCarnet("Un objet est attendu.")
    cle = str(rid or "").strip().lower()[:80]
    _verifier_ids("registre", cle)
    try:
        version = int(corps.get("version"))
    except (TypeError, ValueError):
        raise ErreurCarnet("« version » : un nombre entier est attendu.")
    etat = str(corps.get("etat") or "")
    if etat not in ETATS_REGISTRE:
        raise ErreurCarnet("État de séjour inconnu.")
    arrivee, depart = str(corps.get("arrivee") or "")[:10], str(corps.get("depart") or "")[:10]
    if not DATE.fullmatch(arrivee) or not DATE.fullmatch(depart) or depart < arrivee:
        raise ErreurCarnet("Dates de séjour invalides (AAAA-MM-JJ).")
    repris, test = _booleen(corps.get("repris"), "repris"), _booleen(corps.get("test"), "test")
    versions = c.base.lire("registre_versions", {}) or {}
    avant = versions.get(cle)
    if avant and version <= avant["version"]:
        return {"version_recue": avant["version"]}
    if avant and avant["etat"] in ("annule", "termine") and etat != avant["etat"]:
        etat = avant["etat"]                              # jamais rouvert
    chambre = _texte(corps.get("chambre"), 60)
    refs = [i for i in (corps.get("invites") or [])[:MAX_PERSONNES]
            if isinstance(i, dict) and (i.get("nom") or i.get("personne_id"))]
    if repris:
        idx = _Index(c)
        idents = {i for i in (idx.resoudre(r) for r in refs) if i}
        liens = relier_a_ha(c, arrivee, depart, idents) if etat != "annule" else []
    else:
        idents, liens = set(), []
        if etat == "annule":
            retirer(c, "registre", cle)
        else:
            details = {"chambre": chambre, "arrivee": arrivee, "depart": depart, "etat": etat}
            gens = [{"personne_id": str(i.get("personne_id") or ""), "immich_id": str(i.get("immich_id") or ""),
                     "nom": str(i.get("nom") or ""), "role": "invite", "donnees": details} for i in refs]
            recevoir(c, "registre", cle, {"type": "sejour", "date": arrivee, "titre": f"Séjour — {chambre}".strip(" —"),
                                          "resume": f"Du {arrivee} au {depart}", "personnes": gens})
            idx = _Index(c)
            idents = {i for i in (idx.resoudre(r) for r in refs) if i}
    versions[cle] = {"version": version, "etat": etat, "repris": repris, "test": test, "chambre": chambre,
                     "chambre_nom": _texte(corps.get("chambre_nom"), 60), "arrivee": arrivee, "depart": depart,
                     "invites": sorted(idents), "liens": liens}
    c.base.ecrire("registre_versions", versions)
    return {"version_recue": version}


def _cles_test(c: Carnet) -> set[tuple[str, str]]:
    """Événements marqués « test » par Registre : le séjour annoncé (non repris) ou, pour un séjour repris, les séjours
    de Home Assistant auxquels il est relié."""
    res: set[tuple[str, str]] = set()
    for cle, v in (c.base.lire("registre_versions", {}) or {}).items():
        if v.get("test"):
            res |= {("registre", cle)} if not v.get("repris") else {(a, k) for a, k in v.get("liens") or []}
    return res


def recevoir_compteur(c: Carnet, appli: str, nom: str, corps: dict) -> dict:
    """{personnes: [{personne_id | immich_id | nom, valeur}], complet: bool}. `complet` : la liste couvre tout le monde,
    les personnes absentes repassent à zéro. Une personne non reconnue est ignorée (comptée dans la réponse)."""
    if not APPLI.fullmatch(appli or "") or not NOM_COMPTEUR.fullmatch(nom or ""):
        raise ErreurCarnet("Nom d'appli ou de compteur invalide.")
    if not isinstance(corps, dict) or not isinstance(corps.get("personnes"), list):
        raise ErreurCarnet("« personnes » : une liste est attendue.")
    idx = _Index(c)
    valeurs: dict[str, int] = {}
    inconnues = 0
    for ref in corps["personnes"][:5000]:
        if not isinstance(ref, dict):
            raise ErreurCarnet("Chaque personne est un objet.")
        try:
            v = int(ref.get("valeur"))
        except (TypeError, ValueError):
            raise ErreurCarnet("« valeur » : un nombre entier est attendu.")
        if v < 0:
            raise ErreurCarnet("« valeur » : un nombre positif est attendu.")
        ident = idx.resoudre(ref)
        if ident:
            valeurs[ident] = v
        else:
            inconnues += 1
    le = iso(maintenant())
    with c.base.transaction() as cx:
        if corps.get("complet"):
            cx.execute("DELETE FROM compteurs WHERE appli = ? AND nom = ?", (appli, nom))
        for ident, v in valeurs.items():
            cx.execute("INSERT INTO compteurs(personne, appli, nom, valeur, maj) VALUES (?,?,?,?,?) "
                       "ON CONFLICT(personne, appli, nom) DO UPDATE SET valeur = excluded.valeur, maj = excluded.maj",
                       (ident, appli, nom, v, le))
    return {"enregistres": len(valeurs), "inconnues": inconnues}


# ---------------------------------------------------------------- lecture

def compteur(c: Carnet, ident: str, appli: str, nom: str) -> int | None:
    l = c.base.un("SELECT valeur FROM compteurs WHERE personne = ? AND appli = ? AND nom = ?", (ident, appli, nom))
    return l["valeur"] if l else None


def tous(c: Carnet) -> list[dict]:
    """Tous les événements, avec leurs personnes reconnues : [{appli, cle, type, date, titre, resume, lien, test,
    personnes: [{personne, role, donnees}]}], du plus récent au plus ancien."""
    evts: dict[tuple[str, str], dict] = {}
    marques = _cles_test(c)
    for l in c.base.tous("SELECT * FROM evenements ORDER BY date DESC, appli, cle"):
        evts[(l["appli"], l["cle"])] = ({k: l[k] for k in ("appli", "cle", "type", "date", "titre", "resume", "lien")}
                                        | {"test": (l["appli"], l["cle"]) in marques, "personnes": []})
    for l in c.base.tous("SELECT * FROM evenements_personnes WHERE personne != '' ORDER BY id"):
        e = evts.get((l["appli"], l["cle"]))
        if e is not None:
            e["personnes"].append({"personne": l["personne"], "role": l["role"], "donnees": json.loads(l["donnees"] or "{}")})
    return list(evts.values())


def de_personne(c: Carnet, ident: str) -> list[dict]:
    """Événements d'une personne, sa ligne en plus : [{…, role, donnees}]."""
    res = []
    for e in tous(c):
        moi = next((p for p in e["personnes"] if p["personne"] == ident), None)
        if moi:
            res.append({k: e[k] for k in ("appli", "cle", "type", "date", "titre", "resume", "lien", "test")}
                       | {"role": moi["role"], "donnees": moi["donnees"]})
    return res


def a_rattacher(c: Carnet) -> list[dict]:
    """Personnes d'événements non reconnues : [{id, nom, immich, role, appli, cle, type, date, titre}]."""
    return [dict(l) for l in c.base.tous(
        "SELECT p.id, p.nom, p.immich, p.role, e.appli, e.cle, e.type, e.date, e.titre FROM evenements_personnes p "
        "JOIN evenements e ON e.appli = p.appli AND e.cle = p.cle WHERE p.personne = '' ORDER BY e.date DESC, p.id")]


def rattacher(c: Carnet, ligne_id: int, uid: str) -> dict:
    """Rattache une personne d'événement non reconnue à la fiche `uid` (depuis À traiter)."""
    ident = personnes.de(c, uid)
    l = c.base.un("SELECT appli, cle FROM evenements_personnes WHERE id = ? AND personne = ''", (int(ligne_id),))
    if not l:
        raise ErreurCarnet("Personne d'événement introuvable ou déjà rattachée.")
    if c.base.un("SELECT 1 FROM evenements_personnes WHERE appli = ? AND cle = ? AND personne = ?", (l["appli"], l["cle"], ident)):
        c.base.executer("DELETE FROM evenements_personnes WHERE id = ?", (int(ligne_id),))
    else:
        c.base.executer("UPDATE evenements_personnes SET personne = ? WHERE id = ?", (ident, int(ligne_id)))
    return {"ok": True}


def ecarter(c: Carnet, ligne_id: int) -> dict:
    """Retire une personne d'événement non reconnue (pas quelqu'un de carnet : un invité de passage)."""
    c.base.executer("DELETE FROM evenements_personnes WHERE id = ? AND personne = ''", (int(ligne_id),))
    return {"ok": True}


# ---------------------------------------------------------------- 3.13 : livre d'or par séjour de Registre

class SejourInconnu(LookupError):
    pass


def _sejours_registre(c: Carnet) -> dict[str, dict]:
    """Séjours connus de Registre (annulés exclus) : clé → {chambres (clés de comparaison), arrivee, depart, invites}.
    Un séjour reçu avant la 3.13 (sans dates dans kv) est relu dans son événement."""
    res = {}
    for cle, v in (c.base.lire("registre_versions", {}) or {}).items():
        if v.get("etat") == "annule":
            continue
        if v.get("arrivee"):
            res[cle] = {"chambres": {cle_texte(x) for x in (v.get("chambre"), v.get("chambre_nom")) if x},
                        "arrivee": v["arrivee"], "depart": v["depart"], "invites": set(v.get("invites") or [])}
    for e in tous(c):
        if e["appli"] == "registre" and e["cle"] not in res and e["cle"] in (c.base.lire("registre_versions", {}) or {}):
            d = next((p["donnees"] for p in e["personnes"] if p["donnees"].get("arrivee")), None)
            if d:
                res[e["cle"]] = {"chambres": {cle_texte(d["chambre"])} if d.get("chambre") else set(),
                                 "arrivee": d["arrivee"], "depart": d["depart"],
                                 "invites": {p["personne"] for p in e["personnes"]}}
    return res


def _mot_dans(s: dict, mot: dict, actuel) -> bool:
    """Le mot appartient au séjour : signataire invité, `le` de l'arrivée au lendemain du départ, chambre du mot vide
    ou celle du séjour (la chambre ne sert qu'en second : les anciens mots ont `chambre` vide)."""
    if not mot["personne"] or actuel(mot["personne"]) not in s["invites"]:
        return False
    if not (s["arrivee"] <= mot["le"] <= _lendemain(s["depart"])):
        return False
    return not mot["chambre"] or not s["chambres"] or cle_texte(mot["chambre"]) in s["chambres"]


def _mot(l) -> dict:
    return {"id": l["id"], "message": l["message"], "signataire": l["nom"], "personne_id": l["personne"],
            "chambre": l["chambre"], "le": l["le"]}


def livre_or_du_sejour(c: Carnet, rid: str) -> list[dict]:
    """GET /registre/sejours/{id}/livre-or : [{id, message, signataire, personne_id, chambre, le}], du plus ancien au
    plus récent. Séjour inconnu (ou annulé) : SejourInconnu."""
    cle = str(rid or "").strip().lower()[:80]
    s = _sejours_registre(c).get(cle)
    if s is None:
        raise SejourInconnu("Séjour inconnu.")
    idx = _Index(c)
    actuel = lambda i: idx.actuel(i) or i  # noqa: E731
    return [_mot(l) for l in c.base.tous("SELECT * FROM livre_or ORDER BY le, id") if _mot_dans(s, l, actuel)]


def livre_or_sans_sejour(c: Carnet) -> list[dict]:
    """GET /registre/livre-or?sans_sejour=1 : les mots rattachés à aucun séjour connu (hors fenêtre, signataire non
    reconnu, ou séjour absent de Registre)."""
    sejours = list(_sejours_registre(c).values())
    idx = _Index(c)
    actuel = lambda i: idx.actuel(i) or i  # noqa: E731
    return [_mot(l) for l in c.base.tous("SELECT * FROM livre_or ORDER BY le, id")
            if not any(_mot_dans(s, l, actuel) for s in sejours)]
