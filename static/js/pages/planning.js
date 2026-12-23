// Planning du projet (#/planning) : arbre Pôle › Lot › Tâche › Sous-tâche à gauche, Gantt à
// droite. Une ligne repliée montre une seule barre de synthèse, du début de sa première tâche
// à la fin de sa dernière, remplie selon l'avancement pondéré par la durée ; dépliée, elle
// n'a pas de barre. Les pôles alternent deux fonds ; la vue se déplace dans le temps en
// glissant la souris sur le Gantt ou à la molette (Maj + molette, ou défilement horizontal). Retard, conflit « commence trop tôt », pièces attendues et réceptions
// prévues viennent du serveur, calculés à la date du jour. Au téléphone : « Mes tâches ».

import { api } from "../api.js";
import { formatDate } from "../format.js";
import { remplacerRoute } from "../router.js";
import { aPermission, nomEquipe, nomProjet, reglagesImposes } from "../session.js";
import { afficherErreur, couleurCss, el, largeur, masquerErreur } from "../ui.js";
import { TAILLES, construireSvg, gabarit, liensCritiques, telecharger } from "./planning_export.js";
import { initiales, ouvrirFicheTache, ouvrirNouvelleTache, ouvrirOrganisation, ouvrirElement } from "./planning_fiche.js";
import { quitterFiche, vueLots, vueTelephone } from "./planning_taches.js";

const JOUR_MS = 86400000;
const LARGEUR_ARBRE = 392;
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const ZOOMS = [["semaine", "Semaine"], ["mois", "Mois"], ["periode", "Période"], ["projet", "Projet entier"]];
const MODES = [["poles", "Pôles"], ["lots", "Pôles et lots"], ["taches", "Jusqu’aux tâches"]];
const telephone = window.matchMedia("(max-width: 800px)");

let etat = null;

// --- Dates ------------------------------------------------------------------------------------

function jr(iso) {
  const [a, m, j] = iso.split("-").map(Number);
  return Date.UTC(a, m - 1, j) / JOUR_MS;
}

function versIso(n) {
  return new Date(n * JOUR_MS).toISOString().slice(0, 10);
}

function court(iso) {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

function pct(valeur) {
  return valeur === null || valeur === undefined ? "" : `${Math.round(valeur)} %`;
}

// --- Données dérivées -------------------------------------------------------------------------

function indexer(donnees) {
  const membres = new Map(donnees.membres.map((m) => [m.id, m]));
  const taches = new Map();
  const parents = new Map();
  for (const pole of donnees.poles) {
    for (const lot of pole.lots) {
      for (const t of lot.taches) {
        taches.set(t.id, t);
        for (const s of t.sous_taches) {
          taches.set(s.id, s);
          parents.set(s.id, t);
        }
      }
    }
  }
  return { membres, taches, parents };
}

function couleurPole(pole, rang) {
  const rangBloc = pole.code_bloc ? etat.rangsBlocs.get(pole.code_bloc) : undefined;
  return couleurCss(`--bloc-${((rangBloc ?? rang) % 9) + 1}`);
}

// Une feuille passe les filtres ; un parent passe si une de ses feuilles passe.
function filtreActif() {
  const f = etat.filtres;
  return Boolean(f.personne || f.surveiller || f.sansTerminees);
}

function garde(noeud) {
  const enfants = noeud.lots ?? (noeud.taches ?? (noeud.sous_taches?.length ? noeud.sous_taches : null));
  // Un pôle ou un lot vide reste visible tant qu'aucun filtre ne trie les tâches.
  if (enfants) return enfants.length ? enfants.some(garde) : !filtreActif();
  const f = etat.filtres;
  if (f.sansTerminees && noeud.avancement >= 100) return false;
  const parent = etat.index.parents.get(noeud.id);
  if (f.personne) {
    const gens = [noeud.responsable_id, ...noeud.intervenants];
    if (parent) gens.push(parent.responsable_id, ...parent.intervenants);
    if (!gens.includes(f.personne)) return false;
  }
  if (f.surveiller) {
    const t = parent ?? noeud;
    if (!noeud.en_retard && !t.conflit && !t.attend_pieces && !noeud.conflit) return false;
  }
  return true;
}

function enfantsVisibles(noeud) {
  const enfants = noeud.lots ?? noeud.taches ?? noeud.sous_taches ?? [];
  return enfants.filter(garde);
}

// --- Échelle de temps ---------------------------------------------------------------------------

function vue() {
  const v = vueZoom();
  return { ...v, d0: v.d0 + etat.decalage };
}

function vueZoom() {
  const aujourdhui = jr(etat.donnees.date_du_jour);
  if (etat.zoom === "semaine") {
    const lundi = aujourdhui - ((new Date(aujourdhui * JOUR_MS).getUTCDay() + 6) % 7) - 7;
    return { d0: lundi, n: 35 };
  }
  if (etat.zoom === "mois") {
    const d = new Date(aujourdhui * JOUR_MS);
    const d0 = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - 1, 1) / JOUR_MS;
    return { d0, n: Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 2, 1) / JOUR_MS - d0 };
  }
  const periode = etat.donnees.periodes.find((p) => p.id === etat.periode);
  if (etat.zoom === "periode" && periode) return { d0: jr(periode.debut), n: jr(periode.fin) - jr(periode.debut) + 1 };
  const bornes = [etat.donnees.avancement?.debut, etat.donnees.avancement?.fin, ...[...etat.donnees.periodes, ...etat.donnees.pauses].flatMap((p) => [p.debut, p.fin]), ...etat.donnees.jalons.map((j) => j.date)].filter(Boolean).map(jr);
  if (!bornes.length) return { d0: aujourdhui - 30, n: 120 };
  const d0 = Math.min(...bornes, aujourdhui) - 3;
  return { d0, n: Math.max(...bornes, aujourdhui) + 4 - d0 };
}

function echelle(largeur) {
  const v = vue();
  const ppj = largeur / v.n;
  const X = (j) => (j - v.d0) * ppj;
  const clip = (a, b) => {
    const x0 = Math.max(0, a);
    const x1 = Math.min(largeur, b);
    return x1 > x0 ? { x: x0, w: x1 - x0 } : null;
  };
  return { ...v, ppj, X, clip, largeur };
}

// --- Construction des lignes --------------------------------------------------------------------

// Feuilles visibles (tâches sans sous-tâche, sous-tâches) sous un nœud, filtres appliqués.
function feuillesVisibles(noeud) {
  const enfants = enfantsVisibles(noeud);
  if (!enfants.length) return noeud.lots || noeud.taches ? [] : [noeud];
  return enfants.flatMap(feuillesVisibles);
}

