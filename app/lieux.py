"""3.9 : lieux des fiches pour l'ouverture de Douze points 1.21 (point « maison » ou « ville », jamais l'adresse écrite).

Choix du propriétaire du 11/12/2026 :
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
  « Calculer les lieux » (geste du propriétaire) réessaie tout de suite les adresses en erreur, la nuit attend six heures ;
  le bilan dit la cause de la dernière erreur (type, et code HTTP s'il y en a un), jamais l'adresse ;
- 3.24 (demande du propriétaire du 18/12/2026) : tuile « Lieux à préciser » d'À traiter (hors compteur) : les fiches placées
  au centre de leur commune (« ville ») ou introuvables, avec un lien vers Google Maps ; le propriétaire colle les coordonnées
  (« 44.15, 0.61 ») ou le lien de la maison → statut « manuel » (précision « maison » pour Douze points) ; « La commune
  suffit » → statut « ville_ok » (le centre de la commune est gardé, la fiche sort de la tuile). Ces deux statuts sont
  gardés tant que l'adresse ne change pas (même règle que les autres : même empreinte = inchangé) ; un point donné à la
  main vaut pour toutes les fiches à la même adresse ;
- « Ma fiche » (Réglages) dit quelle fiche est celle du propriétaire : Douze points y fait converger les photos.

Ce qui ne sort jamais : l'adresse écrite (ni dans une réponse, ni dans le journal). Le point ne va qu'à Douze points
(GET /douze-points/personnes, jeton) et ne s'écrit dans aucun journal.
"""
from __future__ import annotations

import hashlib
import logging
import re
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
    connus = {l["empreinte"]: ((l["lat"], l["lon"], l["statut"]) if l["statut"] in PLACES else None)
              for l in deja.values() if l["statut"] in (*PLACES, "introuvable")}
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
                bilan[PRECISION[p[2]]] += 1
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


# 3.24 : statuts qui portent un point, et la précision que voient les applis (Douze points)
PRECISION = {"maison": "maison", "ville": "ville", "manuel": "maison", "ville_ok": "ville"}
PLACES = tuple(PRECISION)
A_PRECISER = ("ville", "introuvable")
DISTANCE_MAX_KM = 50          # un point collé à plus de 50 km de sa commune : sans doute la mauvaise maison


def points(c) -> dict[str, dict]:
    """uid → {lat, lon, precision} pour les fiches placées (5 décimales, environ un mètre)."""
    return {l["uid"]: {"lat": round(l["lat"], 5), "lon": round(l["lon"], 5), "precision": PRECISION[l["statut"]]}
            for l in c.base.tous("SELECT uid, lat, lon, statut FROM lieux WHERE statut IN ('maison', 'ville', 'manuel', 'ville_ok')")}


# ---------------------------------------------------------------- 3.24 : lieux à préciser à la main

_NOMBRE = r"[-+]?\d{1,3}(?:\.\d+)?"


def lire_point(texte: str) -> tuple[float, float]:
    """Les coordonnées collées par le propriétaire : « 44.15, 0.61 » (clic droit sur la maison dans Google Maps), ou un lien
    Google Maps (le repère `!3d…!4d…` d'abord, sinon `q=` / `ll=` / `query=`, sinon le centre de la vue `@…`).
    ValueError avec une phrase pour l'écran si rien ne s'y lit."""
    t = (texte or "").strip()
    if not t:
        raise ValueError("Colle les coordonnées ou le lien Google Maps.")
    if re.search(r"(maps\.app\.goo\.gl|goo\.gl/maps)", t):
        raise ValueError("Lien raccourci : carnet ne peut pas l'ouvrir. Dans Google Maps, fais un clic droit sur la "
                         "maison et copie les coordonnées (la première ligne du menu).")
    motifs = [rf"!3d({_NOMBRE})!4d({_NOMBRE})", rf"[?&](?:q|ll|query|destination)=({_NOMBRE}),\s*\+?({_NOMBRE})",
              rf"/search/({_NOMBRE}),\s*\+?({_NOMBRE})", rf"@({_NOMBRE}),({_NOMBRE})"]
    if not re.match(r"https?://", t):
        motifs = [rf"^\s*\(?\s*({_NOMBRE})\s*[,;\s]\s*({_NOMBRE})\s*\)?\s*$"]
        t = t.replace("%2C", ",")
    for m in motifs:
        r = re.search(m, t.replace("%2C", ",").replace("%20", " "))
        if r:
            lat, lon = float(r.group(1)), float(r.group(2))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
                break
            return round(lat, 6), round(lon, 6)
    raise ValueError("Je ne lis pas de coordonnées là-dedans. Colle « 44.15, 0.61 » (clic droit sur la maison dans "
                     "Google Maps) ou le lien de la maison.")


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    import math
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _une_ligne(a: dict) -> str:
    rue = " ".join((a.get("rue") or "").split())
    ville = " ".join(x for x in ((a.get("cp") or "").strip(), (a.get("ville") or "").strip()) if x)
    return ", ".join(x for x in (rue, ville, (a.get("pays") or "").strip()) if x)


