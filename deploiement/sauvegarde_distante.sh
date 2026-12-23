#!/usr/bin/env bash
# Sauvegarde nocturne, lancée par nomentrace-sauvegarde.service : archive complète (base
# commune, puis base, documents, corbeille et instantanés de jalon de chaque projet), chiffrée
# par age pour les clés publiques configurées, puis envoyée dans le bucket par la demande
# pré-authentifiée.
# L'archive en clair ne quitte jamais le serveur et n'y reste pas.
set -euo pipefail
umask 077

# Trace du résultat, lue par l'application, qui prévient l'administrateur du serveur
# (backend/services/sauvegarde_nuit.py). Écrite à côté puis renommée : jamais à moitié.
donnees="${NOMENTRACE_DATA:-$(dirname "${NOMENTRACE_BASE:-/var/lib/nomentrace/data/nomentrace.db}")}"
traces="$donnees/sauvegarde_nuit"
etape=configuration
travail=""

# Une trace impossible à écrire se signale au journal sans empêcher la sauvegarde.
tracer() {
	if ! { mkdir -p "$traces" && echo "$2" >"$traces/$1.tmp" && mv -f "$traces/$1.tmp" "$traces/$1"; }; then
		echo "Trace « $1 » non écrite dans $traces." >&2
	fi
}

terminer() {
	local code=$?
	# Un ménage raté se signale sans empêcher la trace d'un échec (set -e vaut aussi ici).
	if [[ -n $travail ]]; then rm -rf "$travail" || echo "Dossier $travail non effacé." >&2; fi
	if [[ $code -ne 0 ]]; then tracer echec "$(date +%Y-%m-%dT%H:%M:%S) $etape"; fi
	exit "$code"
}
trap terminer EXIT

tracer expiration "${NOMENTRACE_SAUVEGARDE_EXPIRE:-}"
: "${NOMENTRACE_SAUVEGARDE_URL:?NOMENTRACE_SAUVEGARDE_URL est vide : voir /etc/nomentrace/sauvegarde.env}"
: "${NOMENTRACE_SAUVEGARDE_CLES:?NOMENTRACE_SAUVEGARDE_CLES est vide : voir /etc/nomentrace/sauvegarde.env}"
if ! grep -q '^age1' "$NOMENTRACE_SAUVEGARDE_CLES" 2>/dev/null; then
	echo "Aucune clé publique age dans $NOMENTRACE_SAUVEGARDE_CLES : sauvegarde non chiffrable." >&2
	exit 1
fi

racine="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
travail="$(mktemp -d)"

nom="nomentrace_${NOMENTRACE_PROJET:-principal}_$(date +%Y%m%d_%H%M%S).zip.age"
cd "$racine"
etape=archive
"$racine/.venv/bin/python" -m backend.sauvegarde archive "$travail/archive.zip" >/dev/null
etape=chiffrement
age --encrypt --recipients-file "$NOMENTRACE_SAUVEGARDE_CLES" \
	--output "$travail/$nom" "$travail/archive.zip"
rm -f "$travail/archive.zip"

etape=envoi
curl --fail --silent --show-error --retry 3 --retry-delay 60 \
	--upload-file "$travail/$nom" "${NOMENTRACE_SAUVEGARDE_URL%/}/$nom"
tracer reussite "$(date +%Y-%m-%dT%H:%M:%S)"
echo "Sauvegarde envoyée : $nom ($(stat -c %s "$travail/$nom") octets)."
