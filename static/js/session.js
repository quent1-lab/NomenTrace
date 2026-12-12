// Utilisateur connecté et ses droits, lus une fois au démarrage (GET /api/session).
// L'interface s'en sert pour masquer ce qui est interdit ; le serveur, lui, vérifie chaque
// requête : masquer un bouton n'est jamais la protection.

import { api, INSTANTANE } from "./api.js";

let courante = null;

const ROLES = { lecteur: "Lecteur", contributeur: "Contributeur", administrateur: "Administrateur" };

export async function chargerSession() {
  courante = await api.getSession();
  const corps = document.body.classList;
  corps.toggle("peut-ecrire", peutEcrire());
  corps.toggle("est-admin", estAdmin());
  corps.toggle("peut-achats", aPermission("achats"));
  corps.toggle("peut-ensembles", aPermission("ensembles"));
  corps.toggle("peut-attributs", aPermission("attributs"));
  corps.toggle("peut-planning", aPermission("planning"));
  corps.toggle("reglages-imposes", Boolean(reglagesImposes()));
  corps.toggle("blocs-imposes", familleImposee("blocs"));
  corps.toggle("fournisseurs-imposes", Boolean(reglagesImposes()) && !fournisseursLibres());
  corps.toggle("est-reference", Boolean(dossierReference()));
  // Suivi d'un service achats : option du projet, ses boutons et champs portent « si-suivi ».
  corps.toggle("avec-suivi", Boolean(courante?.suivi_service_achats));
  return courante;
}

export function utilisateur() {
  return courante?.utilisateur ?? null;
}

// Nom du projet de la page (paramètre du projet), vide pour qui n'y a pas de rôle.
export function nomProjet() {
  return courante?.nom_projet ?? null;
}

// Nom d'équipe du projet de la page, affiché après le nom du projet (« Épreuve · Alpha »).
export function nomEquipe() {
  return courante?.nom_equipe ?? null;
}

// Nom du dossier qui impose ses réglages à ce projet, ou null (projet hors dossier).
export function reglagesImposes() {
  return courante?.imposes ?? null;
}

// Famille de réglages que le dossier laisse libre à ce projet (ACH-11) : « blocs »,
// « listes », « attributs » ou « etablissement » (la structure).
export function familleLibre(famille) {
  return (courante?.libres ?? []).includes(famille);
}

// Organisme aux fournisseurs libres (ACH-11b) : le projet tient sa liste, puisée dans la
// base de l'organisme, et en modifie les fiches (écrites dans la base).
export function fournisseursLibres() {
  return Boolean(courante?.fournisseurs_libres);
}

// Famille imposée par le dossier : projet rangé, famille non laissée libre.
export function familleImposee(famille) {
  return Boolean(reglagesImposes()) && !familleLibre(famille);
}

// Le projet choisit-il son nom ? Oui hors dossier ou quand le dossier n'en donne pas.
export function nomLibre() {
  return courante?.nom_libre ?? true;
}

// Le projet fixe-t-il son budget ? Oui hors dossier ou quand le dossier n'en a pas fixé.
export function budgetLibre() {
  return courante?.budget_libre ?? true;
}

// Unité de saisie des budgets (« HT » ou « TTC »), choisie par l'organisme du dossier.
export function saisieBudget() {
  return courante?.saisie_budget ?? "HT";
}

// Nom du dossier dont cette page règle les paramètres communs, ou null (projet ordinaire).
export function dossierReference() {
  return courante?.reference ?? null;
}

// « dossier » ou « organisme » quand la page est une référence (réglages communs, liste de
// fournisseurs), null sinon.
export function typeReference() {
  return courante?.type_reference ?? null;
}

// Code de l'organisme dont la page règle la liste des fournisseurs, ou null.
export function codeOrganisme() {
  return courante?.organisme ?? null;
}

// Code du dossier du projet de la page, ou null.
export function codeDossier() {
  return courante?.dossier ?? null;
}

// Le compte voit-il la page du dossier (commandes communes) ?
export function voitDossier() {
  return Boolean(courante?.voit_dossier);
}

export function modeLocal() {
  return Boolean(courante?.mode_local);
}

// Nom qui signe une action (« demandée par », « par qui ») ; vide en mode local, sans compte.
export function nomAuteur() {
  return modeLocal() ? "" : (utilisateur()?.nom ?? "");
}

export function libelleRole(role) {
  return ROLES[role] ?? role;
}

// Jalon dont la page montre l'instantané, ou null. Dans un instantané, rien ne s'écrit : tous les
// droits d'écriture sont retirés à l'affichage (le serveur refuse de toute façon).
export function instantane() {
  return INSTANTANE;
}

export function estAdmin() {
  return !INSTANTANE && utilisateur()?.role === "administrateur";
}

export function peutEcrire() {
  return !INSTANTANE && ["contributeur", "administrateur"].includes(utilisateur()?.role);
}

// Permission supplémentaire d'un contributeur : « achats », « ensembles » ou « attributs ».
export function aPermission(permission) {
  return estAdmin() || (peutEcrire() && utilisateur().permissions.includes(permission));
}

// Composants d'un bloc : modifiables par l'administrateur et les contributeurs de ce bloc.
export function ecritBloc(bloc) {
  return estAdmin() || (peutEcrire() && (utilisateur().tous_blocs || utilisateur().blocs.includes(bloc)));
}
