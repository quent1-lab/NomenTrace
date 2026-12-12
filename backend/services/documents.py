"""Documents joints aux commandes et aux composants.

Les fichiers sont rangés dans le dossier d'échange (echange/documents/commandes/CMD-001/…,
echange/documents/composants/<id>/…) pour rester accessibles depuis l'explorateur ; la base
garde leur chemin relatif, leur taille et leur empreinte SHA-256.
"""

import base64
import binascii
import hashlib
import logging
import mimetypes
import re
import sqlite3
import unicodedata
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from pathlib import Path
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import commandes, composants, corbeille, journal, parametres

journal_log = logging.getLogger(__name__)

# Taille maximale d'un document, en Mo, quand le projet ne l'a pas réglée
# (paramètre `taille_max_document_mo`, sous le plafond d'envoi du serveur).
TAILLE_MAX_DEFAUT_MO: int = 20
# Taille maximale d'un document échangé encodé en base64 dans du JSON (assistant IA) : le
# fichier passe dans la conversation, qu'un gros document saturerait.
TAILLE_MAX_CONTENU_MO: int = 5
EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
        ".xlsx",
        ".xls",
        ".ods",
        ".csv",
        ".docx",
        ".doc",
        ".odt",
        ".txt",
        ".eml",
        ".msg",
        ".step",
        ".stp",
        ".dxf",
    }
)
# Types ouverts directement dans le navigateur ; les autres sont téléchargés.
TYPES_EN_LIGNE: frozenset[str] = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif", "text/plain"}
)
TYPES_DOCUMENT: tuple[str, ...] = (
    "Devis",
    "Bon de commande",
    "Facture",
    "Bon de livraison",
    "Fiche technique",
    "Plan",
    "Photo",
    "Autre",
)


def nom_sur(nom: str) -> str:
    """Nom de fichier sans chemin, sans accents ni caractères spéciaux."""
    base = Path(nom.replace("\\", "/")).name
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return base[:120] or "document"


def taille_max(conn: sqlite3.Connection) -> int:
    """Taille maximale d'un document du projet, en octets."""
    valeur = parametres.get_parametre(conn, "taille_max_document_mo")
    return int(valeur or TAILLE_MAX_DEFAUT_MO) * 1024 * 1024


def _check_fichier(nom: str, contenu: bytes, maximum: int) -> str:
    """Contrôle extension et taille ; renvoie l'extension en minuscules."""
    extension = Path(nom).suffix.lower()
    if extension not in EXTENSIONS:
        autorises = ", ".join(sorted(e.lstrip(".") for e in EXTENSIONS))
        raise ErreurMetier(
            f"Type de fichier non accepté : « {extension or nom} ». Acceptés : {autorises}."
        )
    if not contenu:
        raise ErreurMetier(f"Le fichier « {nom} » est vide.")
    if len(contenu) > maximum:
        raise ErreurMetier(f"Le fichier « {nom} » dépasse {maximum // (1024 * 1024)} Mo.")
    return extension


def _chemin_libre(dossier: Path, relatif_dossier: Path, nom: str) -> Path:
    """Chemin relatif libre dans le dossier cible : suffixe -2, -3… si le nom est pris."""
    cible = relatif_dossier / nom
    rang = 2
    while (dossier / cible).exists():
        cible = relatif_dossier / f"{Path(nom).stem}-{rang}{Path(nom).suffix}"
        rang += 1
    return cible


def ensure_cible(conn: sqlite3.Connection, commande: str | None, composant: str | None) -> Path:
    """Vérifie la cible du rattachement et renvoie son sous-dossier."""
    if commande is not None:
        commandes.get_commande(conn, commande)
        return Path("commandes") / nom_sur(commande)
    if composant is None:
        raise ErreurMetier("Un document se rattache à une commande ou à un composant.")
    composants.get_composant(conn, composant)
    return Path("composants") / nom_sur(composant)


