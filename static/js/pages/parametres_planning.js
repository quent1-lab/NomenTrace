// Onglet « Planning » des paramètres communs d'un dossier (PLA-04) : périodes et jalons posés
// par le dossier, recopiés dans chacun de ses projets en lecture seule. Chaque projet ajoute
// ensuite les siens depuis son propre planning.

import { api } from "../api.js";
import { aujourdhui, formatDate } from "../format.js";
import { champTexte, ligneChamp } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { afficherErreur, afficherInformation, el, masquerErreur } from "../ui.js";

function champDate(nom, valeur) {
  return el("input", { class: "champ", type: "date", name: nom, value: valeur ?? "", required: true });
}

function table(entetes, lignes, vide) {
  if (!lignes.length) return el("p", { class: "texte-doux" }, vide);
  return el(
    "div",
    { class: "table-cadre" },
    el(
      "table",
      { class: "table table--dense table--parametres" },
      el("thead", {}, el("tr", {}, entetes.map((texte) => el("th", {}, texte)))),
      el("tbody", {}, lignes),
    ),
  );
}

function etatInstantane(jalon) {
  if (!jalon.instantane) return el("span", { class: "texte-doux" }, "Non");
  if (jalon.date > aujourdhui()) return el("span", { class: "avancement avancement--hors-achat" }, `Prévu le ${formatDate(jalon.date)}`);
  return el("span", { class: "avancement avancement--recu" }, `Pris le ${formatDate(jalon.date)}`);
}

async function enregistrer(action, rafraichir, message) {
  try {
    await action();
    masquerErreur();
    fermerPanneau({ silencieux: true });
    if (message) afficherInformation(message);
    await rafraichir();
    return true;
  } catch (erreur) {
    afficherErreur(erreur);
    return false;
  }
}

function boutons(element, chemin, rafraichir) {
  const archiver = async () => {
    if (!window.confirm(`Archiver « ${element.nom} » ? Il disparaît du planning de chaque projet du dossier.`)) return;
    await enregistrer(() => api.archiverElementPlanning(chemin, element.id), rafraichir, "Archivé dans chaque projet.");
  };
  return el(
    "div",
    { class: "actions-formulaire" },
    element ? el("button", { type: "button", class: "bouton bouton--discret bouton--danger", onclick: archiver }, "Archiver") : null,
    el("span", { class: "planning-fiche__espace" }),
    el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
    el("button", { type: "submit", class: "bouton" }, element ? "Enregistrer" : "Créer"),
  );
}

function ouvrirPeriode(periode, rafraichir) {
  const formulaire = el(
    "form",
    { class: "formulaire" },
    ligneChamp("Nom", champTexte("nom", periode?.nom ?? "", { required: true }), { requis: true }),
    ligneChamp("Début", champDate("debut", periode?.debut), { requis: true }),
    ligneChamp("Fin", champDate("fin", periode?.fin), { requis: true }),
  );
  formulaire.append(periode ? boutons(periode, "periodes", rafraichir) : boutons(null, "periodes", rafraichir));
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const corps = { nom: formulaire.nom.value.trim(), debut: formulaire.debut.value, fin: formulaire.fin.value };
    const action = periode ? () => api.patchElementPlanning("periodes", periode.id, corps) : () => api.createElementPlanning("periodes", corps);
    await enregistrer(action, rafraichir, periode ? null : "Période créée dans chaque projet.");
  });
  ouvrirPanneau(periode ? periode.nom : "Nouvelle période", formulaire);
}

