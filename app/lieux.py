"""3.9 : lieux des fiches pour l'ouverture de Douze points 1.21 (point « maison » ou « ville », jamais l'adresse écrite).

Choix de Julien du 11/12/2026 :
- carnet calcule un point (latitude, longitude) à partir de l'adresse de chaque fiche, en demandant une seule fois
  par adresse au service public d'OpenStreetMap (Nominatim). Le résultat est gardé en base avec l'empreinte de
  l'adresse et n'est refait que si l'adresse change ;
- adresse « domicile » d'abord, sinon la première adresse de la fiche ;
- point « maison » seulement si Nominatim répond au niveau du bâtiment ou du numéro (place_rank ≥ 28) ; sinon une
  seconde demande sur la commune seule (code postal, ville, pays) donne un point « ville » (Ultron, constat 1 : ne
  jamais zoomer sur la mauvaise maison devant tout le monde) ;
- une demande par seconde au plus, User-Agent identifié (règles d'usage de Nominatim) ;
- 3.23.1 : User-Agent en ASCII seulement (le « é » de « hébergés » faisait échouer chaque demande avant même
  qu'elle parte : 71 erreurs le 18/12/2026) ; si la recherche par rue ne trouve pas le numéro, une recherche en texte
  libre (l'adresse sur une ligne) est tentée avant le repli sur la commune (lieu-dit écrit dans la ligne de la rue) ;
  « Calculer les lieux » (geste de Julien) réessaie tout de suite les adresses en erreur, la nuit attend six heures ;
  le bilan dit la cause de la dernière erreur (type, et code HTTP s'il y en a un), jamais l'adresse ;
- « Ma fiche » (Réglages) dit quelle fiche est celle de Julien : Douze points y fait converger les photos.

Ce qui ne sort jamais : l'adresse écrite (ni dans une réponse, ni dans le journal). Le point ne va qu'à Douze points
(GET /douze-points/personnes, jeton) et ne s'écrit dans aucun journal.
"""
from __future__ import annotations

import hashlib
import logging
import time
import unicodedata
from typing import Callable

import httpx

from .temps import iso, maintenant

log = logging.getLogger("carnet")

NOMINATIM = "https://nominatim.openstreetmap.org"
USER_AGENT = "carnet-maison/3.23 (contacts auto-heberges; une demande par adresse)"   # ASCII seulement (en-tête HTTP)
INTERVALLE_S = 1.1            # une demande par seconde au plus (marge comprise)
RANG_MAISON = 28              # place_rank de Nominatim : 28 à 30 = numéro, bâtiment
REESSAI_ERREUR_S = 6 * 3600   # Nominatim injoignable : on réessaie au bout de six heures
PLAFOND = 200                 # demandes au plus par passage (le reste au passage suivant)

# Appel remplaçable dans les tests (faux Nominatim, aucun réseau) : (params) → liste de résultats JSON
Appel = Callable[[dict], list]


def _plat(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join("".join(ch for ch in s if not unicodedata.combining(ch)).casefold().split())


def adresse_de(fiche: dict) -> dict | None:
    """L'adresse retenue pour le lieu : « domicile » d'abord, sinon la première ; None si aucune n'a de ville ni
    de code postal (une rue seule ne se place pas)."""
    adresses = [a for a in fiche.get("adresses") or [] if isinstance(a, dict)]
    adresses.sort(key=lambda a: 0 if a.get("type") == "domicile" else 1)
    for a in adresses:
        if (a.get("ville") or "").strip() or (a.get("cp") or "").strip():
            return a
    return None


def empreinte(a: dict) -> str:
    texte = "|".join(_plat(a.get(k) or "") for k in ("rue", "cp", "ville", "pays"))
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:24]


def _appel_reel(base: str) -> Appel:
    def appeler(params: dict) -> list:
        with httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT, "Accept-Language": "fr"}) as cl:
            r = cl.get(f"{base.rstrip('/')}/search", params={**params, "format": "jsonv2", "limit": 1})
            r.raise_for_status()
            donnees = r.json()
            return donnees if isinstance(donnees, list) else []
    return appeler


