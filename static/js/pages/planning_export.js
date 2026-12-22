// Export du planning en image : la vue affichée (zoom, période, dépliage, filtres) redessinée en
// SVG, avec un en-tête (projet, date, réglages) et la légende. Le PNG se tire du SVG dans le
// navigateur, sans passer par le serveur. Les noms trop longs sont coupés avec « … ».

import { couleurCss, enregistrerFichier } from "../ui.js";

const SVG = "http://www.w3.org/2000/svg";
const MARGE = 24;
const HAUT_TITRE = 60;
const HAUT_ENTETE = 48;
const HAUT_LEGENDE = 36;
const LARGEUR_RESP = 32;
const LARGEUR_PCT = 44;

// Largeur de page en pixels CSS (96 par pouce) et en millimètres, paysage.
export const TAILLES = {
  a4: { libelle: "A4 paysage", px: 1123, mm: 297 },
  a3: { libelle: "A3 paysage", px: 1587, mm: 420 },
  ecran: { libelle: "Écran", px: null, mm: null },
};

// Largeur de l'arbre et de la partie temps pour une taille donnée.
export function gabarit(taille, largeurTempsEcran) {
  const page = TAILLES[taille]?.px;
  if (!page) return { arbre: 480, temps: largeurTempsEcran };
  const utile = page - 2 * MARGE;
  const arbre = Math.min(480, Math.round(utile * 0.32));
  return { arbre, temps: utile - arbre };
}

// --- Dessin --------------------------------------------------------------------------------------

let police = "system-ui, sans-serif";
let mesureur = null;

function fonte(taille, gras) {
  return `${gras ? 600 : 400} ${taille}px ${police}`;
}

function largeurTexte(texte, taille, gras) {
  mesureur.font = fonte(taille, gras);
  return mesureur.measureText(texte).width;
}

function tronquer(texte, max, taille, gras) {
  if (max <= 0) return "";
  if (largeurTexte(texte, taille, gras) <= max) return texte;
  let bas = 0;
  let haut = texte.length;
  while (bas < haut) {
    const milieu = Math.ceil((bas + haut) / 2);
    if (largeurTexte(`${texte.slice(0, milieu).trimEnd()}…`, taille, gras) <= max) bas = milieu;
    else haut = milieu - 1;
  }
  return bas ? `${texte.slice(0, bas).trimEnd()}…` : "";
}

function noeud(balise, attributs = {}, ...enfants) {
  const n = document.createElementNS(SVG, balise);
  for (const [cle, valeur] of Object.entries(attributs)) {
    if (valeur !== undefined && valeur !== null && valeur !== false) n.setAttribute(cle, String(valeur));
  }
  for (const e of enfants.flat()) if (e) n.append(e);
  return n;
}

function texte(x, y, contenu, { taille = 12, gras = false, couleur, ancre, italique, max } = {}) {
  const t = noeud("text", {
    x,
    y,
    "font-size": taille,
    "font-weight": gras ? 600 : null,
    "font-style": italique ? "italic" : null,
    fill: couleur ?? couleurCss("--couleur-texte"),
    "text-anchor": ancre,
  });
  t.textContent = max === undefined ? contenu : tronquer(contenu, max, taille, gras);
  return t;
}

// Couleur hexadécimale et opacité séparées : « #rrggbb30 » n'est pas lu partout.
function teinte(couleur, opacite) {
  return { fill: couleur, "fill-opacity": opacite };
}

function boite(x, y, couleurTrait) {
  return noeud("path", {
    d: "M1.5 3.5 6 1l4.5 2.5v5L6 11 1.5 8.5z M1.5 3.5 6 6l4.5-2.5 M6 6v5",
    transform: `translate(${x} ${y})`,
    fill: "#ffffff",
    stroke: couleurTrait,
    "stroke-width": 1.3,
    "stroke-linejoin": "round",
  });
}

function losange(cx, cy, couleur, demi = 7.5) {
  return noeud("polygon", { points: `${cx},${cy - demi} ${cx + demi},${cy} ${cx},${cy + demi} ${cx - demi},${cy}`, fill: couleur });
}

const COULEURS_RECEPTION = { a_temps: "--couleur-ardoise", apres_debut: "--couleur-surveiller", retard: "--couleur-alerte" };

