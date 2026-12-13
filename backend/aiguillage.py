"""Aiguillage des adresses : le projet de la requête est lu dans le chemin /p/<code>/….

Installé à l'extérieur de toutes les autres couches, l'aiguillage retire le préfixe avant
elles : contrôle d'origine, droits (table REGLES), export programmé et routes voient les
adresses habituelles en /api/, et le projet est posé dans `request.state.projet`.

Un code mal formé ou inconnu est refusé ici, sans qu'aucune base soit ouverte : le code
d'adresse n'est jamais un chemin de fichier. Une adresse sans préfixe porte le projet de
l'instance, ce qui garde valables les onglets ouverts et le contrôle de santé.

Les pages communes, `/` (accueil), `/d/<code>/` (dossier) et `/o/<code>/` (organisme), sont
une seule page, `accueil.html`, qui lit son adresse ; leur existence est vérifiée par l'API.

L'instantané d'un jalon se lit sous `/p/<code>/j/<jalon>/api/…` (PLA-02) : le préfixe entier
est retiré, le jalon posé dans `request.state.instantane`. Seules les lectures (GET, HEAD) y
passent, refusées ici avant toute autre couche ; l'assistant IA (`/api/mcp`) y est introuvable.
La page elle-même est servie à `/p/<code>/j/<jalon>/` : son module d'appels lit le préfixe
dans l'adresse, si bien que chaque écran lit l'instantané sans le savoir.
"""

import json
import re
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

from backend import db

# Code d'adresse : minuscules, chiffres et tirets, figé à la création du projet.
MOTIF_CODE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")

PREFIXE = "/p/"
# Instantané d'un jalon : /p/<code>/j/<jalon>/api/…
PREFIXE_INSTANTANE = "j/"
MOTIF_JALON = re.compile(db.MOTIF_ID_JALON)
METHODES_LECTURE: frozenset[str] = frozenset({"GET", "HEAD"})
PREFIXES_COMMUNS: tuple[str, ...] = ("/d/", "/o/")
PAGE_ACCUEIL = "/accueil.html"


def code_valide(code: str) -> bool:
    """Le code respecte le motif d'adresse (aucun point, aucune barre, aucune majuscule)."""
    return MOTIF_CODE.fullmatch(code) is not None


class AiguillageProjet:
    """Middleware ASGI : retire /p/<code> du chemin et pose le projet de la requête."""

    def __init__(self, app: ASGIApp, registre: Any, defaut: str) -> None:
        self.app = app
        # Registre des projets (services.projets.Registre), rempli au démarrage : en ligne
        # ou hors ligne, un projet inscrit est connu ; hors ligne, ses routes répondent 503.
        self.registre = registre
        self.defaut = defaut

    def connu(self, code: str) -> bool:
        return code in self.registre.projets or code in self.registre.hors_ligne

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        chemin: str = scope["path"]
        if chemin == "/index.html":
            await _redirection(send, "/")
            return
        if chemin == "/" or chemin.startswith(PREFIXES_COMMUNS):
            await self._page_commune(scope, receive, send, chemin)
            return
        if chemin != "/p" and not chemin.startswith(PREFIXE):
            await self.app(_avec_projet(scope, chemin, self.defaut), receive, send)
            return
        code, barre, reste = chemin[len(PREFIXE) :].partition("/")
        if not code_valide(code) or not self.connu(code):
            await _introuvable(send)
            return
        if not barre:
            await _redirection(send, f"{PREFIXE}{code}/")
            return
        if reste.startswith(PREFIXE_INSTANTANE):
            await self._instantane(scope, receive, send, code, reste)
            return
        await self.app(_avec_projet(scope, "/" + reste, code), receive, send)

    async def _instantane(
        self, scope: Scope, receive: Receive, send: Send, code: str, reste: str
    ) -> None:
        """Lecture d'un instantané : la page et l'API, sans l'assistant IA, en GET seulement."""
        jalon, barre, suite = reste[len(PREFIXE_INSTANTANE) :].partition("/")
        if MOTIF_JALON.fullmatch(jalon) and not barre:
            await _redirection(send, f"{PREFIXE}{code}/{PREFIXE_INSTANTANE}{jalon}/")
            return
        mcp = suite == "api/mcp" or suite.startswith("api/mcp/")
        page = suite == ""
        if not MOTIF_JALON.fullmatch(jalon) or not (suite.startswith("api/") or page) or mcp:
            await _introuvable(send, "Adresse introuvable dans un instantané.")
            return
        if scope["method"] not in METHODES_LECTURE:
            await _refus(send, "Un instantané se consulte en lecture seule.")
            return
        prefixe = f"{PREFIXE}{code}/{PREFIXE_INSTANTANE}{jalon}"
        nouvelle = _avec_projet(scope, "/" + suite, code, prefixe)
        nouvelle["state"]["instantane"] = jalon
        await self.app(nouvelle, receive, send)

    async def _page_commune(self, scope: Scope, receive: Receive, send: Send, chemin: str) -> None:
        """Accueil, dossier ou organisme : la même page, servie pour un code bien formé."""
        if chemin != "/":
            code, barre, reste = chemin[len(PREFIXE) :].partition("/")
            if not code_valide(code) or reste:
                await _introuvable(send, "Adresse introuvable.")
                return
            if not barre:
                await _redirection(send, f"{chemin}/")
                return
        await self.app(_avec_projet(scope, PAGE_ACCUEIL, self.defaut), receive, send)


def _avec_projet(scope: Scope, chemin: str, code: str, retire: str | None = None) -> Scope:
    """Copie de la portée avec le chemin sans préfixe et le projet dans l'état de la requête."""
    nouvelle = dict(scope)
    if chemin != scope["path"]:
        nouvelle["path"] = chemin
        prefixe = (retire or f"{PREFIXE}{code}").encode()
        brut: bytes = scope.get("raw_path") or b""
        nouvelle["raw_path"] = brut[len(prefixe) :] if brut.startswith(prefixe) else chemin.encode()
    etat = dict(scope.get("state") or {})
    etat["projet"] = code
    nouvelle["state"] = etat
    return nouvelle


async def _redirection(send: Send, adresse: str) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": 302,
            "headers": [(b"location", adresse.encode()), (b"content-length", b"0")],
        }
    )
    await send({"type": "http.response.body", "body": b""})


async def _introuvable(send: Send, message: str = "Projet introuvable.") -> None:
    await _erreur(send, 404, message)


async def _refus(send: Send, message: str) -> None:
    await _erreur(send, 403, message)


async def _erreur(send: Send, statut: int, message: str) -> None:
    corps = json.dumps({"erreur": message}, ensure_ascii=False).encode()
    await send(
        {
            "type": "http.response.start",
            "status": statut,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(corps)).encode()),
                (b"cache-control", b"no-store"),
                (b"x-content-type-options", b"nosniff"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": corps})
