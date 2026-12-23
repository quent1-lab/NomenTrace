// Fiche d'une tâche du planning et formulaires d'organisation (pôles, lots, périodes, jalons,
// membres), dans le panneau latéral. Une tâche à sous-tâches a ses dates et son avancement
// calculés : ils ne se saisissent pas. Sans la permission planning, le responsable ou un
// intervenant règle seulement dates, avancement et intervenants (le serveur fait foi).

import { api } from "../api.js";
import { formatDate } from "../format.js";
import { champChoix, champTexte, ligneChamp } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { cadenas } from "./ensembles_commun.js";
import { aPermission, peutEcrire } from "../session.js";
import { afficherErreur, afficherInformation, el, masquerErreur } from "../ui.js";

const CHAMPS_DU_RESPONSABLE = new Set(["debut", "fin", "avancement", "intervenants"]);

function pct(valeur) {
  return valeur === null || valeur === undefined ? "" : `${Math.round(valeur)} %`;
}

function champDate(nom, valeur, attributs = {}) {
  return el("input", { class: "champ", type: "date", name: nom, value: valeur ?? "", ...attributs });
}

function lots(ctx) {
  return ctx.donnees.poles.flatMap((p) => p.lots.map((l) => [l.id, `${p.nom} › ${l.nom}`]));
}

export function initiales(nom) {
  return (nom ?? "").replace(/\./g, "").split(/\s+/).filter(Boolean).map((m) => m[0]).join("").slice(0, 3).toUpperCase();
}

export function concerne(tache, moi) {
  return Boolean(moi && [tache.responsable_id, ...tache.intervenants].includes(moi));
}

async function executer(action, ctx, message = null, alerte = null) {
  try {
    await action();
    masquerErreur();
    if (message) afficherInformation(message);
    await ctx.recharger();
    return true;
  } catch (erreur) {
    if (alerte) {
      alerte.replaceChildren(erreur.message);
      alerte.scrollIntoView({ block: "nearest" });
    } else afficherErreur(erreur);
    return false;
  }
}

// La liste de membres n'apparaît qu'en réponse à une recherche.
function equipe(ctx, tache, ecrit) {
  let responsable = tache.responsable_id ?? null;
  const autres = new Set(tache.intervenants ?? []);
  const element = el("div", { class: "planning-equipe" });
  const normaliser = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  function champ(libelle, unique, actif) {
    const zone = el("div", { class: "planning-puces" });
    const resultats = el("div", { class: "planning-resultats" });
    const recherche = el("input", {
      type: "search", class: "champ", placeholder: "Nom ou initiales",
      "aria-label": unique ? "Chercher un responsable" : "Ajouter un intervenant",
      oninput: chercher,
      onkeydown: (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          resultats.querySelector("button")?.click();
        }
      },
    });
    function chercher() {
      const mot = normaliser(recherche.value.trim());
      resultats.replaceChildren();
      if (!mot) return;
      const trouves = ctx.donnees.membres.filter((m) => m.id !== responsable && !autres.has(m.id)
        && normaliser(`${m.nom} ${initiales(m.nom)} ${m.id}`).includes(mot));
      for (const m of trouves) {
        resultats.append(el("button", {
          type: "button", class: "bouton bouton--discret",
          onclick: () => {
            if (unique) responsable = m.id;
            else autres.add(m.id);
            recherche.value = "";
            dessiner();
            recherche.focus();
          },
        }, `${m.nom} · ${m.id}`));
      }
      if (!trouves.length) resultats.append(el("span", { class: "texte-doux" }, "Aucun résultat."));
    }
    function remplir(ids) {
      zone.replaceChildren();
      for (const id of ids) {
        const nom = ctx.index.membres.get(id)?.nom ?? id;
        const retirer = actif ? el("button", {
          type: "button", class: "planning-puce__retirer", "aria-label": `Retirer ${nom}`,
          onclick: () => {
            if (unique) responsable = null;
            else autres.delete(id);
            dessiner();
            recherche.focus();
          },
        }, "×") : null;
        zone.append(el("span", { class: "planning-puce" }, nom, retirer));
      }
      if (!ids.length) zone.append(el("span", { class: "texte-doux" }, unique ? "Sans responsable" : "Aucun intervenant"));
      chercher();
    }
    element.append(el("div", { class: "ligne-champ" }, el("span", { class: "ligne-champ__libelle" }, libelle),
      zone, actif ? recherche : null, resultats));
    return remplir;
  }
  const principal = champ("Responsable", true, ecrit("responsable_id"));
  const intervenants = champ("Intervenants", false, ecrit("intervenants"));
  function dessiner() {
    principal(responsable ? [responsable] : []);
    intervenants([...autres]);
  }
  dessiner();
  return { element, responsable: () => responsable, intervenants: () => [...autres] };
}

