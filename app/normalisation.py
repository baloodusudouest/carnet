"""Mise en forme et clés de comparaison des valeurs d'une fiche."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from urllib.parse import urlparse

import phonenumbers
from phonenumbers import PhoneNumberFormat, PhoneNumberType

from .modele import CHAMPS_MULTIPLES, completer


class ValeurInvalide(ValueError):
    """Valeur saisie impossible à interpréter (le message est montré tel quel).
    3.11.0 : `champ` nomme le champ fautif (« anniversaire », « dates_autres.2 »…), pour l'afficher sous ce champ."""

    def __init__(self, message: str, champ: str | None = None):
        super().__init__(message)
        self.champ = champ


def sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in decompose if not unicodedata.combining(c))


def cle_texte(texte: str) -> str:
    """Clé de comparaison : minuscules, sans accents, ponctuation réduite.
    Les lettres de tous les alphabets sont gardées (cyrillique, grec, chinois…)."""
    t = sans_accents(texte).lower()
    t = re.sub(r"[^\w@+]+|_", " ", t)
    return " ".join(t.split())


# ---------------------------------------------------------------- noms

def _majuscule_initiale(mot: str) -> str:
    return mot[:1].upper() + mot[1:].lower() if mot else mot


def formater_prenom(prenom: str) -> str:
    """« jean-pierre » ou « JEAN-PIERRE » → « Jean-Pierre ». Une casse déjà mixte est respectée."""
    p = " ".join((prenom or "").split())
    if not p or (p != p.upper() and p != p.lower()):
        return p
    morceaux = re.split(r"([ \-'’])", p)
    return "".join(_majuscule_initiale(m) if m not in " -'’" else m for m in morceaux)


def formater_nom(nom: str) -> str:
    """Le nom de famille en majuscules (accents conservés) : « Prénom NOM »."""
    return " ".join((nom or "").split()).upper()


def separer_nom_complet(complet: str) -> tuple[str, str]:
    """Repli quand une source n'a qu'un nom complet. Un mot déjà en majuscules est pris
    pour le nom de famille ; sinon le dernier mot."""
    mots = (complet or "").split()
    if not mots:
        return "", ""
    if len(mots) == 1:
        return mots[0], ""
    majuscules = [m for m in mots if len(m) > 1 and m.isupper()]
    if majuscules and len(majuscules) < len(mots):
        nom = " ".join(majuscules)
        prenom = " ".join(m for m in mots if m not in majuscules)
        return prenom, nom
    return " ".join(mots[:-1]), mots[-1]


# ---------------------------------------------------------------- téléphones

def telephone(brut: str, type_: str | None, region: str = "FR") -> dict | None:
    """Retourne {valeur (E.164, extension en « ;ext= »), type, affichage, valide, mobile}.
    Sans type connu : « mobile » pour un numéro de mobile, sinon « autre ».
    Un numéro illisible est gardé tel quel, marqué non valide, pour que l'utilisateur décide."""
    texte = (brut or "").strip()
    if not texte:
        return None
    if texte.startswith("00"):
        texte = "+" + texte[2:]
    # Numéro de poste : « poste 123 », « p123 », « #123 », « ,123 », « ;123 », « ext. 123 »
    texte = re.sub(r"\s*(?:poste|p\.?|#|,|;)\s*(\d{1,6})\s*$", r" ext. \1", texte, flags=re.I)
    try:
        num = phonenumbers.parse(texte, region)
    except phonenumbers.NumberParseException:
        num = None
    if num is not None and phonenumbers.is_valid_number(num):
        mobile = phonenumbers.number_type(num) in (PhoneNumberType.MOBILE,
                                                   PhoneNumberType.FIXED_LINE_OR_MOBILE)
        valeur = phonenumbers.format_number(num, PhoneNumberFormat.E164)
        if num.extension:
            valeur += f";ext={num.extension}"
        affichage = phonenumbers.format_number(num, PhoneNumberFormat.INTERNATIONAL)
        if num.extension:
            # Format de l'iPhone : le point-virgule est une « attente » ; pendant l'appel, un bouton
            # « Composer 123 » affiche le poste (utile si une opératrice répond)
            affichage = affichage.split(" ext.")[0] + f";{num.extension}"
        return {
            "valeur": valeur,
            "type": type_ or ("mobile" if mobile else "autre"),
            "affichage": affichage,
            "valide": True,
            "mobile": mobile,
        }
    return {"valeur": texte, "type": type_ or "autre", "affichage": texte, "valide": False,
            "mobile": False}


