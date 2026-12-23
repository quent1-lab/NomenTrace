// Onglet « Planning » des paramètres communs d'un dossier (PLA-04, PLA-05) : pauses, périodes et
// jalons posés par le dossier, recopiés dans chacun de ses projets en lecture seule. Chaque projet
// ajoute ensuite ses périodes et ses jalons ; une pause, elle, ne se pose qu'ici, après aperçu.

import { api } from "../api.js";
import { aujourdhui, formatDate } from "../format.js";
import { champTexte, ligneChamp } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { codeDossier } from "../session.js";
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

// --- Pauses : l'effet sur chaque projet est montré avant d'écrire ------------------------------

const JOUR_MS = 86400000;

function lendemain(iso) {
  return new Date(Date.parse(iso) + JOUR_MS).toISOString().slice(0, 10);
}

// Premier jour travaillé après une pause : une autre pause qui la suit ou la chevauche compte.
function reprise(fin, pauses) {
  let jour = lendemain(fin);
  for (let p; (p = pauses.find((x) => x.debut <= jour && jour <= x.fin)); ) jour = lendemain(p.fin);
  return jour;
}

function nbJours(debut, fin) {
  return Math.round((Date.parse(fin) - Date.parse(debut)) / JOUR_MS) + 1;
}

function plage(dates) {
  return `${formatDate(dates.debut)} › ${formatDate(dates.fin)}`;
}

function pluriel(n, mot) {
  return `${n} ${mot}${n > 1 ? "s" : ""}`;
}

function effetSurProjet(p) {
  if (!p.taches.length) {
    return el("section", { class: "effet-pause" }, el("h3", {}, p.nom), el("p", { class: "texte-doux" }, "Aucune tâche ne bouge."));
  }
  return el(
    "section",
    { class: "effet-pause" },
    el("h3", {}, p.nom),
    el("p", {}, `${pluriel(p.taches.length, "tâche")} sur ${p.nb_taches} ${p.taches.length > 1 ? "bougent" : "bouge"}. Fin du planning : `, el("strong", {}, `${formatDate(p.fin_avant)} › ${formatDate(p.fin_apres)}`)),
    p.jalons_depasses.map((j) =>
      el("p", { class: "texte-alerte" }, `Jalon « ${j.nom} » du ${formatDate(j.date)} dépassé par ${j.taches.map((t) => `« ${t} »`).join(", ")}.`),
    ),
    p.terminees_gardees ? el("p", { class: "texte-doux" }, `${pluriel(p.terminees_gardees, "tâche")} déjà terminée${p.terminees_gardees > 1 ? "s" : ""} : dates gardées.`) : null,
    el(
      "details",
      {},
      el("summary", { class: "bouton bouton--discret" }, "Voir les dates"),
      table(
        ["Tâche", "Aujourd'hui", "Avec ce changement"],
        p.taches.map((t) => el("tr", {}, el("td", {}, t.mere ? `${t.mere} › ${t.nom}` : t.nom), el("td", {}, plage(t.avant)), el("td", {}, plage(t.apres)))),
        "",
      ),
    ),
  );
}

// `demande` : corps de l'aperçu ; `appliquer` : l'écriture, faite seulement après accord.
async function montrerEffet({ titre, demande, bouton, appliquer, message, retour, rafraichir }) {
  let effet;
  try {
    effet = await api.apercuPause(codeDossier(), demande);
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
    return;
  }
  const confirmer = el("button", { type: "button", class: "bouton" }, bouton);
  confirmer.addEventListener("click", async () => {
    confirmer.disabled = true;
    if (!(await enregistrer(appliquer, rafraichir, message))) confirmer.disabled = false;
  });
  ouvrirPanneau(
    titre,
    el(
      "div",
      { class: "effet-pauses" },
      el("p", { class: "texte-doux" }, "Rien n'est encore écrit. Les jalons et les périodes ne bougent pas."),
      effet.hors_ligne.length ? el("p", { class: "texte-surveiller" }, `Projets hors ligne, non vérifiés : ${effet.hors_ligne.join(", ")}. Ils recevront le changement à leur retour.`) : null,
      effet.projets.length ? effet.projets.map(effetSurProjet) : el("p", { class: "texte-doux" }, "Le dossier n'a pas encore de projet."),
      el("div", { class: "actions-formulaire" }, el("button", { type: "button", class: "bouton bouton--discret", onclick: retour }, "Retour"), confirmer),
    ),
  );
}

