"""Export Excel de la comparaison de deux états du projet (fin de PLA-02).

Trois feuilles : Synthèse (projet, les deux états, date de l'export, puis les indicateurs),
Composants et Tâches, une ligne par champ changé (Identifiant, Désignation ou Nom,
Changement, Champ, Avant, Après). Tout est exporté, quels que soient les filtres de l'écran.
Les valeurs viennent de `instantanes_comparaison.compare`, arrondies une seule fois ici, à
l'écriture ; aucune cellule n'est une formule.
"""

import io
import sqlite3
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

from backend import db
from backend.arrondi import round_output
from backend.services import instantanes_comparaison, parametres, tableur
from backend.services.export_composants import (
    FORMAT_ENTIER,
    FORMAT_MONTANT,
    LIBELLES_AVANCEMENT,
)
from backend.services.projets import EmplacementsProjet

FORMAT_POURCENT: str = '0" %"'
FORMAT_POINTS: str = '+0" points";-0" points";"inchangé"'
FORMAT_ECART_ENTIER: str = '+#,##0;-#,##0;"inchangé"'
FORMAT_ECART_MONTANT: str = '+#,##0.00 "€";-#,##0.00 "€";"inchangé"'
FORMAT_DATE: str = "DD/MM/YYYY"

# Indicateurs de la synthèse : libellé et sorte, dans l'ordre de l'écran.
SYNTHESE: dict[str, tuple[str, str]] = {
    "nb_composants": ("Composants", "nombre"),
    "cout_ht": ("Coût estimé HT", "montant"),
    "montant_engage_ht": ("Engagé HT", "montant"),
    "recu_ht": ("Reçu HT", "montant"),
    "estimation_finale_ht": ("Estimation finale HT", "montant"),
    "avancement_appro_pct": ("Achats reçus", "pourcent"),
    "avancement_planning_pct": ("Avancement du planning", "pourcent"),
}
FORMATS_SYNTHESE: dict[str, tuple[str, str]] = {
    "nombre": (FORMAT_ENTIER, FORMAT_ECART_ENTIER),
    "montant": (FORMAT_MONTANT, FORMAT_ECART_MONTANT),
    "pourcent": (FORMAT_POURCENT, FORMAT_POINTS),
}
CHAMPS: dict[str, str] = {
    "designation": "Désignation",
    "qte_besoin": "Besoin",
    "qte_rechange": "Rechange",
    "pu_ht": "Prix unitaire HT",
    "fournisseur_nom": "Fournisseur",
    "mode_appro": "Mode d'appro",
    "statut_appro": "Statut d'appro",
    "avancement": "Avancement",
    "nom": "Nom",
    "debut": "Début",
    "fin": "Fin",
}
# Listes paramétrables : libellé de valeur_liste.
LISTES: frozenset[str] = frozenset({"mode_appro", "statut_appro"})
CHANGEMENTS: dict[str, str] = {"nouveau": "Nouveau", "modifie": "Modifié"}


def _jour(iso: str) -> str:
    return date.fromisoformat(iso[:10]).strftime("%d/%m/%Y")


def nom_etat(etat: dict) -> str:
    """« Revue, instantané du 01/07/2026 » ou « Aujourd'hui, 13/12/2026 »."""
    if etat["jalon_id"] is None:
        return f"Aujourd'hui, {_jour(etat['jour'])}"
    return f"{etat['nom']}, instantané du {_jour(etat['instantane_le'])}"


def _gras(feuille: Worksheet, ligne: int) -> None:
    for cellule in feuille[ligne]:
        cellule.font = Font(bold=True)


def _feuille_synthese(
    feuille: Worksheet, comparaison: dict, nom_projet: str | None, maintenant: datetime
) -> None:
    titre_apres = "Après" if comparaison["apres"]["jalon_id"] else "Maintenant"
    feuille.title = "Synthèse"
    feuille.append(["Comparaison de deux états du projet"])
    feuille["A1"].font = Font(bold=True, size=13)
    feuille.append(["Projet", nom_projet or ""])
    feuille.append(["Avant", nom_etat(comparaison["avant"])])
    feuille.append([titre_apres, nom_etat(comparaison["apres"])])
    feuille.append(["Exporté le", maintenant.strftime("%d/%m/%Y à %H:%M")])
    feuille.append([])
    feuille.append(["Indicateur", "Avant", titre_apres, "Différence"])
    _gras(feuille, feuille.max_row)
    for ligne in comparaison["synthese"]:
        libelle, sorte = SYNTHESE.get(ligne["cle"], (ligne["cle"], "nombre"))
        feuille.append([libelle, ligne["avant"], ligne["apres"], ligne["ecart"]])
        format_valeur, format_ecart = FORMATS_SYNTHESE[sorte]
        rang = feuille.max_row
        for colonne in ("B", "C"):
            feuille[f"{colonne}{rang}"].number_format = format_valeur
        feuille[f"D{rang}"].number_format = format_ecart
    feuille.column_dimensions["A"].width = 26
    for colonne in ("B", "C", "D"):
        feuille.column_dimensions[colonne].width = 22