def nature(valeur: str) -> str | None:
    """« mobile » ou « fixe » selon le plan de numérotation du pays (+33 6, +32 4… sont des mobiles).
    None si le numéro est illisible ou si le pays ne permet pas de trancher (États-Unis, Canada…).
    Numéros verts, VoIP, numéros spéciaux : comptés comme « fixe »."""
    v = str(valeur or "").split(";")[0]
    if not v.startswith("+"):
        return None
    try:
        num = phonenumbers.parse(v, None)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number(num):
        return None
    sorte = phonenumbers.number_type(num)
    if sorte == PhoneNumberType.MOBILE:
        return "mobile"
    if sorte in (PhoneNumberType.FIXED_LINE_OR_MOBILE, PhoneNumberType.UNKNOWN):
        return None
    return "fixe"


def portable(valeur: str) -> bool:
    return nature(valeur) == "mobile"


def type_pro_attendu(t: dict) -> str | None:
    """Règle bureau / travail pour un numéro professionnel (tous pays) : un portable est
    « travail », un fixe est « bureau ». None si la règle ne s'applique pas."""
    if t.get("type") not in ("bureau", "travail"):
        return None
    n = t.get("nature_choisie") or nature(t.get("valeur", ""))
    return {"mobile": "travail", "fixe": "bureau"}.get(n) if n else None


GROUPES_PROCHES = {"Famille", "Amis", "Jardin secret"}
GROUPES_PROS = {"Artisans et services", "Collègues", "Clients"}
_BASE_PROCHES, _BASE_PROS = set(GROUPES_PROCHES), set(GROUPES_PROS)


def configurer_groupes(perso: list[dict]) -> None:
    """Groupes créés dans carnet : ils rejoignent les règles « proches » ou « travail » choisies."""
    from . import modele
    modele.GROUPES_PERSO[:] = [dict(g) for g in perso]
    GROUPES_PROCHES.clear()
    GROUPES_PROCHES.update(_BASE_PROCHES | {g["nom"] for g in perso if g.get("regle") == "proches"})
    GROUPES_PROS.clear()
    GROUPES_PROS.update(_BASE_PROS | {g["nom"] for g in perso if g.get("regle") == "travail"})


TYPES_TEL_A_PART = ("apple watch", "pager", "fax domicile", "fax travail", "école")


def regle_proches(fiche: dict) -> dict:
    """Règles de type par groupe (tous pays, d'après la nature mobile / fixe du numéro) :
    - Artisans et services, Collègues, Clients : portable → « travail », fixe → « bureau » ;
    - fiche d'entreprise (société sans prénom ni nom) de ces groupes : fixe → « principal » ;
    - Famille, Amis, Jardin secret (prioritaires) : un seul portable → « mobile » ; avec deux
      portables ou plus, rien n'est forcé : la Revue demande lequel est celui du travail.
    Ajoute aussi « nature » à chaque téléphone, pour l'interface."""
    tous = fiche.get("telephones", [])
    for t in tous:
        t["nature"] = t.get("nature_choisie") or nature(t.get("valeur", ""))
    # 2.24 : fax, pager, Apple Watch et « école » sont des choix de l'iPhone : aucune règle de groupe n'y touche
    telephones = [t for t in tous if t.get("type") not in TYPES_TEL_A_PART]
    groupes = set(fiche.get("groupes", []))
    if "Clients" in groupes:  # l'adresse d'un client (personne ou société) est celle de son travail
        for a in fiche.get("adresses", []):
            a["type"] = "travail"
    pros = groupes & GROUPES_PROS
    if pros:
        for t in telephones:
            if t["nature"] and not t.get("type_choisi"):
                t["type"] = "travail" if t["nature"] == "mobile" else "bureau"
    if pros and fiche.get("societe") and not fiche.get("prenom") and not fiche.get("nom"):
        for t in telephones:
            if not t.get("type_choisi"):
                t["type"] = "travail" if t["nature"] == "mobile" else "principal"
    if GROUPES_PROCHES & groupes:
        portables = [t for t in telephones if t["nature"] == "mobile"]
        if len(portables) == 1 and not portables[0].get("type_choisi"):
            portables[0]["type"] = "mobile"
    return fiche