// Barre de synthèse d'une ligne repliée : du début de la première feuille visible à la fin de
// la dernière, avancement pondéré par la durée (même formule que les vues du serveur).
function synthese(noeud) {
  const datees = feuillesVisibles(noeud).filter((f) => f.debut && f.fin);
  if (!datees.length) return null;
  let duree = 0;
  let faite = 0;
  for (const f of datees) {
    const d = f.duree ?? (jr(f.fin) - jr(f.debut) + 1);
    duree += d;
    faite += (d * (f.avancement ?? 0)) / 100;
  }
  const debut = datees.map((f) => f.debut).sort()[0];
  const fin = datees.map((f) => f.fin).sort().at(-1);
  return { id: noeud.id, nom: noeud.nom, debut, fin, avancement: duree ? (faite / duree) * 100 : 0, synthese: true };
}

// Intervalles semi-ouverts. Les dates réelles incluent déjà tous les décalages du serveur.
// Une feuille terminée figée avant une pause ne s'y arrête pas : ses jours travaillés, comptés par
// le serveur, ne sont plus ceux que laissent les pauses, et sa barre reste entière.
function joursTravailles(t, pauses) {
  const debut = jr(t.debut);
  const fin = jr(t.fin) + 1;
  const plages = [];
  let jour = debut;
  for (const p of pauses) {
    const avant = jr(p.debut);
    if (avant >= fin) break;
    if (avant > jour) plages.push({ debut: jour, fin: avant });
    jour = Math.max(jour, jr(p.fin) + 1);
  }
  if (jour < fin) plages.push({ debut: jour, fin });
  const travailles = plages.reduce((n, p) => n + p.fin - p.debut, 0);
  if (!t.a_sous_taches && !t.synthese && t.avancement >= 100 && t.duree !== travailles) return [{ debut, fin }];
  return plages;
}

function segmentsBarre(t, couleur, sousTache, avecPct) {
  if (!t.debut || !t.fin) return [];
  const { X, clip } = etat.e;
  const plages = joursTravailles(t, etat.donnees.pauses);
  const duree = plages.reduce((n, p) => n + p.fin - p.debut, 0);
  let reste = duree * (t.avancement ?? 0) / 100;
  const reprises = plages.slice(1).map((p) => `reprise le ${court(versIso(p.debut))}`);
  const titre = [t.nom, `du ${formatDate(t.debut)} au ${formatDate(t.fin)}`, pct(t.avancement), ...reprises].join(", ");
  const segments = [];
  for (const [i, p] of plages.entries()) {
    const commun = { e: t, couleur, sousTache, haut: 4, hauteur: 22, termine: t.avancement >= 100, titre };
    if (i) {
      const trait = clip(X(plages[i - 1].fin), X(p.debut));
      if (trait) segments.push({ ...commun, ...trait, trait: true });
    }
    const c = clip(X(p.debut), X(p.fin));
    if (c) {
      const fait = Math.max(0, Math.min(100, (X(p.debut + reste) - c.x) * 100 / c.w));
      const nom = i ? reprises[i - 1] : avecPct ? `${t.nom} · ${pct(t.avancement)}` : t.nom;
      segments.push({ ...commun, ...c, fait, nom });
    }
    reste -= p.fin - p.debut;
  }
  return segments;
}

function idsTaches(noeud) {
  if (noeud.lots) return noeud.lots.flatMap(idsTaches);
  if (noeud.taches) return noeud.taches.map((t) => t.id);
  return [noeud.id];
}

function livraisonsDe(ids) {
  return etat.donnees.receptions.filter((r) => ids === null || r.taches.some((t) => ids.includes(t)));
}

// Noms des jalons du projet sur des rangs successifs pour qu'ils ne se chevauchent pas en vue
// large ; passé le dernier rang, le nom précédent du rang le plus libre est raccourci.
const RANGS_JALONS = 3;
const PAS_RANG_JALON = 18;
let mesureJalon = null;

function largeurNom(nom) {
  mesureJalon ??= document.createElement("canvas").getContext("2d");
  mesureJalon.font = `11px ${getComputedStyle(document.body).fontFamily}`;
  return Math.ceil(mesureJalon.measureText(nom).width);
}

function placerJalons(jalons) {
  const { X, largeur } = etat.e;
  const places = jalons.map((j) => ({ j, x: X(jr(j.date)) })).filter((p) => p.x >= 0 && p.x <= largeur).sort((a, b) => a.x - b.x);
  const fins = [];
  const derniers = [];
  for (const p of places) {
    const w = largeurNom(p.j.nom);
    // Nom à gauche du losange quand il ne tient pas à droite, au bord de la vue.
    p.gauche = largeur - p.x - 12 < w && p.x - 12 >= w;
    const debut = p.gauche ? p.x - 9 - w : p.x - 6;
    let rang = fins.findIndex((f) => f <= debut);
    if (rang < 0 && fins.length < RANGS_JALONS) rang = fins.length;
    if (rang < 0) {
      rang = fins.indexOf(Math.min(...fins));
      const prec = derniers[rang];
      if (!prec.gauche) prec.max = Math.max(0, debut - 4 - (prec.x + 9));
    }
    p.rang = rang;
    p.max = p.gauche ? w : Math.min(w, Math.max(0, largeur - p.x - 12));
    fins[rang] = p.gauche ? p.x + 6 : p.x + 9 + p.max + 8;
    derniers[rang] = p;
  }
  return { places, rangs: Math.max(1, fins.length) };
}

function cheminActif() {
  return etat.critique && etat.donnees.chemin_critique?.etat === "trace";
}

