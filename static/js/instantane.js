// Consultation de l'instantané d'un jalon (page servie sous /p/<code>/j/<jalon>/) : bandeau collé
// en haut, fond teinté, pastille dans le menu et date dans le titre de chaque écran. Les écrans
// eux-mêmes ne changent pas : leurs appels vont à l'instantané (api.js) et la session retire
// tous les droits d'écriture (session.js).

import { api, INSTANTANE, PREFIXE_VIVANT } from "./api.js";
import { formatDate } from "./format.js";
import { el } from "./ui.js";

// Écrans sans objet dans un instantané : dépôts d'import vivants, page des jalons du projet.
const ROUTES_MASQUEES = ["/imports", "/jalons"];

let jourInstantane = "";

// Adresse d'un écran du projet vivant : « Revenir au projet actuel », « Comparer ».
export function lienVivant(hash = "#/") {
  return `${PREFIXE_VIVANT}/${hash}`;
}

// Adresse de la page qui montre l'instantané d'un jalon.
export function lienInstantane(jalon, hash = "#/") {
  return `${PREFIXE_VIVANT}/j/${encodeURIComponent(jalon)}/${hash}`;
}

function bandeau(jalon) {
  const jour = formatDate(jalon?.instantane_le);
  return el(
    "div",
    { class: "bandeau-instantane", role: "status" },
    el("span", { class: "bandeau-instantane__titre" }, jour ? `Vous regardez le projet tel qu'il était le ${jour}` : "Vous regardez un instantané du projet"),
    el("span", { class: "bandeau-instantane__detail" }, `${jalon ? `Jalon « ${jalon.nom} ». ` : ""}Rien ne peut être modifié ici.`),
    el("span", { class: "bandeau-instantane__actions" },
      el("a", { class: "bandeau-instantane__lien", href: lienVivant(`#/jalons/${encodeURIComponent(INSTANTANE)}/comparaison`) }, "Comparer à aujourd'hui"),
      el("a", { class: "bouton bouton--petit bandeau-instantane__retour", href: lienVivant("#/jalons") }, "Revenir au projet actuel"),
    ),
  );
}

// Installe le mode instantané ; ne fait rien sur une page du projet vivant.
export async function installerInstantane() {
  if (!INSTANTANE) return;
  document.body.classList.add("mode-instantane");
  for (const route of ROUTES_MASQUEES) {
    document.querySelector(`.menu__lien[data-route="${route}"]`)?.remove();
  }
  let jalon = null;
  try {
    jalon = (await api.getPlanningVivant()).jalons.find((j) => j.id === INSTANTANE) ?? null;
  } catch {
    // Le bandeau reste, sans la date : l'écran affiche l'erreur de l'instantané s'il y en a une.
  }
  jourInstantane = formatDate(jalon?.instantane_le);
  document.querySelector(".entete").after(bandeau(jalon));
  if (jourInstantane) {
    document.getElementById("menu-principal").prepend(el("div", { class: "menu__instantane" }, `Instantané du ${jourInstantane}`));
  }
}

// Après chaque écran : « au JJ/MM/AAAA » à côté du titre, pour ne jamais confondre.
export function marquerTitre(conteneur) {
  if (!INSTANTANE || !jourInstantane) return;
  const titre = conteneur.querySelector("h1");
  if (titre && !titre.querySelector(".titre-instantane")) {
    titre.append(" ", el("span", { class: "titre-instantane" }, `au ${jourInstantane}`));
  }
}
