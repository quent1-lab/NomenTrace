// Page du dossier et registre des commandes (#/commandes).

import { api } from "../api.js";
import { formatMontant, formatPourcent, lireNombre } from "../format.js";
import { champChoix, champNombre, champTexte, suivreModifications } from "../formulaire.js";
import { encartInvitation } from "../invitation.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { afficherErreur, afficherInformation, el, masquerErreur } from "../ui.js";
import { panneauCommunes } from "./communes.js";
import { creerRegistre, telephone } from "./registre.js";
import {
  afficherCompte, carteProjet, codeDepuis, formulairePanneau, icone, libelleAcces, lienCommandes, ligneParametres,
  nomProjet, outil, ouvrirMenu, panneauRepliable, reglage, signauxAchats, zoneSuppression,
} from "./elements.js";

function prefixeDepuis(nom) {
  return codeDepuis(nom).replace(/-/g, "").toUpperCase().slice(0, 10);
}

function nouveauProjet(dossier, rafraichir) {
  const equipe = champTexte("nom_equipe", "", { maxlength: "80" });
  const code = champTexte("code", "", { maxlength: "40" });
  const prefixe = champTexte("prefixe_id", "", { maxlength: "10" });
  equipe.addEventListener("input", () => {
    code.value = codeDepuis(equipe.value);
    prefixe.value = prefixeDepuis(equipe.value);
  });
  const formulaire = formulairePanneau(
    [
      dossier.nom_projet
        ? ["Nom du projet", champTexte("nom_projet", dossier.nom_projet, { disabled: true }), { aide: "Imposé par le dossier." }]
        : ["Nom du projet", champTexte("nom_projet", "", { maxlength: "80" }), { aide: "Le dossier n'en impose pas : modifiable ensuite dans les paramètres du projet." }],
      ["Nom d'équipe", equipe, { requis: true }],
      ["Code d'adresse", code, { requis: true, aide: "Figé après la création." }],
      ["Préfixe d'identifiant", prefixe, { requis: true, aide: "Majuscules et chiffres, figé après la création." }],
      ["Reprendre de", champChoix("modele", dossier.projets.map((c) => [c.code, nomProjet(c)]), null, { vide: "Aucun projet (départ vide)" }), {
        aide: "Reprend ses statuts d'appro et de choix et son arborescence d'ensembles, sans ses composants.",
      }],
      ["Administrateur du projet (adresse, facultatif)", champTexte("admin_identifiant", "", { type: "email", autocomplete: "off" }), {
        aide: "Reçoit un lien d'invitation ; un compte existant reçoit seulement l'accès.",
      }],
    ],
    "Créer le projet",
    async (champs, form) => {
      const admin = champs.admin_identifiant.value.trim();
      const cree = await api.createProjet(dossier.code, {
        nom_equipe: champs.nom_equipe.value.trim(),
        code: champs.code.value.trim(),
        prefixe_id: champs.prefixe_id.value.trim(),
        nom_projet: dossier.nom_projet ? null : champs.nom_projet.value.trim() || null,
        admin_identifiant: admin || null,
        modele: champs.modele.value || null,
      });
      await rafraichir();
      if (cree.invitation && !cree.invitation.existant) {
        form.replaceChildren(encartInvitation(cree.invitation.utilisateur.nom, cree.invitation));
      } else {
        fermerPanneau({ silencieux: true });
      }
    },
  );
  ouvrirPanneau("Nouveau projet", formulaire);
  equipe.focus();
}

// Unité de saisie des budgets, choisie par l'organisme : clé envoyée et suffixe affiché.
function unite(dossier) {
  return dossier.saisie_budget === "TTC" ? { cle: "budget_ttc", suffixe: "TTC" } : { cle: "budget_ht", suffixe: "HT" };
}

function equivalentHt(dossier, montantHt) {
  return dossier.saisie_budget === "TTC" && montantHt != null ? ` Soit ${formatMontant(montantHt)} HT.` : "";
}