let compteurClip = 0;

// Même tracé dans la vue et dans l'image. Le coude passe entre les lignes, y compris
// quand la suivante commence trop tôt ou se trouve au-dessus de la précédente.
export function liensCritiques(lignes, liens, largeur) {
  const positions = new Map();
  let y = 0;
  for (const l of lignes) {
    if (l.critique && l.segments.length) {
      const premier = l.segments[0];
      const dernier = l.segments.at(-1);
      positions.set(l.noeud.id, {
        debut: premier.x, fin: dernier.x + dernier.w, milieu: y + premier.haut + premier.hauteur / 2,
        haut: y, bas: y + l.hauteur,
      });
    }
    y += l.hauteur;
  }
  const encre = couleurCss("--planning-critique");
  const svg = noeud("svg", { width: largeur, height: y, "aria-hidden": "true", class: "planning-liens" });
  for (const lien of liens) {
    const a = positions.get(lien.de);
    const b = positions.get(lien.vers);
    if (!a || !b) continue;
    const sortie = Math.min(largeur - 2, a.fin + 7);
    const entree = Math.max(2, b.debut - 9);
    const entre = a.milieu < b.milieu ? a.bas : a.haut;
    const d = `M${a.fin} ${a.milieu} H${sortie} V${entre} H${entree} V${b.milieu} H${b.debut}`;
    svg.append(noeud("path", { d, fill: "none", stroke: encre, "stroke-width": 3, "stroke-linejoin": "round" }));
    svg.append(noeud("path", { d: `M${b.debut} ${b.milieu} l-8 -5 v10 z`, fill: encre }));
  }
  return svg;
}

function barre(defs, s, x0, y0) {
  const t = s.e;
  const x = x0 + s.x;
  const y = y0 + s.haut;
  const g = noeud("g", { opacity: s.termine && !s.critique ? 0.45 : null }, noeud("title", {}, s.titre));
  if (s.trait) {
    const cy = y + s.hauteur / 2;
    g.append(noeud("line", { x1: x, x2: x + s.w, y1: cy, y2: cy, stroke: s.couleur, "stroke-width": s.critique ? 3 : 1, "stroke-dasharray": s.critique ? "6 4" : null }));
    return g;
  }
  const id = `c${++compteurClip}`;
  defs.append(noeud("clipPath", { id }, noeud("rect", { x, y, width: s.w, height: s.hauteur, rx: 4 })));
  const largeurFait = (s.w * s.fait) / 100;
  defs.append(noeud("clipPath", { id: `${id}f` }, noeud("rect", { x, y, width: largeurFait, height: s.hauteur })));
  const piste = noeud("g", { "clip-path": `url(#${id})` });
  piste.append(
    noeud("rect", { x, y, width: s.w, height: s.hauteur, ...(s.sousTache ? { fill: couleurCss("--couleur-neutre-fond") } : teinte(s.couleur, 0.19)) }),
    noeud("rect", { x, y, width: largeurFait, height: s.hauteur, ...teinte(s.couleur, s.sousTache ? 0.67 : 1) }),
  );
  const decalage = t.attend_pieces ? 16 : 0;
  const nom = tronquer(s.nom, s.w - 12 - decalage, 11, false);
  for (const clair of [false, true]) {
    const calque = noeud("g", { "clip-path": clair ? `url(#${id}f)` : null });
    if (t.attend_pieces) calque.append(boite(x + 6, y + (s.hauteur - 12) / 2, couleurCss("--couleur-surveiller")));
    if (nom) calque.append(texte(x + 6 + decalage, y + s.hauteur / 2 + 4, nom, { taille: 11, couleur: clair ? "#ffffff" : couleurCss("--couleur-texte") }));
    piste.append(calque);
  }
  g.append(piste);
  if (s.critique) g.append(noeud("rect", { x, y, width: s.w, height: s.hauteur, rx: 4, stroke: s.couleur, "stroke-width": 3, fill: "none" }));
  if (t.conflit) g.append(noeud("rect", { x: x - 2, y: y - 2, width: s.w + 4, height: s.hauteur + 4, rx: 5, fill: "none", stroke: couleurCss("--couleur-alerte"), "stroke-width": 2 }));
  return g;
}

