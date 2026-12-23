"""État de la sauvegarde nocturne du serveur, lu dans les traces que laisse son script.

`deploiement/sauvegarde_distante.sh` écrit, dans `sauvegarde_nuit/` du dossier des données,
des fichiers d'une ligne : `reussite` (horodatage du dernier envoi), `echec` (horodatage et
étape du dernier échec) et `expiration` (date de fin de l'adresse d'envoi, si elle est
renseignée). Sans ce dossier, la sauvegarde nocturne n'est pas en service : aucune alerte.
"""

import logging
from datetime import date, datetime, timedelta
from pathlib import Path

journal_log = logging.getLogger(__name__)

DOSSIER = "sauvegarde_nuit"
# Une nuit manquée se rattrape au démarrage suivant ; au-delà de deux jours, plus rien ne part.
DELAI_SANS_REUSSITE = timedelta(hours=48)
PREAVIS_EXPIRATION = timedelta(days=30)
ILLISIBLE = "L'état de la sauvegarde nocturne est illisible : la vérifier sur le serveur."


def _lire(dossier: Path, nom: str) -> str | None:
    try:
        return (dossier / nom).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None


def _jour(moment: date) -> str:
    return moment.strftime("%d/%m/%Y")


def _alerte_envoi(dossier: Path, maintenant: datetime) -> str | None:
    texte_reussite, texte_echec = _lire(dossier, "reussite"), _lire(dossier, "echec")
    reussite = datetime.fromisoformat(texte_reussite) if texte_reussite else None
    if texte_echec:
        moment, _, etape = texte_echec.partition(" ")
        echec = datetime.fromisoformat(moment)
        if reussite is None or echec > reussite:
            derniere = f"Dernière envoyée le {_jour(reussite)}." if reussite else "Aucune envoyée."
            return (
                f"La sauvegarde nocturne a échoué le {_jour(echec)} à {echec:%H:%M}"
                f" (étape : {etape or 'inconnue'}). {derniere}"
            )
    if reussite and maintenant - reussite > DELAI_SANS_REUSSITE:
        return f"Aucune sauvegarde nocturne n'est partie depuis le {_jour(reussite)}."
    return None


def _alerte_expiration(dossier: Path, jour: date) -> str | None:
    texte = _lire(dossier, "expiration")
    if not texte:
        return None
    fin = date.fromisoformat(texte)
    if fin < jour:
        return f"L'adresse d'envoi des sauvegardes a expiré le {_jour(fin)} : la renouveler."
    if fin - jour <= PREAVIS_EXPIRATION:
        return f"L'adresse d'envoi des sauvegardes expire le {_jour(fin)} : la renouveler avant."
    return None


def alertes(dossier_data: Path, maintenant: datetime) -> list[str]:
    """Phrases à montrer à l'administrateur du serveur ; liste vide si tout va bien."""
    dossier = dossier_data / DOSSIER
    if not dossier.is_dir():
        return []
    trouvees: list[str] = []
    # Lues séparément : une trace illisible ne cache pas l'alerte de l'autre.
    for lecture in (
        lambda: _alerte_envoi(dossier, maintenant),
        lambda: _alerte_expiration(dossier, maintenant.date()),
    ):
        try:
            alerte = lecture()
        except (OSError, ValueError) as erreur:
            journal_log.error("Traces de la sauvegarde nocturne illisibles : %s", erreur)
            alerte = ILLISIBLE
        if alerte and alerte not in trouvees:
            trouvees.append(alerte)
    return trouvees
