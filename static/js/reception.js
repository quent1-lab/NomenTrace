// Réception d'une commande ou de plusieurs projets d'une commande commune.
import { formatDate, formatLots, formatNombre, uniteLots } from "./format.js";
import { nomEquipe, nomProjet } from "./session.js";
import { afficherErreur, el } from "./ui.js";

const TRACES = {
  coche: "M5 12l5 5 9-10",
  tout: "M2 12l5 5L17 6M11 15l2 2L23 6",
  suivant: "M9 5l7 7-7 7",
  fleche: "M4 12h16m-7-7 7 7-7 7",
  retour: "M20 12H4m7-7-7 7 7 7",
  crayon: "M4 16L17 3l4 4L8 20l-5 1z M14 6l4 4",
  filtre: "M3 5h18l-7 8v6l-4 2v-8z",
  sortir: "M10 4H4v16h6 M9 12h12m-5-5 5 5-5 5",
  annuler: "M4 4v7h7M4 11a8 8 0 1 1 2 7",
  fermer: "M6 6l12 12M6 18 18 6",
  moins: "M5 12h14",
  plus: "M5 12h14M12 5v14",
  reglage: "M3 7h3m5 0h10M3 17h10m5 0h3 M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0 M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0",
};

function icone(nom) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "icone-fiche");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const trace = document.createElementNS(ns, "path");
  trace.setAttribute("d", TRACES[nom]);
  svg.append(trace);
  return svg;
}

function bouton(texte, onclick, dessin, principal = false) {
  return el("button", {
    type: "button", class: principal ? "bouton" : "bouton bouton--discret", onclick,
  }, dessin ? icone(dessin) : null, texte);
}

function symbole(nom, libelle, onclick) {
  const b = bouton(null, onclick, nom);
  b.title = libelle;
  b.setAttribute("aria-label", libelle);
  return b;
}

function pieces(n) {
  return `${formatNombre(n)} pièce${n > 1 ? "s" : ""}`;
}

function quantite(n, parLot) {
  return parLot > 1 ? formatLots(n, parLot) : pieces(n);
}

function preparer(ligne, projet, equipe) {
  const reste = Math.max(0, ligne.qte_commandee - ligne.qte_recue);
  return {
    ligne, projet, equipe, reste, texte: "", lieu: ligne.emplacement_connu ?? "",
    get qte() {
      if (!reste) return 0;
      const n = Number(this.texte);
      return /^\d+$/.test(this.texte.trim()) && Number.isSafeInteger(n) && n <= reste ? n : null;
    },
  };
}

function detail({ ligne, projet, qte, lieu }) {
  // Le serveur refuse une réception concurrente si la quantité lue a changé.
  return {
    ...(projet ? { projet } : {}),
    id: ligne.id, qte, qte_recue_lue: ligne.qte_recue, emplacement: lieu.trim() || null,
  };
}

function etat({ qte, reste, texte }) {
  if (qte === null) return texte.trim() ? "À corriger" : "À préciser";
  return qte === reste ? "Reçu" : qte ? "Partiel" : "Rien reçu";
}

function couleur({ qte, reste }) {
  if (qte === null) return "texte-alerte";
  return qte === reste ? "reception__recu" : "reception__partiel";
}

