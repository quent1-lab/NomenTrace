// Comparaison « Avant » et « Maintenant » : un instantané de jalon contre aujourd'hui, ou contre
// un autre instantané. Synthèse chiffrée, puis composants et tâches qui ont changé.

import { api } from "../api.js";
import { formatDate, formatMontant, formatNombre, formatPourcent, libelle } from "../format.js";
import { lienRoute, naviguer, remplacerRoute } from "../router.js";
import { afficherErreur, el, enregistrerFichier, masquerErreur } from "../ui.js";

let etat = null;

// Lignes de la synthèse : libellé et sorte de valeur (nombre, montant, pourcentage).
const SYNTHESE = {
  nb_composants: ["Composants", "nombre"],
  cout_ht: ["Coût estimé HT", "montant"],
  montant_engage_ht: ["Engagé HT", "montant"],
  recu_ht: ["Reçu HT", "montant"],
  estimation_finale_ht: ["Estimation finale HT", "montant"],
  avancement_appro_pct: ["Achats reçus", "pourcent"],
  avancement_planning_pct: ["Avancement du planning", "pourcent"],
};

const CHAMPS = {
  designation: "Désignation",
  qte_besoin: "Besoin",
  qte_rechange: "Rechange",
  pu_ht: "Prix unitaire HT",
  fournisseur_nom: "Fournisseur",
  mode_appro: "Mode d'appro",
  statut_appro: "Statut d'appro",
  avancement: "Avancement",
  nom: "Nom",
  debut: "Début",
  fin: "Fin",
};

const NATURES = { nouveau: "Nouveaux", retire: "Retirés", modifie: "Modifiés" };

function valeur(sorte, v) {
  if (v === null || v === undefined) return "—";
  if (sorte === "montant") return formatMontant(v);
  if (sorte === "pourcent") return formatPourcent(v, 0);
  return formatNombre(v);
}

function signe(v) {
  return v > 0 ? "+" : "";
}

function ecart(sorte, v) {
  if (v === null || v === undefined) return "";
  if (sorte === "nombre") return v === 0 ? "inchangé" : `${formatNombre(Math.abs(v))} de ${v > 0 ? "plus" : "moins"}`;
  if (sorte === "montant") return Math.abs(v) < 0.005 ? "inchangé" : `${signe(v)}${formatMontant(v)}`;
  const points = Math.round(v);
  return points === 0 ? "inchangé" : `${signe(points)}${formatNombre(points)} point${Math.abs(points) > 1 ? "s" : ""}`;
}

function tableSynthese(lignes, titreApres) {
  return el("section", { class: "panneau defilement-x" },
    el("table", { class: "table table--comparaison" },
      el("thead", {}, el("tr", {}, el("th", {}, ""), el("th", { class: "nombre" }, "Avant"), el("th", { class: "nombre" }, titreApres), el("th", { class: "nombre" }, "Différence"))),
      el("tbody", {}, lignes.map((l) => {
        const [titre, sorte] = SYNTHESE[l.cle] ?? [l.cle, "nombre"];
        return el("tr", {},
          el("td", {}, titre),
          el("td", { class: "nombre" }, valeur(sorte, l.avant)),
          el("td", { class: "nombre" }, valeur(sorte, l.apres)),
          el("td", { class: "nombre" }, ecart(sorte, l.ecart)),
        );
      })),
    ),
  );
}

// --- Différences ------------------------------------------------------------------------------

function texteChamp(champ, v) {
  if (v === null || v === undefined || v === "") return "vide";
  if (champ === "pu_ht") return formatMontant(v);
  if (["qte_besoin", "qte_rechange"].includes(champ)) return formatNombre(v, Number.isInteger(v) ? 0 : 2);
  if (["debut", "fin"].includes(champ)) return formatDate(v);
  if (champ === "avancement" && typeof v === "number") return formatPourcent(v, 0);
  return libelle(v);
}

function pastille(nature) {
  const classe = { nouveau: "avancement--recu", retire: "avancement--hors-achat" }[nature];
  return el("span", { class: `avancement ${classe}` }, nature === "nouveau" ? "Nouveau" : "Retiré");
}

function descriptionComposant(ligne) {
  if (ligne.nature === "nouveau") {
    const prix = ligne.pu_ht === null || ligne.pu_ht === undefined ? "sans prix" : `${formatMontant(ligne.pu_ht)} la pièce`;
    return [pastille("nouveau"), ` besoin ${formatNombre(ligne.qte_besoin)}, ${prix}`];
  }
  if (ligne.nature === "retire") {
    return [pastille("retire"), ligne.motif === "supprime" ? " supprimé depuis l'instantané" : " archivé depuis l'instantané"];
  }
  return changements(ligne);
}

function descriptionTache(ligne) {
  if (ligne.nature === "nouveau") return [pastille("nouveau"), ` du ${formatDate(ligne.debut)} au ${formatDate(ligne.fin)}`];
  if (ligne.nature === "retire") return [pastille("retire"), " archivée ou supprimée depuis l'instantané"];
  return changements(ligne);
}

function changements(ligne) {
  return ligne.changements.flatMap((c, rang) => [
    rang ? el("br") : null,
    `${CHAMPS[c.champ] ?? c.champ} : ${texteChamp(c.champ, c.avant)} → `,
    el("strong", {}, texteChamp(c.champ, c.apres)),
  ]);
}

function compter(lignes, nature) {
  return lignes.filter((l) => l.nature === nature).length;
}

