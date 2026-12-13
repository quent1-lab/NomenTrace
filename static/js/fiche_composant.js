// Identifiant d'un composant qui ouvre sa fiche dans le panneau latéral, sans quitter l'écran
// où l'on est. Le lien garde l'adresse de la fiche : Ctrl+clic ou clic du milieu ouvrent un
// nouvel onglet, comme pour tout lien.

import { api } from "./api.js";
import { ouvrirFiche } from "./pages/composants_fiche.js";
import { lienRoute } from "./router.js";
import { afficherErreur, el, iconeLienExterne, lienProduit } from "./ui.js";

/** Ouvre la fiche dans le panneau ; `surChangement` recharge l'écran après une modification. */
export async function ouvrirFicheSurPlace(id, { surChangement = null } = {}) {
  const [ensembles, fournisseurs] = await Promise.all([api.getEnsembles(), api.getFournisseurs()]);
  await ouvrirFiche(id, {
    ensembles,
    fournisseurs,
    surChangement: async () => {
      if (surChangement) await surChangement();
    },
    surFermeture: () => {},
  });
}

function clicSimple(e) {
  return e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
}

/** Lien vers la fiche, ouverte sur place. `ouvrir` remplace l'ouverture par défaut
 * (l'écran Composants suit la fiche ouverte dans son adresse). */
export function lienFiche(id, { classe = "code", contenu = id, surChangement = null, ouvrir = null } = {}) {
  const lien = el("a", { class: classe, href: lienRoute("/composants", { fiche: id }), title: "Ouvrir la fiche" }, contenu);
  lien.addEventListener("click", (e) => {
    if (!clicSimple(e)) return;
    e.preventDefault();
    e.stopPropagation();
    if (ouvrir) ouvrir(id);
    else ouvrirFicheSurPlace(id, { surChangement }).catch(afficherErreur);
  });
  return lien;
}

/** Bouton qui ouvre la fiche dans un nouvel onglet. */
export function boutonNouvelOnglet(id) {
  const lien = el(
    "a",
    { class: "lien-produit", href: lienRoute("/composants", { fiche: id }), target: "_blank", rel: "noopener", title: "Ouvrir la fiche dans un nouvel onglet", "aria-label": `Ouvrir la fiche de ${id} dans un nouvel onglet` },
    iconeLienExterne(),
  );
  lien.addEventListener("click", (e) => e.stopPropagation());
  return lien;
}

/** Identifiant ouvrant la fiche sur place, suivi du lien produit s'il existe. */
export function idComposant(id, { lien = null, surChangement = null } = {}) {
  const produit = lienProduit(lien);
  return el("span", {}, lienFiche(id, { surChangement }), produit ? " " : null, produit);
}