function ouvrirPause(pause, pauses, rafraichir, saisie = pause) {
  const autres = pauses.filter((p) => p.id !== pause?.id);
  const debut = champDate("debut", saisie?.debut);
  const fin = champDate("fin", saisie?.fin);
  const texteReprise = el("p", { class: "texte-doux", role: "status" });
  const majReprise = () => {
    const valide = debut.value && fin.value && fin.value >= debut.value;
    texteReprise.textContent = valide ? `${pluriel(nbJours(debut.value, fin.value), "jour")} sans travail, reprise le ${formatDate(reprise(fin.value, autres))}.` : "Le travail reprend le lendemain du dernier jour.";
  };
  debut.addEventListener("input", majReprise);
  fin.addEventListener("input", majReprise);
  majReprise();
  const lire = () => ({ nom: formulaire.nom.value.trim(), debut: debut.value, fin: fin.value });
  const revenir = (valeurs) => () => ouvrirPause(pause, pauses, rafraichir, valeurs);
  const retirer = () =>
    montrerEffet({
      titre: `Retirer « ${pause.nom} »`,
      demande: { id: pause.id, retirer: true },
      bouton: "Retirer la pause",
      appliquer: () => api.archiverElementPlanning("pauses", pause.id),
      message: "Pause retirée de chaque projet.",
      retour: revenir(lire()),
      rafraichir,
    });
  const formulaire = el(
    "form",
    { class: "formulaire" },
    ligneChamp("Nom", champTexte("nom", saisie?.nom ?? "", { required: true, placeholder: "Vacances de Noël" }), { requis: true }),
    ligneChamp("Premier jour", debut, { requis: true }),
    ligneChamp("Dernier jour", fin, { requis: true }),
    texteReprise,
    el(
      "div",
      { class: "actions-formulaire" },
      pause ? el("button", { type: "button", class: "bouton bouton--discret bouton--danger", onclick: retirer }, "Retirer") : null,
      el("span", { class: "planning-fiche__espace" }),
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Voir l'effet"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const corps = lire();
    if (pause && corps.debut === pause.debut && corps.fin === pause.fin) {
      await enregistrer(() => api.patchElementPlanning("pauses", pause.id, { nom: corps.nom }), rafraichir);
      return;
    }
    await montrerEffet({
      titre: corps.nom,
      demande: { id: pause?.id ?? null, debut: corps.debut, fin: corps.fin },
      bouton: pause ? "Déplacer la pause" : "Poser la pause",
      appliquer: () => (pause ? api.patchElementPlanning("pauses", pause.id, corps) : api.createElementPlanning("pauses", corps)),
      message: pause ? "Pause déplacée dans chaque projet." : "Pause posée dans chaque projet.",
      retour: revenir(corps),
      rafraichir,
    });
  });
  ouvrirPanneau(pause ? pause.nom : "Nouvelle pause", formulaire);
}

// --- Périodes des projets en double de celles du dossier ----------------------------------------

function periodesDuProjet(p, choix) {
  if (!p.a_archiver.length) return null;
  return el(
    "section",
    { class: "effet-pause" },
    el("h3", {}, p.nom),
    p.a_archiver.map((d) => {
      const coche = el("input", { type: "checkbox", checked: true });
      choix.push({ coche, projet: p.projet, id: d.id });
      const raison = d.raison === "nom" ? "même nom" : "mêmes dates à un jour près";
      return el(
        "label",
        { class: "periode-double" },
        coche,
        el("span", {}, el("strong", {}, d.nom), ` ${plage(d)}`, el("br"), el("span", { class: "texte-doux" }, `remplacée par « ${d.remplacee_par.nom} » ${plage(d.remplacee_par)}, ${raison}`)),
      );
    }),
    p.gardees.length ? el("p", { class: "texte-doux" }, `Gardées : ${p.gardees.map((g) => g.nom).join(", ")}.`) : null,
  );
}

