"""Aide des tests (3.26.0) : lire ce que carnet a noté, que la ligne soit dans l'ancienne table `journal` (carnet sans
Journal commun) ou dans le Journal commun (carnet monté par FastAPI, `journal.db` dans le dossier de données)."""
from __future__ import annotations

import json
import re

TYPE = re.compile(r"^Type « ([^»]*) »(?: · (.*))?$", re.S)


def lignes(c, type_: str | None = None, limite: int = 200) -> list[dict]:
    """[{type, message, details}] de la plus récente à la plus ancienne ; `message` est la phrase du Journal commun."""
    res = [{"type": l["type"], "message": l["message"], "details": l["details"]}
           for l in c.base.journal(type_, limite)]
    j = getattr(c.base, "journal_commun", None)
    if j is None and (c.cfg.state / "journal.db").exists():      # carnet monté puis arrêté : le fichier du Journal reste
        from app import journal as j_commun
        j = j_commun.Journal(c.cfg.state / "journal.db")
    if j is not None:
        for l in j.lister(1, 200)["lignes"]:
            m = TYPE.match(l["detail"] or "")
            t = m.group(1) if m else l["quoi"] if "quoi" in l else ""
            if type_ and t != type_:
                continue
            try:
                details = json.loads(m.group(2)) if m and m.group(2) else None
            except ValueError:
                details = None
            res.append({"type": t, "message": l["phrase"], "details": details})
    return res[:limite]


def messages(c, type_: str | None = None, limite: int = 200) -> list[str]:
    return [l["message"] for l in lignes(c, type_, limite)]


def automatiques(c, limite: int = 200) -> list[dict]:
    """Les écritures faites par carnet tout seul (table `automatiques`), la plus récente d'abord."""
    return [dict(l, defaisable=l["service"] in ("icloud", "immich") and not l["defaite"])
            for l in c.base.tous("SELECT * FROM automatiques ORDER BY id DESC LIMIT ?", (limite,))]
