"""Chemin critique du planning : la chaîne de tâches liées qui fixe la date de fin.

Seules les tâches non terminées et sans sous-tâche comptent ; un lien posé sur une tâche mère vaut
pour chacune de ses sous-tâches. On part de la tâche liée qui finit le plus tard et on remonte, à
chaque pas, à la ou aux précédentes qui finissent le plus tard : ce sont elles qui la retiennent.

Les marges se comptent en jours travaillés, pauses exclues. Marge d'un lien : jours libres entre
la fin d'une tâche et le début de la suivante (négative : la suivante commence trop tôt). Marge
d'une tâche : jours dont elle peut glisser sans repousser la fin de la chaîne.
"""

from datetime import date
from typing import Any

from backend.services.calendrier import Calendrier


def _jours(avant: str, apres: str) -> int:
    return (date.fromisoformat(apres) - date.fromisoformat(avant)).days


def _bornes(taches: dict[str, dict], pauses: Calendrier) -> dict[str, tuple[str, str]]:
    """Début et fin sans pause des tâches qui restent à faire ; en retard, une tâche retient la
    suite jusqu'à aujourd'hui (fin effective, comme le conflit « commence trop tôt »)."""
    return {
        i: (pauses.debut_au_plus_tot(t["debut"]), pauses.fin_au_plus_tard(t["fin_effective"]))
        for i, t in taches.items()
        if not t["a_sous_taches"] and (t["avancement"] or 0) < 100
    }


def _precedentes(taches: dict[str, dict], actives: set[str]) -> dict[str, set[str]]:
    """Précédentes de chaque tâche à faire, liens des tâches mères étendus à leurs sous-tâches."""
    filles: dict[str, list[str]] = {}
    for i, t in taches.items():
        filles.setdefault(t["parent_id"] or i, []).append(i)
    feuilles = {i: [f for f in (i, *filles.get(i, [])) if f in actives] for i in taches}
    precedentes: dict[str, set[str]] = {i: set() for i in actives}
    for i, t in taches.items():
        for p in t["precedentes"]:
            for suivante in feuilles[i]:
                precedentes[suivante].update(f for f in feuilles[p] if f != suivante)
    return precedentes


def _ordre(precedentes: dict[str, set[str]]) -> list[str] | None:
    """Tâches rangées après leurs précédentes ; None si les liens tournent en rond (possible
    quand une tâche mère et une de ses sous-tâches sont liées par d'autres tâches)."""
    restantes = {i: set(ps) for i, ps in precedentes.items()}
    ordre: list[str] = []
    while restantes:
        libres = sorted(i for i, ps in restantes.items() if not ps)
        if not libres:
            return None
        ordre += libres
        for i in libres:
            del restantes[i]
        for ps in restantes.values():
            ps.difference_update(libres)
    return ordre


def _marges(
    ordre: list[str], suivantes: dict[str, set[str]], bornes: dict[str, tuple[str, str]], fin: str
) -> dict[str, int]:
    marges: dict[str, int] = {}
    for i in reversed(ordre):
        if suivantes[i]:
            marges[i] = min(
                _jours(bornes[i][1], bornes[s][0]) - 1 + marges[s] for s in suivantes[i]
            )
        else:
            marges[i] = _jours(bornes[i][1], fin)
    return marges


def _remonter(
    arrivees: list[str], precedentes: dict[str, set[str]], bornes: dict[str, tuple[str, str]]
) -> tuple[set[str], list[dict[str, Any]]]:
    chaine, liens, pile = set(arrivees), [], list(arrivees)
    while pile:
        i = pile.pop()
        if not precedentes[i]:
            continue
        derniere = max(bornes[p][1] for p in precedentes[i])
        for p in sorted(p for p in precedentes[i] if bornes[p][1] == derniere):
            marge = _jours(derniere, bornes[i][0]) - 1
            liens.append({"de": p, "vers": i, "marge": marge})
            if p not in chaine:
                chaine.add(p)
                pile.append(p)
    return chaine, liens


def marquer(taches: dict[str, dict], pauses: Calendrier) -> dict[str, Any]:
    """Pose `critique` et `marge_jours` sur chaque tâche et décrit la chaîne.

    `etat` : « trace », « sans_lien » (aucune tâche à faire n'est liée à une autre) ou « boucle ».
    `plus_tard` : tâches sans lien qui finissent après la chaîne, à lier ou à surveiller.
    """
    for t in taches.values():
        t["critique"], t["marge_jours"] = False, None
    bornes = _bornes(taches, pauses)
    precedentes = _precedentes(taches, set(bornes))
    suivantes: dict[str, set[str]] = {i: set() for i in bornes}
    for i, ps in precedentes.items():
        for p in ps:
            suivantes[p].add(i)
    liees = [i for i in bornes if precedentes[i] or suivantes[i]]
    vide = {"taches": [], "liens": [], "fin": None, "plus_tard": [], "nb_liees": len(liees)}
    if not liees:
        return {"etat": "sans_lien", **vide}
    ordre = _ordre(precedentes)
    if ordre is None:
        return {"etat": "boucle", **vide}
    fin = max(bornes[i][1] for i in liees)
    chaine, liens = _remonter([i for i in liees if bornes[i][1] == fin], precedentes, bornes)
    marges = _marges(ordre, suivantes, bornes, fin)
    for i in liees:
        taches[i]["marge_jours"] = marges[i]
    for i in chaine:
        taches[i]["critique"] = True
        mere = taches[i]["parent_id"]
        if mere:
            taches[mere]["critique"] = True
    return {
        "etat": "trace",
        "taches": sorted(chaine, key=lambda i: (taches[i]["debut"], i)),
        "liens": liens,
        "fin": max(taches[i]["fin_effective"] for i in chaine),
        "plus_tard": sorted(i for i in bornes if i not in liees and bornes[i][1] > fin),
        "nb_liees": len(liees),
    }