def type_telephone_propose(t: dict) -> dict:
    """Propositions de type : un portable noté « domicile » ou « autre » devient « mobile » ;
    entre « bureau » et « travail », la règle de type_pro_attendu s'applique."""
    if t.get("type") in ("domicile", "autre") and portable(t.get("valeur", "")):
        return {**t, "type": "mobile"}
    attendu = type_pro_attendu(t)
    if attendu and attendu != t.get("type"):
        return {**t, "type": attendu}
    return t


def cle_telephone(tel: dict) -> str:
    return tel["valeur"] if tel.get("valide") else re.sub(r"\D", "", tel["valeur"])


# ---------------------------------------------------------------- autres valeurs

def courriel(brut: str, type_: str) -> dict | None:
    v = (brut or "").strip().strip("<>").strip()
    if v.lower().startswith("mailto:"):
        v = v[7:]
    # Un lien (https://t.me/@pseudo) n'est pas une adresse e-mail, même avec un « @ »
    if "@" not in v or "://" in v or " " in v or v.lower().startswith("www."):
        return None
    return {"valeur": v, "type": type_}


# Messageries grand public : une adresse ailleurs est très probablement professionnelle
DOMAINES_PERSO = {
    "gmail.com", "googlemail.com", "icloud.com", "me.com", "mac.com", "msn.com", "aol.com",
    "ymail.com", "proton.me", "protonmail.com", "pm.me", "tutanota.com", "orange.fr", "wanadoo.fr",
    "free.fr", "sfr.fr", "neuf.fr", "laposte.net", "bbox.fr", "numericable.fr", "club-internet.fr",
    "aliceadsl.fr", "cegetel.net", "noos.fr", "voila.fr", "nordnet.fr", "mail.ru",
}
PREFIXES_PERSO = ("hotmail.", "outlook.", "live.", "yahoo.", "gmx.", "yandex.", "web.de")


def courriel_perso(adresse: str) -> bool:
    domaine = adresse.rsplit("@", 1)[-1].strip().lower()
    return domaine in DOMAINES_PERSO or domaine.startswith(PREFIXES_PERSO)


def type_courriel_propose(c: dict) -> dict:
    """Propose « travail » pour une adresse hors messagerie grand public (exemple@sicaf.fr)."""
    if c.get("type") != "travail" and not courriel_perso(c["valeur"]):
        return {**c, "type": "travail"}
    return c


def domaine_pro(adresse: str) -> str | None:
    """« b.martin@sicaf-cosmetiques.fr » → « sicaf-cosmetiques.fr » ; None pour une messagerie perso."""
    if "@" not in adresse or courriel_perso(adresse):
        return None
    return adresse.rsplit("@", 1)[-1].strip().lower()


def societe_depuis_domaine(domaine: str) -> str:
    """Nom de société deviné à partir du domaine : « sicaf-cosmetiques.fr » → « Sicaf Cosmetiques »,
    « edf.fr » → « EDF », « mail.groupe-exemple.com » → « Groupe Exemple »."""
    morceaux = domaine.split(".")
    nom = morceaux[-2] if len(morceaux) >= 2 else morceaux[0]
    if len(morceaux) >= 3 and morceaux[-2] in ("co", "com", "gouv", "asso"):
        nom = morceaux[-3]
    mots = [m for m in re.split(r"[-_]+", nom) if m]
    # Sigle : 3 lettres ou moins, ou sans voyelle (edf, sncf) ; sinon un mot (port, cosmetiques)
    return " ".join(m.upper() if len(m) <= 3 or not re.search(r"[aeiouy]", m) else m.capitalize()
                    for m in mots)


def cle_courriel(c: dict) -> str:
    return c["valeur"].strip().lower()


DOMAINES_RESEAUX = {
    "linkedin.com": "linkedin", "facebook.com": "facebook", "fb.com": "facebook",
    "instagram.com": "instagram", "tiktok.com": "tiktok", "x.com": "x", "twitter.com": "x",
    "t.me": "telegram", "telegram.me": "telegram", "wa.me": "whatsapp", "signal.me": "signal",
}


MESSAGERIES = {"telegram", "whatsapp", "signal"}


def reseau_detecte(url: str) -> str | None:
    """Réseau ou messagerie reconnu d'après l'adresse (t.me → telegram…), sinon None."""
    return _reseau(url)


def _reseau(url: str) -> str | None:
    hote = urlparse(url if "://" in url else f"https://{url}").hostname or ""
    for domaine, reseau in DOMAINES_RESEAUX.items():
        if hote == domaine or hote.endswith("." + domaine):
            return reseau
    return None