function construireLignes() {
  const lignes = [];
  const filtre = etat.filtres.pole || etat.filtres.personne || etat.filtres.surveiller || etat.filtres.sansTerminees;
  const poles = etat.donnees.poles.filter((p) => (!etat.filtres.pole || p.id === etat.filtres.pole) && garde(p));
  const visibles = poles.flatMap(idsTaches).filter((id) => garde(etat.index.taches.get(id)));
  const pauses = etat.donnees.pauses.flatMap((p) => {
    const c = etat.e.clip(etat.e.X(jr(p.debut)), etat.e.X(jr(p.fin) + 1));
    return c ? [{ ...c, p }] : [];
  });
  if (pauses.length) {
    // Ranger les noms sur plusieurs lignes, même pour deux pauses contiguës en vue projet.
    const fins = [];
    for (const pause of pauses) {
      pause.max = Math.min(largeurNom(pause.p.nom) + 10, etat.e.largeur);
      pause.gauche = Math.min(pause.x, etat.e.largeur - pause.max);
      const libre = fins.findIndex((fin) => fin <= pause.gauche);
      pause.rang = libre < 0 ? fins.length : libre;
      fins[pause.rang] = pause.gauche + pause.max + 4;
    }
    const hauteur = 30 + PAS_RANG_JALON * (fins.length - 1);
    lignes.push({ type: "tete", nom: "Pauses du dossier", hauteur, segments: [], livraisons: [], jalons: [], pauses });
  }
  const receptions = livraisonsDe(filtre ? visibles : null);
  if (receptions.some((r) => etat.e.clip(etat.e.X(jr(r.date_prevue)) - 6, etat.e.X(jr(r.date_prevue)) + 6))) {
    lignes.push({ type: "tete", nom: "Réceptions prévues", hauteur: 30, segments: [], livraisons: receptions, jalons: [] });
  }
  const jalonsProjet = etat.donnees.jalons.filter((j) => !j.pole_id);
  if (jalonsProjet.some((j) => etat.e.clip(etat.e.X(jr(j.date)) - 6, etat.e.X(jr(j.date)) + 6))) {
    const { places, rangs } = placerJalons(jalonsProjet);
    lignes.push({ type: "tete", nom: "Jalons du projet", hauteur: 30 + PAS_RANG_JALON * (rangs - 1), segments: [], livraisons: [], jalons: [], places });
  }
  if (cheminActif()) {
    for (const ligne of lignes) ligne.estompe = !ligne.pauses;
  }
  poles.forEach((pole, rang) => ajouter(lignes, pole, 0, pole.couleur, rang % 2 === 1));
  return lignes;
}

function ouvert(noeud, niveau) {
  if (etat.bascule.has(noeud.id)) return etat.bascule.get(noeud.id);
  if (niveau === 0) return etat.mode !== "poles";
  if (niveau === 1) return etat.mode === "taches";
  return false;
}

function ajouter(lignes, noeud, niveau, couleur, bande) {
  const enfants = enfantsVisibles(noeud);
  const aEnfants = enfants.length > 0;
  const estOuvert = aEnfants && ouvert(noeud, niveau);
  let segments = [];
  let hauteur = 30;
  if (aEnfants && !estOuvert && niveau <= 1) {
    const total = synthese(noeud);
    if (total) segments = segmentsBarre(total, couleur, false, true);
  } else if (!aEnfants || niveau >= 2) {
    segments = segmentsBarre(noeud, couleur, niveau === 3, aEnfants);
  }
  const livraisons = estOuvert ? [] : livraisonsDe(idsTaches(noeud).filter((id) => etat.index.taches.has(id)));
  if (livraisons.length) {
    hauteur += 8;
    segments.forEach((s) => (s.haut += 8));
  }
  const critique = cheminActif() && etat.chaine.has(noeud.id);
  if (critique) {
    const encre = couleurCss("--planning-critique");
    for (const s of segments) Object.assign(s, { critique, couleur: encre, sousTache: false });
  }
  const niveaux = ["pole", "lot", "tache", "sous"];
  lignes.push({
    type: niveaux[niveau],
    critique,
    estompe: cheminActif() && !critique,
    noeud,
    niveau,
    couleur,
    bande,
    nom: noeud.nom,
    hauteur,
    aEnfants: aEnfants && niveau <= 2,
    ouvert: estOuvert,
    segments,
    livraisons,
    jalons: niveau === 0 ? etat.donnees.jalons.filter((j) => j.pole_id === noeud.id) : [],
  });
  if (estOuvert) enfants.forEach((e) => ajouter(lignes, e, niveau + 1, couleur, bande));
}

// --- Rendu du Gantt ---------------------------------------------------------------------------

function bouton(texte, actif, action, extra = {}) {
  return el("button", { type: "button", class: `segmente__bouton${actif ? " segmente__bouton--actif" : ""}`, "aria-pressed": actif ? "true" : "false", onclick: action, ...extra }, texte);
}

function barreOutils() {
  const periodes = etat.donnees.periodes;
  return el(
    "div",
    { class: "planning-outils" },
    el("div", { class: "segmente", role: "group", "aria-label": "Zoom" }, ZOOMS.map(([code, texte]) => bouton(texte, etat.zoom === code, () => changer({ zoom: code }), { disabled: code === "periode" && !periodes.length }))),
    etat.decalage
      ? el("button", { type: "button", class: "bouton bouton--petit bouton--discret", title: "Revenir à la vue d’origine du zoom", onclick: () => decaler(-etat.decalage) }, "Recentrer")
      : null,
    etat.zoom === "periode" && periodes.length
      ? el("div", { class: "segmente", role: "group", "aria-label": "Période" }, periodes.map((p) => bouton(p.nom, etat.periode === p.id, () => changer({ periode: p.id }))))
      : null,
    etat.donnees.chemin_critique ? bascule("Chemin critique", etat.critique, basculerChemin, "Voir les tâches liées qui fixent la fin", " planning-bascule--critique") : null,
    el("div", { class: "segmente", role: "group", "aria-label": "Dépliage" }, MODES.map(([code, texte]) => bouton(texte, etat.mode === code, () => { etat.bascule.clear(); changer({ mode: code }); }))),
  );
}

function choix(libelleTexte, options, valeur, surChangement) {
  const select = el("select", { class: "champ champ--compact", onchange: (e) => surChangement(e.target.value) }, options.map(([code, texte]) => el("option", { value: code, selected: code === valeur }, texte)));
  return el("label", { class: "planning-filtre" }, libelleTexte, select);
}

function bascule(texte, actif, action, aide, variante = "") {
  return el("button", { type: "button", class: `bouton bouton--petit bouton--discret planning-bascule${actif ? " planning-bascule--active" : ""}${variante}`, "aria-pressed": actif ? "true" : "false", title: aide, onclick: action }, texte);
}

function barreFiltres() {
  const f = etat.filtres;
  const moi = etat.donnees.moi;
  const personnes = [["", "Tout le monde"], ...etat.donnees.membres.map((m) => [m.id, m.id === moi ? `${m.nom} (moi)` : m.nom])];
  const actif = f.pole || f.personne || f.surveiller || f.sansTerminees;
  return el(
    "div",
    { class: "planning-filtres" },
    choix("Pôle", [["", "Tous"], ...etat.donnees.poles.map((p) => [p.id, p.nom])], f.pole, (v) => filtrer({ pole: v })),
    choix("Personne", personnes, f.personne, (v) => filtrer({ personne: v })),
    moi ? bascule("Mes tâches", f.personne === moi, () => filtrer({ personne: f.personne === moi ? "" : moi }), "Responsable ou intervenant") : null,
    bascule("À surveiller", f.surveiller, () => filtrer({ surveiller: !f.surveiller }), "En retard, commence trop tôt ou pièces attendues"),
    bascule("Masquer les terminées", f.sansTerminees, () => filtrer({ sansTerminees: !f.sansTerminees }), "Tâches à 100 %"),
    actif ? el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => filtrer({ pole: "", personne: "", surveiller: false, sansTerminees: false }) }, "Tout afficher") : null,
    el("span", { class: "planning-filtres__espace" }),
    etat.vue === "gantt" ? legende() : null,
  );
}