function pastillesLigne(ligne) {
  const t = ligne.noeud;
  if (!t || ligne.niveau < 2) return [];
  const liste = [];
  if (t.attend_pieces) liste.push(["Pièces", "--couleur-surveiller-fond", "--couleur-surveiller"]);
  if (t.en_retard && !t.a_sous_taches) liste.push(["En retard", "--couleur-alerte-fond", "--couleur-alerte"]);
  if (t.conflit) liste.push(["Trop tôt", "--couleur-alerte-fond", "--couleur-alerte"]);
  return liste.map(([libelle, fond, encre]) => ({ libelle, fond, encre, largeur: largeurTexte(libelle, 11, false) + 12 }));
}

function chevron(x, y, ouvert) {
  return noeud("path", {
    d: ouvert ? "M2.5 4.5 6 8l3.5-3.5" : "M4.5 2.5 8 6l-3.5 3.5",
    transform: `translate(${x} ${y})`,
    fill: "none",
    stroke: couleurCss("--couleur-texte-doux"),
    "stroke-width": 1.5,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
  });
}

function ligneArbre(m, ligne, y) {
  const terminee = !ligne.critique && ligne.niveau >= 2 && ligne.noeud.avancement >= 100;
  const g = noeud("g", { opacity: ligne.estompe ? 0.28 : terminee ? 0.5 : null });
  const xa = MARGE;
  const larg = m.arbre;
  if (ligne.bande) g.append(noeud("rect", { x: xa, y, width: larg, height: ligne.hauteur, fill: "#2b4a6e", "fill-opacity": ligne.type === "pole" ? 0.11 : 0.06 }));
  else if (ligne.type === "pole") g.append(noeud("rect", { x: xa, y, width: larg, height: ligne.hauteur, fill: "#f7f9fb" }));
  const milieu = y + ligne.hauteur / 2;
  const gras = ligne.critique || ["pole", "lot", "tete"].includes(ligne.type);
  const petit = ligne.type === "sous";
  const taille = petit ? 12 : 13;
  const couleur = petit || ligne.type === "tete" ? couleurCss("--couleur-texte-doux") : couleurCss("--couleur-texte");
  let x = xa + (ligne.type === "tete" ? 12 : 8 + (ligne.niveau ?? 0) * 16);
  if (ligne.type !== "tete") {
    if (ligne.aEnfants) g.append(chevron(x + 2, milieu - 6, ligne.ouvert));
    x += 24;
  }
  if (ligne.niveau === 0) {
    g.append(noeud("rect", { x, y: milieu - 5, width: 10, height: 10, rx: 3, fill: ligne.couleur }));
    x += 18;
  }
  if (ligne.critique) {
    g.append(noeud("path", { d: `M${x} ${milieu - 5} l9 5 -9 5 z`, fill: couleurCss("--planning-critique") }));
    x += 13;
  }
  const t = ligne.noeud;
  const finNom = xa + larg - 12 - LARGEUR_PCT - 8 - LARGEUR_RESP - 8;
  const puces = pastillesLigne(ligne);
  const placePuces = puces.reduce((somme, p) => somme + p.largeur + 6, 0);
  const nom = tronquer(ligne.nom, finNom - x - placePuces, taille, gras);
  g.append(texte(x, milieu + 4.5, nom, { taille, gras, couleur }));
  x += largeurTexte(nom, taille, gras) + 6;
  for (const p of puces) {
    g.append(noeud("rect", { x, y: milieu - 8, width: p.largeur, height: 16, rx: 8, fill: couleurCss(p.fond) }));
    g.append(texte(x + 6, milieu + 4, p.libelle, { taille: 11, couleur: couleurCss(p.encre) }));
    x += p.largeur + 6;
  }
  const responsable = t?.responsable_id ? m.index.membres.get(t.responsable_id) : null;
  if (responsable) {
    const cx = xa + larg - 12 - LARGEUR_PCT - 8 - LARGEUR_RESP / 2;
    const moi = responsable.id === m.donnees.moi;
    g.append(noeud("circle", { cx, cy: milieu, r: 12, fill: couleurCss(moi ? "--couleur-ardoise" : "--couleur-ardoise-clair") }));
    g.append(texte(cx, milieu + 4, m.initiales(responsable.nom), { taille: 11, gras: true, ancre: "middle", couleur: moi ? "#ffffff" : couleurCss("--couleur-ardoise-fonce") }));
  }
  if (t) {
    const calcule = t.a_sous_taches || ligne.niveau < 2;
    g.append(texte(xa + larg - 12, milieu + 4, m.pct(t.avancement), { taille: 12, ancre: "end", italique: calcule, couleur: couleurCss(calcule ? "--couleur-texte-doux" : "--couleur-texte") }));
  }
  return g;
}

