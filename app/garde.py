"""Erreurs communes, et garde du mode lecture seule.

Mode lecture seule (MAISON_LECTURE_SEULE=oui, ou CARNET_LECTURE_SEULE=oui qui l'emporte, dans la stack) : carnet lit tout, calcule tout,
mais n'écrit dans aucun service extérieur (iCloud, Immich, Synology Contacts, kit
d'urgence). Sert à essayer une nouvelle version sans risque. La garde est posée deux fois :
à l'entrée des opérations (message clair avant tout travail) et dans les accès réseau
eux-mêmes (rien ne passe, même par un chemin oublié).
"""
from __future__ import annotations


class ErreurCarnet(Exception):
    """Erreur à afficher telle quelle dans l'interface.
    3.11.0 : `champ` (facultatif) nomme le champ de la fiche en cause ; l'écran l'affiche sous ce champ."""

    def __init__(self, *args, champ: str | None = None):
        super().__init__(*args)
        self.champ = champ


class EstUnFoyer(ErreurCarnet):
    """Geste propre à une personne demandé sur une fiche « Foyer » (409)."""


class Occupe(ErreurCarnet):
    """Une autre écriture est en cours."""


# 3.23 : carnet ne fait que lire l'arbre (Gramps Web ; 3.28 : Racines y écrit un nom ou un mariage à sa demande) ; un geste resté d'avant (ancien point, ancienne écriture
# automatique) répond ce texte au lieu d'une erreur.
DANS_RACINES = "Se corrige dans Racines."


class LectureSeule(ErreurCarnet):
    """Écriture refusée : carnet est en mode lecture seule."""

    def __init__(self, service: str):
        super().__init__(f"Mode lecture seule : rien n'est écrit dans {service}. "
                         "Retire MAISON_LECTURE_SEULE (ou mets CARNET_LECTURE_SEULE=non) dans la stack pour écrire de nouveau.")
        self.service = service