function basculerChemin() {
  etat.critique = !etat.critique;
  if (cheminActif()) {
    // Une chaîne coupée par le bord de la vue ou par un filtre ne se lit pas : tout le projet, le
    // temps de la voir.
    etat.vueAvant = { zoom: etat.zoom, decalage: etat.decalage, mode: etat.mode, bascule: new Map(etat.bascule), filtres: { ...etat.filtres } };
    etat.zoom = "projet";
    etat.decalage = 0;
    etat.filtres = { pole: "", personne: "", surveiller: false, sansTerminees: false };
    // Révéler les maillons même si le planning était replié au niveau des lots.
    for (const pole of etat.donnees.poles) {
      for (const lot of pole.lots) {
        for (const t of lot.taches) {
          const enfant = t.sous_taches.some((s) => etat.chaine.has(s.id));
          if (enfant || etat.chaine.has(t.id)) {
            etat.bascule.set(pole.id, true);
            etat.bascule.set(lot.id, true);
            if (enfant) etat.bascule.set(t.id, true);
          }
        }
      }
    }
  } else if (etat.vueAvant) {
    // Ce qui a été changé entre-temps (zoom, dépliage, filtre) reste comme choisi.
    const avant = etat.vueAvant;
    if (etat.zoom === "projet") Object.assign(etat, { zoom: avant.zoom, decalage: avant.decalage });
    if (etat.mode === avant.mode) etat.bascule = avant.bascule;
    if (!Object.values(etat.filtres).some(Boolean)) etat.filtres = avant.filtres;
    etat.vueAvant = null;
  }
  rendre();
}

function boutonMaillon(id) {
  const t = etat.index.taches.get(id);
  return el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => ouvrirFicheTache(id, contexteFiche()) }, t?.nom ?? id);
}

// Respecter les embranchements : ne jamais relier deux précédentes à égalité.
function bandeauChemin() {
  const c = etat.donnees.chemin_critique;
  const zone = el("div", { class: "planning-chaine" }, el("strong", {}, "Chemin critique"));
  if (c.etat === "sans_lien") zone.append("Reliez les tâches dans « Commence après » pour voir la chaîne.");
  else if (c.etat === "boucle") zone.append("Retirez un lien dans « Commence après » pour ouvrir la boucle.");
  else {
    const entrants = new Set(c.liens.map((l) => l.vers));
    const sorties = new Map();
    for (const lien of c.liens) {
      if (!sorties.has(lien.de)) sorties.set(lien.de, []);
      sorties.get(lien.de).push(lien);
    }
    for (const id of etat.chaine) {
      if (entrants.has(id)) continue;
      const file = [id];
      while (file.length) {
        let courant = file.shift();
        const suite = el("span", { class: "planning-chaine__suite" }, boutonMaillon(courant));
        while (sorties.get(courant)?.length) {
          const liens = sorties.get(courant);
          const lien = liens.shift();
          if (liens.length) file.push(courant);
          if (lien.marge > 0) suite.append(el("span", {}, `marge de ${lien.marge} j`));
          if (lien.marge < 0) suite.append(el("span", { class: "texte-alerte" }, "commence trop tôt"));
          courant = lien.vers;
          suite.append("›", boutonMaillon(courant));
        }
        if (!sorties.has(courant) && c.fin) suite.append(`› fin le ${court(c.fin)}`);
        zone.append(suite);
      }
    }
  }
  if (c.plus_tard?.length) {
    zone.append(el("strong", {}, "Sans lien, fin plus tardive"));
    for (const t of c.plus_tard) zone.append(boutonMaillon(t.id ?? t));
  }
  return zone;
}

function legende() {
  return el(
    "div",
    { class: "planning-legende" },
    el("span", {}, el("span", { class: "planning-losange" }), "Jalon"),
    el("span", {}, el("span", { class: "planning-hachures" }), "Pause"),
    el("span", {}, el("span", { class: "planning-fleche" }), "Chemin critique"),
    el("span", {}, el("span", { class: "planning-legende__auj" }), "Aujourd’hui"),
    el("span", {}, iconeBoite("planning-boite planning-boite--a_temps"), "Réception prévue"),
    el("span", {}, el("span", { class: "planning-legende__conflit" }), "Commence trop tôt"),
  );
}

const SVG = "http://www.w3.org/2000/svg";

function iconeBoite(classe) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 12 12");
  svg.setAttribute("class", classe);
  svg.setAttribute("aria-hidden", "true");
  const chemin = document.createElementNS(SVG, "path");
  chemin.setAttribute("d", "M1.5 3.5 6 1l4.5 2.5v5L6 11 1.5 8.5z M1.5 3.5 6 6l4.5-2.5 M6 6v5");
  svg.append(chemin);
  return svg;
}

function chevron(ouvertOuNon) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 12 12");
  svg.setAttribute("aria-hidden", "true");
  const chemin = document.createElementNS(SVG, "path");
  chemin.setAttribute("d", ouvertOuNon ? "M2.5 4.5 6 8l3.5-3.5" : "M4.5 2.5 8 6l-3.5 3.5");
  svg.append(chemin);
  return svg;
}

function pastilles(ligne) {
  const t = ligne.noeud;
  if (!t || ligne.niveau < 2) return [];
  const liste = [];
  if (t.attend_pieces) liste.push(el("span", { class: "puce-planning puce-planning--pieces", title: `Pièces non reçues : ${t.pieces_manquantes.join(", ")}` }, "Pièces"));
  if (t.en_retard && !t.a_sous_taches) liste.push(el("span", { class: "puce-planning puce-planning--alerte", title: "Fin prévue dépassée, pas terminée" }, "En retard"));
  if (t.conflit) {
    const p = etat.index.taches.get(t.conflit.precedente_id);
    liste.push(el("span", { class: "puce-planning puce-planning--alerte", title: `Commence avant la fin de « ${p?.nom ?? t.conflit.precedente_id} » (${court(t.conflit.fin_precedente)}) : ${t.conflit.jours} j de chevauchement` }, "Trop tôt"));
  }
  return liste;
}