// Liste éditable : puces retirables et une liste de choix pour ajouter.
function listeEditable(options, valeurs, actif, videTexte) {
  const etatListe = [...valeurs];
  const zone = el("div", { class: "planning-puces" });
  const libelles = new Map(options);
  const choix = el("select", { class: "champ champ--compact", disabled: !actif, "aria-label": "Ajouter" });
  function dessiner() {
    zone.replaceChildren(
      ...(etatListe.length
        ? etatListe.map((v) =>
            el("span", { class: "planning-puce" }, libelles.get(v) ?? v, actif ? el("button", { type: "button", class: "planning-puce__retirer", "aria-label": `Retirer ${libelles.get(v) ?? v}`, onclick: () => { etatListe.splice(etatListe.indexOf(v), 1); dessiner(); } }, "×") : null),
          )
        : [el("span", { class: "texte-doux texte-petit" }, videTexte)]),
    );
    choix.replaceChildren(el("option", { value: "" }, "Ajouter…"), ...options.filter(([v]) => !etatListe.includes(v)).map(([v, t]) => el("option", { value: v }, t)));
  }
  choix.addEventListener("change", () => {
    if (choix.value) etatListe.push(choix.value);
    dessiner();
  });
  dessiner();
  return { element: el("div", { class: "planning-liste" }, zone, actif ? choix : null), valeurs: () => [...etatListe] };
}

// --- Fiche d'une tâche ------------------------------------------------------------------------

function chemin(ctx, tache) {
  const parent = ctx.index.parents.get(tache.id);
  for (const pole of ctx.donnees.poles) {
    const lot = pole.lots.find((l) => l.id === (parent?.lot_id ?? tache.lot_id));
    if (lot) {
      return [pole.nom, lot.nom, parent?.nom].filter(Boolean).join(" › ");
    }
  }
  return "";
}

function puces(calcul, ctx) {
  const liste = [];
  if (calcul.avancement >= 100) liste.push(el("span", { class: "puce-fiche puce-fiche--conforme" }, "Terminée"));
  else if (calcul.avancement > 0) liste.push(el("span", { class: "puce-fiche puce-fiche--actions" }, "En cours"));
  if (calcul.en_retard) liste.push(el("span", { class: "puce-fiche puce-fiche--alerte" }, "En retard"));
  if (calcul.attend_pieces) liste.push(el("span", { class: "puce-fiche puce-fiche--actions" }, `${calcul.pieces_manquantes.length} pièce(s) non reçue(s)`));
  if (calcul.conflit) {
    const p = ctx.index.taches.get(calcul.conflit.precedente_id);
    liste.push(el("span", { class: "puce-fiche puce-fiche--alerte" }, `Commence ${calcul.conflit.jours} j avant la fin de « ${p?.nom ?? calcul.conflit.precedente_id} »`));
  }
  return liste.length ? el("div", { class: "planning-fiche__puces" }, liste) : null;
}

function suivantesEnConflit(ctx, identifiant) {
  return [...ctx.index.taches.values()].filter((t) => t.conflit?.precedente_id === identifiant);
}

async function decaler(identifiant, ctx) {
  let apercu;
  try {
    apercu = await api.getDecalage(identifiant);
  } catch (erreur) {
    afficherErreur(erreur);
    return;
  }
  if (!apercu.length) {
    afficherInformation("Aucune tâche suivante à décaler.");
    return;
  }
  const texte = apercu.map((d) => `${d.nom} : +${d.jours} j, du ${formatDate(d.debut)} au ${formatDate(d.fin)}`).join("\n");
  if (!window.confirm(`Décaler ${apercu.length} tâche(s) ?\n\n${texte}`)) return;
  if (await executer(() => api.appliquerDecalage(identifiant), ctx, `${apercu.length} tâche(s) décalée(s).`) && !ctx.choisir) ouvrirFicheTache(identifiant, ctx);
}

