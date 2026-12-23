// Vue par lot sur ordinateur et par échéance au téléphone.
import { api } from "../api.js";
import { aPermission, peutEcrire } from "../session.js";
import { afficherErreur, el, masquerErreur } from "../ui.js";
import { concerne, initiales, ouvrirFicheTache, ouvrirNouvelleTache } from "./planning_fiche.js";

function equipe(t, ctx) {
  const ids = new Set([t.responsable_id, ...t.intervenants]);
  return [...ids].filter(Boolean).map((id) => {
    const nom = ctx.index.membres.get(id)?.nom ?? id;
    const titre = `${id === t.responsable_id ? "Responsable" : "Intervenant"} · ${nom}`;
    return el("span", {
      class: `planning-initiales${id === ctx.donnees.moi ? " planning-initiales--moi" : ""}`,
      title: titre, "aria-label": titre,
    }, initiales(nom));
  });
}

function resume(t, ctx) {
  return el("span", { class: "planning-carte__puces" },
    ctx.pastilles({ noeud: t, niveau: 2 }),
    el("span", { class: "texte-doux" }, `${ctx.court(t.debut)} › ${ctx.court(t.fin)}`),
    el("strong", {}, ctx.pct(t.avancement)),
    equipe(t, ctx),
  );
}

function choix(texte, action) {
  return el("button", { type: "button", class: "planning-choix", onclick: action }, texte);
}

// Quitter la fiche en cours : confirmé si une saisie n'est pas enregistrée.
export function quitterFiche(selection) {
  if (selection.modifiee && !window.confirm("Quitter cette tâche ? Les modifications non enregistrées seront perdues.")) return false;
  selection.modifiee = false;
  return true;
}

function suivreSaisie(fiche, selection) {
  const noter = (e) => {
    if (e.type === "click" ? e.target.closest(".planning-equipe button, .planning-puce__retirer") : e.target.type !== "search") selection.modifiee = true;
  };
  for (const type of ["input", "change", "click"]) fiche.addEventListener(type, noter, true);
}

// Une zone neuve par ouverture : une réponse tardive ne remplace jamais la fiche suivante.
export function vueLots(ctx, selection, garde, poleFiltre) {
  const lots = el("aside", { class: "planning-colonne", "aria-label": "Lots" });
  const liste = el("section", { class: "planning-colonne", "aria-label": "Tâches du lot" });
  // Page redessinée (sous-tâche ajoutée, fenêtre rétrécie) : une saisie en cours garde sa fiche.
  const enCours = selection.modifiee ? selection.fiche : null;
  const fiche = enCours ?? el("section", { class: "planning-colonne planning-colonne--fiche", "aria-label": "Fiche de la tâche" });
  selection.fiche = fiche;
  const visibles = new Map();
  const boutons = new Map();
  const parLot = new Map();

  if (!enCours) suivreSaisie(fiche, selection);

  function choisir(id) {
    selection.modifiee = false;
    selection.tache = id;
    for (const [cle, b] of boutons) b.setAttribute("aria-pressed", String(cle === id));
    const zone = el("div", { "aria-live": "polite" }, id ? "Chargement…" : "Sélectionnez une tâche.");
    fiche.replaceChildren(zone);
    fiche.scrollTop = 0;
    if (id) ouvrirFicheTache(id, ctx, zone);
  }

  function choisirLot(id) {
    selection.lot = id;
    for (const [cle, b] of parLot) b.setAttribute("aria-pressed", String(cle === id));
    const { lot, taches } = visibles.get(id);
    liste.replaceChildren(el("div", { class: "planning-lot" },
      el("h2", {}, lot.nom),
      aPermission("planning") ? el("button", {
        type: "button", class: "bouton bouton--discret",
        onclick: () => ouvrirNouvelleTache(ctx, { lot: id }),
      }, "Ajouter dans ce lot") : null,
    ));
    liste.scrollTop = 0;
    boutons.clear();
    for (const t of taches) {
      const b = choix(el("strong", {}, t.nom), () => { if (quitterFiche(selection)) choisir(t.id); });
      if (t.parent_id) b.classList.add("planning-choix--sous");
      b.append(resume(t, ctx), el("progress", { value: t.avancement, max: 100, "aria-label": "Avancement" }));
      boutons.set(t.id, b);
      liste.append(b);
    }
    if (!taches.length) liste.append(el("p", { class: "planning-vide" }, "Aucune tâche à afficher."));
    if (selection.modifiee && boutons.has(selection.tache)) boutons.get(selection.tache).setAttribute("aria-pressed", "true");
    else choisir(boutons.has(selection.tache) ? selection.tache : taches[0]?.id);
  }

  for (const pole of ctx.donnees.poles) {
    if ((poleFiltre && pole.id !== poleFiltre) || !garde(pole)) continue;
    const point = el("span", { class: "planning-pastille" });
    point.style.background = pole.couleur;
    lots.append(el("h2", {}, point, pole.nom));
    for (const lot of pole.lots.filter(garde)) {
      const taches = lot.taches.filter(garde).flatMap((t) => [t, ...t.sous_taches.filter(garde)]);
      visibles.set(lot.id, { lot, taches });
      const b = choix(`${lot.nom} · ${taches.length}`, () => { if (quitterFiche(selection)) choisirLot(lot.id); });
      parLot.set(lot.id, b);
      lots.append(b);
    }
  }
  if (!visibles.size) return el("p", { class: "texte-doux" }, "Aucun lot à afficher.");
  const premier = [...visibles.values()].find((v) => v.taches.length) ?? visibles.values().next().value;
  choisirLot(visibles.has(selection.lot) ? selection.lot : premier.lot.id);
  return el("div", { class: "planning-colonnes" }, lots, liste, fiche);
}

