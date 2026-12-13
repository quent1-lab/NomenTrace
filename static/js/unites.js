// Unités des attributs nombre : affichage à l'unité la plus grande (12 000 g → 12 kg).
// Même table que backend/services/unites.py : les deux se modifient ensemble. La valeur
// stockée reste dans l'unité de l'attribut ; seul l'affichage change d'échelle.

import { formatNombre } from "./format.js";

const FAMILLES = [
  { mg: 1e-3, g: 1, kg: 1e3, t: 1e6 },
  { mW: 1e-3, W: 1, kW: 1e3, MW: 1e6 },
  { mV: 1e-3, V: 1, kV: 1e3 },
  { "µA": 1e-6, mA: 1e-3, A: 1 },
  { mWh: 1e-3, Wh: 1, kWh: 1e3, MWh: 1e6 },
  { mAh: 1e-3, Ah: 1 },
];

function famille(unite) {
  return FAMILLES.find((f) => unite in f) ?? null;
}

// Au plus trois décimales, sans zéros inutiles : 1,68 et non 1,680.
function court(valeur) {
  const arrondi = Math.round(valeur * 1000) / 1000;
  const decimales = (String(arrondi).split(".")[1] ?? "").length;
  return formatNombre(arrondi, Math.min(3, decimales));
}

/** Valeur dans l'unité la plus grande qui laisse au moins 1 : 920 g, 1,68 kg, 2,3 t. */
export function formatMesure(valeur, unite) {
  const f = unite ? famille(unite) : null;
  if (!f || !valeur) return null;
  const base = valeur * f[unite];
  const symboles = Object.entries(f).sort((x, y) => x[1] - y[1]);
  let choisi = symboles[0];
  for (const s of symboles) if (Math.abs(base) >= s[1] * (1 - 1e-9)) choisi = s;
  return `${court(base / choisi[1])} ${choisi[0]}`;
}

/** Vrai si la saisie se termine par une unité (« 0,35 kg ») : le serveur la convertit. */
export function porteUnite(texte) {
  return /\d\s*[^\d\s.,−-]+$/.test(texte.trim());
}
