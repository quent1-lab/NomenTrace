// L'organisme compare ses dossiers avant de présenter ses réglages et ses accès.

import { api } from "../api.js";
import { formatMontant } from "../format.js";
import { champChoix, champTexte } from "../formulaire.js";
import { encartInvitation } from "../invitation.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { afficherErreur, el, masquerErreur } from "../ui.js";
import {
  PROFILS, afficherCompte, codeDepuis, formulairePanneau, ligneParametres,
  panneauRepliable, reglage, signauxAchats, titreDossier, zoneSuppression,
} from "./elements.js";

function nouveauDossier(organisme, rafraichir) {
  const nom = champTexte("nom", "", { maxlength: "80" });
  const code = champTexte("code", "", { maxlength: "40" });
  nom.addEventListener("input", () => {
    code.value = codeDepuis(nom.value);
  });
  const formulaire = formulairePanneau(
    [
      ["Nom", nom, { requis: true }],
      ["Code d'adresse", code, { requis: true, aide: "Figé après la création." }],
      ["Nom du projet", champTexte("nom_projet", "", { maxlength: "80" }), { aide: "Imposé aux projets du dossier, par exemple le nom de l'épreuve. Vide : chaque projet choisit le sien." }],
    ],
    "Créer le dossier",
    async (champs) => {
      await api.createDossier(organisme.code, {
        nom: champs.nom.value.trim(),
        code: champs.code.value.trim(),
        nom_projet: champs.nom_projet.value.trim() || null,
      });
      fermerPanneau({ silencieux: true });
      await rafraichir();
    },
  );
  ouvrirPanneau("Nouveau dossier", formulaire);
  nom.focus();
}

function inviter(organisme, rafraichir) {
  const formulaire = formulairePanneau(
    [
      ["Adresse mail", champTexte("identifiant", "", { type: "email", autocomplete: "off" }), { requis: true }],
      ["Nom affiché", champTexte("nom", "", { maxlength: "60" }), { requis: true }],
      ["Profil", champChoix("profil", PROFILS, "lecture"), { requis: true }],
    ],
    "Inviter",
    async (champs, form) => {
      const cree = await api.createMembreOrganisme(organisme.code, {
        identifiant: champs.identifiant.value.trim(),
        nom: champs.nom.value.trim(),
        profil: champs.profil.value,
      });
      await rafraichir();
      if (cree.jeton) form.replaceChildren(encartInvitation(champs.nom.value.trim(), cree));
      else fermerPanneau({ silencieux: true });
    },
  );
  ouvrirPanneau("Inviter un administrateur d'organisme", formulaire);
}

async function agir(action, rafraichir) {
  try {
    await action();
    masquerErreur();
    await rafraichir();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

function panneauMembres(organisme, rafraichir) {
  if (!organisme.gestion) return null;
  const lignes = organisme.membres.map((m) => {
    const profil = champChoix(`profil-${m.id}`, PROFILS, m.profil);
    profil.setAttribute("aria-label", `Profil de ${m.nom}`);
    profil.addEventListener("change", () => agir(() => api.patchMembreOrganisme(organisme.code, m.id, profil.value), rafraichir));
    const retirer = () => confirm(`Retirer le profil de ${m.nom} ?`) && agir(() => api.retirerMembreOrganisme(organisme.code, m.id), rafraichir);
    return el(
      "li",
      { class: "membre" },
      el("span", {}, m.nom),
      el("span", { class: "membre__adresse texte-doux texte-petit" }, m.identifiant),
      el("span", { class: "membre__actions" }, profil, el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: retirer }, "Retirer")),
    );
  });
  return panneauRepliable("membres", "Administrateurs de l'organisme",
    lignes.length ? organisme.membres.map((m) => m.nom).join(", ") : "Aucun administrateur",
    el("button", { type: "button", class: "bouton bouton--discret", onclick: () => inviter(organisme, rafraichir) }, "Inviter"),
    lignes.length
      ? el("ul", { class: "liste-simple" }, lignes)
      : el("p", { class: "texte-doux" }, "Aucun administrateur d'organisme."),
    el("p", { class: "texte-doux texte-petit" }, "Les membres d'un projet s'invitent depuis l'écran Utilisateurs de ce projet."),
  );
}

const AIDE_FOURNISSEURS =
  "Imposée : la liste de l'organisme est recopiée entière dans chaque projet. Propre à chaque projet : chacun ajoute les fournisseurs dont il a besoin, pris dans la base de l'organisme ou créés « à valider », et la base rassemble ceux de tous les projets. La fiche d'un fournisseur reste commune. Revenir à la liste imposée n'est possible que si aucun projet n'en a retiré.";