def add_documents(
    conn: sqlite3.Connection,
    dossier: Path,
    fichiers: list[tuple[str, bytes]],
    meta: dict[str, Any],
) -> dict:
    """Enregistre chaque fichier ; un refus n'empêche pas les autres d'être joints."""
    ensure_cible(conn, meta.get("commande_numero"), meta.get("composant_id"))
    joints, erreurs = [], []
    for fichier in fichiers:
        try:
            joints.append(add_document(conn, dossier, fichier, meta))
        except ErreurMetier as erreur:
            journal_log.info("Document refusé (%s) : %s", fichier[0], erreur.message)
            erreurs.append(erreur.message)
    if not joints:
        raise ErreurMetier(" ".join(erreurs) or "Aucun fichier reçu.")
    return {"documents": joints, "erreurs": erreurs}


def add_document(
    conn: sqlite3.Connection,
    dossier: Path,
    fichier: tuple[str, bytes],
    meta: dict[str, Any],
    transaction: Callable[[sqlite3.Connection], AbstractContextManager] = db.transaction,
) -> dict:
    """Enregistre un fichier et sa fiche. `meta` porte la cible, le type et le commentaire.

    `transaction` : la copie d'une commande commune s'écrit sous son verrou levé
    (communes_sync.ouverte), depuis la page du dossier seulement."""
    nom, contenu = fichier
    _check_fichier(nom, contenu, taille_max(conn))
    if meta["type_document"] not in TYPES_DOCUMENT:
        raise ErreurMetier(f"Type de document inconnu : « {meta['type_document']} ».")
    empreinte = hashlib.sha256(contenu).hexdigest()
    commande, composant = meta.get("commande_numero"), meta.get("composant_id")
    with transaction(conn):
        sous_dossier = ensure_cible(conn, commande, composant)
        doublon = db.fetch_one(
            conn,
            "SELECT nom_origine FROM document WHERE archive = 0 AND empreinte = ?"
            " AND commande_numero IS ? AND composant_id IS ?",
            (empreinte, commande, composant),
        )
        if doublon:
            raise Conflit(f"Ce fichier est déjà joint (sous le nom « {doublon['nom_origine']} »).")
        relatif = _chemin_libre(dossier, sous_dossier, nom_sur(nom))
        (dossier / relatif).parent.mkdir(parents=True, exist_ok=True)
        (dossier / relatif).write_bytes(contenu)
        identifiant = _insert_fiche(
            conn,
            dossier / relatif,
            {
                "commande_numero": commande,
                "composant_id": composant,
                "type_document": meta["type_document"],
                "nom_origine": Path(nom.replace("\\", "/")).name,
                "chemin": relatif.as_posix(),
                "type_mime": mimetypes.guess_type(nom)[0],
                "taille": len(contenu),
                "empreinte": empreinte,
                "commentaire": meta.get("commentaire"),
            },
        )
        cle = commande or composant
        table = "commande" if commande else "composant"
        journal.write_journal(conn, table, cle, f"document {identifiant}", None, nom)
        if commande and meta["type_document"] == "Devis":
            _dater_devis(conn, commande)
    return get_document(conn, identifiant)


def _dater_devis(conn: sqlite3.Connection, numero: str) -> None:
    """Un devis joint à une commande sans date de réception du devis la date du jour.
    La copie d'une commande commune est datée par sa commune (communes.dater_devis)."""
    commande = db.fetch_one(
        conn, "SELECT date_reception_devis, commune FROM commande WHERE numero = ?", (numero,)
    )
    if commande and not commande["date_reception_devis"] and commande["commune"] is None:
        journal.update_with_journal(
            conn,
            "commande",
            numero,
            {"date_reception_devis": date.today().isoformat()},
            frozenset({"date_reception_devis"}),
        )


def _insert_fiche(conn: sqlite3.Connection, fichier: Path, valeurs: dict[str, Any]) -> int:
    """Insère la fiche du document ; en cas d'échec, le fichier déjà écrit est retiré."""
    try:
        return db.insert_row(conn, "document", valeurs)
    except sqlite3.Error:
        fichier.unlink(missing_ok=True)
        raise


def get_document(conn: sqlite3.Connection, identifiant: int) -> dict:
    document = db.fetch_one(
        conn, "SELECT * FROM document WHERE id = ? AND archive = 0", (identifiant,)
    )
    if document is None:
        raise Introuvable(f"Document {identifiant} introuvable ou retiré.")
    return document


def list_documents_commande(conn: sqlite3.Connection, numero: str) -> list[dict]:
    commandes.get_commande(conn, numero)
    return db.fetch_all(
        conn,
        "SELECT * FROM document WHERE commande_numero = ? AND archive = 0 ORDER BY ajoute_le, id",
        (numero,),
    )


