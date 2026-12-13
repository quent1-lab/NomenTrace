// Écran paramètres (#/parametres?onglet=…) : projet, blocs, ensembles, fournisseurs, listes de
// valeurs, export et sauvegardes.

import { api, lienLogo } from "../api.js";
import { formatDate, formatNombre } from "../format.js";
import { champChoix, champNombre, champTexte, champZone, lireFormulaire, ligneChamp, suivreModifications } from "../formulaire.js";
import { lienRoute, remplacerRoute } from "../router.js";
import { afficherErreur, el, enregistrerFichier, masquerErreur } from "../ui.js";
import { afficherOngletBlocs, afficherOngletEnsembles, afficherOngletFournisseurs } from "./parametres_entites.js";
import { afficherOngletAttributs } from "./parametres_attributs.js";
import { afficherOngletHistorique } from "./parametres_historique.js";
import { afficherOngletIa } from "./parametres_ia.js";
import { afficherListes } from "./parametres_listes.js";
import { afficherOngletPlanning } from "./parametres_planning.js";
import { afficherOngletUtilisateurs } from "./parametres_utilisateurs.js";
import { aPermission, budgetLibre, chargerSession, dossierReference, estAdmin, familleImposee, familleLibre, modeLocal, nomLibre, reglagesImposes, saisieBudget, typeReference } from "../session.js";

// [code, titre, affichage, visible ?] : les onglets de réglage sont réservés à l'administrateur,
// sauf Attributs, ouvert aussi aux contributeurs qui ont la permission.
// La référence d'un dossier (paramètres communs) n'a que ses réglages imposés ; celle d'un
// organisme, que sa liste de fournisseurs.
const horsReference = () => !dossierReference();
const horsOrganisme = () => typeReference() !== "organisme";
const ONGLETS = [
  ["projet", "Projet", afficherOngletProjet, horsOrganisme],
  ["blocs", "Blocs", afficherOngletBlocs, horsOrganisme],
  ["ensembles", "Ensembles", afficherOngletEnsembles, horsReference],
  ["fournisseurs", "Fournisseurs", afficherOngletFournisseurs, () => !dossierReference() || !horsOrganisme()],
  ["listes", "Listes de valeurs", afficherListes, () => estAdmin() && horsOrganisme()],
  ["attributs", "Attributs", afficherOngletAttributs, () => aPermission("attributs") && horsOrganisme()],
  ["utilisateurs", "Utilisateurs", afficherOngletUtilisateurs, () => estAdmin() && !modeLocal() && horsReference()],
  ["ia", "Assistant IA", afficherOngletIa, () => horsReference() && horsOrganisme()],
  ["planning", "Planning", afficherOngletPlanning, () => Boolean(dossierReference()) && horsOrganisme() && estAdmin()],
  ["historique", "Historique", afficherOngletHistorique, () => true],
  ["sauvegardes", "Export et sauvegardes", afficherOngletSauvegardes, horsReference],
];

// L'en-tête (nom du projet) se relit aussitôt après une modification du projet.
function signalerProjetModifie() {
  window.dispatchEvent(new Event("nomentrace:projet"));
}

function message(texte, classe = "message-info") {
  return el("p", { class: `message ${classe}` }, texte);
}

// --- Projet -----------------------------------------------------------------------------------

const DESCRIPTION_PROJET = { nom_projet: "texte", prefixe_id: "texte", budget_ht: "montant", taux_tva_defaut: "taux", taille_max_document_mo: "entier" };
// La référence d'un dossier n'affiche que ces champs : ni nom, ni préfixe, ni budget.
const DESCRIPTION_REFERENCE = { taux_tva_defaut: "taux", taille_max_document_mo: "entier" };
const LIBELLES_PROJET = { budget_ht: "Budget HT", budget_ttc: "Budget TTC", taux_tva_defaut: "TVA par défaut", taille_max_document_mo: "Taille maximale d'un document" };