function sectionSousTaches(ctx, tache, calcul) {
  if (tache.parent_id) return null;
  const sous = calcul.sous_taches ?? [];
  return el(
    "section",
    { class: "planning-fiche__section" },
    el("div", { class: "planning-fiche__titre" }, el("h3", {}, "Sous-tâches"),
      el("button", { type: "button", class: "bouton bouton--discret si-planning", onclick: () => ouvrirNouvelleTache(ctx, { parent: tache }) }, "Ajouter une sous-tâche")),
    sous.length ? sous.map((s) => el("button", {
      type: "button", class: "bouton bouton--discret planning-sous-tache",
      onclick: () => ctx.choisir ? ctx.choisir(s.id) : ouvrirFicheTache(s.id, ctx),
    }, el("strong", {}, s.nom), ctx.index.membres.get(s.responsable_id)?.nom,
    el("span", {}, `${formatDate(s.debut)} › ${formatDate(s.fin)} · ${pct(s.avancement)}`)))
      : el("p", { class: "texte-doux texte-petit" }, "Aucune sous-tâche."),
  );
}

const CHAMPS_JOURNAL = {
  creation: "Création",
  nom: "Nom",
  debut: "Début",
  fin: "Fin",
  avancement: "Avancement",
  responsable_id: "Responsable",
  intervenants: "Intervenants",
  precedentes: "Commence après",
  pieces: "Pièces attendues",
  lot_id: "Lot",
  archive: "Archivage",
};

// Remplace les identifiants du planning (TAC-0001, MEM-003, LOT-001) par leur nom.
function lisible(valeur, ctx) {
  if (valeur === null || valeur === undefined || valeur === "") return "∅";
  const noms = new Map([
    ...[...ctx.index.taches.values()].map((t) => [t.id, t.nom]),
    ...ctx.donnees.membres.map((m) => [m.id, m.nom]),
    ...ctx.donnees.poles.flatMap((p) => p.lots.map((l) => [l.id, l.nom])),
  ]);
  return String(valeur).replace(/\b(TAC|MEM|LOT)-\d+\b/g, (id) => noms.get(id) ?? id).replace(/^(\d{4}-\d{2}-\d{2})$/, (d) => formatDate(d));
}

async function sectionHistorique(identifiant, ctx) {
  const section = el("section", { class: "planning-fiche__section" }, el("h3", {}, "Historique"));
  try {
    const lignes = (await api.getJournalPlanning("tache", identifiant)).slice(0, 12);
    section.append(
      lignes.length
        ? el("ul", { class: "planning-historique" }, lignes.map((j) => el("li", {}, `${formatDate(j.horodatage.slice(0, 10))} ${j.horodatage.slice(11, 16)}, ${j.utilisateur ?? "?"} : ${CHAMPS_JOURNAL[j.champ] ?? j.champ}${j.champ === "creation" ? "" : ` ${lisible(j.ancienne_valeur, ctx)} › ${lisible(j.nouvelle_valeur, ctx)}`}`)))
        : el("p", { class: "texte-doux texte-petit" }, "Aucune modification."),
    );
  } catch (erreur) {
    section.append(el("p", { class: "texte-alerte texte-petit" }, erreur.message));
  }
  return section;
}

function report(tache, pauses) {
  const { debut_saisi: debut, fin_saisie: fin } = tache;
  if (!debut || !fin || (debut === tache.debut && fin === tache.fin)) return null;
  // Toutes les pauses antérieures à la fin réelle contribuent, même avant le début.
  const noms = (pauses ?? []).filter((p) => p.debut <= tache.fin).map((p) => p.nom);
  return el("p", { class: "texte-doux" }, `Prévue du ${formatDate(debut)} au ${formatDate(fin)}, repoussée par ${noms.join(", ") || "les pauses du dossier"}.`);
}

function texteMarge(jours) {
  if (jours > 0) return `Peut glisser de ${jours} j sans repousser la fin de la chaîne.`;
  if (jours === 0) return "Aucune marge : tout retard repousse la fin de la chaîne.";
  return `Il manque ${-jours} j pour que la suite tienne ses dates.`;
}