function celluleNom(ligne) {
  const span = el("span", { class: "planning-nom__texte" }, ligne.nom);
  const conteneur = el("span", { class: "planning-nom", title: ligne.nom }, span);
  // Nom coupé : il défile au survol, de la longueur qui dépasse.
  requestAnimationFrame(() => {
    const depasse = span.scrollWidth - conteneur.clientWidth;
    if (depasse > 2) {
      span.classList.add("planning-nom__texte--defile");
      span.style.setProperty("--defile", `${-depasse - 6}px`);
    }
  });
  return conteneur;
}

function ligneArbre(ligne) {
  const t = ligne.noeud;
  const responsable = t?.responsable_id ? etat.index.membres.get(t.responsable_id) : null;
  const classes = ["planning-ligne", `planning-ligne--${ligne.type}`];
  if (ligne.critique) classes.push("planning-ligne--critique");
  if (ligne.estompe) classes.push("planning-estompe");
  if (!ligne.critique && t && ligne.niveau >= 2 && (t.avancement ?? 0) >= 100) classes.push("planning-ligne--terminee");
  if (ligne.bande) classes.push("planning-ligne--bande");
  const div = el(
    "div",
    { class: classes.join(" ") },
    el(
      "span",
      { class: "planning-ligne__chevron" },
      ligne.aEnfants
        ? el("button", { type: "button", class: "bouton-icone bouton-icone--petit", "aria-label": `${ligne.ouvert ? "Replier" : "Déplier"} ${ligne.nom}`, "aria-expanded": ligne.ouvert ? "true" : "false", onclick: () => basculer(t.id, ligne.ouvert) }, chevron(ligne.ouvert))
        : null,
    ),
    el(t ? "button" : "span", {
      class: "planning-nom__bouton",
      type: t ? "button" : null,
      onclick: t ? () => ouvrirLigne(ligne) : null,
    },
      ligne.niveau === 0 ? el("span", { class: "planning-pastille" }) : null,
      ligne.critique ? el("span", { class: "planning-fleche", role: "img", "aria-label": "Chemin critique" }) : null,
      celluleNom(ligne),
      pastilles(ligne),
      el("span", { class: "planning-ligne__resp" }, responsable ? el("span", { class: `planning-initiales${responsable.id === etat.donnees.moi ? " planning-initiales--moi" : ""}`, title: responsable.nom, "aria-label": responsable.nom }, initiales(responsable.nom)) : null),
      el("span", { class: `planning-ligne__pct${t && (t.a_sous_taches || ligne.niveau < 2) ? " planning-ligne__pct--calcule" : ""}` }, t ? pct(t.avancement) : ""),
    ),
  );
  div.style.height = `${ligne.hauteur}px`;
  div.style.paddingLeft = `${8 + (ligne.niveau ?? 0) * 16}px`;
  if (ligne.niveau === 0) div.querySelector(".planning-pastille").style.background = ligne.couleur;
  return div;
}

function barre(s) {
  const t = s.e;
  const classes = ["planning-barre"];
  if (s.critique) classes.push("planning-barre--critique");
  else if (s.termine) classes.push("planning-barre--terminee");
  if (t.conflit) classes.push("planning-barre--conflit");
  if (s.trait) classes.push("planning-barre--trait");
  const enveloppe = el("button", {
    type: "button", class: classes.join(" "), title: s.titre, "aria-label": s.titre,
    onclick: () => t.synthese ? basculer(t.id, false) : ouvrirFicheTache(t.id, contexteFiche()),
  });
  Object.assign(enveloppe.style, { left: `${s.x}px`, width: `${s.w}px`, top: `${s.haut}px`, height: `${s.hauteur}px` });
  if (s.trait) {
    enveloppe.style.color = s.couleur;
    return enveloppe;
  }
  const piste = el("span", { class: "planning-barre__piste" });
  const fait = el("span", { class: "planning-barre__fait" });
  const texte = el("span", { class: "planning-barre__texte" }, t.attend_pieces ? iconeBoite("planning-boite planning-boite--pieces") : null, s.nom);
  // Même texte en clair sur la partie faite : lisible des deux côtés du remplissage.
  const texteClair = el("span", { class: "planning-barre__texte planning-barre__texte--clair", "aria-hidden": "true" }, t.attend_pieces ? iconeBoite("planning-boite planning-boite--pieces") : null, s.nom);
  texteClair.style.width = `${s.w}px`;
  fait.append(texteClair);
  piste.append(texte, fait);
  enveloppe.append(piste);
  piste.style.background = s.sousTache ? couleurCss("--couleur-neutre-fond") : `${s.couleur}30`;
  largeur(fait, s.fait);
  fait.style.background = s.sousTache ? `${s.couleur}aa` : s.couleur;
  // Nom coupé dans la barre : bulle du nom complet au survol, ancrée pour rester dans le Gantt.
  requestAnimationFrame(() => {
    if (texte.scrollWidth > texte.clientWidth + 1) {
      const bulle = el("span", { class: "planning-bulle" }, s.titre);
      if (s.x > etat.e.largeur - 260) bulle.classList.add("planning-bulle--droite");
      enveloppe.append(bulle);
    }
  });

  return enveloppe;
}