def a_preciser(c) -> list[dict]:
    """Les fiches placées au centre de leur commune ou introuvables, adresse actuelle (une fiche dont l'adresse a
    changé depuis le calcul attend le prochain calcul). Un lien Google Maps par fiche ; triées par nom."""
    from urllib.parse import quote
    from .modele import nom_affiche
    fiches = c.fiches()
    sortie = []
    for l in c.base.tous("SELECT uid, empreinte, lat, lon, statut FROM lieux WHERE statut IN ('ville', 'introuvable')"):
        f = fiches.get(l["uid"])
        a = adresse_de(f) if f else None
        if not a or empreinte(a) != l["empreinte"]:
            continue
        ligne = _une_ligne(a)
        sortie.append({"uid": l["uid"], "nom": nom_affiche(f), "adresse": ligne, "statut": l["statut"],
                       "maps": "https://www.google.com/maps/search/?api=1&query=" + quote(ligne)})
    sortie.sort(key=lambda x: _plat(x["nom"]))
    return sortie


def _ligne_a_jour(c, uid: str) -> dict:
    l = c.base.un("SELECT uid, empreinte, lat, lon, statut FROM lieux WHERE uid = ?", (uid,))
    f = c.fiches().get(uid)
    a = adresse_de(f) if f else None
    if not l or not a or empreinte(a) != l["empreinte"] or l["statut"] not in A_PRECISER:
        raise LookupError("Ce lieu n'est plus à préciser (adresse changée, ou déjà fait) : recharge la tuile.")
    return l


def poser_point(c, uid: str, texte: str, forcer: bool = False) -> dict:
    """Enregistre le point donné à la main (statut « manuel ») pour la fiche et toutes celles à la même adresse.
    Plus de DISTANCE_MAX_KM du centre de la commune : refusé sauf `forcer` (le propriétaire confirme)."""
    l = _ligne_a_jour(c, uid)
    lat, lon = lire_point(texte)
    if l["statut"] == "ville" and l["lat"] is not None and not forcer:
        d = _km((l["lat"], l["lon"]), (lat, lon))
        if d > DISTANCE_MAX_KM:
            return {"ok": False, "loin_km": round(d), "message": f"Ce point est à {round(d)} km du centre de la commune "
                    "de la fiche : est-ce bien la bonne maison ?"}
    n = 0
    for r in c.base.tous("SELECT uid FROM lieux WHERE empreinte = ? AND statut IN ('ville', 'introuvable')", (l["empreinte"],)):
        _ecrire(c, r["uid"], l["empreinte"], (lat, lon, "manuel"), "manuel")
        n += 1
    log.info("Lieux : point donné à la main (%d fiche(s))", n)
    return {"ok": True, "fiches": n, "lat": lat, "lon": lon}


def commune_suffit(c, uid: str) -> dict:
    """Garde le centre de la commune (statut « ville_ok ») : la fiche, et celles à la même adresse, sortent de la tuile."""
    l = _ligne_a_jour(c, uid)
    if l["statut"] != "ville":
        raise LookupError("Adresse introuvable : pas de centre de commune à garder. Colle un point ou corrige l'adresse.")
    n = len(c.base.tous("SELECT uid FROM lieux WHERE empreinte = ? AND statut = 'ville'", (l["empreinte"],)))
    c.base.executer("UPDATE lieux SET statut = 'ville_ok', le = ? WHERE empreinte = ? AND statut = 'ville'",
                    (iso(maintenant()), l["empreinte"]))
    return {"ok": True, "fiches": n}


def compte(c) -> dict:
    """Nombres seulement (fiche Connexion) : placées « maison », « ville », introuvables, en erreur, sans adresse."""
    n = {"maison": 0, "ville": 0, "introuvable": 0, "erreur": 0, "manuel": 0, "ville_ok": 0}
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