export async function ouvrirFicheTache(identifiant, ctx, zone = null) {
  let tache;
  let composants;
  let ensembles;
  try {
    [tache, composants, ensembles] = await Promise.all([api.getTache(identifiant), api.getComposants({ tri: "id" }), api.getEnsembles()]);
  } catch (erreur) {
    if (zone) zone.replaceChildren(el("p", { class: "texte-alerte", role: "alert" }, erreur.message));
    else afficherErreur(erreur);
    return;
  }
  if (zone && !zone.isConnected) return;
  const calcul = ctx.index.taches.get(identifiant) ?? { ...tache, sous_taches: [] };
  const planning = aPermission("planning");
  const assigne = concerne(tache, ctx.donnees.moi);
  const ecrit = (champ) => peutEcrire() && (planning || (assigne && CHAMPS_DU_RESPONSABLE.has(champ)));
  const calcule = calcul.a_sous_taches;
  const actif = (champ) => (ecrit(champ) ? {} : { disabled: true });

  const personnes = equipe(ctx, tache, ecrit);
  const alerte = el("div", { class: "texte-alerte", role: "alert" });
  const autres = [...ctx.index.taches.values()].filter((t) => t.id !== identifiant && t.parent_id !== identifiant && t.id !== tache.parent_id).map((t) => [t.id, t.nom]);
  const precedentes = listeEditable(autres, tache.precedentes, ecrit("precedentes"), "Aucune");
  const optionsPieces = [...ensembles.map((e) => [`E:${e.code}`, `Ensemble ${e.code} · ${e.nom}`]), ...composants.map((c) => [`C:${c.id}`, `${c.id} · ${c.designation}`])];
  const pieces = listeEditable(optionsPieces, [...tache.pieces.ensembles.map((e) => `E:${e}`), ...tache.pieces.composants.map((c) => `C:${c}`)], ecrit("pieces"), "Aucune");

  const formulaire = el(
    "form",
    { class: "formulaire planning-fiche" },
    el("p", { class: "texte-doux texte-petit" }, chemin(ctx, tache)),
    puces(calcul, ctx),
    ligneChamp("Nom", champTexte("nom", tache.nom, { required: true, ...actif("nom") }), { requis: true }),
    el(
      "div",
      { class: "planning-fiche__grille" },
      ligneChamp("Début", calcule ? el("span", { class: "planning-fiche__calcule" }, formatDate(calcul.debut)) : champDate("debut", tache.debut, actif("debut"))),
      ligneChamp("Fin", calcule ? el("span", { class: "planning-fiche__calcule" }, formatDate(calcul.fin)) : champDate("fin", tache.fin, actif("fin"))),
    ),
    calcule ? null : report(tache, ctx.donnees.pauses),
    calcul.marge_jours == null ? null : el("p", { class: calcul.marge_jours < 0 ? "texte-alerte" : "" }, texteMarge(calcul.marge_jours)),
    calcule
      ? el("div", { class: "planning-fiche__avancement" }, el("strong", {}, pct(calcul.avancement)), el("span", { class: "texte-doux texte-petit" }, "Calculé sur les sous-tâches, au prorata de leur durée."))
      : ligneChamp("Avancement (%)", el("input", { class: "champ champ--nombre", type: "number", name: "avancement", min: "0", max: "100", step: "5", value: String(tache.avancement), ...actif("avancement") })),
    personnes.element,
    ligneChamp("Commence après", precedentes.element),
    ligneChamp("Pièces attendues", pieces.element, { aide: "Un ensemble compte ses composants et ceux de ses sous-ensembles." }),
  );
  function fermer() {
    if (!zone) fermerPanneau();
  }

  const conflits = suivantesEnConflit(ctx, identifiant);
  const enchainement = conflits.length
    ? el(
        "div",
        { class: "planning-fiche__conflit" },
        el("span", {}, `${conflits.map((t) => t.nom).join(", ")} commence(nt) avant la fin de cette tâche.`),
        el("button", { type: "button", class: "bouton bouton--petit bouton--danger si-planning", onclick: () => decaler(identifiant, ctx) }, "Décaler les suivantes"),
      )
    : null;

  async function enregistrer(e) {
    e.preventDefault();
    const f = formulaire.elements;
    const modifs = {};
    const lire = (nom) => f.namedItem(nom);
    if (ecrit("nom") && lire("nom").value.trim() !== tache.nom) modifs.nom = lire("nom").value.trim();
    if (!calcule) {
      for (const champ of ["debut", "fin"]) if (ecrit(champ) && lire(champ).value !== tache[champ]) modifs[champ] = lire(champ).value;
      if ("debut" in modifs || "fin" in modifs) {
        modifs.debut_lu = tache.debut;
        modifs.fin_lue = tache.fin;
      }
      if (ecrit("avancement") && Number(lire("avancement").value) !== tache.avancement) modifs.avancement = Number(lire("avancement").value);
    }
    if (ecrit("responsable_id") && personnes.responsable() !== tache.responsable_id) modifs.responsable_id = personnes.responsable();
    const intervenants = personnes.intervenants();
    if (ecrit("intervenants") && intervenants.sort().join() !== [...tache.intervenants].sort().join()) modifs.intervenants = intervenants;
    if (ecrit("precedentes") && precedentes.valeurs().sort().join() !== [...tache.precedentes].sort().join()) modifs.precedentes = precedentes.valeurs();
    const choisies = pieces.valeurs();
    const nouvelles = { composants: choisies.filter((v) => v.startsWith("C:")).map((v) => v.slice(2)), ensembles: choisies.filter((v) => v.startsWith("E:")).map((v) => v.slice(2)) };
    if (ecrit("pieces") && JSON.stringify([...nouvelles.composants].sort()) + JSON.stringify([...nouvelles.ensembles].sort()) !== JSON.stringify([...tache.pieces.composants].sort()) + JSON.stringify([...tache.pieces.ensembles].sort())) modifs.pieces = nouvelles;
    if (!Object.keys(modifs).length) return fermer();
    if (await executer(async () => { await api.patchTache(identifiant, modifs); ctx.saisieEnregistree(); }, ctx, null, alerte)) fermer();
  }

  formulaire.addEventListener("submit", enregistrer);
  const actions = el(
    "div",
    { class: "actions-formulaire" },
    el("button", { type: "button", class: "bouton bouton--discret bouton--danger si-planning", onclick: async () => { if (window.confirm(`Archiver la tâche « ${tache.nom} » ?`) && (await executer(async () => { await api.archiverTache(identifiant); ctx.saisieEnregistree(); }, ctx, "Tâche archivée."))) fermer(); } }, "Archiver"),
    el("span", { class: "planning-fiche__espace" }),
    zone ? null : el("button", { type: "button", class: "bouton bouton--discret", onclick: fermer }, "Fermer"),
    peutEcrire() && (planning || assigne) ? el("button", { type: "submit", class: "bouton" }, "Enregistrer") : null,
  );
  // append écrit « null » en texte : sans conflit, pas de bandeau de décalage.
  formulaire.append(...[enchainement, sectionSousTaches(ctx, tache, calcul), alerte, actions].filter(Boolean));
  const contenu = el("div", { class: "planning-detail" }, formulaire);
  if (zone) zone.replaceChildren(contenu);
  else ouvrirPanneau(tache.nom, contenu);
  contenu.append(await sectionHistorique(identifiant, ctx));
}