function ligneTemps(ligne) {
  const div = el("div", { class: `planning-temps__ligne${ligne.bande ? " planning-temps__ligne--bande" : ""}` });
  div.style.height = `${ligne.hauteur}px`;
  if (ligne.estompe) div.classList.add("planning-estompe");
  for (const { p, gauche, rang, max } of ligne.pauses ?? []) {
    const titre = `${p.nom}, du ${formatDate(p.debut)} au ${formatDate(p.fin)}`;
    const nom = el("span", { class: "planning-jalon__nom planning-pause__nom", title: titre }, p.nom);
    Object.assign(nom.style, { left: `${gauche}px`, top: `${7 + PAS_RANG_JALON * rang}px`, maxWidth: `${max}px` });
    div.append(nom);
  }
  ligne.segments.forEach((s) => div.append(barre(s)));
  for (const r of ligne.livraisons) {
    const x = etat.e.X(jr(r.date_prevue));
    if (x < 0 || x > etat.e.largeur) continue;
    const etats = { retard: "en retard, non reçue", apres_debut: "arrive après le début de la tâche", a_temps: "" };
    const marque = el("span", { class: "planning-reception", title: `${r.numero} (${r.fournisseur_nom ?? "sans fournisseur"}), réception prévue le ${formatDate(r.date_prevue)}${etats[r.etat] ? " : " + etats[r.etat] : ""}` }, iconeBoite(`planning-boite planning-boite--${r.etat}`));
    marque.style.left = `${x - 6}px`;
    div.append(marque);
  }
  for (const j of ligne.jalons) {
    const x = etat.e.X(jr(j.date));
    if (x < 0 || x > etat.e.largeur) continue;
    const losange = el("span", { class: "planning-losange planning-losange--gantt", title: `${j.nom}, ${formatDate(j.date)}${origine(j)}` });
    losange.style.left = `${x - 5}px`;
    losange.style.background = ligne.couleur;
    div.append(losange);
  }
  for (const p of ligne.places ?? []) {
    const titre = `${p.j.nom}, ${formatDate(p.j.date)}${origine(p.j)}`;
    const losange = el("span", { class: "planning-losange planning-losange--gantt", title: titre });
    losange.style.left = `${p.x - 5}px`;
    losange.style.top = `${9 + PAS_RANG_JALON * p.rang}px`;
    div.append(losange);
    if (p.max < 16) continue;
    const nom = el("span", { class: "planning-jalon__nom", title: titre }, p.j.nom);
    Object.assign(nom.style, { top: `${7 + PAS_RANG_JALON * p.rang}px`, maxWidth: `${p.max}px` });
    if (p.gauche) nom.style.right = `${etat.e.largeur - p.x + 9}px`;
    else nom.style.left = `${p.x + 9}px`;
    div.append(nom);
  }
  return div;
}

// Graduations de l'en-tête : semaines, ou mois coupés au bord de la vue.
function decoupage() {
  const { d0, n, X, clip, ppj } = etat.e;
  const liste = [];
  if (etat.zoom === "semaine") {
    for (let j = d0; j < d0 + n; j += 7) liste.push({ x: X(j), w: 7 * ppj, texte: `Sem. du ${court(versIso(j))}` });
    return liste;
  }
  const d = new Date(d0 * JOUR_MS);
  let a = d.getUTCFullYear();
  let m = d.getUTCMonth();
  for (;;) {
    const debut = Date.UTC(a, m, 1) / JOUR_MS;
    if (debut >= d0 + n) break;
    const c = clip(X(debut), X(Date.UTC(a, m + 1, 1) / JOUR_MS));
    if (c) liste.push({ ...c, texte: c.w < 28 ? "" : etat.zoom === "projet" || c.w < 90 ? MOIS_COURTS[m] : `${MOIS[m]} ${a}` });
    m += 1;
    if (m > 11) {
      m = 0;
      a += 1;
    }
  }
  return liste;
}

// Bulle d'un jalon ou d'une période posé par le dossier (PLA-04) : même dessin, origine dite.
function origine(element) {
  return element.du_dossier ? `\nPosé par le dossier « ${reglagesImposes() ?? etat.donnees.dossier_planning} »` : "";
}

function entete() {
  const bandes = el("div", { class: "planning-entete__bandes" });
  etat.donnees.periodes.forEach((p, i) => {
    const c = etat.e.clip(etat.e.X(jr(p.debut)), etat.e.X(jr(p.fin) + 1));
    if (!c) return;
    const b = el("div", { class: `planning-entete__periode${i % 2 ? "" : " planning-entete__periode--paire"}`, title: `${p.nom}, du ${formatDate(p.debut)} au ${formatDate(p.fin)}${origine(p)}` }, p.nom);
    Object.assign(b.style, { left: `${c.x}px`, width: `${c.w}px` });
    bandes.append(b);
  });
  const graduations = el("div", { class: "planning-entete__graduations" });
  for (const gr of decoupage()) {
    const g = el("div", { class: "planning-entete__graduation" }, gr.texte);
    Object.assign(g.style, { left: `${gr.x}px`, width: `${gr.w}px` });
    graduations.append(g);
  }
  const tempsEntete = el("div", { class: "planning-entete__temps" }, bandes, graduations);
  tempsEntete.style.width = `${etat.e.largeur}px`;
  tempsEntete.style.flex = "none";
  return el("div", { class: "planning-entete" }, el("div", { class: "planning-entete__arbre" }, el("span", { class: "planning-entete__nom" }, "Pôle, lot, tâche"), el("span", { class: "planning-ligne__resp", title: "Responsable" }, "Resp."), el("span", { class: "planning-ligne__pct" }, "Av.")), tempsEntete);
}

function fondTemps(pauses) {
  const fond = el("div", { class: "planning-temps__fond" });
  etat.donnees.periodes.forEach((p, i) => {
    const c = etat.e.clip(etat.e.X(jr(p.debut)), etat.e.X(jr(p.fin) + 1));
    if (!c) return;
    const b = el("div", { class: `planning-temps__periode${i % 2 ? "" : " planning-temps__periode--paire"}` });
    Object.assign(b.style, { left: `${c.x}px`, width: `${c.w}px` });
    fond.append(b);
  });
  for (const { x, w } of pauses) {
    const bande = el("div", { class: "planning-temps__periode planning-hachures" });
    Object.assign(bande.style, { left: `${x}px`, width: `${w}px` });
    fond.append(bande);
  }
  const x = etat.e.X(jr(etat.donnees.date_du_jour));
  if (x >= 0 && x <= etat.e.largeur) {
    const trait = el("div", { class: "planning-temps__aujourdhui" });
    trait.style.left = `${x}px`;
    fond.append(trait);
  }
  return fond;
}

function rendreGantt() {
  const zone = etat.zoneGantt;
  const largeur = Math.max(320, Math.floor(zone.clientWidth - LARGEUR_ARBRE - 2));
  etat.e = echelle(largeur);
  const lignes = construireLignes();
  const arbre = el("div", { class: "planning-arbre" }, lignes.map(ligneArbre));
  const pauses = lignes.find((l) => l.pauses)?.pauses ?? [];
  const liens = cheminActif() ? liensCritiques(lignes, etat.donnees.chemin_critique.liens, largeur) : null;
  const temps = el("div", { class: "planning-temps" }, fondTemps(pauses), liens, lignes.map(ligneTemps));
  temps.style.width = `${largeur}px`;
  glisserDansLeTemps(temps);
  const vide = !etat.donnees.poles.length
    ? el("p", { class: "texte-doux planning-vide" }, "Le planning est vide. ", aPermission("planning") ? el("button", { type: "button", class: "bouton bouton--discret", onclick: () => ouvrirOrganisation(contexteFiche()) }, "Organiser les pôles et les lots") : "Un administrateur ou la permission planning l’organise.")
    : !lignes.some((l) => l.noeud)
      ? el("p", { class: "texte-doux planning-vide" }, "Aucune tâche ne répond aux filtres.")
      : null;
  zone.replaceChildren(...[entete(), el("div", { class: "planning-corps" }, arbre, temps), vide].filter(Boolean));
}