function reglagesOrganisme(org, rafraichir) {
  const libres = Boolean(org.fournisseurs_libres);
  const unite = org.saisie_budget ?? "HT";
  const liste = libres ? "Liste propre à chaque projet" : "Liste imposée par l'organisme";
  const fournisseurs = ligneParametres("Ouvrir la liste des fournisseurs",
    org.a_valider == null ? "Fiches et validation" : `Fiches et validation · ${org.a_valider} à valider`,
    `/p/${org.fournisseurs}/#/parametres?onglet=fournisseurs`);
  if (!org.gestion) return fournisseurs;

  // Chaque formulaire écrit sa seule famille, sans renvoyer les autres valeurs.
  function famille(cle, titre, resume, champ, valeurs) {
    return panneauRepliable(cle, titre, resume, reglage([champ], async (champs) => {
      await api.patchOrganisme(org.code, valeurs(champs));
      await rafraichir();
    }));
  }

  return el("section", {},
    el("h2", {}, "Réglages de l'organisme"),
    el("div", { class: "familles-reglages" },
      famille("nom", "Nom de l'organisme", org.nom,
        ["Nom", champTexte("nom", org.nom, { maxlength: "80" }), { requis: true }],
        (champs) => ({ nom: champs.nom.value.trim() })),
      famille("unite", "Saisie des budgets", `${unite} pour les dossiers et les projets`,
        ["Budgets saisis en", champChoix("saisie_budget", [["HT", "HT"], ["TTC", "TTC"]], unite), {
          aide: "Les budgets restent calculés en HT. Chaque dossier applique son taux de TVA par défaut.",
        }], (champs) => ({ saisie_budget: champs.saisie_budget.value })),
      panneauMembres(org, rafraichir),
      famille("liste", "Qui tient la liste des fournisseurs", liste,
        ["Fournisseurs", champChoix("fournisseurs_libres", [
          ["impose", "Liste imposée à tous les projets"], ["libre", "Liste propre à chaque projet"],
        ], libres ? "libre" : "impose"), { aide: AIDE_FOURNISSEURS }],
        (champs) => ({ fournisseurs_libres: champs.fournisseurs_libres.value === "libre" })),
      fournisseurs,
      org.compte.admin_serveur ? panneauRepliable("retrait", "Supprimer l'organisme",
        `${org.nom} · ${org.dossiers.length} dossier(s) et la liste des fournisseurs`,
        zoneSuppression("Supprimer l'organisme", org.code,
          `Supprimer l'organisme « ${org.nom} », ses ${org.dossiers.length} dossier(s), tous leurs projets et sa liste de fournisseurs ?`,
          async (confirmation) => {
            await api.supprimerOrganisme(org.code, confirmation);
            window.location.assign("/");
          })) : null));
}

function bilanDossier(dossier) {
  const { enveloppe_ht: enveloppe, budget_ht: budgets } = dossier;
  const depasse = enveloppe != null && budgets != null && budgets - enveloppe >= 0.005;
  return el("section", { class: "panneau commun__dossier" },
    titreDossier(dossier, dossier.nb_projets),
    signauxAchats(dossier.code, dossier.achats, enveloppe),
    el("div", {},
      el("div", { class: "ligne-budget" }, "Enveloppe HT",
        el("strong", { class: enveloppe ? "" : "texte-doux" }, formatMontant(enveloppe) || "Non fixée")),
      el("div", { class: "ligne-budget" }, "Budgets connus des projets HT",
        el("strong", { class: depasse ? "texte-alerte" : budgets ? "" : "texte-doux" }, formatMontant(budgets) || "—")),
      enveloppe > 0 && budgets != null
        ? el("progress", { class: "barre barre--fine", max: enveloppe, value: budgets, "aria-label": "Enveloppe répartie" })
        : null));
}

export async function afficherOrganisme(code, { contenu, fil }) {
  const rafraichir = () => afficherOrganisme(code, { contenu, fil });
  const org = await api.getOrganisme(code);
  afficherCompte(org.compte);
  fil.replaceChildren(el("span", {}, org.nom));
  document.title = `${org.nom} · Nomentrace`;
  contenu.replaceChildren(
    el("div", { class: "titre-section" },
      el("h1", {}, org.nom),
      org.gestion ? el("button", { type: "button", class: "bouton bouton--discret", onclick: () => nouveauDossier(org, rafraichir) }, "Nouveau dossier") : null,
      org.a_valider ? el("a", { class: "bouton bouton--discret", href: `/p/${org.fournisseurs}/#/parametres?onglet=fournisseurs` },
        `${org.a_valider} fournisseur${org.a_valider > 1 ? "s" : ""} à valider`) : null),
    org.dossiers.length
      ? el("section", { class: "comparaison-dossiers", "aria-label": "Dossiers" }, org.dossiers.map(bilanDossier))
      : el("p", { class: "texte-doux" }, "Aucun dossier."),
    reglagesOrganisme(org, rafraichir));
}
