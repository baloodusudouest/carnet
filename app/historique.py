"""carnet au Journal commun (3.26.0, charte § 11).

Le Journal commun (`app/journal.py`, `journal.db` dans le dossier de données) est le seul historique qui s'affiche dans
Réglages. Il remplace deux listes de carnet :
- « Entrées du journal » (table `journal`, ~65 endroits du code appellent `Base.noter`) : `Base.noter` écrit désormais au
  Journal commun (hook `sortie_journal`, posé par `installer`) ; sans Journal (tests, outils), la table sert encore ;
- « Écrit par carnet tout seul » (table `automatiques`) : chaque écriture y garde sa ligne au Journal, annulable tant que
  la valeur écrite est encore celle de la fiche. L'annulation, c'est l'ancien « Défaire » (`famille.defaire`), qui reste le
  MOTEUR : il vérifie la valeur, refuse pour l'arbre (Racines), coupe l'interrupteur de la fête ou de la famille.

Reprise sans perte, sans marque globale : chaque ancienne ligne a sa clé (table `migrations` du Journal) ; la reprise compare
TOUJOURS les clés de la base à celles du Journal. Une ligne en échec est notée et n'empêche pas les suivantes. La ligne d'une
écriture automatique garde le numéro ET l'empreinte de l'écriture : si une base restaurée porte, sous ce numéro, une autre
écriture, la ligne n'est plus annulable.

L'origine d'une ligne (« ecran », « automatique », « externe ») vient de l'adresse de la requête (la garde pose ORIGINE) ;
hors requête (la nuit, un fil de fond), elle vaut « automatique ». Jamais de secret dans une ligne.
"""
from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timedelta

from . import journal as j_commun
from . import maison
from .garde import ErreurCarnet

log = logging.getLogger("carnet.historique")

ORIGINE: contextvars.ContextVar[str] = contextvars.ContextVar("carnet_origine", default="automatique")
TAILLE_LOT = 200

# type de l'ancienne table `journal` → service de la fiche « Connexion » (None : aucun service en particulier)
SERVICE_DU_TYPE = {
    "ecriture": "icloud", "sauvegarde": "icloud", "restauration": "icloud", "kit": "kit-urgence",
    "synology": "synology-contacts", "coffre": "coffre-contacts", "registre": "registre", "linkedin": "linkedin",
    "liens": "immich", "photos": "immich",
}
RESEAUX = (("Telegram", "telegram"), ("Facebook", "facebook"), ("Instagram", "instagram"))


def _service(type_: str, message: str) -> str | None:
    if type_ == "reseaux":
        return next((s for debut, s in RESEAUX if message.startswith(debut)), None)
    if type_ == "veille":
        return "icloud" if message.startswith("Lecture d'iCloud") else None
    return SERVICE_DU_TYPE.get(type_)


def phrase_de(message: str) -> str:
    """Une phrase complète : majuscule au début, un point à la fin (sauf !, ? ou …)."""
    t = " ".join(str(message or "").split())
    if not t:
        return "Ligne sans texte."
    t = t[0].upper() + t[1:]
    return t if t.endswith((".", "!", "?", "…")) else t + "."