// Structure qui achète (école, association, entreprise…) : coordonnées reprises dans l'en-tête
// des demandes de devis envoyées aux fournisseurs. Les clés stockées gardent leur nom d'origine.
const CHAMPS_ETABLISSEMENT = [
  ["etablissement_nom", "Nom de la structure", "texte"],
  ["siret", "SIRET", "texte"],
  ["numero_tva", "N° de TVA intracommunautaire", "texte"],
  ["adresse_livraison", "Adresse de livraison", "zone"],
  ["adresse_facturation", "Adresse de facturation", "zone"],
  ["contact_achats_nom", "Contact achats", "texte"],
  ["contact_achats_mail", "Adresse mail du contact", "texte"],
  ["contact_achats_tel", "Téléphone du contact", "texte"],
  ["mentions_facture", "Mentions pour la facture", "zone", "Ce que le fournisseur doit reporter sur sa facture : code service, numéro de commande, exonération de TVA…"],
];
// Classeur de suivi tenu par un service achats, en aller-retour : option du projet.
const OPTIONS_SUIVI = [["1", "Activé"], ["0", "Désactivé"]];

function sectionEtablissement(parametres) {
  const retour = el("div");
  const formulaire = el(
    "form",
    { class: "formulaire formulaire--reglages", novalidate: true },
    CHAMPS_ETABLISSEMENT.map(([cle, libelle, type, aide]) =>
      ligneChamp(libelle, type === "zone" ? champZone(cle, parametres[cle] ?? "") : champTexte(cle, parametres[cle] ?? ""), { aide }),
    ),
    ligneChamp("Suivi du service achats", champChoix("suivi_service_achats", OPTIONS_SUIVI, parametres.suivi_service_achats === "0" ? "0" : "1"), {
      aide: "Pour une structure dont un service achats passe les commandes et tient son propre classeur : Nomentrace le complète et en relit les dates et montants.",
    }),
    el("div", { class: "actions-formulaire" }, el("button", { type: "submit", class: "bouton" }, "Enregistrer")),
    retour,
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const modifs = {};
    for (const [cle] of CHAMPS_ETABLISSEMENT) {
      const valeur = formulaire.elements.namedItem(cle).value.trim() || null;
      if (valeur !== (parametres[cle] ?? null)) modifs[cle] = valeur;
    }
    const suivi = formulaire.elements.namedItem("suivi_service_achats").value;
    if (suivi !== (parametres.suivi_service_achats === "0" ? "0" : "1")) modifs.suivi_service_achats = suivi;
    if (!Object.keys(modifs).length) return retour.replaceChildren(message("Rien à enregistrer : aucune valeur n'a changé."));
    try {
      Object.assign(parametres, await api.patchParametres(modifs));
      masquerErreur();
      repartir();
      retour.replaceChildren(message("Coordonnées enregistrées.", "message-ok"));
      // Le suivi montre ou masque des boutons dans tout le projet : la session le relit.
      if ("suivi_service_achats" in modifs) await chargerSession();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  const repartir = suivreModifications(formulaire);
  if (!estAdmin()) formulaire.querySelectorAll("input, textarea, button").forEach((champ) => { champ.disabled = true; });
  return el("section", { class: "panneau" }, el("h2", {}, "Structure"), el("p", { class: "texte-doux texte-petit" }, "La structure qui achète : école, association, entreprise… Ses coordonnées sont reprises dans l'en-tête des demandes de devis."), formulaire);
}

function sectionLogo() {
  const zoneLogo = el("div", { class: "logo-etablissement" });
  rendreLogo(zoneLogo);
  return el("section", { class: "panneau" }, zoneLogo);
}

// Logo en tête des demandes de devis : aperçu, envoi d'une image PNG ou JPEG, retrait.
async function rendreLogo(zone) {
  let infos;
  try {
    infos = await api.getLogoInfos();
  } catch (erreur) {
    afficherErreur(erreur);
    return;
  }
  const fichier = el("input", { type: "file", accept: "image/png,image/jpeg", hidden: true });
  fichier.addEventListener("change", async () => {
    if (!fichier.files.length) return;
    const donnees = new FormData();
    donnees.append("fichier", fichier.files[0]);
    try {
      await api.envoyerLogo(donnees);
      masquerErreur();
      rendreLogo(zone);
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  const retirer = async () => {
    if (!confirm("Retirer le logo des demandes de devis ?")) return;
    try {
      await api.deleteLogo();
      rendreLogo(zone);
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  zone.replaceChildren(
    el("h2", {}, "Logo"),
    infos.present
      ? el("img", { class: "logo-etablissement__apercu", src: lienLogo(infos.modifie_le), alt: "Logo de la structure" })
      : el("p", { class: "texte-doux texte-petit" }, "Aucun logo : les demandes de devis n'en portent pas."),
    estAdmin()
      ? el("div", { class: "actions-formulaire" },
          fichier,
          infos.present ? el("button", { type: "button", class: "bouton bouton--discret", onclick: retirer }, "Retirer") : null,
          el("button", { type: "button", class: "bouton", onclick: () => fichier.click() }, infos.present ? "Remplacer…" : "Choisir une image…"),
        )
      : "",
    el("p", { class: "texte-doux texte-petit" }, "Image PNG ou JPEG, 2 Mo au plus, placée en haut à droite du PDF et du classeur Excel."),
  );
}

// Champs de base qu'un projet peut rendre obligatoires ; même liste que services/obligatoires.py.
const CHAMPS_OBLIGATOIRES = [
  ["lien_produit", "Lien produit"],
  ["fournisseur_nom", "Fournisseur"],
  ["ref_fabricant", "Réf fabricant"],
  ["fabricant", "Fabricant"],
  ["pu_releve", "PU relevé"],
];

// Chaque case s'enregistre aussitôt ; le serveur fait respecter la règle.
function sectionObligatoires(parametres) {
  const choisis = new Set((parametres.champs_obligatoires ?? "").split(",").filter(Boolean));
  const cases = CHAMPS_OBLIGATOIRES.map(([code, libelle]) => {
    const coche = el("input", { type: "checkbox", value: code, checked: choisis.has(code) });
    return el("label", { class: "filtre-case" }, coche, libelle);
  });
  const portee = champChoix(
    "champs_obligatoires_portee",
    [["achat", "aux composants en mode Achat"], ["tous", "à tous les composants"]],
    parametres.champs_obligatoires_portee ?? "achat",
  );
  const enregistrer = async (modifs) => {
    try {
      await api.patchParametres(modifs);
      masquerErreur();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  for (const label of cases) {
    label.querySelector("input").addEventListener("change", () =>
      enregistrer({ champs_obligatoires: cases.map((c) => c.querySelector("input")).filter((c) => c.checked).map((c) => c.value) }),
    );
  }
  portee.addEventListener("change", () => enregistrer({ champs_obligatoires_portee: portee.value }));
  const section = el(
    "section",
    { class: "panneau" },
    el("h2", {}, "Champs obligatoires des composants"),
    el("div", { class: "filtres" }, cases),
    ligneChamp("La règle s'applique", portee, {
      aide: "Les attributs obligatoires se règlent dans l'onglet Attributs. Un composant existant qui ne respecte pas la règle reste modifiable ; l'écran Nettoyage le signale.",
    }),
  );
  if (!estAdmin()) section.querySelectorAll("input, select").forEach((champ) => { champ.disabled = true; });
  return section;
}

async function afficherOngletProjet(cible) {
  const [parametres, limites] = await Promise.all([api.getParametres(), api.getLimitesEnvoi()]);
  const plafondMo = limites.envoi_max_octets / (1024 * 1024);
  const nombre = (texte) => (texte === null || texte === undefined ? null : Number(texte));
  const tva = nombre(parametres.taux_tva_defaut);
  const prefixe = champTexte("prefixe_id", parametres.prefixe_id ?? "", { maxlength: "10", autocomplete: "off" });
  prefixe.addEventListener("input", () => {
    prefixe.value = prefixe.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
  });
  const retour = el("div");
  const reference = Boolean(dossierReference());
  // Projet rangé qui choisit son nom : le nom a son propre panneau, hors du cadre verrouillé.
  const nomAPart = Boolean(reglagesImposes()) && nomLibre();
  const formulaire = el(
    "form",
    { class: "formulaire formulaire--reglages", novalidate: true },
    reference || nomAPart ? null : ligneChamp("Nom du projet", champTexte("nom_projet", parametres.nom_projet ?? ""), { requis: true }),
    reference
      ? null
      : ligneChamp("Préfixe des identifiants", prefixe, {
          requis: true,
          aide:
            "Lettres majuscules et chiffres. Il ne s'applique qu'aux composants créés ensuite : " +
            "les identifiants existants ne sont jamais renommés, car tout l'historique y est rattaché.",
        }),
    reference || (reglagesImposes() && budgetLibre()) ? null : ligneChamp("Budget HT", champNombre("budget_ht", nombre(parametres.budget_ht), 2)),
    ligneChamp("TVA par défaut (%)", champNombre("taux_tva_defaut", tva === null ? null : tva * 100, 1), {
      aide: "Sert à convertir en HT un prix relevé TTC quand le composant n'a pas de taux propre.",
    }),
    ligneChamp("Taille maximale d'un document (Mo)", champNombre("taille_max_document_mo", limites.document_max_octets / (1024 * 1024), 0), {
      aide: `Fiches techniques, devis, plans joints aux composants et aux commandes. Le serveur accepte au plus ${plafondMo} Mo par envoi.`,
    }),
    el("div", { class: "actions-formulaire" }, el("button", { type: "submit", class: "bouton" }, "Enregistrer")),
    retour,
  );
  suivreModifications(formulaire);
  if (!estAdmin()) {
    // Consultable par tous, modifiable par l'administrateur seulement.
    formulaire.querySelectorAll("input, select, textarea, button").forEach((champ) => {
      champ.disabled = true;
    });
  }
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const lu = lireFormulaire(formulaire, reference ? DESCRIPTION_REFERENCE : DESCRIPTION_PROJET, LIBELLES_PROJET);
    if (lu.erreur) return afficherErreur(lu.erreur);
    if (!reference && !nomAPart && !lu.valeurs.nom_projet) return afficherErreur("Le nom du projet est obligatoire.");
    if (!reference && !lu.valeurs.prefixe_id) return afficherErreur("Le préfixe des identifiants est obligatoire.");
    const taille = lu.valeurs.taille_max_document_mo;
    if (taille !== undefined && (taille === null || taille < 1 || taille > plafondMo)) {
      return afficherErreur(`La taille maximale d'un document va de 1 à ${plafondMo} Mo.`);
    }
    const modifs = {};
    for (const [cle, valeur] of Object.entries(lu.valeurs)) {
      const actuelle = cle === "nom_projet" || cle === "prefixe_id" ? parametres[cle] : cle === "taille_max_document_mo" ? limites.document_max_octets / (1024 * 1024) : nombre(parametres[cle]);
      const identique = typeof valeur === "number" && actuelle !== null ? Math.abs(valeur - actuelle) < 1e-9 : valeur === actuelle;
      if (!identique) modifs[cle] = valeur;
    }
    if (!Object.keys(modifs).length) return retour.replaceChildren(message("Rien à enregistrer : aucune valeur n'a changé."));
    if (
      modifs.prefixe_id &&
      parametres.prefixe_id &&
      !confirm(
        `Changer le préfixe « ${parametres.prefixe_id} » en « ${modifs.prefixe_id} » ?\n\n` +
          `Les prochains composants s'appelleront ${modifs.prefixe_id}-BLOC-001, etc. ` +
          `Les identifiants existants gardent l'ancien préfixe : ils ne sont pas renommés.`,
      )
    ) {
      return;
    }
    try {
      await api.patchParametres(modifs);
      masquerErreur();
      signalerProjetModifie();
      await afficherOngletProjet(cible);
      cible.querySelector("form").append(message("Paramètres enregistrés.", "message-ok"));
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  // Panneaux en colonnes qui se remplissent l'une après l'autre : pas de trou sous un
  // panneau court, quelle que soit la largeur de l'écran.
  const grille = el(
    "div",
    { class: "grille-reglages" },
    el("section", { class: "panneau" }, el("h2", {}, reference ? "Valeurs par défaut" : "Projet"), formulaire),
    sectionEtablissement(parametres),
    sectionLogo(),
    sectionObligatoires(parametres),
  );
  // Tout cet onglet vient du dossier dans un projet rangé : nom, préfixe figé, budget, TVA,
  // structure, logo. Le cadre désactivé couvre aussi ce qui s'affiche ensuite (logo).
  // Le nom et le budget restent au projet quand le dossier ne les fixe pas.
  if (!reglagesImposes()) return cible.replaceChildren(grille);
  if (familleLibre("etablissement")) {
    // Structure libre (ACH-11) : TVA, coordonnées, logo, champs obligatoires au projet ;
    // le préfixe reste figé, le nom et le budget suivent leur propre règle.
    for (const nom of ["prefixe_id", "nom_projet", "budget_ht"]) {
      const champ = formulaire.elements.namedItem(nom);
      if (champ) {
        champ.readOnly = true;
        champ.title = "Fixé par le dossier";
      }
    }
    return cible.replaceChildren(...[nomLibre() || budgetLibre() ? sectionLibre(parametres, cible) : null, grille].filter(Boolean));
  }
  cible.replaceChildren(
    ...[nomLibre() || budgetLibre() ? sectionLibre(parametres, cible) : null, el("fieldset", { class: "verrou", disabled: true }, grille)].filter(Boolean),
  );
}

// Paramètres communs : les familles laissées libres ne sont recopiées qu'aux projets neufs.
function bandeauReference() {
  const noms = { blocs: "blocs", listes: "listes de valeurs", attributs: "attributs", etablissement: "structure" };
  const libres = Object.keys(noms).filter((f) => familleLibre(f)).map((f) => noms[f]);
  const base = `Paramètres communs du dossier « ${dossierReference()} » : chaque modification est recopiée dans tous ses projets.`;
  if (!libres.length) return base;
  return `${base} Sauf ${libres.join(", ")} : libres dans chaque projet, ils ne servent que de modèle aux projets créés ensuite.`;
}

// Ce que le dossier et son organisme fixent à ce projet ; les familles libres n'y sont pas.
function bandeauImposes() {
  const fixes = [
    familleImposee("blocs") ? "Blocs" : null,
    familleImposee("listes") ? "listes imposées" : null,
    familleImposee("attributs") ? "attributs" : null,
    "fournisseurs",
    familleImposee("etablissement") ? "structure, logo, TVA, taille des documents" : null,
    nomLibre() ? null : "nom",
    budgetLibre() ? null : "budget",
  ].filter(Boolean);
  const texte = fixes.join(", ");
  return `${texte.charAt(0).toUpperCase()}${texte.slice(1)} sont fixés par le dossier « ${reglagesImposes()} » et son organisme.`;
}

// Projet rangé dont le dossier ne fixe pas le nom ou le budget : le projet règle les siens.
function sectionLibre(parametres, cible) {
  const dossier = reglagesImposes();
  const ttc = saisieBudget() === "TTC";
  const cle = ttc ? "budget_ttc" : "budget_ht";
  const description = {};
  if (nomLibre()) description.nom_projet = "texte";
  if (budgetLibre()) description[cle] = "montant";
  const montant = parametres[cle] == null ? null : Number(parametres[cle]);
  const formulaire = el(
    "form",
    { class: "formulaire formulaire--reglages", novalidate: true },
    nomLibre()
      ? ligneChamp("Nom du projet", champTexte("nom_projet", parametres.nom_projet ?? "", { maxlength: "80" }), { requis: true, aide: `Le dossier « ${dossier} » laisse chaque projet choisir son nom.` })
      : null,
    budgetLibre()
      ? ligneChamp(ttc ? "Budget TTC" : "Budget HT", champNombre(cle, montant, 2), {
          aide: `Le dossier « ${dossier} » n'a pas fixé de budget à ce projet. S'il en fixe un, il s'imposera.${ttc ? " Converti en HT au taux de TVA par défaut ; les calculs restent en HT." : ""}`,
        })
      : null,
    el("div", { class: "actions-formulaire" }, el("button", { type: "submit", class: "bouton" }, "Enregistrer")),
  );
  suivreModifications(formulaire);
  if (!estAdmin()) formulaire.querySelectorAll("input, button").forEach((c) => { c.disabled = true; });
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const lu = lireFormulaire(formulaire, description, LIBELLES_PROJET);
    if (lu.erreur) return afficherErreur(lu.erreur);
    if (nomLibre() && !lu.valeurs.nom_projet) return afficherErreur("Le nom du projet est obligatoire.");
    const modifs = {};
    if (nomLibre() && lu.valeurs.nom_projet !== parametres.nom_projet) modifs.nom_projet = lu.valeurs.nom_projet;
    const budget = lu.valeurs[cle];
    if (budgetLibre() && !(budget === montant || (budget != null && montant != null && Math.abs(budget - montant) < 0.005))) modifs[cle] = budget;
    if (!Object.keys(modifs).length) return;
    try {
      await api.patchParametres(modifs);
      masquerErreur();
      signalerProjetModifie();
      await afficherOngletProjet(cible);
      cible.querySelector("form").append(message("Enregistré.", "message-ok"));
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  return el("section", { class: "panneau" }, el("h2", {}, "Réglages propres au projet"), formulaire);
}

// --- Export et sauvegardes --------------------------------------------------------------------

function formatTaille(octets) {
  if (octets < 1024 * 1024) return `${formatNombre(octets / 1024, 0)} Ko`;
  return `${formatNombre(octets / (1024 * 1024), 1)} Mo`;
}

function formatHorodatage(iso) {
  return `${formatDate(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
}

// Bilan des fichiers joints après une restauration.
function texteDocuments(documents) {
  if (!documents) return "";
  const lignes = [];
  if (documents.remis.length) lignes.push(`${documents.remis.length} document(s) remis en place depuis la corbeille.`);
  if (documents.ranges_corbeille) lignes.push(`${documents.ranges_corbeille} fichier(s) inconnu(s) de cette sauvegarde rangé(s) dans la corbeille.`);
  if (documents.manquants.length) {
    lignes.push(`Fichier(s) introuvable(s), ni dans les documents ni dans la corbeille : ${documents.manquants.map((m) => m.nom).join(", ")}.`);
  }
  return lignes.length ? `\n\nDocuments joints : ${lignes.join(" ")}` : "";
}

async function restaurer(sauvegarde, rafraichir) {
  const quand = formatHorodatage(sauvegarde.date);
  if (!confirm(`Restaurer la sauvegarde du ${quand} ?\n\nToutes les modifications faites depuis seront remplacées.`)) return;
  if (
    !confirm(
      "Confirmer la restauration.\n\nL'état actuel est d'abord sauvegardé : " +
        "on pourra y revenir en restaurant cette nouvelle sauvegarde, en tête de liste.",
    )
  ) {
    return;
  }
  try {
    const resultat = await api.restaurerSauvegarde(sauvegarde.nom);
    masquerErreur();
    const migrations =
      resultat.version_sauvegarde < resultat.version_schema
        ? ` La sauvegarde datait du schéma ${resultat.version_sauvegarde} : elle a été mise à niveau (schéma ${resultat.version_schema}).`
        : "";
    alert(`Base restaurée depuis la sauvegarde du ${quand}.${migrations}${texteDocuments(resultat.documents)}\n\nL'état précédent est conservé dans ${resultat.securite}. La page va se recharger.`);
    window.location.reload();
  } catch (erreur) {
    afficherErreur(erreur);
    await rafraichir();
  }
}

// Bouton qui fait construire un fichier par le serveur puis le propose au téléchargement.
function boutonTelechargement(texte, telecharger, { enCours, principal = false } = {}) {
  const bouton = el("button", { type: "button", class: principal ? "bouton" : "bouton bouton--discret" }, texte);
  bouton.addEventListener("click", async () => {
    bouton.disabled = true;
    bouton.textContent = enCours ?? texte;
    try {
      enregistrerFichier(await telecharger());
      masquerErreur();
    } catch (erreur) {
      afficherErreur(erreur);
    } finally {
      bouton.disabled = false;
      bouton.textContent = texte;
    }
  });
  return bouton;
}

function sectionArchive() {
  return el(
    "section",
    { class: "panneau" },
    el("h2", {}, "Archive complète"),
    el(
      "p",
      { class: "texte-doux" },
      "La base et tous les documents joints dans un fichier .zip, à conserver hors de la machine.",
    ),
    el(
      "div",
      { class: "actions" },
      boutonTelechargement("Télécharger une archive complète", api.telechargerArchive, { enCours: "Préparation de l'archive…", principal: true }),
    ),
  );
}

function sectionCorbeille(corbeille, rafraichir) {
  const vider = async () => {
    const texte =
      `Vider la corbeille des documents (${corbeille.nb_fichiers} fichier(s), ${formatTaille(corbeille.taille)}) ?\n\n` +
      "Les fichiers sont effacés définitivement : une sauvegarde plus ancienne qui les cite ne pourra plus les remettre en place.";
    if (!confirm(texte)) return;
    try {
      await api.viderCorbeille();
      masquerErreur();
      await rafraichir();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  return el(
    "section",
    { class: "panneau" },
    el(
      "div",
      { class: "titre-section" },
      el("h2", {}, "Corbeille des documents"),
      corbeille.nb_fichiers ? el("button", { type: "button", class: "bouton bouton--danger", onclick: vider }, "Vider la corbeille") : null,
    ),
    el(
      "p",
      { class: "texte-doux" },
      "Un fichier joint n'est jamais effacé : quand sa commande est supprimée, il part dans la corbeille, " +
        "d'où une restauration le remet en place.",
    ),
    el("p", {}, corbeille.nb_fichiers ? `${corbeille.nb_fichiers} fichier(s), ${formatTaille(corbeille.taille)}.` : "La corbeille est vide."),
  );
}

function sectionExport(retour) {
  const bouton = el("button", { type: "button", class: "bouton si-ecriture" }, "Exporter maintenant");
  bouton.addEventListener("click", async () => {
    bouton.disabled = true;
    try {
      const resultat = await api.exporter();
      masquerErreur();
      retour.replaceChildren(
        resultat.statut === "ok"
          ? message("Export écrit : echange/exports/nomenclature.xlsx.", "message-ok")
          : message("Le fichier d'export est ouvert dans Excel : il sera réécrit dès sa fermeture.", "message-attention"),
      );
    } catch (erreur) {
      afficherErreur(erreur);
    } finally {
      bouton.disabled = false;
    }
  });
  return el(
    "section",
    { class: "panneau" },
    el("h2", {}, "Export Excel"),
    el(
      "p",
      { class: "texte-doux" },
      "Réécrit quelques secondes après chaque modification. C'est une copie de lecture : ce qu'on y change ne revient pas dans l'outil.",
    ),
    el(
      "div",
      { class: "actions" },
      bouton,
      boutonTelechargement("Télécharger l'Excel global", api.telechargerExcelGlobal, { enCours: "Préparation du classeur…" }),
    ),
    retour,
  );
}

async function afficherOngletSauvegardes(cible) {
  const rafraichir = () => afficherOngletSauvegardes(cible);
  const retourExport = el("div");
  // Archive, sauvegardes et corbeille contiennent toute la base : administrateur seulement.
  if (!estAdmin()) return cible.replaceChildren(sectionExport(retourExport));
  const [sauvegardes, corbeille] = await Promise.all([api.getSauvegardes(), api.getCorbeille()]);
  const retourSauvegarde = el("div");
  const sauvegarder = el("button", { type: "button", class: "bouton" }, "Sauvegarder maintenant");
  sauvegarder.addEventListener("click", async () => {
    sauvegarder.disabled = true;
    try {
      const { nom } = await api.createSauvegarde();
      masquerErreur();
      await rafraichir();
      cible.querySelector(".retour-sauvegarde").replaceChildren(message(`Sauvegarde créée : ${nom}.`, "message-ok"));
    } catch (erreur) {
      afficherErreur(erreur);
      sauvegarder.disabled = false;
    }
  });
  retourSauvegarde.className = "retour-sauvegarde";
  const lignes = sauvegardes.map((s, rang) =>
    el(
      "tr",
      {},
      el("td", {}, formatHorodatage(s.date), rang === 0 ? el("span", { class: "etiquette etiquette--espace" }, "la plus récente") : null),
      el("td", { class: "texte-doux" }, s.nom),
      el("td", { class: "nombre" }, formatTaille(s.taille)),
      el("td", { class: "nombre" }, el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: () => restaurer(s, rafraichir) }, "Restaurer")),
    ),
  );
  cible.replaceChildren(
    sectionExport(retourExport),
    sectionArchive(),
    el(
      "section",
      { class: "panneau" },
      el("div", { class: "titre-section" }, el("h2", {}, "Sauvegardes de la base"), sauvegarder),
      el(
        "p",
        { class: "texte-doux" },
        "Prises à chaque démarrage et avant chaque restauration ; les 20 plus récentes sont gardées. " +
          "Elles ne contiennent que la base : l'archive complète y ajoute les documents.",
      ),
      retourSauvegarde,
      lignes.length
        ? el(
            "div",
            { class: "table-cadre" },
            el(
              "table",
              { class: "table table--dense table--parametres" },
              el("thead", {}, el("tr", {}, el("th", {}, "Date"), el("th", {}, "Fichier"), el("th", { class: "nombre" }, "Taille"), el("th", {}))),
              el("tbody", {}, lignes),
            ),
          )
        : el("p", { class: "texte-doux" }, "Aucune sauvegarde pour l'instant."),
    ),
    sectionCorbeille(corbeille, rafraichir),
  );
}

// --- Onglets ----------------------------------------------------------------------------------

export async function afficherParametres(conteneur, parametres) {
  const demande = parametres?.get("onglet");
  const visibles = ONGLETS.filter(([, , , visible]) => visible());
  const courant = visibles.some(([code]) => code === demande) ? demande : visibles[0][0];
  const corps = el("div", { class: "onglet-parametres" });
  const barre = el(
    "nav",
    { class: "onglets", role: "tablist" },
    visibles.map(([code, titre]) =>
      el(
        "button",
        {
          type: "button",
          role: "tab",
          class: code === courant ? "onglet onglet--actif" : "onglet",
          "aria-selected": code === courant ? "true" : "false",
          onclick: () => {
            remplacerRoute("/parametres", { onglet: code === "projet" ? "" : code });
            afficherParametres(conteneur, new URLSearchParams({ onglet: code }));
          },
        },
        titre,
      ),
    ),
  );
  const titre = el(
    "div",
    { class: "titre-page" },
    el("h1", {}, "Paramètres"),
    el("a", { class: "bouton bouton--discret si-admin", href: lienRoute("/nettoyage"), title: "Composants mal remplis, suppressions, journal" }, "Nettoyage de la base"),
  );
  const bandeau = reglagesImposes()
    ? message(bandeauImposes())
    : typeReference() === "organisme"
    ? message(`Liste des fournisseurs de l'organisme « ${dossierReference()} » : chaque modification est recopiée dans tous ses projets.`)
    : dossierReference()
      ? message(bandeauReference())
      : null;
  conteneur.replaceChildren(...[titre, bandeau, barre, corps].filter(Boolean));
  // Sur téléphone, les onglets défilent sur une ligne : l'onglet ouvert reste en vue.
  barre.querySelector(".onglet--actif")?.scrollIntoView({ block: "nearest", inline: "center" });
  const [, , afficher] = visibles.find(([code]) => code === courant);
  try {
    await afficher(corps, parametres);
  } catch (erreur) {
    corps.replaceChildren(el("p", { class: "texte-doux" }, "Chargement impossible."));
    afficherErreur(erreur);
  }
}