// --- Nouvelle tâche ---------------------------------------------------------------------------

export function ouvrirNouvelleTache(ctx, { parent = null, lot = null } = {}) {
  const listeLots = lots(ctx);
  if (!parent && !listeLots.length) {
    afficherErreur("Créez d’abord un pôle et un lot (bouton « Organiser »).");
    return;
  }
  const aujourdhui = ctx.donnees.date_du_jour;
  const personnes = equipe(ctx, {}, () => aPermission("planning"));
  const alerte = el("div", { class: "texte-alerte", role: "alert" });
  const formulaire = el(
    "form",
    { class: "formulaire planning-fiche" },
    parent ? el("p", { class: "texte-doux texte-petit" }, `Sous-tâche de « ${parent.nom} »`) : ligneChamp("Lot", champChoix("lot_id", listeLots, lot ?? listeLots[0][0], { requis: true }), { requis: true }),
    ligneChamp("Nom", champTexte("nom", "", { required: true }), { requis: true }),
    el("div", { class: "planning-fiche__grille" }, ligneChamp("Début", champDate("debut", aujourdhui, { required: true }), { requis: true }), ligneChamp("Fin", champDate("fin", aujourdhui, { required: true }), { requis: true })),
    personnes.element,
    alerte,
    el("div", { class: "actions-formulaire" }, el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"), el("button", { type: "submit", class: "bouton" }, "Créer")),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formulaire.elements;
    const corps = { nom: f.namedItem("nom").value.trim(), debut: f.namedItem("debut").value, fin: f.namedItem("fin").value };
    if (parent) corps.parent_id = parent.id;
    else corps.lot_id = f.namedItem("lot_id").value;
    if (personnes.responsable()) corps.responsable_id = personnes.responsable();
    if (personnes.intervenants().length) corps.intervenants = personnes.intervenants();
    let creee = null;
    if (await executer(async () => (creee = await api.createTache(corps)), ctx, null, alerte)) {
      if (ctx.choisir) {
        fermerPanneau();
        ctx.choisir(creee.id);
      } else ouvrirFicheTache(parent?.id ?? creee.id, ctx);
    }
  });
  ouvrirPanneau(parent ? "Nouvelle sous-tâche" : "Nouvelle tâche", formulaire);
}