function fixerBudget(dossier, carte, rafraichir) {
  const { cle, suffixe } = unite(dossier);
  const impose = Boolean(carte.resume?.budget_impose);
  const budget = champNombre(cle, impose ? (carte.resume?.[cle] ?? null) : null, 2);
  const actuel = !impose && carte.resume?.[cle] != null ? ` Le projet a fixé le sien : ${formatMontant(carte.resume[cle])} ${suffixe}.` : "";
  const formulaire = formulairePanneau(
    [[`Budget ${suffixe}`, budget, { aide: `Fixé ici, il s'impose au projet. Laisser vide pour le rendre au projet, qui garde le dernier montant.${actuel}${impose ? equivalentHt(dossier, carte.resume?.budget_ht) : ""}` }]],
    "Enregistrer",
    async (champs) => {
      const valeur = lireNombre(champs[cle].value);
      if (Number.isNaN(valeur)) throw new Error("Budget illisible.");
      await api.patchProjet(carte.code, { [cle]: valeur });
      fermerPanneau({ silencieux: true });
      await rafraichir();
    },
  );
  suivreModifications(formulaire);
  ouvrirPanneau(`Budget de ${nomProjet(carte)}`, formulaire);
  budget.focus();
}

// Nom d'équipe et retrait d'un projet, pour qui gère l'organisme.
function modifierProjet(dossier, carte, rafraichir) {
  const equipe = champTexte("nom_equipe", carte.nom_equipe ?? "", { maxlength: "80" });
  const formulaire = formulairePanneau(
    [["Nom d'équipe", equipe, { aide: `Affiché après le nom du projet. Le code d'adresse (${carte.code}) ne change pas.` }]],
    "Enregistrer",
    async (champs) => {
      await api.patchProjet(carte.code, { nom_equipe: champs.nom_equipe.value.trim() || null });
      fermerPanneau({ silencieux: true });
      await rafraichir();
    },
  );
  suivreModifications(formulaire);
  const retirer = el("button", { type: "button", class: "bouton bouton--danger" }, "Retirer le projet");
  retirer.addEventListener("click", async () => {
    const question =
      `Retirer le projet « ${nomProjet(carte)} » ?

` +
      "Vide (ni composant, ni commande, ni mouvement de stock, ni document), il est supprimé : " +
      "une sauvegarde est prise et ses fichiers partent à la corbeille du serveur. " +
      "Sinon, il est seulement archivé : masqué, ses données gardées.";
    if (!confirm(question)) return;
    try {
      const resultat = await api.retirerProjet(carte.code);
      fermerPanneau({ silencieux: true });
      masquerErreur();
      await rafraichir();
      afficherInformation(
        resultat.action === "archive" ? `Projet archivé : il contient encore ${resultat.traces.join(", ")}.` : "Projet supprimé.",
      );
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  const definitif = dossier.compte?.admin_serveur
    ? zoneSuppression("Supprimer définitivement", carte.code, `Supprimer le projet « ${nomProjet(carte)} » et tout son contenu ?`, async (confirmation) => {
        await api.supprimerProjet(carte.code, confirmation);
        fermerPanneau({ silencieux: true });
        await rafraichir();
        afficherInformation("Projet supprimé : ses fichiers sont dans la corbeille du serveur.");
      })
    : null;
  ouvrirPanneau(
    `Projet ${nomProjet(carte)}`,
    el("div", {}, formulaire, el("section", { class: "zone-retrait" }, el("h3", {}, "Retirer le projet"), el("p", { class: "texte-doux texte-petit" }, "Supprimé s'il est vide, archivé sinon."), retirer), definitif),
  );
  equipe.focus();
}

function projetDuDossier(dossier, carte, rafraichir) {
  const gestion = dossier.gestion && !carte.hors_ligne;
  const aJour = dossier.a_jour?.[carte.code];
  const etat = dossier.gestion && aJour != null && !aJour
    ? el("span", { class: "etiquette etiquette--attention" }, "Réglages communs en retard") : null;
  const nom = nomProjet(carte);
  const bouton = (titre, action) => el("button", {
    type: "button", class: "bouton bouton--discret",
    "aria-label": `${titre} · ${nom}`, onclick: () => action(dossier, carte, rafraichir),
  }, titre);
  const menu = gestion ? outil("menu", `Gérer ${nom}`, () => {
    const impose = carte.resume?.budget_impose;
    ouvrirMenu(nom, el("div", { class: "commun-pile" },
      el("span", { class: "texte-doux" }, libelleAcces(carte.acces),
        carte.resume?.budget_ht != null ? ` · Budget fixé par le ${impose ? "dossier" : "projet"}` : null),
      bouton("Renommer ou retirer", modifierProjet),
      bouton(impose ? "Modifier le budget" : "Fixer le budget", fixerBudget)), menu);
  }) : null;
  return carteProjet(carte, menu, { ttc: dossier.saisie_budget === "TTC", etat, appro: true });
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

function panneauResponsables(dossier, rafraichir) {
  const lignes = dossier.responsables.map((r) =>
    el(
      "li",
      { class: "ligne-compacte" },
      el("span", {}, r.nom),
      dossier.gestion
        ? el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => agir(() => api.retirerResponsable(dossier.code, r.id), rafraichir) }, "Retirer")
        : null,
    ),
  );
  const pris = new Set(dossier.responsables.map((r) => r.id));
  const candidats = dossier.candidats.filter((c) => !pris.has(c.id));
  const choix = champChoix("candidat", candidats.map((c) => [String(c.id), c.nom]), null, { vide: "Choisir un membre" });
  choix.setAttribute("aria-label", "Nouveau responsable achats");
  return panneauRepliable("responsables", "Responsables achats",
    lignes.length ? dossier.responsables.map((r) => r.nom).join(", ") : "Aucun responsable achats",
    lignes.length ? el("ul", { class: "liste-simple" }, lignes) : el("p", { class: "texte-doux" }, "Aucun responsable achats."),
    dossier.gestion && candidats.length
      ? el(
          "div",
          { class: "formulaire-ligne" },
          choix,
          el("button", { type: "button", class: "bouton bouton--discret", onclick: () => choix.value && agir(() => api.addResponsable(dossier.code, Number(choix.value)), rafraichir) }, "Ajouter"),
        )
      : null,
  );
}

const AIDE_PARTAGE =
  "À la création d'un composant, chaque équipe se voit proposer les références qui ressemblent chez les autres équipes du dossier, avec leurs fiches techniques. Aucune liste n'est montrée en entier ; quantités, commandes et identifiants restent propres à chaque équipe.";

function reglagesDossier(dossier, rafraichir) {
  const { cle, suffixe } = unite(dossier);
  const { reference, gestion } = dossier;
  const etats = Object.values(dossier.a_jour ?? {});
  const synchronisation = etats.length
    ? `Projets à jour · ${etats.filter(Boolean).length} sur ${etats.length}`
    : dossier.projets.length ? "État des projets indisponible" : "Aucun projet";
  function famille(id, titre, resume, champs, valeurs) {
    if (!gestion) return null;
    return panneauRepliable(id, titre, resume, reglage(champs, async (saisie) => {
      await api.patchDossier(dossier.code, valeurs(saisie));
      await rafraichir();
    }));
  }
  const noms = famille("noms", "Noms du dossier et des projets",
    `${dossier.nom} · ${dossier.nom_projet || "Nom libre dans chaque projet"}`, [
      ["Nom du dossier", champTexte("nom", dossier.nom, { maxlength: "80" }), { requis: true }],
      ["Nom du projet", champTexte("nom_projet", dossier.nom_projet ?? "", { maxlength: "80" }),
        { aide: "Imposé à tous les projets du dossier. Laisser vide pour que chaque projet choisisse le sien." }],
    ], (champs) => ({ nom: champs.nom.value.trim(), nom_projet: champs.nom_projet.value.trim() || null }));
  const budget = famille("budget", "Enveloppe du dossier",
    dossier[cle] == null ? "Non fixée" : `${formatMontant(dossier[cle])} ${suffixe}`,
    [[`Enveloppe budgétaire ${suffixe}`, champNombre(cle, dossier[cle] ?? null, 2), {
      aide: `Budget global à répartir entre les projets. Laisser vide pour retirer l'enveloppe.${equivalentHt(dossier, dossier.budget_ht)}`,
    }]], (champs) => {
      const montant = lireNombre(champs[cle].value);
      if (Number.isNaN(montant)) throw new Error("Enveloppe budgétaire illisible.");
      return { [cle]: montant };
    });
  const partage = dossier.partage_composants ? "Composants mis en commun" : "Composants non partagés";
  const composants = gestion
    ? famille("partage", "Partage des composants", partage, [["Mettre en commun les composants",
        el("input", { type: "checkbox", name: "partage_composants", checked: Boolean(dossier.partage_composants) }),
        { aide: AIDE_PARTAGE }]], (champs) => ({ partage_composants: champs.partage_composants.checked }))
    : panneauRepliable("partage", "Partage des composants", partage,
        el("p", { class: "etat-partage" }, "Réglé par l'organisme pour ce dossier. ", AIDE_PARTAGE));
  const suppression = gestion && dossier.compte.admin_serveur
    ? panneauRepliable("retrait", "Supprimer le dossier", `${dossier.nom} · ${dossier.projets.length} projet(s)`,
        zoneSuppression("Supprimer le dossier", dossier.code,
          `Supprimer le dossier « ${dossier.nom} », ses ${dossier.projets.length} projet(s) et ses paramètres communs ?`,
          async (confirmation) => {
            await api.supprimerDossier(dossier.code, confirmation);
            window.location.assign(`/o/${dossier.organisme.code}/`);
          }))
    : null;
  return el("div", { class: "familles-reglages" },
    budget, panneauAutonomie(dossier, rafraichir), composants, panneauResponsables(dossier, rafraichir),
    reference ? ligneParametres("Paramètres communs", synchronisation,
      `/p/${reference}/#/parametres`) : null,
    reference ? ligneParametres("Planning du dossier", `Périodes, jalons et pauses de ${dossier.nom}`,
      `/p/${reference}/#/parametres?onglet=planning`) : null,
    noms, suppression);
}

// Autonomie des projets (ACH-11) : chaque famille de réglages imposée par le dossier ou
// libre dans chaque projet. Le serveur refuse le retour à « imposé » quand un projet a ses
// propres réglages, que l'alignement modifierait.
const FAMILLES = [
  ["blocs", "Blocs"],
  ["listes", "Listes de valeurs", "Mode d'appro, criticité, types de mouvement et de frais."],
  ["attributs", "Attributs"],
  ["etablissement", "Structure", "TVA, coordonnées, logo, suivi du service achats, champs obligatoires, taille des documents."],
];
const AIDE_AUTONOMIE =
  "Imposé : réglé dans les paramètres communs et recopié dans chaque projet. Libre : chaque projet garde sa copie et la modifie lui-même. Revenir à « imposé » n'est possible que si aucun projet n'a modifié la sienne.";

function panneauAutonomie(dossier, rafraichir) {
  const libres = dossier.libres ?? {};
  const familles = FAMILLES.filter(([famille]) => libres[famille]).map(([, libelle]) => libelle.toLowerCase());
  const resume = familles.length ? `Libre dans chaque projet · ${familles.join(", ")}` : "Tout est imposé par le dossier";
  if (!dossier.gestion) {
    return panneauRepliable("autonomie", "Autonomie des projets", resume,
      el("ul", { class: "liste-simple" }, FAMILLES.map(([famille, libelle]) =>
        el("li", { class: "ligne-compacte" }, el("span", {}, libelle),
          el("span", { class: "texte-doux" }, libres[famille] ? "Libre dans le projet" : "Imposé par le dossier")))),
      el("p", { class: "texte-doux texte-petit" }, "Réglé par l'organisme."));
  }
  const options = [["impose", "Imposé par le dossier"], ["libre", "Libre dans chaque projet"]];
  const formulaire = reglage(
    FAMILLES.map(([famille, libelle, aide]) => [libelle, champChoix(famille, options, libres[famille] ? "libre" : "impose"), aide ? { aide } : {}]),
    async (champs) => {
      const voulu = {};
      for (const [famille] of FAMILLES) {
        const libre = champs[famille].value === "libre";
        if (libre !== Boolean(libres[famille])) voulu[famille] = libre;
      }
      if (!Object.keys(voulu).length) return;
      await api.patchDossier(dossier.code, { libres: voulu });
      await rafraichir();
    },
  );
  return panneauRepliable("autonomie", "Autonomie des projets", resume, el("p", { class: "texte-doux texte-petit" }, AIDE_AUTONOMIE), formulaire);
}

function bilanDossier(dossier, lecture, commandes) {
  const { suffixe } = unite(dossier);
  const valeur = (base) => dossier[`${base}_${suffixe.toLowerCase()}`];
  const budget = {
    suffixe, enveloppe: valeur("budget"), reste: valeur("budget_reste"),
    budgets: dossier.projets.some((c) => c.resume?.budget_ht != null) ? valeur("budget_reparti") : null,
  };
  const suivi = el("div", { class: "cadre-commun", role: "status" }, "Chargement des achats…");
  function rendre(achats, erreur) {
    suivi.replaceChildren(signauxAchats(dossier.code, achats, dossier.budget_ht, budget, erreur));
    if (suffixe === "TTC") suivi.append(el("p", { class: "texte-doux texte-petit" },
      budget.enveloppe == null ? "" : `Enveloppe ${formatMontant(budget.enveloppe)} TTC. `,
      `TVA ${formatPourcent(dossier.taux_tva * 100, 1)}. Calcul en HT.`));
  }
  lecture.then(({ totaux, complet }) => {
    commandes.replaceChildren(...lienCommandes(dossier, totaux.nb).childNodes);
    rendre({ ...totaux, complet });
  }).catch((erreur) => rendre(null, erreur.message));
  return suivi;
}

function sectionProjets(dossier, rafraichir) {
  return el("section", {},
    el("div", { class: "titre-commun" }, el("h2", {}, "Projets"),
      dossier.gestion ? el("button", { type: "button", class: "bouton bouton--discret", onclick: () => nouveauProjet(dossier, rafraichir) }, icone("plus"), "Nouveau projet") : null),
    dossier.projets.length
      ? el("div", { class: "cadre-commun" }, dossier.projets.map((carte) => projetDuDossier(dossier, carte, rafraichir)))
      : el("p", { class: "texte-doux" }, "Aucun projet dans ce dossier."));
}

// accueil.js rappelle afficherDossier à chaque changement de hash, sauf sur la fiche
// complète d'une commune. Les filtres parcourent le registre déjà chargé.
let registre = null;
telephone.addEventListener("change", () => registre?.rendreListe());
const surCommandes = () => window.location.hash.split("?")[0] === "#/commandes";
window.addEventListener("hashchange", () => {
  if (registre && !surCommandes()) {
    fermerPanneau({ silencieux: true });
    registre = null;
  }
});

export async function afficherDossier(code, { contenu, fil }) {
  const adresse = window.location.hash;
  if (surCommandes() && registre) return registre.afficher();
  const rafraichir = () => afficherDossier(code, { contenu, fil });
  const dossier = await api.getDossier(code);
  if (adresse !== window.location.hash) return;
  const organisme = { href: `/o/${dossier.organisme.code}/`, titre: `Retour à ${dossier.organisme.nom}` };
  afficherCompte(dossier.compte, { retour: surCommandes() ? { href: "#/", titre: "Retour au dossier" } : organisme });
  fil.replaceChildren();
  if (surCommandes()) {
    fermerPanneau({ silencieux: true });
    document.title = `Commandes · ${dossier.nom} · Nomentrace`;
    registre = creerRegistre(dossier, contenu);
    return registre.charger();
  }
  document.title = `${dossier.nom} · Nomentrace`;
  const lecture = api.getRegistreAchats(code);
  const commandes = lienCommandes(dossier);
  const titre = "Réglages du dossier";
  const ouvrir = () => ouvrirMenu(titre, reglagesDossier(dossier, rafraichir), reglages);
  const reglages = el("button", { type: "button", class: "ligne-commune cadre-commun", onclick: ouvrir },
    icone("filtre"), el("strong", { class: "commun-texte" }, titre), icone("droite"));
  const panneau = document.querySelector(".panneau-lateral__corps:has(.familles-reglages)");
  contenu.replaceChildren(
    el("div", { class: "titre-commun" }, el("h1", {}, dossier.nom), commandes),
    el("div", { class: "commun-duo" },
      el("div", { class: "commun-pile" }, bilanDossier(dossier, lecture, commandes), sectionProjets(dossier, rafraichir)),
      el("div", { class: "commun-pile" }, panneauCommunes(code), reglages)));
  if (panneau) {
    const position = panneau.scrollTop;
    ouvrir();
    document.querySelector(".panneau-lateral__corps").scrollTop = position;
  }
}
