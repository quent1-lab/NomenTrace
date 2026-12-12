// Graphique « Dépenses dans le temps » du tableau de bord : commandé cumulé, ligne du budget
// et projection en pointillé jusqu'à l'estimation finale. Dessiné en SVG à la taille réelle
// du panneau (pas d'étirement du texte), redessiné quand la fenêtre change de taille.

import { formatNombre } from "../format.js";

const SVG = "http://www.w3.org/2000/svg";
const MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const JOUR = 86400000;
const HORIZON_JOURS = 30;
const TAILLE_TEXTE = 12;

function forme(nom, attributs = {}, texte = null) {
  const element = document.createElementNS(SVG, nom);
  for (const [cle, valeur] of Object.entries(attributs)) element.setAttribute(cle, valeur);
  if (texte !== null) element.textContent = texte;
  return element;
}

function euros(valeur) {
  return `${formatNombre(Math.round(valeur))} €`;
}

// Fin de l'axe : le dernier jalon annoncé, au moins un mois après aujourd'hui.
function finAxe(d, aujourdhui) {
  const jalons = d.planning.echeances.filter((e) => e.type === "jalon").map((e) => Date.parse(e.date));
  const dernier = jalons.length ? Math.max(...jalons) : 0;
  return Math.max(aujourdhui + HORIZON_JOURS * JOUR, dernier);
}

function moisEntre(debut, fin) {
  const ticks = [];
  const date = new Date(debut);
  date.setDate(1);
  date.setMonth(date.getMonth() + 1);
  while (date.getTime() <= fin) {
    ticks.push({ t: date.getTime(), texte: MOIS[date.getMonth()] });
    date.setMonth(date.getMonth() + 1);
  }
  return ticks;
}

// Interpolation cubique monotone (Fritsch et Carlson) : la courbe ne dépasse jamais les
// points voisins, donc un cumul lissé reste croissant.
function cheminMonotone(pts) {
  const n = pts.length;
  const f = ([a, b]) => `${a.toFixed(1)},${b.toFixed(1)}`;
  if (n < 3) return `M${pts.map(f).join(" L")}`;
  const pentes = [];
  for (let i = 0; i < n - 1; i += 1) pentes.push((pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]));
  const tangentes = [pentes[0]];
  for (let i = 1; i < n - 1; i += 1) {
    tangentes.push(pentes[i - 1] * pentes[i] <= 0 ? 0 : (2 * pentes[i - 1] * pentes[i]) / (pentes[i - 1] + pentes[i]));
  }
  tangentes.push(pentes[n - 2]);
  let d = `M${f(pts[0])}`;
  for (let i = 0; i < n - 1; i += 1) {
    const h = (pts[i + 1][0] - pts[i][0]) / 3;
    d += ` C${f([pts[i][0] + h, pts[i][1] + tangentes[i] * h])} ${f([pts[i + 1][0] - h, pts[i + 1][1] - tangentes[i + 1] * h])} ${f(pts[i + 1])}`;
  }
  return d;
}