def _detail(type_: str, details) -> str:
    texte = f"Type « {type_} »"
    if details:
        try:
            brut = details if isinstance(details, str) else json.dumps(details, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            brut = str(details)
        texte += " · " + brut
    return texte


class JournalCarnet(j_commun.Journal):
    """Le Journal commun de carnet : la purge de 400 jours retire AUSSI les lignes reprises de l'ancien historique
    (le Journal commun les garde pour toujours ; carnet, non : une ligne de plus d'un an n'a plus d'utilité)."""

    def conserver(self, jours: int = j_commun.JOURS_CONSERVES) -> int:
        n = super().conserver(jours)
        limite = (self._maintenant() - timedelta(days=jours)).timestamp()
        with self._transaction() as c:
            n += c.execute("DELETE FROM lignes WHERE ts < ? AND quoi = 'ancien'", (limite,)).rowcount
        return int(n)


# ---------------------------------------------------------------- écrire

def ecrire(c, quoi: str, phrase: str, service: str | None = None, avant: dict | None = None, apres: dict | None = None,
           annulable: bool = False, detail: str | None = None, origine: str | None = None, maintenir: bool = False):
    """Une ligne au Journal commun ; rend son numéro, ou None si le Journal est absent ou en panne (le geste est déjà
    fait : une panne du journal ne le défait jamais)."""
    j = getattr(c.base, "journal_commun", None)
    if j is None:
        return None
    try:
        return j.ecrire(quoi, phrase, origine or ORIGINE.get(), service, avant=avant, apres=apres, annulable=annulable,
                        detail=detail, maintenir=maintenir)
    except Exception as exc:  # noqa: BLE001
        log.warning("geste fait, mais non noté au Journal (%s)", maison.message_erreur(exc))
        return None


def _instant(le) -> datetime | None:
    """La date donnée à `noter(..., le=)` (ISO ou datetime), avec fuseau ; None si absente ou illisible."""
    if not le:
        return None
    try:
        t = le if isinstance(le, datetime) else datetime.fromisoformat(str(le).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


def _sortie_noter(c):
    def sortie(type_: str, message: str, details, le) -> bool:
        j = getattr(c.base, "journal_commun", None)
        if j is None:
            return False
        instant = _instant(le)
        if instant is None:
            j.ecrire(type_, phrase_de(message), ORIGINE.get(), _service(type_, message), detail=_detail(type_, details))
        else:                                       # 3.26.0 : la date donnée par l'appelant est celle de la ligne
            with j._transaction() as cx:           # noqa: SLF001 — module commun, même processus
                j._inserer(cx, type_, phrase_de(message), ORIGINE.get(), _service(type_, message), None, None,   # noqa: SLF001
                           j_commun._GESTE_COURANT.get(), False, _detail(type_, details), instant)     # noqa: SLF001
        return True
    return sortie


# ---------------------------------------------------------------- écritures automatiques (table `automatiques`)

def empreinte(l) -> str:
    graine = "\x1f".join(str(l[k] or "") for k in ("id", "le", "service", "sujet", "cible", "avant", "apres"))
    return hashlib.sha1(graine.encode()).hexdigest()[:12]


def cle_automatique(l) -> str:
    return f"carnet-auto-{l['id']}-{empreinte(l)}"


LIEUX = {"icloud": "iCloud", "immich": "Immich", "arbre": "l'arbre"}
QUOI = {"fete": "Fête", "mariage": "Mariage", "deces": "Décès", "naissance": "Naissance"}


def phrase_automatique(c, l) -> str:
    """« Fête : 3 mars (avant : 4 mars) pour Camille Garnier, écrite tout seul dans iCloud. » (jamais d'identifiant)."""
    from . import famille
    fiches = c.fiches()
    f = fiches.get(l["cible"])
    if not f and l["sujet"] == "naissance":
        uid = next((u for u, v in c.liaisons().items() if v.get(l["service"]) == l["cible"]), None)
        f = fiches.get(uid) if uid else None
    from .modele import nom_affiche
    nom = nom_affiche(f) if f else ("un couple de l'arbre" if "|" in (l["cible"] or "") else "une personne de l'arbre")
    quoi = QUOI.get(l["sujet"], l["sujet"])
    texte = f"{quoi} : {famille.date_lisible(l['apres'] or '')}"
    if l["avant"]:
        texte += f" (avant : {famille.date_lisible(l['avant'])})"
    fin = f"{texte} pour {nom}, écrit tout seul dans {LIEUX.get(l['service'], l['service'])}."
    if l["service"] == "icloud" and not l["defaite"]:
        # 3.26.0 : annuler coupe l'écriture automatique, sinon la nuit réécrirait la date
        fin += (" Annuler coupe aussi l'écriture automatique des fêtes." if l["sujet"] == "fete"
                else " Annuler coupe aussi l'écriture automatique des dates de famille.")
    return fin


def _annulable(l) -> bool:
    return l["service"] in ("icloud", "immich") and not l["defaite"]


def _efface_en_annulant(l) -> bool:
    """3.27.0 (charte 0.18.0) : la valeur écrite n'existait pas avant : annuler la ligne l'EFFACE chez le service."""
    return _annulable(l) and not l["avant"]


def ligne_automatique(c, j, l, origine: str, instant: datetime | None = None) -> bool:
    """La ligne du Journal de cette écriture, écrite une seule fois (sa clé, dans la même transaction). Vrai si écrite."""
    k = cle_automatique(l)
    annulable = _annulable(l)
    texte = phrase_automatique(c, l)
    if l["defaite"]:
        texte = f"{texte[:-1]} (défaite)."
    if instant is None:
        try:
            instant = datetime.fromisoformat(str(l["le"]).replace("Z", "+00:00"))
            if instant.tzinfo is None:
                instant = instant.astimezone()
        except ValueError:
            instant = None
    with j._transaction() as cx:                                             # noqa: SLF001 — module commun, même processus
        if cx.execute("SELECT 1 FROM migrations WHERE cle = ?", (k,)).fetchone():
            return False
        cx.execute("INSERT INTO migrations (cle, le) VALUES (?, ?)", (k, j._maintenant().isoformat(timespec="seconds")))  # noqa: SLF001
        j._inserer(cx, "automatique" if annulable else "ancien", texte, origine, l["service"],                         # noqa: SLF001
                   {"id": l["id"], "empreinte": empreinte(l)} if annulable else None, None, None, annulable,
                   f"Écriture automatique n° {l['id']} · {l['sujet']}", instant, _efface_en_annulant(l))
    return True


def _defaire_automatique(c):
    def defaire(avant, apres) -> None:
        from . import famille
        from .carnet import Occupe
        avant = avant or {}
        try:
            ident = int(avant.get("id"))
        except (TypeError, ValueError) as exc:
            raise j_commun.PlusAnnulable("Cette ligne ne peut plus être annulée.") from exc
        l = c.base.un("SELECT * FROM automatiques WHERE id = ?", (ident,))
        if l is None or l["defaite"]:
            raise j_commun.PlusAnnulable("Cette écriture a déjà été défaite.")
        if empreinte(l) != avant.get("empreinte"):
            raise j_commun.PlusAnnulable("Cette ligne ne correspond plus à l'écriture gardée : rien n'est défait.")
        try:
            res = famille.defaire(c, ident)
        except (ErreurCarnet, Occupe) as exc:
            raise j_commun.PlusAnnulable(str(exc)) from exc
        if isinstance(res, dict) and res.get("defaite") is False:
            raise j_commun.PlusAnnulable(res.get("message") or "Cette écriture ne se défait plus ici.")
    return defaire


def _sortie_automatique(c):
    def sortie(ident: int) -> None:
        j = getattr(c.base, "journal_commun", None)
        l = c.base.un("SELECT * FROM automatiques WHERE id = ?", (ident,))
        if j is not None and l is not None:
            ligne_automatique(c, j, l, ORIGINE.get())
    return sortie


# ---------------------------------------------------------------- « Délier » (liaisons et réseaux)

SERVICE_LIAISON = {"immich": "immich", "arbre": "racines", "telegram": "telegram", "facebook": "facebook",
                   "instagram": "instagram", "linkedin": "linkedin"}
NOM_LIEN = {"immich": "Immich", "arbre": "Racines", "telegram": "Telegram", "facebook": "Facebook",
            "instagram": "Instagram", "linkedin": "LinkedIn"}


def noter_deliaison(c, uid: str, service: str, ext_id: str | None = None, statut: str = "confirmee",
                    annulable: bool = False) -> None:
    """« Délier » écrit une ligne au Journal (jamais d'identifiant dans la phrase). Annulable pour Immich et Racines : la
    liaison revient, le refus est retiré, sauf si une liaison existe déjà pour cette fiche ou cette personne."""
    from .modele import nom_affiche
    f = c.fiches().get(uid)
    nom = nom_affiche(f) if f else "un contact"
    phrase = f"Liaison avec {NOM_LIEN.get(service, service)} retirée pour {nom}."
    avant = {"uid": uid, "service": service, "ext_id": ext_id, "statut": statut} if annulable else None
    ecrire(c, "deliaison" if annulable else "liaison", phrase, SERVICE_LIAISON.get(service), avant=avant,
           annulable=annulable)


def _defaire_deliaison(c):
    def defaire(avant, apres) -> None:
        avant = avant or {}
        uid, service, ext_id = avant.get("uid"), avant.get("service"), avant.get("ext_id")
        if not (uid and ext_id and service in ("immich", "arbre")):
            raise j_commun.PlusAnnulable("Cette ligne ne peut plus être annulée.")
        if uid not in c.fiches():
            raise j_commun.PlusAnnulable("Ce contact n'existe plus : rien n'est remis.")
        # sous le verrou de carnet : la nuit ne relie pas la même personne entre la vérification et la remise
        with c.base.transaction() as cx:
            if cx.execute("SELECT 1 FROM liaisons WHERE (uid = ? AND service = ?) OR (service = ? AND ext_id = ?)",
                          (uid, service, service, ext_id)).fetchone():
                raise j_commun.PlusAnnulable("Une liaison existe déjà : rien n'est remis.")
            cx.execute("INSERT INTO liaisons(uid, service, ext_id, statut, le) VALUES (?,?,?,?,?)",
                       (uid, service, ext_id, avant.get("statut") or "confirmee", maison_iso()))
            cx.execute("DELETE FROM refus WHERE uid = ? AND service = ? AND ext_id = ?", (uid, service, ext_id))
        c.oublier()
    return defaire


def maison_iso() -> str:
    from .temps import iso, maintenant
    return iso(maintenant())


# ---------------------------------------------------------------- réglages (annulables seulement si inchangés)

def noter_reglage(c, phrase: str, avant: dict, apres: dict, detail: str | None = None) -> None:
    """Un réglage changé : une ligne annulable (le réglage revient à `avant` tant qu'il vaut encore `apres`). Sans Journal :
    l'ancienne table."""
    if ecrire(c, "reglage", phrase, avant=avant, apres=apres, annulable=True,
              detail=detail or _detail("reglages", None)) is None:
        c.base.noter("reglages", phrase)


def _defaire_reglage(c):
    def defaire(avant, apres) -> None:
        from . import reglages
        avant, apres = avant or {}, apres or {}
        actuel = reglages.tout(c)
        if not apres or any(actuel.get(k) != v for k, v in apres.items()):
            raise j_commun.PlusAnnulable("Ce réglage a changé depuis : rien n'a été remis.")
        try:
            reglages.changer(c, avant, journal=False)
        except ErreurCarnet as exc:
            raise j_commun.PlusAnnulable(f"Ce réglage ne peut plus être remis : {exc}") from exc
    return defaire


# ---------------------------------------------------------------- reprise de l'ancien historique

def _ligne_ancienne(r: dict) -> dict:
    texte = phrase_de(r["message"])
    return {"phrase": texte, "le": r["le"], "origine": "ecran", "service": _service(r["type"], r["message"]),
            "detail": _detail(r["type"], r.get("details"))}


def cle_ancienne(r: dict) -> str:
    graine = "\x1f".join(str(r.get(k) or "") for k in ("id", "type", "le", "message", "details"))
    return f"carnet-journal-{r['id']}-{hashlib.sha1(graine.encode()).hexdigest()[:12]}"


def _cles_reprises(j) -> set[str]:
    try:
        cx = sqlite3.connect(f"file:{j.chemin}?mode=ro", uri=True, timeout=5)
        try:
            return {r[0] for r in cx.execute("SELECT cle FROM migrations WHERE cle LIKE 'carnet-%'")}
        finally:
            cx.close()
    except sqlite3.Error:
        return set()


def _a_reprendre(c, j) -> tuple[list[dict], list]:
    deja = _cles_reprises(j)
    anciennes = [r for r in c.base.anciennes_lignes() if cle_ancienne(r) not in deja]
    automatiques = [l for l in c.base.tous("SELECT * FROM automatiques ORDER BY id") if cle_automatique(l) not in deja]
    return anciennes, automatiques


def _reprendre_lot(c, j, anciennes: list[dict], automatiques: list) -> int:
    n = 0
    for r in anciennes:
        try:
            n += j.migrer([_ligne_ancienne(r)], cle_ancienne(r))
        except Exception as exc:  # noqa: BLE001 — une ligne en échec n'empêche pas les suivantes
            log.warning("ligne n° %s de l'ancien journal non reprise (%s)", r["id"], maison.message_erreur(exc))
    for l in automatiques:
        try:
            n += 1 if ligne_automatique(c, j, l, "automatique") else 0
        except Exception as exc:  # noqa: BLE001
            log.warning("écriture automatique n° %s non reprise (%s)", l["id"], maison.message_erreur(exc))
    return n


def verifier_lignes(c, j) -> int:
    """Rend non annulables les lignes dont l'écriture a disparu (base restaurée en arrière) ou dont l'empreinte ne
    correspond plus, et celles d'un réglage qui ne vaut plus la valeur écrite. À la reprise et après une restauration.
    Rend le nombre de lignes rendues non annulables."""
    from . import reglages
    try:
        actuel = reglages.tout(c)
        encore = c.base.tous("SELECT * FROM automatiques WHERE defaite IS NULL OR defaite = ''")
        gardees = {l["id"]: empreinte(l) for l in encore}
        effacent = {l["id"] for l in encore if _efface_en_annulant(l)}
        a_fermer: list[int] = []
        a_maintenir: list[int] = []            # 3.27.0 : lignes écrites avant que « maintenir » existe
        with j._connexion() as cx:                                                  # noqa: SLF001
            for r in cx.execute("SELECT id, quoi, avant, apres FROM lignes WHERE annulable = 1 AND annulee = 0 "
                                "AND quoi IN ('automatique', 'reglage', 'restauration')"):
                if r["quoi"] == "automatique":
                    avant = j_commun._lire_json(r["avant"]) or {}                    # noqa: SLF001
                    try:
                        ok = gardees.get(int(avant.get("id"))) == avant.get("empreinte")
                    except (TypeError, ValueError):
                        ok = False
                else:
                    apres = j_commun._lire_json(r["apres"]) or {}                    # noqa: SLF001
                    ok = bool(apres) and all(actuel.get(k) == v for k, v in apres.items())
                if not ok:
                    a_fermer.append(r["id"])
                elif r["quoi"] == "automatique" and int(avant.get("id")) in effacent:
                    a_maintenir.append(r["id"])
        if a_fermer:
            with j._transaction() as cx:                                            # noqa: SLF001
                cx.executemany("UPDATE lignes SET annulable = 0 WHERE id = ?", [(i,) for i in a_fermer])
        if a_maintenir:
            with j._transaction() as cx:                                            # noqa: SLF001
                cx.executemany("UPDATE lignes SET maintenir = 1 WHERE id = ?", [(i,) for i in a_maintenir])
        return len(a_fermer)
    except Exception as exc:  # noqa: BLE001 — une vérification ratée ne bloque jamais le démarrage
        log.warning("vérification des lignes annulables ratée (%s)", maison.message_erreur(exc))
        return 0


def reprendre(c, j) -> int:
    """Reprise d'un seul tenant (tests, petites bases) : rend le nombre de lignes reprises."""
    try:
        anciennes, automatiques = _a_reprendre(c, j)
        n = _reprendre_lot(c, j, anciennes, automatiques)
        verifier_lignes(c, j)
        return n
    except Exception as exc:  # noqa: BLE001
        log.warning("reprise de l'ancien historique ratée (%s)", maison.message_erreur(exc))
        return 0


async def reprendre_en_fond(c, j, lot: int = TAILLE_LOT) -> int:
    """La même reprise hors du démarrage : par lots, dans un fil, l'appli répond pendant ce temps."""
    repris = 0
    try:
        anciennes, automatiques = await asyncio.to_thread(_a_reprendre, c, j)
        for i in range(0, len(anciennes), lot):
            repris += await asyncio.to_thread(_reprendre_lot, c, j, anciennes[i:i + lot], [])
            await asyncio.sleep(0)
        for i in range(0, len(automatiques), lot):
            repris += await asyncio.to_thread(_reprendre_lot, c, j, [], automatiques[i:i + lot])
            await asyncio.sleep(0)
        await asyncio.to_thread(verifier_lignes, c, j)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        log.warning("reprise de l'ancien historique ratée (%s)", maison.message_erreur(exc))
    return repris


# ---------------------------------------------------------------- installation

def installer(c, j) -> None:
    """Branche carnet sur son Journal commun : hooks de la base et annuleurs."""
    c.base.journal_commun = j
    c.base.sortie_journal = _sortie_noter(c)
    c.base.sortie_automatique = _sortie_automatique(c)
    j.annuleur("automatique", _defaire_automatique(c))
    from . import foyers                  # ici : foyers importe ce module
    j.annuleur("foyer", foyers.annuleur(c))
    j.annuleur("deliaison", _defaire_deliaison(c))
    j.annuleur("reglage", _defaire_reglage(c))
    j.annuleur("restauration", _defaire_reglage(c))


def retirer(c) -> None:
    c.base.journal_commun = None
    c.base.sortie_journal = None
    c.base.sortie_automatique = None