class _Cadence:
    """Une demande par INTERVALLE_S au plus, sur tout le passage."""

    def __init__(self, attendre: Callable[[float], None], horloge: Callable[[], float]):
        self.attendre, self.horloge, self.derniere = attendre, horloge, None

    def __call__(self) -> None:
        if self.derniere is not None:
            reste = INTERVALLE_S - (self.horloge() - self.derniere)
            if reste > 0:
                self.attendre(reste)
        self.derniere = self.horloge()


def _point(resultats: list) -> tuple[float, float, int] | None:
    if not resultats:
        return None
    r = resultats[0]
    try:
        return float(r["lat"]), float(r["lon"]), int(r.get("place_rank") or 0)
    except (KeyError, TypeError, ValueError):
        return None


def placer(a: dict, appeler: Appel, cadence: Callable[[], None]) -> tuple[float, float, str] | None:
    """(lat, lon, précision) pour une adresse, ou None si introuvable. Exceptions réseau : remontées."""
    pays = (a.get("pays") or "").strip()
    rue, cp, ville = (a.get("rue") or "").strip(), (a.get("cp") or "").strip(), (a.get("ville") or "").strip()
    if rue:
        rue = " ".join(rue.split())
        cadence()
        p = _point(appeler({k: v for k, v in (("street", rue), ("postalcode", cp), ("city", ville),
                                              ("country", pays)) if v}))
        if p and p[2] >= RANG_MAISON:
            return p[0], p[1], "maison"
        # 3.23.1 : texte libre (Nominatim y retrouve souvent le numéro quand un lieu-dit suit la rue)
        cadence()
        p = _point(appeler({"q": ", ".join(x for x in (rue, " ".join(y for y in (cp, ville) if y), pays) if x)}))
        if p and p[2] >= RANG_MAISON:
            return p[0], p[1], "maison"
    cadence()
    p = _point(appeler({k: v for k, v in (("postalcode", cp), ("city", ville), ("country", pays)) if v}))
    return (p[0], p[1], "ville") if p else None


def _cause(exc: Exception) -> str:
    """Le type de l'erreur, avec le code HTTP s'il y en a un ; jamais l'adresse ni l'URL."""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    return type(exc).__name__


def calculer(c, appeler: Appel | None = None, attendre: Callable[[float], None] = time.sleep,
             horloge: Callable[[], float] = time.monotonic, plafond: int = PLAFOND, reessayer: bool = False) -> dict:
    """Calcule les lieux manquants ou dont l'adresse a changé ; retire ceux des fiches disparues ou sans adresse.
    `reessayer` (3.23.1, geste « Calculer les lieux ») : les adresses en erreur sont redemandées tout de suite, sans
    attendre six heures. Renvoie un bilan sans aucun nom ni adresse."""
    appeler = appeler or _appel_reel(getattr(c.cfg, "nominatim_url", "") or NOMINATIM)
    cadence = _Cadence(attendre, horloge)
    deja = {l["uid"]: l for l in c.base.tous("SELECT uid, empreinte, lat, lon, statut, le FROM lieux")}
    # 11/12/2026 : plusieurs fiches à la même adresse → un seul point (Douze points en fait un seul faisceau avec
    # toutes leurs photos) et une seule demande à Nominatim pour cette adresse
    connus = {l["empreinte"]: ((l["lat"], l["lon"], l["statut"]) if l["statut"] in ("maison", "ville") else None)
              for l in deja.values() if l["statut"] in ("maison", "ville", "introuvable")}
    bilan = {"calcules": 0, "maison": 0, "ville": 0, "introuvables": 0, "erreurs": 0, "inchanges": 0, "retires": 0,
             "reportes": 0, "cause": ""}
    fiches = c.fiches()
    gardes = set()
    demandes = 0
    for uid, f in fiches.items():
        a = adresse_de(f)
        if not a:
            continue
        gardes.add(uid)
        e = empreinte(a)
        l = deja.get(uid)
        if l and l["empreinte"] == e:
            if l["statut"] != "erreur":
                bilan["inchanges"] += 1
                continue
            if not reessayer:
                try:
                    if time.time() - _epoque(l["le"]) < REESSAI_ERREUR_S:
                        bilan["inchanges"] += 1
                        continue
                except ValueError:
                    pass
        if e in connus:                          # même adresse qu'une autre fiche : même point, sans demande
            p = connus[e]
            _ecrire(c, uid, e, p, p[2] if p else "introuvable")
            bilan["inchanges" if l and l["empreinte"] == e else "calcules" if p else "introuvables"] += 1
            if p and not (l and l["empreinte"] == e):
                bilan[p[2]] += 1
            continue
        if demandes >= plafond:
            bilan["reportes"] += 1
            continue
        demandes += 1
        try:
            p = placer(a, appeler, cadence)
        except (httpx.HTTPError, ValueError) as exc:
            bilan["cause"] = _cause(exc)
            log.info("Lieux : Nominatim injoignable (%s)", bilan["cause"])
            _ecrire(c, uid, e, None, "erreur")
            bilan["erreurs"] += 1
            continue
        connus[e] = p
        if p:
            _ecrire(c, uid, e, p, p[2])
            bilan["calcules"] += 1
            bilan[p[2]] += 1
        else:
            _ecrire(c, uid, e, None, "introuvable")
            bilan["introuvables"] += 1
    for uid in set(deja) - gardes:
        c.base.executer("DELETE FROM lieux WHERE uid = ?", (uid,))
        bilan["retires"] += 1
    log.info("Lieux : %s", bilan)
    c.base.ecrire("lieux", {"le": iso(maintenant()), **bilan})
    return bilan