function ligneTemps(m, defs, ligne, x0, y) {
  const g = noeud("g", { opacity: ligne.estompe ? 0.28 : null });
  for (const { p, gauche, rang, max } of ligne.pauses ?? []) {
    g.append(texte(x0 + gauche + 2, y + 19 + 18 * rang, p.nom, { taille: 11, gras: true, max: max - 3 }));
  }
  if (ligne.bande) g.append(noeud("rect", { x: x0, y, width: m.e.largeur, height: ligne.hauteur, fill: "#2b4a6e", "fill-opacity": 0.06 }));
  ligne.segments.forEach((s) => g.append(barre(defs, s, x0, y)));
  for (const r of ligne.livraisons) {
    const x = m.e.X(m.jr(r.date_prevue));
    if (x < 0 || x > m.e.largeur) continue;
    g.append(boite(x0 + x - 6, y + 1, couleurCss(COULEURS_RECEPTION[r.etat] ?? "--couleur-ardoise")));
  }
  for (const j of ligne.jalons) {
    const x = m.e.X(m.jr(j.date));
    if (x < 0 || x > m.e.largeur) continue;
    g.append(losange(x0 + x, y + 14.5, ligne.couleur));
  }
  // Rangs et largeurs calculés par le planning à la largeur de l'export.
  for (const p of ligne.places ?? []) {
    const dy = 18 * p.rang;
    g.append(losange(x0 + p.x, y + 14.5 + dy, couleurCss("--couleur-texte")));
    if (p.max < 16) continue;
    if (p.gauche) g.append(texte(x0 + p.x - 10, y + 18 + dy, p.j.nom, { taille: 11, ancre: "end", max: p.max + 2 }));
    else g.append(texte(x0 + p.x + 10, y + 18 + dy, p.j.nom, { taille: 11, max: p.max + 2 }));
  }
  return g;
}

function enteteTemps(m, x0, y0) {
  const g = noeud("g");
  const { e } = m;
  m.donnees.periodes.forEach((p, i) => {
    const c = e.clip(e.X(m.jr(p.debut)), e.X(m.jr(p.fin) + 1));
    if (!c) return;
    g.append(noeud("rect", { x: x0 + c.x, y: y0, width: c.w, height: 24, fill: couleurCss(i % 2 ? "--couleur-fond" : "--couleur-ardoise-clair") }));
    g.append(texte(x0 + c.x + 6, y0 + 16, p.nom, { taille: 12, gras: true, couleur: couleurCss("--couleur-ardoise"), max: c.w - 12 }));
  });
  for (const gr of m.graduations) {
    g.append(noeud("line", { x1: x0 + gr.x, x2: x0 + gr.x, y1: y0 + 24, y2: y0 + 48, stroke: couleurCss("--couleur-neutre-fond") }));
    if (gr.texte) g.append(texte(x0 + gr.x + 6, y0 + 40, gr.texte, { taille: 12, couleur: couleurCss("--couleur-texte-doux"), max: gr.w - 12 }));
  }
  return g;
}

function fondTemps(m, x0, y0, hauteur) {
  const g = noeud("g");
  const { e } = m;
  m.donnees.periodes.forEach((p, i) => {
    const c = e.clip(e.X(m.jr(p.debut)), e.X(m.jr(p.fin) + 1));
    if (!c) return;
    if (!(i % 2)) g.append(noeud("rect", { x: x0 + c.x, y: y0, width: c.w, height: hauteur, fill: "rgb(230,236,243)", "fill-opacity": 0.45 }));
    g.append(noeud("line", { x1: x0 + c.x + 0.5, x2: x0 + c.x + 0.5, y1: y0, y2: y0 + hauteur, stroke: couleurCss("--couleur-bordure") }));
  });
  for (const { x, w } of m.lignes.find((l) => l.pauses)?.pauses ?? []) {
    g.append(noeud("rect", { x: x0 + x, y: y0, width: w, height: hauteur, fill: "url(#pause)" }));
  }
  return g;
}