def site(brut: str, type_: str | None = None) -> dict | None:
    """Une adresse web. Les liens internes d'applications (ms-outlook://…, x-apple:…) sont ignorés."""
    v = (brut or "").strip()
    if not v:
        return None
    schema = re.match(r"^([a-z][a-z0-9+.-]*):", v, re.I)
    if schema and schema.group(1).lower() not in ("http", "https") and not re.match(r"^[^/]+\.[a-z]{2,}(:\d+)?(/|$)", v, re.I):
        return None
    if not type_ or type_ in ("site", "autre"):
        type_ = _reseau(v) or type_
    return {"valeur": v, "type": type_ or "site"}


def cle_site(s: dict) -> str:
    v = s["valeur"].strip().lower()
    v = re.sub(r"^https?://", "", v)
    v = re.sub(r"^www\.", "", v)
    return v.rstrip("/")


def adresse(rue: str, cp: str, ville: str, region: str, pays: str, type_: str) -> dict | None:
    a = {
        "rue": "\n".join(ligne.strip() for ligne in (rue or "").replace("\r", "").split("\n")
                         if ligne.strip()),
        "cp": (cp or "").strip(), "ville": (ville or "").strip(),
        "region": (region or "").strip(), "pays": (pays or "").strip(), "type": type_,
    }
    if not any(a[k] for k in ("rue", "cp", "ville", "region", "pays")):
        return None
    return a


def cle_adresse(a: dict) -> str:
    cle = cle_texte(" ".join(a.get(k, "") for k in ("rue", "cp", "ville")))
    return cle or cle_texte(" ".join(a.get(k, "") for k in ("region", "pays")))


def nom_associe(brut: str, type_: str) -> dict | None:
    v = " ".join((brut or "").split())
    return {"valeur": v, "type": type_} if v else None


def cle_nom_associe(n: dict) -> str:
    return cle_texte(n["valeur"]) or n["valeur"].strip().lower()


CLES = {
    "telephones": cle_telephone,
    "courriels": cle_courriel,
    "adresses": cle_adresse,
    "sites": cle_site,
    "noms_associes": cle_nom_associe,
    "dates_autres": lambda d: f"{d.get('valeur', '')}|{cle_texte(d.get('type') or 'autre')}",
    "messageries": lambda m: f"{cle_texte(m.get('type') or '')}|{(m.get('valeur') or '').strip().lower()}",
}


# Texte ajouté automatiquement par Outlook dans les contacts synchronisés : ce n'est pas une note
# (complet, ou tronqué par l'export : on retire alors le reste de la ligne)
BOILERPLATE_NOTES = [
    re.compile(r"Ce contact est en lecture seule\b.*?modifier dans Outlook\.?", re.S | re.I),
    re.compile(r"This contact is read-only\b.*?edit it in Outlook\.?", re.S | re.I),
    re.compile(r"Ce contact est en lecture seule\b[^\n]*", re.I),
    re.compile(r"This contact is read-only\b[^\n]*", re.I),
]


def note(texte: str) -> str:
    """Nettoie une note : retire le texte automatique d'Outlook ; une note sans aucune lettre
    ni chiffre (« ***** ***** », « --- ») est considérée vide."""
    t = str(texte or "")
    for motif in BOILERPLATE_NOTES:
        t = motif.sub("", t)
    t = t.strip()
    return t if any(c.isalnum() for c in t) else ""


# Règles « émoji → groupe » lues dans les réglages (écran Réglages, 2.26), jamais dans le code
EMOJI_GROUPES: dict[str, str] = {}


def configurer_emojis(texte: str) -> None:
    """« 🍕:Amis;🔧:Artisans et services » → {"🍕": "Amis", "🔧": "Artisans et services"}."""
    EMOJI_GROUPES.clear()
    for regle in (texte or "").split(";"):
        emoji, _, groupe = regle.partition(":")
        if emoji.strip() and groupe.strip():
            EMOJI_GROUPES[emoji.strip()] = groupe.strip()


CHAMPS_LISIBLES = {"prenom": "prénom", "nom": "nom", "surnom": "surnom", "societe": "société",
                   "fonction": "fonction", "notes": "notes", "telephones": "téléphones",
                   "courriels": "courriels", "adresses": "adresses", "sites": "sites",
                   "noms_associes": "noms associés"}