function editeur(s, livraison, modifier, fermer) {
  const { composant_id: id, qte_par_lot: lot } = s.ligne;
  const unite = lot > 1 ? "un lot" : "une pièce";
  const champ = el("input", {
    class: "champ", type: "text", inputmode: "numeric", value: s.texte, placeholder: "À préciser",
    "aria-label": `Reçu pour ${id}, en ${uniteLots(lot) || "pièces"}`, oninput: lire,
  });
  const lieu = el("input", {
    class: "champ", type: "text", value: s.lieu, placeholder: livraison.emplacement || "Non renseigné",
    "aria-label": `Emplacement de ${id}`, oninput: () => { s.lieu = lieu.value; },
  });
  const effet = el("div", { "aria-live": "polite", class: "reception__effet" });
  const tout = bouton("Tout reçu", () => fixer(s.reste), "coche");
  const rien = bouton("Rien reçu", () => fixer(0));
  const moins = symbole("moins", `Retirer ${unite} pour ${id}`, () => fixer(s.qte - 1));
  const plus = symbole("plus", `Ajouter ${unite} pour ${id}`, () => fixer((s.qte ?? 0) + 1));
  const initial = { lieu: s.lieu, texte: s.texte, collectif: s.collectif };

  function fixer(n) {
    champ.value = String(Math.max(0, Math.min(s.reste, n)));
    lire();
  }

  function lire() {
    modifier(s, champ.value);
    actualiser();
  }

  function actualiser() {
    const n = s.qte;
    const erreur = n === null && !!s.texte.trim();
    champ.setAttribute("aria-invalid", String(erreur));
    tout.setAttribute("aria-pressed", String(n === s.reste));
    rien.setAttribute("aria-pressed", String(n === 0));
    moins.disabled = !n;
    plus.disabled = n === s.reste;
    effet.classList.toggle("texte-alerte", erreur);
    if (n === null) {
      effet.textContent = erreur ? `Saisir un entier de 0 à ${formatNombre(s.reste)}.` : "À préciser";
    } else {
      const ajout = n ? `+ ${pieces(n * lot)} en stock` : "Aucune entrée";
      effet.textContent = `${ajout} · Reste ${quantite(s.reste - n, lot)}`;
    }
  }

  actualiser();
  return [
    el("div", { class: "reception__choix" }, rien, tout),
    el("div", { class: "reception__pile" },
      el("strong", {}, lot > 1 ? "Lots reçus" : "Pièces reçues"),
      el("div", { class: "reception__quantite" }, moins, champ, plus), effet),
    el("label", {}, "Emplacement", lieu),
    el("div", { class: "reception__choix" },
      bouton("Annuler", () => { Object.assign(s, initial); fermer(); }),
      bouton("Enregistrer", fermer, null, true)),
  ];
}

// La boîte occupe une entrée de même adresse. Retour et Échap gardent le brouillon
// et ne déclenchent pas la fermeture du panneau latéral qui héberge le registre.
function proteger(section, revenu, commencee, quitter, boite) {
  const controleur = new AbortController();
  const options = { capture: true, signal: controleur.signal };
  const adresse = location.href;
  const origine = history.state;
  // Posée avant l'affichage de la section, que l'appelant insère ensuite.
  let affichee = false;
  const observer = new MutationObserver(() => {
    if (section.isConnected) affichee = true;
    if (section.isConnected || !affichee) return;
    controleur.abort();
    observer.disconnect();
  });
  observer.observe(document.body, { childList: true, subtree: true });

  window.addEventListener("beforeunload", (e) => {
    if (commencee()) e.preventDefault();
  }, options);
  window.addEventListener("popstate", () => {
    if (location.href === adresse) revenu();
  }, options);
  window.addEventListener("hashchange", (e) => {
    if (quitter()) return;
    e.stopImmediatePropagation();
    history.pushState(origine, "", adresse);
  }, options);
  const dansPanneau = () => !!section.closest(".panneau-lateral");
  window.addEventListener("click", (e) => {
    if (dansPanneau() && e.target.closest(".panneau-lateral__entete .bouton-fermer") && !quitter()) e.stopPropagation();
  }, options);
  window.addEventListener("keydown", (e) => {
    if (dansPanneau() && e.key === "Escape" && (boite.open || !quitter())) e.stopPropagation();
  }, options);
}