export function graphiqueDepenses(zone, d) {
  const largeur = zone.clientWidth;
  const hauteur = zone.clientHeight;
  zone.replaceChildren();
  if (largeur < 120 || hauteur < 80) return;
  const points = d.depenses.filter((p) => p.date);
  const p = d.pilotage;
  const aujourdhui = Date.parse(d.date_du_jour);
  const total = points.length ? points.at(-1).cumul : 0;
  const debut = points.length ? Math.min(Date.parse(points[0].date), aujourdhui) - 3 * JOUR : aujourdhui - HORIZON_JOURS * JOUR;
  const fin = finAxe(d, aujourdhui);
  const estimation = p.estimation_finale_ht;
  const plafond = Math.max(p.budget_ht ?? 0, estimation, total, 1) * 1.08;
  const gauche = 8;
  const droite = largeur - 8;
  const haut = 26;
  const bas = hauteur - 22;
  const x = (t) => gauche + ((t - debut) / (fin - debut)) * (droite - gauche);
  const y = (v) => bas - (v / plafond) * (bas - haut);
  const svg = forme("svg", { width: largeur, height: hauteur, viewBox: `0 0 ${largeur} ${hauteur}`, class: "tb-svg", role: "img", "aria-label": "Commandé cumulé dans le temps" });
  svg.append(forme("line", { x1: gauche, y1: bas, x2: droite, y2: bas, class: "tb-svg__axe" }));
  for (const tick of moisEntre(debut, fin)) {
    svg.append(forme("text", { x: x(tick.t), y: hauteur - 6, "text-anchor": "middle", "font-size": TAILLE_TEXTE, class: "tb-svg__doux" }, tick.texte));
  }
  if (p.budget_ht) {
    svg.append(forme("line", { x1: gauche, y1: y(p.budget_ht), x2: droite, y2: y(p.budget_ht), class: "tb-svg__budget" }));
    svg.append(forme("text", { x: gauche + 2, y: y(p.budget_ht) - 6, "font-size": TAILLE_TEXTE, class: "tb-svg__texte" }, `budget ${euros(p.budget_ht)}`));
  }
  // Une étiquette se pose où elle ne touche ni le cadre ni la ligne du budget.
  const yBudget = p.budget_ht ? y(p.budget_ht) : null;
  const libre = (base) => base - TAILLE_TEXTE >= 4 && base <= bas - 4 && (yBudget === null || yBudget < base - TAILLE_TEXTE - 4 || yBudget > base + 8);
  // Commandé cumulé : courbe lissée qui passe par chaque commande, sans jamais redescendre.
  const xAuj = x(aujourdhui);
  const trace = [[x(debut), y(0)]];
  for (const point of points) {
    const t = x(Date.parse(point.date));
    if (t - trace.at(-1)[0] < 0.5) trace.at(-1)[1] = y(point.cumul);
    else trace.push([t, y(point.cumul)]);
  }
  if (xAuj - trace.at(-1)[0] >= 0.5) trace.push([xAuj, y(total)]);
  const chemin = cheminMonotone(trace);
  svg.append(forme("path", { d: `${chemin} L${xAuj.toFixed(1)},${bas} L${trace[0][0].toFixed(1)},${bas} Z`, class: "tb-svg__aire" }));
  svg.append(forme("path", { d: chemin, class: "tb-svg__courbe" }));
  if (estimation > total + 0.005) {
    svg.append(forme("line", { x1: xAuj, y1: y(total), x2: x(fin), y2: y(estimation), class: "tb-svg__projection" }));
    // Au-dessus du bout de la projection, ou dessous, sans toucher la ligne du budget.
    const candidats = [y(estimation) - 8, y(estimation) + 18, y(estimation) - 24, y(estimation) + 34];
    const yTexte = candidats.find(libre) ?? candidats[0];
    svg.append(forme("text", { x: droite, y: yTexte, "text-anchor": "end", "font-size": TAILLE_TEXTE, class: "tb-svg__doux" }, `≈ ${euros(estimation)} prévu`));
  }
  svg.append(forme("circle", { cx: xAuj, cy: y(total), r: 4.5, class: "tb-svg__point" }));
  // Le montant du jour se place sous la courbe, du côté où il reste de la place.
  const aGauche = xAuj > (gauche + droite) / 2;
  const candidatsAuj = [y(total) + 22, y(total) + 40, y(total) - 12];
  const yAuj = candidatsAuj.find(libre) ?? Math.min(bas - 8, candidatsAuj[0]);
  svg.append(forme("text", { x: aGauche ? xAuj - 8 : xAuj + 8, y: yAuj, "text-anchor": aGauche ? "end" : "start", "font-size": TAILLE_TEXTE + 1, class: "tb-svg__fort" }, `${euros(total)} aujourd'hui`));
  zone.append(svg);
}