// --- Déplacement dans le temps ----------------------------------------------------------------

// Glisser la souris sur le Gantt (hors d'une barre) ou faire défiler à l'horizontale décale
// la vue d'autant de jours ; « Aujourd'hui » la recentre. Le décalage n'est pas mémorisé.
function decaler(jours) {
  const arrondi = Math.round(jours);
  if (!arrondi) return 0;
  etat.decalage += arrondi;
  rendreGantt();
  etat.zoneOutils.replaceChildren(barreOutils());
  return arrondi;
}

function glisserDansLeTemps(temps) {
  temps.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest(".planning-barre, .planning-reception, .planning-losange")) return;
    e.preventDefault();
    let origine = e.clientX;
    let image = null;
    temps.classList.add("planning-temps--glisse");
    const bouger = (m) => {
      if (image) return;
      image = requestAnimationFrame(() => {
        image = null;
        const jours = decaler((origine - m.clientX) / etat.e.ppj);
        origine -= jours * etat.e.ppj;
      });
    };
    const lacher = () => {
      window.removeEventListener("pointermove", bouger);
      window.removeEventListener("pointerup", lacher);
      document.querySelector(".planning-temps")?.classList.remove("planning-temps--glisse");
    };
    window.addEventListener("pointermove", bouger);
    window.addEventListener("pointerup", lacher);
  });
  temps.addEventListener(
    "wheel",
    (e) => {
      const dx = e.shiftKey ? e.deltaY || e.deltaX : e.deltaX;
      if (!dx || (Math.abs(e.deltaX) < Math.abs(e.deltaY) && !e.shiftKey)) return;
      e.preventDefault();
      etat.molette = (etat.molette ?? 0) + dx / etat.e.ppj;
      const jours = decaler(etat.molette);
      etat.molette -= jours;
    },
    { passive: false },
  );
}

// --- État, navigation -------------------------------------------------------------------------

function contexteFiche() {
  const ctx = { donnees: etat.donnees, index: etat.index, recharger, saisieEnregistree: () => { etat.selection.modifiee = false; }, rangsBlocs: etat.rangsBlocs };
  if (etat.vue === "taches" && !telephone.matches) {
    ctx.choisir = (id) => {
      if (!quitterFiche(etat.selection)) return;
      const t = etat.index.taches.get(id);
      const parent = etat.index.parents.get(id);
      etat.selection = { lot: parent?.lot_id ?? t?.lot_id, tache: id };
      rendre();
    };
  }
  return ctx;
}

function ouvrirLigne(ligne) {
  if (ligne.niveau >= 2) ouvrirFicheTache(ligne.noeud.id, contexteFiche());
  else ouvrirElement(ligne.niveau === 0 ? "poles" : "lots", ligne.noeud, contexteFiche());
}

function basculer(id, etaitOuvert) {
  etat.bascule.set(id, !etaitOuvert);
  rendre();
}

function memoriser() {
  const f = etat.filtres;
  const personne = telephone.matches ? etat.personneMobile : f.personne;
  remplacerRoute("/planning", {
    vue: etat.vue, zoom: etat.zoom, periode: etat.periode, mode: etat.mode,
    pole: f.pole, personne, surveiller: f.surveiller ? 1 : "", sans_terminees: f.sansTerminees ? 1 : "",
  });
}

function changer(modifs) {
  if (!etat.mobile && etat.vue === "taches" && !quitterFiche(etat.selection)) return;
  // Un autre zoom ou une autre période repart de sa vue d'origine.
  if ("zoom" in modifs || "periode" in modifs) etat.decalage = 0;
  Object.assign(etat, modifs);
  memoriser();
  rendre();
}

function filtrer(modifs) {
  if (etat.vue === "taches" && !quitterFiche(etat.selection)) {
    // Refusé : les filtres reprennent leur valeur, la fiche reste en place.
    etat.conteneur.querySelector(".planning-filtres").replaceWith(barreFiltres());
    return;
  }
  Object.assign(etat.filtres, modifs);
  memoriser();
  rendre();
}

function rendre() {
  const page = etat.conteneur;
  const ctx = { ...contexteFiche(), jr, court, pct, bouton, choix, pastilles };
  etat.mobile = telephone.matches;
  if (etat.mobile) {
    const personne = etat.personneMobile === "tous" ? "" : etat.personneMobile || etat.donnees.moi || "";
    page.replaceChildren(...vueTelephone(ctx, personne, (valeur) => changer({ personneMobile: valeur || "tous" })));
    return;
  }
  const entete = titre();
  if (etat.vue === "taches") {
    page.replaceChildren(entete, barreFiltres(), vueLots(ctx, etat.selection, garde, etat.filtres.pole));
    return;
  }
  const haut = etat.zoneGantt.scrollTop;
  etat.zoneOutils.replaceChildren(barreOutils());
  page.replaceChildren(entete, etat.zoneOutils, barreFiltres(), ...(etat.critique ? [bandeauChemin()] : []), etat.zoneGantt);
  rendreGantt();
  etat.zoneGantt.scrollTop = haut;
}