function legende(x, y, largeur) {
  const g = noeud("g");
  const doux = couleurCss("--couleur-texte-doux");
  const elements = [
    [(cx) => noeud("rect", { x: cx, y: y - 6, width: 12, height: 12, fill: "url(#pause)" }), "Pause"],
    [(cx) => noeud("path", { d: `M${cx} ${y - 5} l10 5 -10 5 z`, fill: couleurCss("--planning-critique") }), "Chemin critique"],
    [(cx) => losange(cx + 5, y, couleurCss("--couleur-texte"), 6), "Jalon"],
    [(cx) => noeud("rect", { x: cx + 4, y: y - 6, width: 2, height: 12, fill: couleurCss("--couleur-surveiller") }), "Aujourd’hui"],
    [(cx) => boite(cx, y - 6, couleurCss("--couleur-ardoise")), "Réception prévue"],
    [(cx) => noeud("rect", { x: cx, y: y - 5, width: 18, height: 10, rx: 3, fill: "none", stroke: couleurCss("--couleur-alerte"), "stroke-width": 2 }), "Commence trop tôt"],
  ];
  let cx = x;
  for (const [dessin, libelle] of elements) {
    g.append(dessin(cx));
    const decalage = libelle === "Commence trop tôt" ? 24 : 16;
    g.append(texte(cx + decalage, y + 4, libelle, { taille: 12, couleur: doux }));
    cx += decalage + largeurTexte(libelle, 12, false) + 20;
  }
  g.append(texte(x + largeur, y + 4, "Nomentrace", { taille: 12, couleur: doux, ancre: "end" }));
  return g;
}

// Construit le document SVG à partir du modèle préparé par planning.js.
export function construireSvg(m) {
  police = getComputedStyle(document.body).fontFamily || police;
  mesureur = document.createElement("canvas").getContext("2d");
  compteurClip = 0;
  const largeurTable = m.arbre + m.e.largeur;
  const largeur = largeurTable + 2 * MARGE;
  const hauteurLignes = m.lignes.reduce((somme, l) => somme + l.hauteur, 0);
  const yTable = MARGE + HAUT_TITRE;
  const yCorps = yTable + HAUT_ENTETE;
  const hauteur = yCorps + Math.max(hauteurLignes, 40) + HAUT_LEGENDE + MARGE;
  const svg = noeud("svg", {
    xmlns: SVG,
    viewBox: `0 0 ${largeur} ${hauteur}`,
    width: m.mm ? `${m.mm}mm` : largeur,
    height: m.mm ? `${((m.mm * hauteur) / largeur).toFixed(1)}mm` : hauteur,
    "font-family": police,
  });
  const defs = noeud("defs");
  defs.append(noeud("pattern", { id: "pause", width: 8, height: 8, patternUnits: "userSpaceOnUse" },
    noeud("rect", { width: 8, height: 8, ...teinte(couleurCss("--couleur-neutre"), 0.1) }),
    noeud("path", { d: "M0 8 L8 0", stroke: couleurCss("--couleur-neutre"), "stroke-opacity": 0.5, "stroke-width": 2 }),
  ));
  svg.append(defs, noeud("rect", { width: largeur, height: hauteur, fill: "#ffffff" }));
  svg.append(texte(MARGE, MARGE + 20, m.titre, { taille: 20, gras: true, max: largeurTable }));
  svg.append(texte(MARGE, MARGE + 44, m.sousTitre, { taille: 12, couleur: couleurCss("--couleur-texte-doux"), max: largeurTable }));

  const x0 = MARGE + m.arbre;
  const bordure = couleurCss("--couleur-bordure");
  const doux = couleurCss("--couleur-texte-doux");
  svg.append(texte(MARGE + 12, yTable + 42, "Pôle, lot, tâche", { taille: 12, couleur: doux }));
  svg.append(texte(x0 - 12 - LARGEUR_PCT - 8 - LARGEUR_RESP / 2, yTable + 42, "Resp.", { taille: 12, couleur: doux, ancre: "middle" }));
  svg.append(texte(x0 - 12, yTable + 42, "Av.", { taille: 12, couleur: doux, ancre: "end" }));
  svg.append(enteteTemps(m, x0, yTable));
  svg.append(fondTemps(m, x0, yCorps, hauteurLignes));

  let y = yCorps;
  const separateurs = noeud("g", { stroke: couleurCss("--couleur-neutre-fond") });
  const arbre = noeud("g");
  const temps = noeud("g");
  for (const ligne of m.lignes) {
    arbre.append(ligneArbre(m, ligne, y));
    temps.append(ligneTemps(m, defs, ligne, x0, y));
    y += ligne.hauteur;
    separateurs.append(noeud("line", { x1: MARGE, x2: x0, y1: y - 0.5, y2: y - 0.5 }));
  }
  svg.append(separateurs, arbre);
  const xAuj = m.e.X(m.jr(m.donnees.date_du_jour));
  if (xAuj >= 0 && xAuj <= m.e.largeur) svg.append(noeud("rect", { x: x0 + xAuj, y: yCorps, width: 2, height: hauteurLignes, fill: couleurCss("--couleur-surveiller") }));
  if (m.liens?.length) {
    const liens = liensCritiques(m.lignes, m.liens, m.e.largeur);
    liens.setAttribute("x", x0);
    liens.setAttribute("y", yCorps);
    svg.append(liens);
  }
  svg.append(temps);
  if (!m.lignes.some((l) => l.noeud)) svg.append(texte(MARGE + 12, yCorps + 26, "Aucune tâche à afficher.", { taille: 13, couleur: doux }));

  const hauteurTable = HAUT_ENTETE + Math.max(hauteurLignes, 40);
  svg.append(
    noeud("line", { x1: MARGE, x2: MARGE + largeurTable, y1: yCorps - 0.5, y2: yCorps - 0.5, stroke: bordure }),
    noeud("line", { x1: x0 - 0.5, x2: x0 - 0.5, y1: yTable, y2: yTable + hauteurTable, stroke: bordure }),
    noeud("rect", { x: MARGE - 0.5, y: yTable - 0.5, width: largeurTable + 1, height: hauteurTable + 1, rx: 4, fill: "none", stroke: bordure }),
  );
  svg.append(legende(MARGE, yTable + hauteurTable + 22, largeurTable));
  return { svg: new XMLSerializer().serializeToString(svg), largeur, hauteur };
}