// --- Pôles, lots, périodes, jalons, membres --------------------------------------------------------

const TITRES = { poles: "pôle", lots: "lot", periodes: "période", jalons: "jalon", membres: "membre" };

async function champsElement(chemin, noeud, ctx, defauts) {
  const v = noeud ?? defauts;
  const champs = [ligneChamp("Nom", champTexte("nom", v.nom ?? "", { required: true }), { requis: true })];
  if (chemin === "poles") {
    const blocs = await api.getBlocs();
    champs.push(ligneChamp("Bloc repris", champChoix("code_bloc", blocs.map((b) => [b.code, `${b.code} · ${b.nom}`]), v.code_bloc ?? null, { vide: "Aucun" }), { aide: "Le pôle prend la couleur du bloc." }));
  }
  if (chemin === "lots") champs.push(ligneChamp("Pôle", champChoix("pole_id", ctx.donnees.poles.map((p) => [p.id, p.nom]), v.pole_id ?? ctx.donnees.poles[0]?.id, { requis: true }), { requis: true }));
  if (chemin === "jalons") {
    champs.push(ligneChamp("Date", champDate("date", v.date ?? ctx.donnees.date_du_jour, { required: true }), { requis: true }));
    champs.push(ligneChamp("Pôle", champChoix("pole_id", ctx.donnees.poles.map((p) => [p.id, p.nom]), v.pole_id ?? null, { vide: "Tout le projet" })));
  }
  if (chemin === "periodes") {
    champs.push(ligneChamp("Début", champDate("debut", v.debut ?? "", { required: true }), { requis: true }));
    champs.push(ligneChamp("Fin", champDate("fin", v.fin ?? "", { required: true }), { requis: true }));
  }
  if (chemin === "poles" || chemin === "lots") champs.push(ligneChamp("Ordre", el("input", { class: "champ champ--nombre", type: "number", name: "ordre", value: String(v.ordre ?? 0) })));
  return champs;
}

function lireElement(formulaire, chemin) {
  const corps = {};
  for (const nom of ["nom", "code_bloc", "pole_id", "date", "debut", "fin", "ordre"]) {
    const champ = formulaire.elements.namedItem(nom);
    if (!champ) continue;
    const valeur = champ.value.trim();
    if (nom === "ordre") corps.ordre = Number(valeur) || 0;
    else corps[nom] = valeur === "" ? null : valeur;
  }
  if (chemin !== "poles") delete corps.code_bloc;
  return corps;
}

