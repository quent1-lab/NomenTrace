// Onglet « Mouvements » de l'écran stock : le journal des mouvements et des rangements,
// en lignes courtes groupées par jour, avec ses filtres.

import { api } from "../api.js";
import { aujourdhui, formatDate, formatNombre, libelle } from "../format.js";
import { champComposant, lireComposant } from "../formulaire.js";
import { lienRoute } from "../router.js";
import { el } from "../ui.js";
import { valeursListe } from "../valeurs.js";

function veille() {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function titreJour(jour) {
  if (jour === aujourdhui()) return "Aujourd'hui";
  if (jour === veille()) return "Hier";
  return formatDate(jour);
}

function lienComposant(id) {
  return el("a", { class: "code", href: lienRoute("/composants", { fiche: id }) }, id);
}

function ligneMouvement(m) {
  const sortie = m.sens === "Sortie";
  const precisions = [
    libelle(m.type_mouvement),
    m.ensemble_code ? [sortie ? " → " : " ← ", el("a", { href: lienRoute(`/ensembles/${m.ensemble_code}`) }, m.ensemble_code)] : null,
    m.commande_numero ? [" · ", el("a", { href: lienRoute(`/achats/${m.commande_numero}`) }, m.commande_numero)] : null,
    m.emplacement ? ` · ${m.emplacement}` : null,
    m.commentaire ? ` · ${m.commentaire}` : null,
  ];
  return el(
    "div",
    { class: "stock-mvt" },
    el("span", { class: `stock-mvt__qte ${sortie ? "texte-surveiller" : "texte-conforme"}` }, `${sortie ? "−" : "+"}${formatNombre(m.qte)}`),
    el("div", { class: "stock-mvt__quoi" }, el("span", { class: "stock-mvt__nom" }, m.designation ?? ""), " ", lienComposant(m.composant_id), el("br"), precisions.flat()),
    el("span", { class: "stock-mvt__qui" }, m.par_qui ?? ""),
  );
}

function ligneRangement(r) {
  const plusieurs = r.composants.length > 1;
  return el(
    "div",
    { class: "stock-mvt" },
    el("span", { class: "stock-mvt__qte stock-mvt__qte--range" }, "rangé"),
    el(
      "div",
      { class: "stock-mvt__quoi" },
      plusieurs ? el("span", { class: "stock-mvt__nom" }, `${r.composants.length} composants `) : null,
      r.composants.flatMap((id, rang) => [rang ? ", " : "", lienComposant(id)]),
      el("br"),
      r.emplacement ? `Emplacement : ${r.emplacement}` : "Emplacement retiré",
    ),
    el("span", { class: "stock-mvt__qui" }, r.utilisateur ?? ""),
  );
}

/** Onglet Mouvements ; `filtres` est l'objet de l'écran, gardé dans l'adresse. */
export function vueMouvements({ composants, ensembles, filtres, surFiltre }) {
  const zone = el("div", { class: "stock-journal" });
  const recharger = async () => {
    // Un rangement n'a ni type ni ensemble : il ne s'affiche que sans ces filtres.
    const avecRangements = !filtres.type_mouvement && !filtres.ensemble;
    const [mouvements, rangements] = await Promise.all([
      api.getMouvements(filtres),
      avecRangements ? api.getRangements({ composant: filtres.composant }) : [],
    ]);
    const parJour = new Map();
    const ajouter = (jour, element) => {
      if (!parJour.has(jour)) parJour.set(jour, []);
      parJour.get(jour).push(element);
    };
    // Dans un même jour, les rangements (horodatés) passent avant les mouvements (datés).
    rangements.forEach((r) => ajouter(r.horodatage.slice(0, 10), ligneRangement(r)));
    mouvements.forEach((m) => ajouter(m.date, ligneMouvement(m)));
    const jours = [...parJour.keys()].sort().reverse();
    zone.replaceChildren(
      ...(jours.length
        ? jours.flatMap((jour) => [el("h3", { class: "stock-jour" }, titreJour(jour)), ...parJour.get(jour)])
        : [el("p", { class: "texte-doux" }, "Aucun mouvement ne correspond.")]),
    );
  };
  const changer = async (cle, valeur) => {
    filtres[cle] = valeur;
    surFiltre();
    await recharger();
  };
  const composant = champComposant("filtre_composant", composants);
  const entree = composant.querySelector("input");
  entree.classList.replace("champ", "filtre");
  entree.placeholder = "Filtrer par composant";
  entree.value = filtres.composant;
  entree.addEventListener("change", () => changer("composant", lireComposant(entree.value, composants)?.id ?? ""));
  const filtresDom = el(
    "div",
    { class: "filtres" },
    composant,
    el("select", { class: "filtre", onchange: (e) => changer("type_mouvement", e.target.value) }, el("option", { value: "" }, "Tous les types"), valeursListe("type_mouvement", { inclureInactives: true }).map(([code, texte]) => el("option", { value: code, selected: code === filtres.type_mouvement }, texte))),
    el("select", { class: "filtre", onchange: (e) => changer("ensemble", e.target.value) }, el("option", { value: "" }, "Tous les ensembles"), ensembles.map((e) => el("option", { value: e.code, selected: e.code === filtres.ensemble }, `${e.code} · ${e.nom}`))),
  );
  return { element: el("div", { class: "stock-historique" }, filtresDom, zone), recharger };
}