// --- Fichiers ------------------------------------------------------------------------------------

function chargerImage(adresse) {
  return new Promise((resoudre, rejeter) => {
    const image = new Image();
    image.onload = () => resoudre(image);
    image.onerror = () => rejeter(new Error("Le navigateur n’a pas pu dessiner l’image du planning."));
    image.src = adresse;
  });
}

// Résolution : 300 points par pouce pour une page imprimée, double de l'écran sinon, dans la
// limite de ce qu'un navigateur sait tirer en une image.
function echellePng(taille, largeur, hauteur) {
  const voulue = TAILLES[taille]?.px ? 300 / 96 : 2;
  return Math.max(1, Math.min(voulue, 16000 / largeur, 16000 / hauteur, Math.sqrt(100e6 / (largeur * hauteur))));
}

export async function telecharger({ svg, largeur, hauteur }, format, taille, nom) {
  const blobSvg = new Blob([`<?xml version="1.0" encoding="UTF-8"?>\n${svg}`], { type: "image/svg+xml" });
  if (format === "svg") {
    enregistrerFichier({ contenu: blobSvg, nom: `${nom}.svg` });
    return;
  }
  const adresse = URL.createObjectURL(blobSvg);
  try {
    const image = await chargerImage(adresse);
    const echelle = echellePng(taille, largeur, hauteur);
    const toile = document.createElement("canvas");
    toile.width = Math.round(largeur * echelle);
    toile.height = Math.round(hauteur * echelle);
    toile.getContext("2d").drawImage(image, 0, 0, toile.width, toile.height);
    const png = await new Promise((resoudre, rejeter) => toile.toBlob((b) => (b ? resoudre(b) : rejeter(new Error("Image trop grande pour le navigateur."))), "image/png"));
    enregistrerFichier({ contenu: png, nom: `${nom}.png` });
  } finally {
    URL.revokeObjectURL(adresse);
  }
}