async function regler(id, avancement, ctx) {
  try {
    await api.patchTache(id, { avancement });
    masquerErreur();
    await ctx.recharger();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

function carte(t, pole, lot, ctx) {
  const parent = ctx.index.parents.get(t.id);
  const chemin = [pole.nom, lot.nom, parent?.nom].filter(Boolean).join(" › ");
  const modifiable = peutEcrire() && (aPermission("planning") || concerne(t, ctx.donnees.moi));
  const carte = el("article", { class: "planning-carte" },
    el("button", { type: "button", class: "planning-carte__nom", onclick: () => ouvrirFicheTache(t.id, ctx) },
      el("span", { class: "texte-doux texte-petit" }, chemin),
      el("strong", {}, t.nom), resume(t, ctx)),
    modifiable ? el("div", { class: "planning-carte__avancement", role: "group", "aria-label": `Avancement de ${t.nom}` },
      [0, 25, 50, 75, 100].map((v) => ctx.bouton(ctx.pct(v), t.avancement === v, () => regler(t.id, v, ctx)))) : null,
  );
  carte.style.borderLeftColor = pole.couleur;
  return carte;
}

export function vueTelephone(ctx, personne, filtrer) {
  const { moi, membres, poles, date_du_jour } = ctx.donnees;
  const options = [["", "Tout le monde"], ...membres.map((m) => [m.id, m.id === moi ? `${m.nom} (moi)` : m.nom])];
  const groupes = [["En retard", []], ["Dans les 7 jours", []], ["De 8 à 31 jours", []], ["Ensuite", []]];
  const jour = ctx.jr(date_du_jour);
  for (const pole of poles) {
    for (const lot of pole.lots) {
      for (const mere of lot.taches) {
        for (const t of mere.sous_taches.length ? mere.sous_taches : [mere]) {
          if (t.avancement >= 100) continue;
          if (personne && !concerne(t, personne) && !concerne(mere, personne)) continue;
          const delai = ctx.jr(t.fin) - jour;
          groupes[delai < 0 ? 0 : delai <= 7 ? 1 : delai <= 31 ? 2 : 3][1].push({ t, pole, lot });
        }
      }
    }
  }
  const remplis = groupes.filter(([, liste]) => liste.length);
  return [
    el("div", { class: "titre-page" }, el("h1", {}, moi && personne === moi ? "Mes tâches" : "Tâches")),
    ctx.choix("Personne", options, personne, filtrer),
    ...remplis.map(([titre, liste]) => el("section", { class: "planning-mobile__groupe" },
      el("h2", { class: titre === "En retard" ? "texte-alerte" : "" }, `${titre} · ${liste.length}`),
      liste.sort((a, b) => a.t.fin.localeCompare(b.t.fin)).map(({ t, pole, lot }) => carte(t, pole, lot, ctx)))),
    remplis.length ? null : el("p", { class: "texte-doux" }, "Aucune tâche en cours."),
    el("p", { class: "texte-doux texte-petit planning-mobile__note" }, "Le Gantt complet s’ouvre sur ordinateur."),
  ].filter(Boolean);
}