async function ouvrirPeriodesEnDouble(rafraichir) {
  let vue;
  try {
    vue = await api.getPeriodesEnDouble(codeDossier());
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
    return;
  }
  const choix = [];
  const projets = vue.projets.map((p) => periodesDuProjet(p, choix)).filter(Boolean);
  const horsLigne = vue.hors_ligne.length ? el("p", { class: "texte-surveiller" }, `Projets hors ligne, non vérifiés : ${vue.hors_ligne.join(", ")}.`) : null;
  const confirmer = el("button", { type: "button", class: "bouton" }, "Archiver les périodes cochées");
  const majBouton = () => {
    confirmer.disabled = !choix.some((c) => c.coche.checked);
  };
  for (const c of choix) c.coche.addEventListener("change", majBouton);
  confirmer.addEventListener("click", async () => {
    confirmer.disabled = true;
    const periodes = choix.filter((c) => c.coche.checked).map(({ projet, id }) => ({ projet, id }));
    let resultat;
    const fait = await enregistrer(async () => {
      resultat = await api.archiverPeriodesEnDouble(codeDossier(), periodes);
    }, rafraichir);
    if (!fait) return majBouton();
    const reste = resultat.ignorees.length ? ` ${resultat.ignorees.length} non archivée(s) : modifiée entre-temps ou projet hors ligne.` : "";
    return afficherInformation(`${pluriel(resultat.archivees.length, "période")} archivée${resultat.archivees.length > 1 ? "s" : ""}.${reste}`);
  });
  ouvrirPanneau(
    "Remplacer les périodes des projets",
    el(
      "div",
      { class: "effet-pauses" },
      projets.length
        ? el("p", { class: "texte-doux" }, "Ces périodes font double emploi avec celles du dossier. Elles sont archivées, pas supprimées : chaque projet peut les remettre en service. Les autres ne sont pas touchées.")
        : el("p", {}, "Aucune période de projet ne fait double emploi avec celles du dossier."),
      horsLigne,
      projets,
      projets.length ? el("div", { class: "actions-formulaire" }, el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"), confirmer) : null,
    ),
  );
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
    ...(archives.pauses ?? []).map((p) => ["pauses", p, `pause, ${plage(p)}`]),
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

// Toute la ligne s'ouvre au clic ; au clavier, par le bouton du nom, qui la recouvre.
function ligneOuvrable(ouvrir, nom, cellules) {
  return el("tr", { class: "ligne-ouvrable" }, el("td", {}, el("button", { type: "button", class: "ligne-ouvrable__bouton", onclick: ouvrir }, nom)), cellules.map((c) => el("td", {}, c)));
}

export async function afficherOngletPlanning(cible) {
  const rafraichir = () => afficherOngletPlanning(cible);
  const planning = await api.getPlanning();
  const pauses = planning.pauses.map((p) =>
    ligneOuvrable(() => ouvrirPause(p, planning.pauses, rafraichir), p.nom, [formatDate(p.debut), formatDate(p.fin), pluriel(nbJours(p.debut, p.fin), "jour"), formatDate(reprise(p.fin, planning.pauses))]),
  );
  const periodes = planning.periodes.map((p) => ligneOuvrable(() => ouvrirPeriode(p, rafraichir), p.nom, [formatDate(p.debut), formatDate(p.fin)]));
  const jalons = planning.jalons.map((j) => ligneOuvrable(() => ouvrirJalon(j, rafraichir), j.nom, [formatDate(j.date), etatInstantane(j)]));
  cible.replaceChildren(
    el("p", { class: "texte-doux" }, "Pauses, périodes et jalons communs à tous les projets du dossier : chaque projet les voit dans son planning sans pouvoir les modifier. Il ajoute ses propres périodes et jalons ; les pauses ne se posent qu'ici."),
    el(
      "section",
      { class: "panneau" },
      el("div", { class: "planning-fiche__titre" }, el("h2", {}, "Pauses"), el("button", { type: "button", class: "bouton", onclick: () => ouvrirPause(null, planning.pauses, rafraichir) }, "Nouvelle pause")),
      table(["Nom", "Premier jour", "Dernier jour", "Durée", "Reprise"], pauses, "Aucune pause. Pendant une pause (vacances, fermeture), le travail s'arrête et tout ce qui suit est repoussé d'autant."),
    ),
    el(
      "section",
      { class: "panneau" },
      el("div", { class: "planning-fiche__titre" }, el("h2", {}, "Périodes"), el("div", { class: "actions" }, planning.periodes.length ? el("button", { type: "button", class: "bouton bouton--discret", onclick: () => ouvrirPeriodesEnDouble(rafraichir) }, "Remplacer les périodes des projets") : null, el("button", { type: "button", class: "bouton", onclick: () => ouvrirPeriode(null, rafraichir) }, "Nouvelle période"))),
      table(["Nom", "Début", "Fin"], periodes, "Aucune période posée par le dossier."),
    ),
    el(
      "section",
      { class: "panneau" },
      el("div", { class: "planning-fiche__titre" }, el("h2", {}, "Jalons"), el("button", { type: "button", class: "bouton", onclick: () => ouvrirJalon(null, rafraichir) }, "Nouveau jalon")),
      table(["Nom", "Date", "Instantané dans chaque projet"], jalons, "Aucun jalon posé par le dossier. La fin du projet, par exemple, est un jalon."),
    ),
  );
  const archives = await sectionArchives(rafraichir);
  if (archives) cible.append(archives);
}