/** Les quantités restent en texte jusqu'au contrôle, y compris les saisies invalides. */
export function reception({
  commande, contexte = nomEquipe() || nomProjet(), groupes, dateInitiale, auteur = "", identifiant, annuler, valider,
}) {
  const projets = groupes.map(({ projet, nom, lignes }) => ({
    nom, saisies: lignes.filter((l) => l.statut_ligne !== "Annulee").map((l) => preparer(l, projet, nom || contexte)),
  }));
  const commune = groupes.some((g) => g.projet);
  const absents = groupes.filter((g) => g.hors_ligne).map((g) => g.nom || g.projet);
  const lignes = projets.flatMap((p) => p.saisies);
  const saisies = lignes.filter((s) => s.reste);
  const livraison = { date: dateInitiale, personne: auteur, emplacement: "" };
  const entete = [commande.numero, commande.fournisseur_nom || "Sans fournisseur"].join(" · ");
  const contenu = el("div", { class: "reception__contenu" });
  const barre = el("div", { class: "reception__barre" });
  const boite = el("dialog", { class: "reception__boite", "aria-labelledby": "reception-titre" });
  const section = el("section", { class: "reception", "aria-label": "Réception de la livraison" }, contenu, barre, boite);
  section.classList.toggle("reception--commune", commune);
  let filtre = false;
  let controle = false;
  let envoi = false;
  let cible;
  let position = 0;
  // history.back() n'agit qu'un peu plus tard : ouvrir une autre ligne avant son effet
  // mêlerait les deux entrées, et le retour suivant quitterait la page.
  let retour = null;

  function commencee() {
    return livraison.date !== dateInitiale || livraison.personne !== auteur || !!livraison.emplacement ||
      saisies.some((s) => s.texte.trim() || s.lieu !== (s.ligne.emplacement_connu ?? ""));
  }

  function quitter() {
    return !envoi && (!commencee() || confirm("Quitter la réception et effacer la saisie ?"));
  }

  function fermer() {
    boite.close();
    if (history.state?.saisieReception && !retour) {
      retour = {};
      history.back();
    }
    rendre(cible);
  }

  function revenu() {
    const suite = retour?.suite;
    if (retour) retour = null;
    else if (boite.open) fermer();
    suite?.();
  }

  function ouvrir(titre, elements, ligne = null) {
    if (retour) {
      retour.suite = () => ouvrir(titre, elements, ligne);
      return;
    }
    cible = ligne;
    boite.replaceChildren(el("div", { class: "reception__feuille" },
      el("div", { class: "reception__ligne" }, el("h2", { id: "reception-titre" }, titre),
        symbole("fermer", "Fermer", fermer)), ...elements));
    history.pushState({ ...history.state, saisieReception: true }, "");
    boite.showModal();
  }
  boite.addEventListener("cancel", (e) => { e.preventDefault(); fermer(); });
  boite.addEventListener("click", (e) => { if (e.target === boite) fermer(); });

  function details() {
    function champ(nom, cle, type = "text") {
      const entree = el("input", { class: "champ", type, value: livraison[cle], oninput: () => {
        livraison[cle] = entree.value.trim();
      } });
      return el("label", {}, nom, entree);
    }
    function remplir() {
      if (!livraison.emplacement) return;
      for (const s of saisies) if (!s.lieu.trim()) s.lieu = livraison.emplacement;
      fermer();
    }
    ouvrir("Détails de la livraison", [
      champ("Date", "date", "date"), champ("Reçu par", "personne"), champ("Emplacement commun", "emplacement"),
      el("span", { class: "texte-doux" }, "Ce lieu s’applique aux lignes sans emplacement."),
      bouton("Remplir les emplacements vides", remplir),
      bouton("Enregistrer", fermer, null, true),
    ]);
  }

  function modifier(s, texte) {
    if (texte !== s.texte) s.collectif = false;
    s.texte = texte;
  }

  function editer(s) {
    const { ligne, projet, equipe, reste } = s;
    const { qte_commandee: commande, qte_recue: recu, qte_par_lot: lot } = ligne;
    const id = identifiant(ligne, projet);
    id.querySelector(".lien-produit")?.setAttribute("aria-label", "Ouvrir la page produit");
    // La fiche du projet s'ouvre sur place, derrière la boîte modale si on la laisse ouverte.
    id.querySelector("a:not([target])")?.addEventListener("click", (e) => {
      if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) fermer();
    }, { capture: true });
    ouvrir(ligne.designation || ligne.composant_id, [
      el("div", { class: "reception__ligne" }, id, equipe),
      el("div", { class: "texte-doux" },
        `Commandé · ${quantite(commande, lot)} / Déjà reçu · ${quantite(recu, lot)}`,
        el("div", {}, reste ? `À recevoir · ${quantite(reste, lot)}` : "Déjà reçu intégralement")),
      ...(reste ? editeur(s, livraison, modifier, fermer) : [bouton("Retour", fermer, "retour", true)]),
    ], s);
  }

  function ligneSaisie(s) {
    const { ligne, reste, qte } = s;
    const { composant_id: id, qte_par_lot: lot } = ligne;
    const nom = [ligne.designation, id, s.equipe].filter(Boolean).join(" · ");
    const vide = !s.texte.trim();
    const attendu = quantite(reste, lot);
    const valeur = qte === null ? attendu : `${formatNombre(qte)} / ${attendu}`;
    const ouvrir = el("button", { type: "button", class: "reception__ouvrir", onclick: () => editer(s) },
      el("span", { class: "reception__texte" }, el("strong", {}, designation(ligne)),
        el("span", { class: "reception__ref" }, el("code", {}, id),
          reste ? el("b", {}, valeur) : [icone("coche"), "Déjà reçu"])), icone("suivant"));
    s.ouvrir = ouvrir;
    if (!reste) {
      ouvrir.classList.add("reception__soldee");
      return ouvrir;
    }
    const rapide = bouton(vide ? "Tout reçu" : etat(s), () => {
      if (!vide) return editer(s);
      modifier(s, String(reste));
      rendre(s);
    }, vide ? null : qte === reste ? "coche" : "crayon");
    rapide.classList.add("reception__rapide");
    if (!vide) rapide.classList.add(couleur(s));
    rapide.setAttribute("aria-label", `${vide ? "Tout reçu" : etat(s) + " · Corriger"} · ${nom}`);
    return el("div", { class: "reception__article" }, ouvrir, rapide);
  }

  function destination(s) {
    return s.lieu.trim() || livraison.emplacement || "Sans emplacement";
  }

  function resume(s, lieuPartage) {
    const { ligne, qte, reste } = s;
    const lot = ligne.qte_par_lot;
    const recu = !qte ? etat(s) : lot > 1 ? quantite(qte, lot) : `+ ${pieces(qte)}`;
    const infos = [qte && lot > 1 ? `+ ${pieces(qte * lot)}` : "", qte && !lieuPartage ? destination(s) : ""];
    s.ouvrir = el("button", { type: "button", class: "reception__ouvrir reception__resume", onclick: () => editer(s) },
      el("span", { class: "reception__texte" }, el("strong", {}, designation(ligne)),
        el("span", { class: "reception__ref" }, el("code", {}, ligne.composant_id), infos.filter(Boolean).join(" · "))),
      el("span", { class: "reception__valeur" }, el("b", { class: couleur(s) }, recu),
        qte !== null && qte < reste ? el("small", {}, `Reste ${quantite(reste - qte, lot)}`) : null),
      icone("crayon"));
    return s.ouvrir;
  }

  function designation(ligne) {
    const nom = ligne.designation || ligne.composant_id;
    return nom.replace(/, (?:sachet|boîte) de (\d+)$/, (suffixe, n) => Number(n) === ligne.qte_par_lot ? "" : suffixe);
  }

  function liste(lieuPartage) {
    const grille = el("div", { class: "reception__grille" });
    for (const { nom, saisies } of projets) {
      const visibles = saisies.filter((s) => s.reste && (controle || !filtre || s.qte === null));
      const completes = controle || filtre ? [] : saisies.filter((s) => !s.reste);
      if (!visibles.length && !completes.length) continue;
      grille.append(el("div", { class: "reception__groupe" },
        nom ? el("h3", {}, nom) : null,
        visibles.map((s) => controle ? resume(s, lieuPartage) : ligneSaisie(s)),
        completes.map(ligneSaisie)));
    }
    return grille;
  }

  function enteteSaisie(manque) {
    if (!manque) filtre = false;
    const choix = bouton(filtre ? "Toutes les lignes" : `À saisir · ${manque}`, () => {
      filtre = !filtre;
      rendre(null, 0);
    }, "filtre", filtre);
    choix.setAttribute("aria-pressed", String(filtre));
    const fin = el("span", { class: "reception__recu" }, icone("coche"), " Saisie complète");
    return [
      el("div", { class: "reception__ligne" }, el("strong", {}, contexte), manque ? choix : fin),
      el("progress", { class: "barre barre--fine", max: saisies.length, value: saisies.length - manque,
        "aria-label": "Lignes renseignées" }),
    ];
  }

  function actionsSaisie() {
    const vides = saisies.filter((s) => !s.texte.trim());
    const ajout = saisies.filter((s) => s.collectif);
    const debut = vides.length === saisies.length;
    const libelle = debut ? "Tout est arrivé" : vides.length === 1 ? "Tout reçu sur 1 ligne vide"
      : `Tout reçu sur ${vides.length} lignes vides`;
    const collectif = bouton(ajout.length ? "Annuler le remplissage" : libelle, () => {
      for (const s of ajout.length ? ajout : vides) {
        s.texte = ajout.length ? "" : String(s.reste);
        s.collectif = !ajout.length;
      }
      filtre = false;
      rendre();
    }, ajout.length ? "annuler" : "tout", debut);
    const verifier = bouton("Vérifier", () => {
      position = contenu.scrollTop;
      controle = true;
      rendre(null, 0);
    }, null, !debut);
    verifier.append(icone("fleche"));
    return el("div", { class: "reception__commandes" },
      symbole("sortir", "Annuler la réception", () => { if (quitter()) annuler(); }),
      ajout.length || vides.length ? collectif : null, verifier);
  }

  function actionsControle(invalide) {
    const revenir = bouton("Retour à la saisie", () => {
      controle = false;
      rendre(null, position);
    }, "retour");
    const confirmer = bouton("Valider", async () => {
      if (invalide || envoi || !controle || !confirmer.isConnected) return;
      envoi = true;
      section.inert = true;
      confirmer.disabled = true;
      try {
        await valider({
          date: livraison.date || null, emplacement: livraison.emplacement || null,
          par_qui: livraison.personne || null, lignes: lignes.map(detail),
        });
      } catch (erreur) {
        afficherErreur(erreur);
        envoi = false;
        section.inert = false;
        confirmer.disabled = false;
      }
    }, "coche", true);
    confirmer.disabled = invalide;
    return el("div", { class: "reception__pile" },
      el("span", { class: "texte-doux" }, "Après validation, seul un retour pourra corriger le stock."),
      el("div", { class: "reception__choix" }, revenir, confirmer));
  }

  function rendre(s = null, haut = contenu.scrollTop) {
    const manque = saisies.filter((s) => s.qte === null).length;
    const arrivees = saisies.filter((s) => s.qte > 0);
    const total = arrivees.reduce((n, s) => n + s.qte * s.ligne.qte_par_lot, 0);
    const lieux = new Set(arrivees.map(destination));
    const partage = lieux.size === 1 ? destination(arrivees[0]) : "";
    const date = formatDate(livraison.date) || "Date à préciser";
    const meta = [date, livraison.personne && `Reçu par ${livraison.personne}`, partage].filter(Boolean).join(" · ");
    const reglage = bouton(controle ? meta : el("span", {}, date, el("small", {}, "Reçu par · Lieu")), details, "reglage");
    reglage.setAttribute("aria-label", `Date, reçu par et emplacement commun · ${meta}`);
    const titre = el("h1", { tabindex: "-1" }, controle ? "Vérifier la réception" : "Réception");
    const avertir = manque ? "Préciser chaque quantité. Choisir « Rien reçu » pour un article absent."
      : !total ? "Aucune pièce à ajouter au stock." : "";
    contenu.replaceChildren(el("div", { class: controle ? "reception__pile" : "reception__ligne" },
      el("div", {}, titre, el("span", { class: "texte-doux" }, entete)), reglage));
    if (absents.length) contenu.append(el("div", { class: "fiche__note", role: "status" },
      `Projets hors ligne · ${absents.join(", ")}. Les quantités sont incomplètes.`));
    if (!saisies.length) contenu.append(el("strong", {}, "Aucune ligne à réceptionner."));
    else if (!controle) contenu.append(...enteteSaisie(manque));
    else if (avertir) contenu.append(el("strong", { class: "texte-surveiller", role: "alert" }, avertir));
    contenu.append(liste(partage));
    const reste = manque ? `${manque} à préciser` : "Reste · " +
      pieces(saisies.reduce((n, s) => n + (s.reste - s.qte) * s.ligne.qte_par_lot, 0));
    barre.replaceChildren(el("div", { class: "reception__ligne", role: "status" },
      el("strong", {}, `${pieces(total)} à ajouter`),
      controle ? el("span", { class: "texte-doux texte-petit" }, reste) : null),
      !saisies.length ? bouton("Retour", annuler, "retour") :
        controle ? actionsControle(!!avertir) : actionsSaisie());
    contenu.scrollTop = haut;
    if (!section.isConnected) return;
    const focus = s?.ouvrir?.isConnected ? s.ouvrir : cible === null ? reglage : titre;
    focus.focus({ preventScroll: true });
    if (focus === s?.ouvrir) focus.scrollIntoView({ block: "nearest" });
    cible = undefined;
  }

  rendre();
  proteger(section, revenu, commencee, quitter, boite);
  requestAnimationFrame(() => {
    if (!section.isConnected) return;
    contenu.querySelector("h1").focus({ preventScroll: true });
    section.scrollIntoView({ block: "nearest" });
  });
  return section;
}