function zoneDifferences() {
  const composants = etat.donnees.composants;
  const taches = etat.donnees.taches;
  const surComposants = etat.onglet === "composants";
  const lignes = surComposants ? composants : taches;
  const visibles = etat.filtre ? lignes.filter((l) => l.nature === etat.filtre) : lignes;
  const onglet = (cle, titre, nombre) => el("button", {
    type: "button",
    class: `onglet${etat.onglet === cle ? " onglet--actif" : ""}`,
    "aria-pressed": String(etat.onglet === cle),
    onclick: () => { etat.onglet = cle; etat.filtre = ""; dessinerDifferences(); },
  }, `${titre} (${formatNombre(nombre)})`);
  const puce = (cle, titre) => el("button", {
    type: "button",
    class: `puce-filtre${etat.filtre === cle ? " puce-filtre--active" : ""}`,
    "aria-pressed": String(etat.filtre === cle),
    onclick: () => { etat.filtre = cle; dessinerDifferences(); },
  }, titre);
  const corps = visibles.length
    ? el("div", { class: "defilement-x" },
        el("table", { class: "table table--differences" },
          el("thead", {}, el("tr", {}, el("th", {}, surComposants ? "Composant" : "Tâche"), el("th", {}, "Ce qui a changé"))),
          el("tbody", {}, visibles.map((l) => el("tr", {},
            el("td", {}, surComposants ? [el("span", { class: "identifiant" }, l.id), " ", l.designation ?? ""] : l.nom),
            el("td", {}, surComposants ? descriptionComposant(l) : descriptionTache(l)),
          ))),
        ),
      )
    : el("p", { class: "texte-doux comparaison__vide" }, lignes.length ? "Rien dans ce filtre." : "Rien n'a changé.");
  return [
    el("div", { class: "onglets comparaison__onglets" },
      onglet("composants", "Composants", composants.length),
      onglet("taches", "Tâches du planning", taches.length),
    ),
    el("div", { class: "comparaison__filtres" },
      puce("", "Tout"),
      Object.entries(NATURES).map(([cle, titre]) => puce(cle, `${titre} (${formatNombre(compter(lignes, cle))})`)),
    ),
    corps,
  ];
}

function dessinerDifferences() {
  etat.zone.replaceChildren(...zoneDifferences());
}

// --- Choix des deux états ---------------------------------------------------------------------

function nomEtat(e) {
  return e.jalon_id ? `instantané du ${formatDate(e.instantane_le)}` : `aujourd'hui, ${formatDate(e.jour)}`;
}

function choixEtats(jalons) {
  const options = (choisi, avecAujourdhui) => [
    avecAujourdhui ? el("option", { value: "", selected: !choisi }, "Aujourd'hui") : null,
    ...jalons.map((j) => el("option", { value: j.id, selected: j.id === choisi }, `${j.nom} · ${formatDate(j.instantane_le)}`)),
  ];
  const avant = el("select", { class: "champ" }, options(etat.avant, false));
  const apres = el("select", { class: "champ" }, options(etat.apres, true));
  const appliquer = () => naviguer(`/jalons/${avant.value}/comparaison`, { apres: apres.value });
  avant.addEventListener("change", appliquer);
  apres.addEventListener("change", appliquer);
  return el("details", { class: "comparaison__choix" },
    el("summary", { class: "bouton-lien" }, "Changer d'instantané"),
    el("div", { class: "comparaison__choix-champs" },
      el("label", {}, "Avant", avant),
      el("label", {}, "Après", apres),
    ),
  );
}

// Classeur de toute la comparaison, quels que soient l'onglet et le filtre affichés.
async function exporter(evenement) {
  const bouton = evenement.currentTarget;
  bouton.disabled = true;
  try {
    enregistrerFichier(await api.exporterComparaison(etat.avant, etat.apres));
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
  } finally {
    bouton.disabled = false;
  }
}

export async function afficherComparaison(conteneur, parametres, avant) {
  const apres = parametres.get("apres") || null;
  const [donnees, planning] = await Promise.all([api.getComparaison(avant, apres), api.getPlanning()]);
  const instantanes = planning.jalons.filter((j) => j.instantane_le).sort((a, b) => a.date.localeCompare(b.date));
  etat = { donnees, avant, apres, onglet: "composants", filtre: "", zone: el("section", { class: "panneau comparaison__differences" }) };
  remplacerRoute(`/jalons/${avant}/comparaison`, { apres });
  // Contre un autre instantané, l'état d'arrivée s'appelle « Après » ; contre aujourd'hui, « Maintenant ».
  const titreApres = donnees.apres.jalon_id ? "Après" : "Maintenant";
  conteneur.replaceChildren(
    el("div", { class: "comparaison__tete" },
      el("a", { class: "texte-petit", href: lienRoute("/jalons", { jalon: avant }) }, "← Jalons"),
      el("div", { class: "comparaison__titre" },
        el("h1", {}, `Ce qui a changé depuis « ${donnees.avant.nom} »`),
        choixEtats(instantanes),
        el("button", { type: "button", class: "bouton bouton--discret comparaison__exporter", title: "Classeur Excel : synthèse, composants et tâches", onclick: exporter }, "Exporter"),
      ),
      el("p", { class: "texte-doux" }, `Avant : ${nomEtat(donnees.avant)}. ${titreApres} : ${nomEtat(donnees.apres)}.`),
    ),
    tableSynthese(donnees.synthese, titreApres),
    etat.zone,
  );
  dessinerDifferences();
}