export async function ouvrirElement(chemin, noeud, ctx, defauts = {}) {
  const nouveau = !noeud;
  const formulaire = el("form", { class: "formulaire" }, await champsElement(chemin, noeud, ctx, defauts));
  // Un élément posé par le dossier se lit seulement : il se règle dans les paramètres communs.
  const planning = aPermission("planning") && !noeud?.du_dossier;
  if (!planning) formulaire.querySelectorAll("input, select").forEach((c) => (c.disabled = true));
  if (noeud?.du_dossier) formulaire.prepend(el("p", { class: "texte-doux texte-petit" }, "Posé par le dossier : il se règle dans ses paramètres communs, pour tous ses projets."));
  formulaire.append(
    el(
      "div",
      { class: "actions-formulaire" },
      !nouveau && planning ? el("button", { type: "button", class: "bouton bouton--discret bouton--danger", onclick: async () => { if (window.confirm(`Archiver « ${noeud.nom} » ?`) && (await executer(() => api.archiverElementPlanning(chemin, noeud.id), ctx, "Archivé."))) fermerPanneau(); } }, "Archiver") : null,
      el("span", { class: "planning-fiche__espace" }),
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, planning ? "Annuler" : "Fermer"),
      planning ? el("button", { type: "submit", class: "bouton" }, nouveau ? "Créer" : "Enregistrer") : null,
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const corps = lireElement(formulaire, chemin);
    const action = nouveau ? () => api.createElementPlanning(chemin, corps) : () => api.patchElementPlanning(chemin, noeud.id, corps);
    if (await executer(action, ctx)) fermerPanneau();
  });
  ouvrirPanneau(nouveau ? `Nouveau ${TITRES[chemin]}`.replace("Nouveau période", "Nouvelle période") : noeud.nom, formulaire);
}

// --- Organiser : pôles et lots, périodes, membres ---------------------------------------------

async function creerPolesParBloc(ctx) {
  const blocs = await api.getBlocs();
  const cites = new Set(ctx.donnees.poles.map((p) => p.code_bloc).filter(Boolean));
  const manquants = blocs.filter((b) => !cites.has(b.code));
  if (!manquants.length) {
    afficherInformation("Chaque bloc a déjà son pôle.");
    return;
  }
  if (!window.confirm(`Créer ${manquants.length} pôle(s) : ${manquants.map((b) => b.nom).join(", ")} ?`)) return;
  await executer(async () => {
    for (const b of manquants) await api.createElementPlanning("poles", { nom: b.nom, code_bloc: b.code, ordre: b.ordre });
  }, ctx, `${manquants.length} pôle(s) créé(s).`);
  ouvrirOrganisation(ctx);
}

function lienElement(chemin, noeud, ctx, texte = noeud.nom) {
  return el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => ouvrirElement(chemin, noeud, ctx) }, texte);
}

// --- Éléments archivés : désarchiver depuis l'organisation ----------------------------------

const SORTES_ARCHIVEES = [
  ["poles", "Pôles"],
  ["lots", "Lots"],
  ["taches", "Tâches"],
  ["periodes", "Périodes"],
  ["jalons", "Jalons"],
  ["membres", "Membres"],
];

function detailArchive(chemin, ligne) {
  if (chemin === "periodes" || chemin === "taches") {
    const dates = `${formatDate(ligne.debut)} › ${formatDate(ligne.fin)}`;
    return ligne.parent ? `${ligne.parent} · ${dates}` : dates;
  }
  if (chemin === "jalons") return ligne.instantane_le ? `${formatDate(ligne.date)} · instantané pris` : formatDate(ligne.date);
  return ligne.parent ?? "";
}

async function remplirArchives(cible, ctx) {
  let archives;
  try {
    archives = await api.getArchivesPlanning();
  } catch (erreur) {
    afficherErreur(erreur);
    return;
  }
  const desarchiver = async (chemin, ligne) => {
    const action = chemin === "taches" ? () => api.desarchiverTache(ligne.id) : () => api.desarchiverElementPlanning(chemin, ligne.id);
    if (await executer(action, ctx, `« ${ligne.nom} » désarchivé.`)) await remplirArchives(cible, ctx);
  };
  const groupes = SORTES_ARCHIVEES.filter(([chemin]) => archives[chemin]?.length).map(([chemin, titre]) =>
    el(
      "div",
      { class: "planning-archives__groupe" },
      el("h4", {}, titre),
      el(
        "ul",
        { class: "planning-organisation__liste planning-archives__liste" },
        archives[chemin].map((ligne) =>
          el(
            "li",
            { class: "planning-archives__ligne" },
            el("span", { class: "planning-archives__nom" }, ligne.nom, el("span", { class: "texte-doux texte-petit" }, ` ${detailArchive(chemin, ligne)}`)),
            el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => desarchiver(chemin, ligne) }, "Désarchiver"),
          ),
        ),
      ),
    ),
  );
  cible.replaceChildren(...(groupes.length ? groupes : [el("p", { class: "texte-doux texte-petit" }, "Aucun élément archivé.")]));
}