def _epoque(texte: str) -> float:
    from datetime import datetime
    return datetime.fromisoformat(texte).timestamp()


def _ecrire(c, uid: str, e: str, p, statut: str) -> None:
    lat, lon = (p[0], p[1]) if p else (None, None)
    c.base.executer("INSERT INTO lieux(uid, empreinte, lat, lon, statut, le) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(uid) DO UPDATE SET empreinte=excluded.empreinte, lat=excluded.lat, lon=excluded.lon, "
                    "statut=excluded.statut, le=excluded.le", (uid, e, lat, lon, statut, iso(maintenant())))


def points(c) -> dict[str, dict]:
    """uid → {lat, lon, precision} pour les fiches placées (5 décimales, environ un mètre)."""
    return {l["uid"]: {"lat": round(l["lat"], 5), "lon": round(l["lon"], 5), "precision": l["statut"]}
            for l in c.base.tous("SELECT uid, lat, lon, statut FROM lieux WHERE statut IN ('maison', 'ville')")}


def compte(c) -> dict:
    """Nombres seulement (fiche Connexion) : placées « maison », « ville », introuvables, en erreur, sans adresse."""
    n = {"maison": 0, "ville": 0, "introuvable": 0, "erreur": 0}
    for l in c.base.tous("SELECT statut, COUNT(*) AS n FROM lieux GROUP BY statut"):
        n[l["statut"]] = l["n"]
    placees = {l["uid"] for l in c.base.tous("SELECT uid FROM lieux")}
    n["sans_adresse"] = sum(1 for uid, f in c.fiches().items() if uid not in placees and not adresse_de(f))
    return n


def message(b: dict) -> str:
    morceaux = [f"{b['calcules']} lieu(x) calculé(s) ({b['maison']} à la maison, {b['ville']} à la ville)"]
    if b["introuvables"]:
        morceaux.append(f"{b['introuvables']} adresse(s) introuvable(s)")
    if b["erreurs"]:
        cause = f" ({b['cause']})" if b.get("cause") else ""
        morceaux.append(f"{b['erreurs']} erreur(s) de Nominatim{cause}, réessai à la main ou dans six heures")
    if b["reportes"]:
        morceaux.append(f"{b['reportes']} reporté(s) au prochain passage")
    morceaux.append(f"{b['inchanges']} inchangé(s)")
    return "Lieux : " + ", ".join(morceaux) + "."