function ouvrirJalon(jalon, rafraichir) {
  const passe = jalon && jalon.date <= aujourdhui();
  const date = champDate("date", jalon?.date);
  const coche = el("input", { type: "checkbox", name: "instantane", checked: Boolean(jalon?.instantane) });
  const aide = el("span", { class: "texte-doux texte-petit" });
  const majAide = () => {
    aide.textContent = date.value && date.value <= aujourdhui()
      ? "Pour une date à venir seulement : chaque projet prend son instantané le même jour."
      : "Chaque projet du dossier enregistrera son état ce jour-là, pour le revoir et le comparer plus tard.";
  };
  date.addEventListener("input", majAide);
  majAide();
  const formulaire = el(
    "form",
    { class: "formulaire" },
    ligneChamp("Nom", champTexte("nom", jalon?.nom ?? "", { required: true }), { requis: true }),
    ligneChamp("Date", date, { requis: true }),
    el("label", { class: "jalons-nouveau__case" }, coche, el("span", {}, "Prendre un instantané de chaque projet à cette date", el("br"), aide)),
  );
  if (passe) coche.disabled = true;
  formulaire.append(boutons(jalon, "jalons", rafraichir));
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const corps = { nom: formulaire.nom.value.trim(), date: date.value };
    const action = async () => {
      // Case décochée d'abord, date ensuite, case cochée en dernier : la date à venir est
      // contrôlée avant que l'instantané ne soit prévu.
      if (jalon && jalon.instantane && !coche.checked) await api.annulerInstantane(jalon.id);
      const resultat = jalon ? await api.patchElementPlanning("jalons", jalon.id, corps) : await api.createElementPlanning("jalons", corps);
      if (coche.checked && !resultat.instantane) await api.demanderInstantane(resultat.id);
    };
    await enregistrer(action, rafraichir, jalon ? null : "Jalon créé dans chaque projet.");
  });
  ouvrirPanneau(jalon ? jalon.nom : "Nouveau jalon", formulaire);
}

async function sectionArchives(rafraichir) {
  const archives = await api.getArchivesPlanning();
  const lignes = [
    ...(archives.periodes ?? []).map((p) => ["periodes", p, `${formatDate(p.debut)} › ${formatDate(p.fin)}`]),
    ...(archives.jalons ?? []).map((j) => ["jalons", j, formatDate(j.date)]),
  ];
  if (!lignes.length) return null;
  return el(
    "section",
    { class: "panneau" },
    el("h2", {}, "Archivés"),
    el(
      "ul",
      { class: "planning-organisation__liste planning-archives__liste" },
      lignes.map(([chemin, ligne, detail]) =>
        el(
          "li",
          { class: "planning-archives__ligne" },
          el("span", { class: "planning-archives__nom" }, ligne.nom, el("span", { class: "texte-doux texte-petit" }, ` ${detail}`)),
          el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => enregistrer(() => api.desarchiverElementPlanning(chemin, ligne.id), rafraichir, `« ${ligne.nom} » désarchivé.`) }, "Désarchiver"),
        ),
      ),
    ),
  );
}

export async function afficherOngletPlanning(cible) {
  const rafraichir = () => afficherOngletPlanning(cible);
  const planning = await api.getPlanning();
  const periodes = planning.periodes.map((p) =>
    el(
      "tr",
      {},
      el("td", { class: "identifiant" }, p.id),
      el("td", {}, el("button", { type: "button", class: "bouton-lien", onclick: () => ouvrirPeriode(p, rafraichir) }, p.nom)),
      el("td", {}, formatDate(p.debut)),
      el("td", {}, formatDate(p.fin)),
    ),
  );
  const jalons = planning.jalons.map((j) =>
    el(
      "tr",
      {},
      el("td", { class: "identifiant" }, j.id),
      el("td", {}, el("button", { type: "button", class: "bouton-lien", onclick: () => ouvrirJalon(j, rafraichir) }, j.nom)),
      el("td", {}, formatDate(j.date)),
      el("td", {}, etatInstantane(j)),
    ),
  );
  cible.replaceChildren(
    el("p", { class: "texte-doux" }, "Périodes et jalons communs à tous les projets du dossier : chaque projet les voit dans son planning sans pouvoir les modifier, et ajoute les siens."),
    el(
      "section",
      { class: "panneau" },
      el("div", { class: "planning-fiche__titre" }, el("h2", {}, "Périodes"), el("button", { type: "button", class: "bouton bouton--petit", onclick: () => ouvrirPeriode(null, rafraichir) }, "+ Période")),
      table(["Code", "Nom", "Début", "Fin"], periodes, "Aucune période posée par le dossier."),
    ),
    el(
      "section",
      { class: "panneau" },
      el("div", { class: "planning-fiche__titre" }, el("h2", {}, "Jalons"), el("button", { type: "button", class: "bouton bouton--petit", onclick: () => ouvrirJalon(null, rafraichir) }, "+ Jalon")),
      table(["Code", "Nom", "Date", "Instantané dans chaque projet"], jalons, "Aucun jalon posé par le dossier. La fin du projet, par exemple, est un jalon."),
    ),
  );
  const archives = await sectionArchives(rafraichir);
  if (archives) cible.append(archives);
}