async function recharger() {
  try {
    const donnees = await api.getPlanning();
    donnees.poles.forEach((p, rang) => (p.couleur = couleurPole(p, rang)));
    donnees.pauses = (donnees.pauses ?? []).sort((a, b) => a.debut.localeCompare(b.debut));
    etat.donnees = donnees;
    etat.chaine = new Set((donnees.chemin_critique?.taches ?? []).map((t) => t.id ?? t));
    if (!donnees.chemin_critique) etat.critique = false;
    etat.index = indexer(donnees);
    for (const t of etat.index.taches.values()) {
      if (t.critique) etat.chaine.add(t.id);
    }
    if (!donnees.periodes.some((p) => p.id === etat.periode)) {
      const courante = donnees.periodes.find((p) => p.debut <= donnees.date_du_jour && donnees.date_du_jour <= p.fin);
      etat.periode = (courante ?? donnees.periodes[0])?.id ?? "";
    }
    if (etat.zoom === "periode" && !donnees.periodes.length) etat.zoom = "projet";
    rendre();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

// --- Export en image ----------------------------------------------------------------------------

const choixExport = { format: "png", taille: "a4" };

function nomFichier(projet) {
  const base = (projet || "projet").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `planning-${base || "projet"}-${etat.donnees.date_du_jour}-${choixExport.taille}`;
}

function sousTitre() {
  const f = etat.filtres;
  const fin = versIso(etat.e.d0 + etat.e.n - 1);
  const periode = etat.zoom === "periode" ? etat.donnees.periodes.find((p) => p.id === etat.periode) : null;
  const zoom = periode ? `Période ${periode.nom}` : `Zoom ${ZOOMS.find(([c]) => c === etat.zoom)[1].toLowerCase()}`;
  const filtres = [
    f.pole ? `pôle ${etat.donnees.poles.find((p) => p.id === f.pole)?.nom ?? ""}` : "",
    f.personne ? `personne ${etat.index.membres.get(f.personne)?.nom ?? ""}` : "",
    f.surveiller ? "à surveiller" : "",
    f.sansTerminees ? "terminées masquées" : "",
  ].filter(Boolean);
  const av = etat.donnees.avancement?.avancement;
  return [
    `Au ${formatDate(etat.donnees.date_du_jour)}`,
    av === null || av === undefined ? "" : `avancement du projet ${pct(av)}`,
    `${zoom}, du ${formatDate(versIso(etat.e.d0))} au ${formatDate(fin)}`,
    MODES.find(([c]) => c === etat.mode)[1],
    filtres.length ? `Filtres : ${filtres.join(", ")}` : "",
  ].filter(Boolean).join(" · ");
}

// Redessine la vue affichée à la largeur de la taille choisie, sans toucher à l'écran.
async function exporter() {
  const ecran = etat.e;
  const { arbre, temps } = gabarit(choixExport.taille, ecran.largeur);
  try {
    etat.e = echelle(temps);
    const projet = [nomProjet(), nomEquipe()].filter(Boolean).join(" · ");
    const dessin = construireSvg({
      lignes: construireLignes(),
      liens: cheminActif() ? etat.donnees.chemin_critique.liens : [],
      e: etat.e,
      graduations: decoupage(),
      donnees: etat.donnees,
      index: etat.index,
      arbre,
      mm: TAILLES[choixExport.taille].mm,
      titre: projet ? `Planning · ${projet}` : "Planning",
      sousTitre: sousTitre(),
      jr,
      pct,
      initiales,
    });
    const nom = nomFichier(projet);
    await telecharger(dessin, choixExport.format, choixExport.taille, nom);
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
  } finally {
    etat.e = ecran;
  }
}

function menuExport() {
  const liste = el("div", { class: "menu-plus__liste planning-export" });
  const menu = el("details", { class: "menu-plus" }, el("summary", { class: "bouton bouton--discret", title: "Image de la vue affichée" }, "Exporter"), liste);
  const remplir = () => {
    liste.replaceChildren(
      el("span", { class: "texte-petit texte-doux" }, "Format"),
      el("div", { class: "segmente", role: "group", "aria-label": "Format" }, [["png", "PNG"], ["svg", "SVG"]].map(([code, texte]) => bouton(texte, choixExport.format === code, () => { choixExport.format = code; remplir(); }))),
      el("span", { class: "texte-petit texte-doux" }, "Taille"),
      el("div", { class: "segmente", role: "group", "aria-label": "Taille" }, Object.entries(TAILLES).map(([code, t]) => bouton(t.libelle, choixExport.taille === code, () => { choixExport.taille = code; remplir(); }))),
      el("span", { class: "texte-petit texte-doux" }, "La vue affichée : zoom, dépliage et filtres."),
      el("button", { type: "button", class: "bouton", onclick: async () => { menu.open = false; await exporter(); } }, "Télécharger"),
    );
  };
  remplir();
  return menu;
}

function titre() {
  const av = etat.donnees.avancement?.avancement;
  return el(
    "div",
    { class: "titre-page planning-titre" },
    el("div", { class: "planning-titre__gauche" }, el("h1", {}, "Planning"),
      el("div", { class: "segmente", role: "group", "aria-label": "Vue du planning" },
        bouton("Gantt", etat.vue === "gantt", () => changer({ vue: "gantt" })),
        bouton("Tâches", etat.vue === "taches", () => changer({ vue: "taches" }))),
      av == null ? null : el("span", { class: "texte-doux texte-petit planning-titre__avancement" }, `Avancement du projet ${pct(av)}`)),
    el(
      "div",
      { class: "planning-titre__actions" },
      etat.vue === "gantt" ? menuExport() : null,
      el("button", { type: "button", class: "bouton bouton--discret si-planning", onclick: () => ouvrirOrganisation(contexteFiche()) }, "Organiser"),
      el("button", { type: "button", class: "bouton bouton--discret si-planning", onclick: () => ouvrirElement("jalons", null, contexteFiche()) }, "Nouveau jalon"),
      el("button", { type: "button", class: "bouton si-planning", onclick: () => ouvrirNouvelleTache(contexteFiche()) }, "Nouvelle tâche"),
    ),
  );
}

let surRedimension = null;

export async function afficherPlanning(conteneur, parametres) {
  const blocs = await api.getBlocs();
  const tries = [...blocs].sort((a, b) => a.ordre - b.ordre || a.code.localeCompare(b.code));
  const page = el("div", { class: "planning-page" });
  conteneur.replaceChildren(page);
  etat = {
    conteneur: page,
    vue: parametres.get("vue") === "taches" ? "taches" : "gantt",
    selection: {},
    critique: false,
    personneMobile: parametres.get("personne") || "",
    zoom: parametres.get("zoom") || "periode",
    periode: parametres.get("periode") || "",
    mode: parametres.get("mode") || "lots",
    decalage: 0,
    bascule: new Map(),
    filtres: {
      pole: parametres.get("pole") || "",
      personne: parametres.get("personne") === "tous" ? "" : parametres.get("personne") || "",
      surveiller: parametres.get("surveiller") === "1",
      sansTerminees: parametres.get("sans_terminees") === "1",
    },
    rangsBlocs: new Map(tries.map((b, rang) => [b.code, rang])),
    zoneOutils: el("div"),
    zoneGantt: el("section", { class: "planning-gantt", "aria-label": "Gantt" }),
  };
  if (surRedimension) window.removeEventListener("resize", surRedimension);
  let minuterie = null;
  surRedimension = () => {
    clearTimeout(minuterie);
    minuterie = setTimeout(() => {
      if (!etat?.donnees || !etat.conteneur.isConnected || !location.hash.startsWith("#/planning")) return;
      if (etat.mobile !== telephone.matches) rendre();
      else if (!etat.mobile && etat.vue === "gantt") rendreGantt();
    }, 150);
  };
  window.addEventListener("resize", surRedimension);
  await recharger();
}