def _valeur(champ: str, valeur: Any, libelles: dict[tuple[str, str], str]) -> tuple[Any, str]:
    """Valeur de cellule et son format : libellé pour les listes, date, nombre ou montant."""
    if valeur is None or valeur == "":
        return None, "General"
    if champ in LISTES:
        return libelles.get((champ, valeur), valeur), "General"
    if champ == "avancement":
        if isinstance(valeur, int | float):
            return valeur, FORMAT_POURCENT
        return LIBELLES_AVANCEMENT.get(valeur, valeur), "General"
    if champ in ("debut", "fin"):
        return date.fromisoformat(valeur), FORMAT_DATE
    if champ == "pu_ht":
        return valeur, FORMAT_MONTANT
    if isinstance(valeur, int | float):
        return valeur, "#,##0.##" if isinstance(valeur, float) else FORMAT_ENTIER
    return valeur, "General"


def _changement(ligne: dict) -> str:
    if ligne["nature"] == "retire":
        return "Retiré (supprimé)" if ligne.get("motif") == "supprime" else "Retiré (archivé)"
    return CHANGEMENTS[ligne["nature"]]


def _feuille_differences(
    feuille: Worksheet,
    lignes: list[dict],
    titre_nom: str,
    cle_nom: str,
    libelles: dict[tuple[str, str], str],
) -> None:
    """Une ligne par champ changé ; une seule pour un élément nouveau ou retiré."""
    feuille.append(["Identifiant", titre_nom, "Changement", "Champ", "Avant", "Après"])
    _gras(feuille, 1)
    for ligne in lignes:
        tete = [ligne["id"], ligne.get(cle_nom), _changement(ligne)]
        if not ligne["changements"]:
            feuille.append([*tete, None, None, None])
            continue
        for changement in ligne["changements"]:
            champ = changement["champ"]
            avant, format_avant = _valeur(champ, changement["avant"], libelles)
            apres, format_apres = _valeur(champ, changement["apres"], libelles)
            feuille.append([*tete, CHAMPS.get(champ, champ), avant, apres])
            feuille.cell(feuille.max_row, 5).number_format = format_avant
            feuille.cell(feuille.max_row, 6).number_format = format_apres
    feuille.freeze_panes = "A2"
    feuille.auto_filter.ref = feuille.dimensions
    for colonne, largeur in zip("ABCDEF", (16, 40, 18, 18, 24, 24), strict=True):
        feuille.column_dimensions[colonne].width = largeur


def _contexte_vivant(emp: EmplacementsProjet) -> tuple[str | None, dict[tuple[str, str], str]]:
    conn: sqlite3.Connection = db.connect(emp.base, creer=False)
    try:
        lignes = db.fetch_all(conn, "SELECT liste, code, libelle FROM valeur_liste")
        nom = parametres.get_parametre(conn, "nom_projet")
    finally:
        conn.close()
    return nom, {(ligne["liste"], ligne["code"]): ligne["libelle"] for ligne in lignes}


def build_export(
    emp: EmplacementsProjet,
    avant: str,
    apres: str | None = None,
    maintenant: datetime | None = None,
) -> bytes:
    """Classeur de la comparaison de l'instantané `avant` à `apres`, ou à l'état actuel."""
    comparaison = round_output(instantanes_comparaison.compare(emp, avant, apres))
    nom_projet, libelles = _contexte_vivant(emp)
    classeur = Workbook()
    _feuille_synthese(classeur.active, comparaison, nom_projet, maintenant or datetime.now())
    _feuille_differences(
        classeur.create_sheet("Composants"),
        comparaison["composants"],
        "Désignation",
        "designation",
        libelles,
    )
    _feuille_differences(
        classeur.create_sheet("Tâches"), comparaison["taches"], "Nom", "nom", libelles
    )
    for feuille in classeur.worksheets:
        for rangee in feuille.iter_rows():
            for cellule in rangee:
                cellule.value = tableur.cellule(cellule.value)
    tableur.neutraliser_formules(classeur)
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()


def nom_fichier(avant: str, maintenant: datetime | None = None) -> str:
    """nomentrace_comparaison_JAL-n_AAAAMMJJ_HHMM.xlsx"""
    return f"nomentrace_comparaison_{avant}_{(maintenant or datetime.now()):%Y%m%d_%H%M}.xlsx"