def list_documents_composant(conn: sqlite3.Connection, identifiant: str) -> list[dict]:
    """Documents du composant et documents des commandes où il figure, archivé compris."""
    composants.get_existant(conn, identifiant)
    return db.fetch_all(
        conn,
        "SELECT * FROM v_document_composant WHERE pour_composant = ?"
        " ORDER BY source DESC, ajoute_le, id",
        (identifiant,),
    )


def get_fichier(conn: sqlite3.Connection, dossier: Path, identifiant: int) -> dict:
    """Chemin absolu du fichier, son nom d'origine et le mode d'ouverture."""
    document = get_document(conn, identifiant)
    chemin = (dossier / document["chemin"]).resolve()
    if not chemin.is_relative_to(dossier.resolve()):
        chemin = None
    elif not chemin.is_file():
        # Fiche supprimée depuis (lue dans un instantané de jalon) : son fichier est à la
        # corbeille, sous son empreinte.
        chemin = corbeille.chercher(dossier, document["empreinte"])
    if chemin is None:
        raise Introuvable(
            f"Le fichier de « {document['nom_origine']} » est absent du dossier des documents."
        )
    en_ligne = document["type_mime"] in TYPES_EN_LIGNE
    return {
        "chemin": chemin,
        "nom": document["nom_origine"],
        "type_mime": document["type_mime"],
        "en_ligne": en_ligne,
    }


def _plafond_contenu(conn: sqlite3.Connection) -> int:
    return min(taille_max(conn), TAILLE_MAX_CONTENU_MO * 1024 * 1024)


def get_contenu(conn: sqlite3.Connection, dossier: Path, identifiant: int) -> dict:
    """Fiche d'un document et son fichier encodé en base64, refusé au-delà du plafond."""
    fichier = get_fichier(conn, dossier, identifiant)
    plafond = _plafond_contenu(conn)
    taille = fichier["chemin"].stat().st_size
    if taille > plafond:
        raise ErreurMetier(
            f"« {fichier['nom']} » pèse {taille / (1024 * 1024):.1f} Mo : au-delà de"
            f" {plafond // (1024 * 1024)} Mo, ouvrez-le depuis l'interface."
        )
    return {
        **get_document(conn, identifiant),
        "contenu_base64": base64.b64encode(fichier["chemin"].read_bytes()).decode("ascii"),
    }


def add_contenu(
    conn: sqlite3.Connection, dossier: Path, contenu: dict[str, Any], meta: dict[str, Any]
) -> dict:
    """Joint un document reçu en base64 (assistant IA), plafonné comme un téléchargement."""
    try:
        octets = base64.b64decode(contenu["contenu_base64"], validate=True)
    except binascii.Error, ValueError:
        raise ErreurMetier("Le contenu du fichier n'est pas un base64 valide.") from None
    plafond = _plafond_contenu(conn)
    if len(octets) > plafond:
        raise ErreurMetier(
            f"Le fichier « {contenu['nom']} » dépasse {plafond // (1024 * 1024)} Mo :"
            " joignez-le depuis l'interface."
        )
    return add_document(conn, dossier, (contenu["nom"], octets), meta)


def patch_document(conn: sqlite3.Connection, identifiant: int, modifs: dict[str, Any]) -> dict:
    if "type_document" in modifs and modifs["type_document"] not in TYPES_DOCUMENT:
        raise ErreurMetier(f"Type de document inconnu : « {modifs['type_document']} ».")
    with db.transaction(conn):
        get_document(conn, identifiant)
        journal.update_with_journal(
            conn, "document", identifiant, modifs, frozenset({"type_document", "commentaire"})
        )
    return get_document(conn, identifiant)


def archive_document(
    conn: sqlite3.Connection,
    identifiant: int,
    transaction: Callable[[sqlite3.Connection], AbstractContextManager] = db.transaction,
) -> None:
    """Retire un document des listes ; le fichier reste dans le dossier des documents."""
    with transaction(conn):
        get_document(conn, identifiant)
        journal.update_with_journal(
            conn, "document", identifiant, {"archive": 1}, frozenset({"archive"})
        )