def emojis_sans_groupe(fiche: dict) -> list[dict]:
    """Émojis configurés présents dans la fiche alors qu'elle n'est pas dans le groupe associé."""
    manques = []
    for emoji, groupe in EMOJI_GROUPES.items():
        if groupe in fiche.get("groupes", []):
            continue
        champs = [CHAMPS_LISIBLES.get(k, k) for k, v in fiche.items()
                  if k != "groupes" and emoji in json.dumps(v, ensure_ascii=False)]
        if champs:
            manques.append({"emoji": emoji, "groupe": groupe, "champs": champs})
    return manques


def groupes_par_emoji(fiche: dict) -> dict:
    """Ajoute le groupe associé quand un émoji configuré apparaît n'importe où dans la fiche."""
    if EMOJI_GROUPES:
        texte = json.dumps({k: v for k, v in fiche.items() if k != "groupes"}, ensure_ascii=False)
        for emoji, groupe in EMOJI_GROUPES.items():
            if emoji in texte and groupe not in fiche.setdefault("groupes", []):
                fiche["groupes"].append(groupe)
    return fiche


def nettoyer(fiche: dict) -> dict:
    """Appliqué aussi aux fiches déjà importées, à la lecture : notes et liens parasites."""
    fiche["notes"] = note(fiche.get("notes"))
    # site() renvoie la valeur reclassée (un lien t.me importé comme « site » devient « telegram »)
    sites = [r for s in fiche.get("sites", []) if (r := site(s.get("valeur", ""), s.get("type")))]
    courriels = []
    for c in fiche.get("courriels", []):
        if courriel(c.get("valeur", ""), c.get("type", "domicile")):
            courriels.append(type_courriel_propose(c))
        elif (s := site(c.get("valeur", ""))):  # lien rangé par erreur dans les courriels
            sites.append(s)
    fiche["courriels"], fiche["sites"] = courriels, sites
    fiche["telephones"] = [type_telephone_propose(t) for t in fiche.get("telephones", [])]
    groupes_par_emoji(fiche)
    return fiche


# ---------------------------------------------------------------- dates

MOIS = {"janvier": 1, "janv": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "avril": 4, "avr": 4,
        "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8, "septembre": 9, "sept": 9,
        "octobre": 10, "oct": 10, "novembre": 11, "nov": 11, "decembre": 12, "dec": 12}


def anniversaire(brut: str, sans_annee: bool = False, ordre: str = "jm") -> str:
    """Accepte AAAA-MM-JJ (ou A-M-J sans zéros), AAAAMMJJ, --MM-JJ, « 15 mars 1985 »,
    « 15 mars », J/M/AAAA, J.M.AAAA. `ordre` dit comment lire 05/03 : « jm » (France, saisie)
    ou « mj » (export Outlook américain) ; un nombre > 12 tranche de lui-même.
    Retourne « AAAA-MM-JJ », « --MM-JJ » (année inconnue) ou « » si la date est illisible."""
    t = (brut or "").strip()
    if not t or t in ("0/0/00", "00/00/0000"):
        return ""
    t = t.split("T")[0]
    a = m = j = None
    if mo := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t) or re.fullmatch(r"(\d{4})(\d{2})(\d{2})", t):
        a, m, j = (int(x) for x in mo.groups())
    elif mo := re.fullmatch(r"--(\d{2})-?(\d{2})", t):
        m, j = (int(x) for x in mo.groups())
    elif mo := re.fullmatch(r"(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?", t):
        x, y = int(mo.group(1)), int(mo.group(2))
        a = int(mo.group(3)) if mo.group(3) else None
        if a is not None and a < 100:
            a += 1900 if a > 30 else 2000
        if x > 12:
            j, m = x, y
        elif y > 12:
            m, j = x, y
        else:
            (j, m) = (x, y) if ordre == "jm" else (y, x)
    elif mo := re.fullmatch(r"(\d{1,2})(?:er)?\s+([^\W\d_]+)\.?(?:\s+(\d{4}))?", sans_accents(t).lower()):
        j, nom_mois = int(mo.group(1)), mo.group(2)
        m = MOIS.get(nom_mois)
        a = int(mo.group(3)) if mo.group(3) else None
        if m is None:
            return ""
    else:
        return ""
    if a is not None and (sans_annee or a <= 1604 or a == 1900):
        # 1604 = année « inconnue » chez Apple ; 1900 = « je ne connais pas l'année » (saisie de Julien)
        a = None
    try:
        date(a or 2000, m, j)
    except ValueError:
        return ""
    return f"{a:04d}-{m:02d}-{j:02d}" if a else f"--{m:02d}-{j:02d}"


# ---------------------------------------------------------------- fiche entière