function sectionArchives(ctx) {
  const cible = el("div", {}, el("p", { class: "texte-doux texte-petit" }, "Chargement…"));
  remplirArchives(cible, ctx);
  return el(
    "section",
    { class: "planning-fiche__section" },
    el("h3", {}, "Archivés"),
    el("p", { class: "texte-doux texte-petit" }, "Un élément archivé n'apparaît plus dans le planning. Le désarchiver le remet à sa place ; un lot ou une tâche demande que son parent soit en service."),
    cible,
  );
}

// Périodes : celles du dossier en tête, à lire seulement, puis celles du projet (PLA-04, piste B).
function dates(p) {
  return el("span", { class: "texte-doux texte-petit planning-periodes__dates" }, `${formatDate(p.debut)} › ${formatDate(p.fin)}`);
}

function sectionPeriodes(ctx) {
  const d = ctx.donnees;
  const duDossier = d.periodes.filter((p) => p.du_dossier);
  const duProjet = d.periodes.filter((p) => !p.du_dossier);
  const groupeDossier = duDossier.length
    ? el(
        "div",
        { class: "planning-periodes__dossier" },
        el("div", { class: "planning-periodes__titre" }, cadenas("Posées par le dossier : elles se règlent dans ses paramètres communs"), "Posées par le dossier"),
        el("ul", { class: "planning-organisation__liste" }, duDossier.map((p) => el("li", { class: "planning-periodes__ligne" }, el("span", {}, p.nom), dates(p)))),
      )
    : null;
  const lignesProjet = duProjet.map((p) =>
    el(
      "li",
      {},
      el("div", { class: "planning-periodes__ligne" }, lienElement("periodes", p, ctx), dates(p)),
      p.doublon_dossier ? el("p", { class: "planning-periodes__doublon" }, "Même nom qu'une période du dossier. Si c'est la même, archivez la vôtre.") : null,
    ),
  );
  return el(
    "section",
    { class: "planning-fiche__section" },
    el("h3", {}, "Périodes"),
    groupeDossier,
    groupeDossier ? el("div", { class: "planning-periodes__titre" }, "Du projet") : null,
    lignesProjet.length ? el("ul", { class: "planning-organisation__liste" }, lignesProjet) : el("p", { class: "texte-doux texte-petit" }, groupeDossier ? "Aucune période propre au projet." : "Aucune période : le zoom « Période » reste fermé."),
    el("button", { type: "button", class: "bouton bouton--petit", onclick: () => ouvrirElement("periodes", null, ctx) }, "+ Période"),
  );
}

export function ouvrirOrganisation(ctx) {
  const d = ctx.donnees;
  const contenu = el(
    "div",
    { class: "planning-organisation" },
    el(
      "section",
      { class: "planning-fiche__section" },
      el("div", { class: "planning-fiche__titre" }, el("h3", {}, "Pôles et lots"), el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => creerPolesParBloc(ctx) }, "Créer un pôle par bloc")),
      d.poles.length
        ? el("ul", { class: "planning-organisation__liste" }, d.poles.map((p) => el("li", {}, lienElement("poles", p, ctx), el("ul", {}, p.lots.map((l) => el("li", {}, lienElement("lots", l, ctx))), el("li", {}, el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => ouvrirElement("lots", null, ctx, { pole_id: p.id }) }, "+ Lot"))))))
        : el("p", { class: "texte-doux texte-petit" }, "Aucun pôle."),
      el("button", { type: "button", class: "bouton bouton--petit", onclick: () => ouvrirElement("poles", null, ctx) }, "+ Pôle"),
    ),
    sectionPeriodes(ctx),
    el(
      "section",
      { class: "planning-fiche__section" },
      el("h3", {}, "Membres"),
      el("p", { class: "texte-doux texte-petit" }, "Les comptes du projet y entrent seuls ; ajoutez une personne sans compte si besoin."),
      el("ul", { class: "planning-organisation__liste" }, d.membres.map((m) => el("li", {}, lienElement("membres", m, ctx), m.compte_id ? el("span", { class: "texte-doux texte-petit" }, " · compte") : null))),
      el("button", { type: "button", class: "bouton bouton--petit", onclick: () => ouvrirElement("membres", null, ctx) }, "+ Membre"),
    ),
    sectionArchives(ctx),
  );
  ouvrirPanneau("Organiser le planning", contenu);
}