def dedoublonner(fiche: dict) -> dict:
    """Retire les valeurs répétées dans les champs multiples (même clé). Une valeur dont la
    clé est vide est gardée (jamais de suppression silencieuse)."""
    for champ in CHAMPS_MULTIPLES:
        vues, gardees = set(), []
        for item in fiche.get(champ, []):
            cle = CLES[champ](item)
            if not cle:
                gardees.append(item)
            elif cle not in vues:
                vues.add(cle)
                gardees.append(item)
        fiche[champ] = gardees
    return fiche


def normaliser_fiche(fiche: dict, region: str = "FR") -> dict:
    """Mise en forme d'une fiche saisie ou modifiée dans l'interface.
    Lève ValeurInvalide si l'anniversaire saisi n'est pas reconnu (plutôt que de l'effacer)."""
    f = completer(fiche)
    f["prenom"] = formater_prenom(f["prenom"])
    f["nom"] = formater_nom(f["nom"])
    from .modele import CHAMPS_224
    for cle in ("surnom", "societe", "fonction", "service", "prononciation_prenom", "prononciation_nom", *CHAMPS_224):
        f[cle] = " ".join(str(f[cle] or "").split())
    f["second_prenom"] = formater_prenom(f["second_prenom"])
    # 2.24 : dates libres (libellé d'Apple ou écrit à la main) et messageries instantanées
    dates = []
    for i, d in enumerate(f["dates_autres"]):
        saisi = str(d.get("valeur") or "").strip()
        if not saisi:
            continue
        valeur = anniversaire(saisi)
        if not valeur:
            raise ValeurInvalide(f"Date « {saisi} » non reconnue : écris par exemple 15/03/1985 ou 15 mars.",
                                 champ=f"dates_autres.{i}")
        dates.append({"valeur": valeur, "type": " ".join(str(d.get("type") or "autre").split()) or "autre"})
    f["dates_autres"] = dates
    f["messageries"] = [{"valeur": str(m.get("valeur") or "").strip(), "type": str(m.get("type") or "Skype").strip() or "Skype"}
                        for m in f["messageries"] if str(m.get("valeur") or "").strip()]
    for cle, nom_champ in (("fete", "Fête"), ("mariage", "Mariage"), ("deces", "Décès")):
        saisi = str(f[cle] or "").strip()
        f[cle] = anniversaire(saisi) if saisi else ""
        if saisi and not f[cle]:
            raise ValeurInvalide(f"{nom_champ} « {saisi} » non reconnue : écris par exemple 15/03/1985 ou 15 mars.",
                                 champ=cle)
        if cle == "fete" and len(f[cle]) == 10:
            f[cle] = "--" + f[cle][5:]
    f["notes"] = note(f["notes"])
    saisi = str(f["anniversaire"] or "").strip()
    f["anniversaire"] = anniversaire(saisi) if saisi else ""
    if saisi and not f["anniversaire"]:
        raise ValeurInvalide(f"Anniversaire « {saisi} » non reconnu : écris par exemple 15/03/1985, "
                             "15 mars 1985 ou 15 mars.", champ="anniversaire")
    tels = []
    for t in f["telephones"]:
        # La valeur garde l'extension éventuelle (« ;ext=12 »)
        n = telephone(t.get("valeur", ""), t.get("type") or None, region)
        if n:
            if t.get("nature_choisie") in ("mobile", "fixe"):  # choix fait dans la Revue
                n["nature_choisie"] = t["nature_choisie"]
            if t.get("type_choisi"):                            # 2.17.5 : type changé à la main dans la fiche
                n["type_choisi"] = True
            tels.append(n)
    f["telephones"] = tels
    f["courriels"] = [c for c in (courriel(x.get("valeur", ""), x.get("type") or "domicile")
                                  for x in f["courriels"]) if c]
    f["sites"] = [s for s in (site(x.get("valeur", ""), x.get("type")) for x in f["sites"]) if s]
    f["noms_associes"] = [n for n in (nom_associe(x.get("valeur", ""), x.get("type") or "autre")
                                      for x in f["noms_associes"]) if n]
    f["adresses"] = [a for a in (adresse(x.get("rue", ""), x.get("cp", ""), x.get("ville", ""),
                                         x.get("region", ""), x.get("pays", ""),
                                         x.get("type") or "domicile") for x in f["adresses"]) if a]
    groupes_par_emoji(f)
    f["groupes"] = sorted(set(g for g in f["groupes"] if isinstance(g, str) and g.strip()))
    regle_proches(f)
    return dedoublonner(f)
