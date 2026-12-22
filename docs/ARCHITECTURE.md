# Architecture technique

Ce document explique comment Nomentrace est construit, pour qui veut le lire, le modifier
ou le faire évoluer. Le modèle de données et les formules de calcul sont dans
[MODELE.md](MODELE.md), la liste des routes dans [API.md](API.md), les règles de
contribution dans [CONTRIBUER.md](CONTRIBUER.md).

## Vue d'ensemble

L'application tient en trois couches et une base.

Le navigateur charge une page unique, `static/index.html`, et des modules JavaScript
natifs, sans framework ni étape de construction. Ces modules appellent une API JSON sous
`/api/`. L'API est servie par FastAPI : des routes minces qui valident la requête avec
Pydantic et appellent un service. Les services portent la logique métier et parlent à
SQLite avec le module `sqlite3` de la bibliothèque standard, en SQL écrit à la main. Les
calculs (quantités à acheter, coûts, avancement, budgets de bloc, indicateurs d'ensemble)
vivent dans des vues SQL.

```
navigateur ──► static/ (HTML, CSS, modules ES)
                   │  fetch, uniquement depuis static/js/api.js
                   ▼
backend/routes/   validation Pydantic, appel d'un service, arrondi de la réponse
                   ▼
backend/services/ logique métier, transactions, journal
                   ▼
SQLite            tables, déclencheurs de contrôle, vues de calcul (backend/migrations/)
```

Le choix est délibérément sobre. Un projet suivi compte quelques centaines de composants
et une poignée d'utilisateurs : SQLite suffit largement, une base est un fichier qu'on
copie, et l'absence d'ORM et de framework front garde le code lisible par une seule
personne. Les dépendances Python se limitent à FastAPI, Uvicorn, Pydantic, openpyxl et
python-multipart. Aucune bibliothèque JavaScript n'est livrée : l'interface n'en emploie aucune.

## Organisation du dépôt

| Chemin | Rôle |
|---|---|
| `backend/main.py` | Construction de l'application, démarrage, gestion des erreurs, middleware |
| `backend/config.py` | Chemins et constantes, surchargeables par variables d'environnement |
| `backend/db.py` | Connexion, transactions, helpers de requête, migrations |
| `backend/deps.py` | Dépendances FastAPI : utilisateur de la requête, connexions SQLite, contrôle des droits |
| `backend/securite.py` | Contrôle d'origine des écritures, restriction du mode local, en-têtes de sécurité |
| `backend/aiguillage.py` | Projet de la requête lu dans l'adresse `/p/<code>/`, et instantané de jalon lu dans `/p/<code>/j/<jalon>/` |
| `backend/limite_envoi.py` | Plafond d'un envoi : corps trop gros refusé avant d'être reçu |
| `backend/__main__.py` | Lancement par `python -m backend` : adresse, port, options d'Uvicorn |
| `backend/comptes.py` | Ligne de commande : premier administrateur et secours |
| `backend/sauvegarde.py` | Ligne de commande du serveur : archive complète et restauration |
| `backend/models.py` | Modèles Pydantic des corps de requête |
| `backend/arrondi.py` | Arrondi des montants à la sortie de l'API |
| `backend/erreurs.py` | Exceptions métier (`ErreurMetier`, `Introuvable`, `Conflit`) |
| `backend/routes/` | Une route par fichier de domaine, sans logique ni SQL |
| `backend/services/` | La logique métier, un fichier par domaine. `montage.py` monte et démonte des pièces depuis la page de montage (refus sans stock, au-delà du reste à monter, hors affectation) ; `mouvements.insert_mouvement` insère un mouvement dans la transaction de l'appelant et, pour un montage, appelle `ensembles.update_statut_montage`, qui tient le statut de l'ensemble. `rangement.py` tient l'emplacement des composants (`ranger`, `apply_entree` appelée par `mouvements.insert_mouvement` et par la réception, `list_rangements` lu au journal), et `inventaire.py` transforme les quantités comptées d'un emplacement en mouvements « Inventaire » dans une seule transaction, en refusant le comptage si le stock a bougé. `composants_lot.py` traite les modifications et affectations en masse : l'aperçu est la vraie exécution dans une transaction annulée à la fin, avec un point de reprise par composant pour qu'un refus n'entraîne pas les autres ; `composants.modifier_composant` et `ensembles.insert_affectation` s'exécutent dans la transaction de l'appelant |
| `backend/migrations/` | Le schéma, en fichiers SQL numérotés |
| `backend/migrations_comptes/` | Le schéma de la base commune (comptes, registre des projets) |
| `static/js/` | Modules partagés (API, format, routeur, édition, panneau, récapitulatif « Ajouté au stock » de `recap_stock.js` partagé par les réceptions, saisie d'une réception en tuiles de `reception.js` commune aux commandes et aux communes, bandeau des fiches archivées de `archivage.js`, ouverture de la fiche d'un composant sur place depuis son identifiant par `fiche_composant.js`…) |
| `static/js/pages/` | Un module par écran (la page de montage d'un ensemble est `ensemble_montage.js`, route `#/ensembles/CODE/montage` ; la sélection et les modifications en masse de la liste des composants sont dans `composants_lot.js`, l'onglet « Remplir les attributs » (grille au bureau, cartes au téléphone) dans `composants_remplir.js`, et la saisie d'un attribut, avec son bouton « Sans objet », dans `static/js/attributs.js` ; le schéma des ensembles est `ensembles_schema.js`, avec sa liste en retrait pour le téléphone ; le planning est `planning.js` pour le Gantt et les filtres, `planning_fiche.js` pour la fiche d'une tâche, les formulaires d'élément et le panneau « Organiser », et `planning_export.js` qui redessine la vue affichée en SVG, puis en PNG par un canevas, pour l'export en image ; les jalons sont `jalons.js` et `jalons_comparaison.js` ; le tableau de bord est `tableau.js`, avec `tableau_depenses.js` qui dessine en SVG la courbe des dépenses, sans bibliothèque de graphiques ; l'écran Stock est `stock.js` pour l'état groupé, la sélection et le comptage d'un emplacement, `stock_saisie.js` pour les fenêtres de saisie (« − » et « + », « Ranger dans… ») et le formulaire complet, et `stock_mouvements.js` pour l'onglet Mouvements, qui fusionne le journal des mouvements et celui des rangements par jour) ; le planning tient en quatre modules : `planning.js` (Gantt), `planning_taches.js` (onglet Tâches), `planning_fiche.js`, `planning_export.js` |
| `static/css/style.css` | Toute la feuille de style, écrite à la main |
| `tests/` | Tests pytest et jeu d'essai fictif |
| `lancer.bat` | Lancement Windows en double-clic |
| `deploiement/` | Hébergement sur une VM Ubuntu : scripts, unités systemd, Caddy, guide |
| `.github/workflows/` | Intégration continue : lint, format, tests, scripts de déploiement |

## Le serveur

`create_app()` dans `backend/main.py` construit l'application. Elle reçoit en option le
dossier des bases, le dossier d'échange, la base commune, le code du projet de l'instance
et le mode (local ou connecté), ce qui permet aux tests de tout faire tourner sur des
fichiers temporaires. Sans mode local explicite, la connexion est exigée.

Chaque projet a sa base, `data/projets/<code>/nomentrace.db`, et son dossier
`echange/projets/<code>/` ; le registre des projets est la table `projet` de la base
commune. `services/projets.py` porte ces emplacements (`EmplacementsProjet`) et le
registre en mémoire (`Registre` : projets en ligne et hors ligne). Au démarrage, la
fonction `lifespan` sauvegarde et migre la base commune, s'assure que le projet de
l'instance existe, puis sauvegarde et migre chaque projet inscrit, un par un : un échec
met ce projet seul hors ligne (ses routes répondent 503), les autres démarrent. Elle lance
enfin un fil d'export Excel par projet.

`services/retrait_projet.py` retire un projet : il compte ses traces (composants, commandes,
mouvements de stock, documents), met le projet hors ligne, puis le supprime s'il est vide
(dossiers déplacés dans `_corbeille/`, lignes `jeton_api`, `acces` et `projet` effacées) ou
l'archive sinon. Si l'opération échoue, les dossiers sont remis en place et le projet remis
en ligne. Le même module porte les suppressions de l'administrateur du serveur : projet non
vide, dossier ou organisme entiers, en une transaction après le déplacement de tous les
dossiers concernés.

`services/budgets.py` convertit un budget saisi en TTC (organisme en `saisie_budget = 'TTC'`)
en HT au taux de TVA par défaut, celui des paramètres communs pour un dossier et ses projets,
et calcule les équivalents TTC renvoyés à l'écran. Rien n'est stocké en TTC.

S'assurer du projet de l'instance suit une règle écrite en tête de `services/projets.py`.
L'ancienne base unique d'avant la version 1.10 (`NOMENTRACE_BASE`), si elle n'est pas
encore marquée, est recopiée par l'API de sauvegarde de SQLite (journal WAL compris), avec
les dossiers repris de l'échange, dans des dossiers temporaires renommés à la fin ; puis
elle est marquée (`schema_version` à 999), ce qui fait refuser l'ancien code, et le projet
est inscrit. Une copie interrompue est reprise entière. Une ancienne base non marquée alors
que le projet est inscrit fait refuser le démarrage. Une base de projet n'est jamais créée
par une requête : `get_conn` l'ouvre en `mode=rw`, et `db.connect` exige un chemin.

`python -m backend` (`backend/__main__.py`) lance Uvicorn avec les réglages de
l'environnement. En mode connecté, il ne croit les en-têtes `X-Forwarded-*` que de
`127.0.0.1`, où tourne le proxy HTTPS ; en mode local, il les ignore. Il limite le nombre de
connexions simultanées (`NOMENTRACE_CONCURRENCE`). Les migrations refusent une base dont le
schéma est plus récent que le code (`db.SchemaTropRecent`) : une version antérieure ne
démarre pas sur une base migrée par une plus récente, ce qui déclenche le retour arrière
du script de mise à jour.

Le projet de chaque requête est lu dans son adresse. `backend/aiguillage.py` est la couche
la plus extérieure : pour `/p/<code>/...`, il vérifie le code (motif d'adresse, projet
connu), retire le préfixe et pose le code dans `request.state.projet`, que les routes
lisent par la dépendance `deps.get_projet`. Toutes les autres couches (contrôle d'origine,
droits, export programmé) voient donc les adresses habituelles en `/api/`. Un code refusé
reçoit 404 sans qu'aucune base soit ouverte : le code d'adresse ne sert jamais de chemin de
fichier. Une adresse sans préfixe porte le projet de l'instance, et `/` renvoie vers
`/p/<code>/`. Côté navigateur, `api.js` lit le préfixe dans l'adresse de la page et le
place devant chaque appel et chaque lien vers le serveur ; les fichiers de l'interface et la
page de connexion restent à la racine, communs à tous les projets.

L'instantané d'un jalon se lit sous `/p/<code>/j/<JAL-n>/` (ou `<D-JAL-n>` pour un jalon posé par le dossier). Le motif d'identifiant de jalon est unique, `db.MOTIF_ID_JALON` (`(?:D-)?JAL-n`), repris par l'aiguillage, par la reconnaissance des fichiers d'instantané et par les sauvegardes. Pour une adresse de cette forme,
l'aiguillage retire le préfixe entier, pose le jalon dans `request.state.instantane` et ne laisse
passer que GET et HEAD (403 sinon, avant toute autre couche) ; `/api/mcp` et tout ce qui n'est ni
une page ni `/api/` y reçoivent 404. La dépendance `Emplacements` de `deps.py` sert alors
`instantanes.ouvrir`, qui renvoie un `EmplacementsInstantane` : la base de l'instantané, les
documents du projet, et des dossiers de travail propres au jalon (exports, modèles) sous
`jalons/cache/<jalon>/`, jamais dans ceux du projet vivant. `ROUTES_HORS_INSTANTANE` (assistant
IA, sauvegardes, imports, catalogue, utilisateurs, comparaison) et les références de dossier y
sont refusées en 404. Toute base rangée dans `jalons/` ou `jalons/cache/` s'ouvre par
`db.connect_lecture` : fichier immuable (`immutable=1`, donc ni verrou ni `-wal`) et `query_only`,
quel que soit le service qui l'ouvre, de sorte qu'une route de lecture qui voudrait écrire échoue
au lieu d'écrire. `api.js` lit le préfixe de l'instantané dans l'adresse comme celui du projet, si
bien que chaque écran lit l'instantané sans modification.

Les routes qui reçoivent des fichiers (documents joints, imports Excel, liste de
fournisseurs) sont asynchrones pour lire l'envoi, puis confient le traitement
(empreinte, écriture, lecture des classeurs) à `run_in_threadpool` : fait dans la boucle
d'événements, il figerait le serveur pour tous les utilisateurs. Côté navigateur,
`requeteFormulaire` d'`api.js` passe par `XMLHttpRequest`, seul à donner l'avancement de
l'envoi, affiché par `ui.suiviEnvoi()`.

Un envoi voué au refus n'est pas transféré. `limite_envoi.py`, la couche la plus
extérieure, refuse en 413 dès l'en-tête un corps annoncé au-delà de
`NOMENTRACE_ENVOI_MAX_MO`, et compte pendant la lecture un corps sans longueur annoncée.
Avant d'envoyer, `static/js/envoi.js` lit `GET /api/envoi` et vérifie le type de chaque
fichier, la taille d'un document réglée par le projet et le poids total ; le serveur refait
ces contrôles et fait foi.

## Comptes et droits

Trois dépendances de `deps.py` s'enchaînent sur chaque route. `get_utilisateur` lit le
cookie de session, retrouve la session par l'empreinte du jeton dans la base des comptes
et charge l'utilisateur avec son rôle, ses blocs et ses permissions, relus à chaque
requête ; en mode local, c'est un administrateur implicite. `get_conn` ouvre la connexion
au projet en y attachant le nom de l'utilisateur. `verifier_acces`, posée sur tous les
routeurs par `create_app()`, applique la règle de la route demandée, prise dans la table
`REGLES` de `services/droits.py` par méthode et chemin. Une route absente de la table
n'est ouverte qu'à l'administrateur, et un test vérifie que chaque route y figure.

Le rôle lu par `get_utilisateur` est le rôle effectif : `comptes.get_utilisateur` prend le
plus fort du rôle direct et du profil d'organisme (`droits.combiner`), quand le projet est
rangé dans un dossier de cet organisme. L'écran Utilisateurs lit et écrit les seuls droits
directs (`comptes.get_droits_directs`) : un droit hérité n'y est jamais recopié.

Les routes communes (connexion, `routes/hierarchie.py` : accueil, organismes, dossiers,
rangement des projets) sont hors de tout projet. Elles passent par
`verifier_acces_commun`, qui n'ouvre aucune base de projet et ne vérifie que la connexion ;
le service (`services/hierarchie.py`) contrôle ensuite l'organisme ou le dossier visé.
`services/accueil.py` assemble l'accueil et les pages de dossier et d'organisme, avec le
résumé de chaque projet lu dans sa base ; un projet hors ligne garde sa carte, sans résumé.
La création d'un projet (`projets.creer_projet`) prépare sa base dans un dossier temporaire
sous verrou, l'inscrit en dernier et la met en ligne dans le registre avec son fil d'export
(`projets.mettre_en_ligne`), sans redémarrage.

Les commandes communes (`routes/communes.py`) sont aussi des routes communes. Une commune
écrit dans plusieurs bases sans transaction qui les couvre toutes : son en-tête et ses frais
dans la référence du dossier, chaque ligne dans la copie de son projet. La cohérence tient à
une règle de version (`services/communes_sync.py`) : version augmentée d'abord, écriture
ensuite, puis synchronisation, qui recalcule toutes les parts depuis l'état et n'écrit que
si la version n'a pas bougé. Une écriture interrompue laisse une copie en retard, rattrapée
au passage suivant. Un projet hors ligne arrête la synchronisation avant toute écriture.

Le catalogue du dossier (`services/catalogue.py`) lit, à chaque recherche, les bases des
autres projets du dossier, sans index ni copie. Composants et empreintes de chaque base
restent en mémoire tant que la base et son journal WAL gardent la même date et la même
taille. Une reprise relit la source et écrit le composant et ses fiches techniques dans une
seule transaction de la base du projet ; les fichiers écrits avant un échec sont retirés.

Les réglages imposés par un dossier vivent dans sa référence, un projet `ref-<dossier>`
réglé par les écrans ordinaires. `services/propagation.py` en recopie les tables imposées
dans un projet par une synchronisation complète : la référence est attachée à la base du
projet, en lecture seule, et tout se fait dans une transaction qui écrit aussi l'empreinte
appliquée. Une ligne absente de la référence n'est supprimée que si rien ne l'utilise ; elle
est sinon désactivée, ou gardée pour un bloc qui porte des composants. `services/reference.py`
orchestre : référence créée avec le dossier, initialisée par le premier projet rangé (copie
inverse), créé ou réglé, propagation après chaque écriture réussie sur une référence (dans le
middleware d'écriture), reprise des projets en retard au démarrage. Le verrou est en base,
par des déclencheurs : aucune route ne peut l'oublier. `services/duplication.py` prépare la
base neuve d'un projet repris d'un modèle (listes locales, ensembles) avant son inscription.
`services/fournisseurs_communs.py` ajoute à la synchronisation la liste de l'organisme,
attachée sous un second schéma : il rejoue d'abord les renommages non encore appliqués au
projet (journal à identifiants aléatoires, cascade vers composants et commandes, fusion si le
nouveau nom existe), aligne les noms qui ne diffèrent que par la casse ou les accents, puis
accorde les fiches. L'union d'un projet qui entre dans l'organisme précède sa synchronisation.

Chaque famille de réglages imposés peut être laissée libre (blocs, listes, attributs,
structure par dossier, fournisseurs par organisme) : le choix est une colonne `*_libres`
de la base commune, recopiée en drapeau dans la table `reglages_imposes` de chaque projet,
où les déclencheurs ne verrouillent plus la famille. `services/autonomie.py` règle ce choix
(gestion de l'organisme) et refuse le retour à « imposé » par une synchronisation à blanc,
`propagation.simuler_retour` pour les quatre familles du dossier et
`simuler_retour_fournisseurs` pour la liste de l'organisme : la transaction est annulée et
le nombre de lignes qui changeraient est compté. `propagation.synchroniser` saute les
familles libres, hors la copie des lignes absentes à l'entrée d'un projet, et refuse
(`Conflit`) de repasser à « imposé » une famille dont le drapeau est libre en dehors de ces
routes ; l'empreinte ne porte que les familles imposées et les drapeaux, et une seule
fonction la calcule pour la synchronisation et pour l'état des projets.

Quand les fournisseurs sont libres, `fournisseurs_communs.synchroniser` n'ajoute ni ne retire
rien : il accorde les fiches que le projet détient, rejoue les renommages, retire l'ancienne
ligne d'une fusion, et expose `fiche_de_la_base` et `placer_fiche` pour copier une fiche de
la base dans un projet. `reference.propager_fiches` accorde les fiches projet par projet,
sans sauvegarde, après toute écriture sur la base de l'organisme.
`services/fournisseurs_proposes.py` porte les écritures venues d'un projet rangé : un nom
nouveau entre dans la base « A valider » avant d'entrer dans le projet, un nom de la base
est copié, une fiche modifiée dans un projet est écrite dans la base puis accordée ; le
même service propose les fournisseurs d'un import avant son application et refuse la
suppression, dans la base, d'un fournisseur que détient un projet. Les commandes communes
(`communes_sync`) remettent la fiche du fournisseur dans la liste d'un projet participant
avant la copie, et refusent d'écrire quand un projet n'a pas un type de frais de la commande.

Certaines règles ont besoin du corps de la requête : le bloc d'un composant créé, le
composant d'une affectation, les champs de budget d'un ensemble, le statut d'un
fournisseur. La table les déclare alors au niveau « écriture » et la route appelle la
vérification fine de `droits` avant le service. L'import applique la même logique ligne
par ligne : une ligne hors des droits de l'utilisateur est refusée et signalée, les autres
s'appliquent.

Les mots de passe (scrypt) et les sessions sont dans `services/authentification.py`, les
comptes et les invitations dans `services/comptes.py`. Les sessions vivent dans la base
des comptes plutôt que dans un cookie signé : la déconnexion, la désactivation d'un compte
ou un nouveau lien les ferment vraiment, et aucun secret de signature n'est à gérer. Les
échecs de connexion sont comptés en mémoire, par identifiant et par adresse IP, ce qui
suppose un seul processus. Comme toutes les routes tournent dans un pool de fils fixe et
que scrypt est lent à dessein, la connexion et l'invitation passent par
`authentification.limiter_connexions()` : au-delà de six traitements simultanés, la requête
est refusée aussitôt au lieu d'occuper un fil, sans quoi une rafale gèlerait l'application
(voir [SECURITE.md](SECURITE.md)).

`securite.py` installe un middleware qui s'exécute avant tous les autres. Il refuse une
écriture dont l'en-tête `Origin` ne désigne pas le serveur lui-même, et, en mode local,
toute requête qui ne vient pas du poste ou n'est pas adressée à `127.0.0.1` ou
`localhost`. Il ajoute à chaque réponse une politique de sécurité du contenu (scripts et
styles de l'outil seulement, aucun cadre), `X-Content-Type-Options: nosniff`, et
`Cache-Control: no-store` sur l'API.

Un middleware fait deux choses. Toute écriture réussie sur l'API (POST, PATCH, PUT, DELETE
avec un statut inférieur à 400) signale au planificateur qu'un export est à refaire. Les
fichiers statiques sont servis avec `Cache-Control: no-cache`, pour qu'un navigateur ne
garde pas d'anciens modules après une mise à jour.

Les erreurs sont toutes traduites en une réponse `{"erreur": "message en français"}`, sans
trace Python. Une `ErreurMetier` porte son propre code HTTP (400 par défaut, 404 pour
`Introuvable`, 409 pour `Conflit`). Les erreurs de validation Pydantic donnent un 422 au
message traduit champ par champ. Une contrainte SQLite refusée donne un 409. Toute autre
exception est journalisée avec sa trace et renvoie un 500 générique.

Chaque requête ouvre sa propre connexion SQLite (`deps.get_conn`) et la ferme à la fin. La
connexion est en autocommit : les transactions s'ouvrent explicitement avec
`db.transaction(conn)`, qui prend le verrou d'écriture dès l'ouverture (`BEGIN IMMEDIATE`)
et annule tout en cas d'exception. `PRAGMA foreign_keys = ON`, `journal_mode = WAL` et
`busy_timeout = 5000` sont posés à chaque ouverture : deux écritures simultanées
s'attendent au plus cinq secondes au lieu d'échouer.

## Routes et services

Une route ne fait que trois choses : valider le corps avec un modèle Pydantic à champs
fermés (`extra="forbid"`), appeler un service, arrondir la réponse. Tout le reste est dans
les services.

| Service | Domaine |
|---|---|
| `composants`, `reclassement` | Composants, identifiants, fiche, reclassement dans un autre bloc |
| `prix_achat` | Dernier prix d'achat d'un composant (champ `dernier_achat` de la fiche), écart à la pièce et relevé proposé |
| `suivi_achats` | Classeur de suivi du service achats (option `suivi_service_achats` du projet, vérifiée avant toute analyse), en aller-retour : colonnes repérées par leur titre, couleurs lues dans la légende, référence en colonne masquée |
| `frais`, `demande_document` | Frais d'une commande ; document de demande de devis (PDF par fpdf2, Excel par openpyxl) |
| `obligatoires` | Champs obligatoires des composants, vérifiés à la création, à la modification et à l'import |
| `attributs`, `attributs_requetes`, `attributs_analyse` | Caractéristiques paramétrables, filtres et tris sur attribut, calculs d'analyse (routes et outils MCP, plus d'écran dédié) ; `attributs` porte aussi le marqueur « sans objet » (`SANS_OBJET`, `pour_api`), la conversion au changement d'unité (`convertir_unite`) et les attributs d'exemple |
| `attributs_cumul` | Somme d'un attribut de type nombre par ensemble, par bloc et pour le projet : les calculs sont dans les vues `v_ensemble_attribut` et `v_attribut_projet` (migration 047), le module les range dans l'ordre de l'arbre et complète les ensembles absents |
| `unites` | Familles d'unités des attributs nombre : lecture d'une saisie avec son unité (`lire`), facteur de conversion entre deux unités (`facteur`). La table des familles est recopiée dans `static/js/unites.js`, qui sert à l'affichage à l'unité la plus grande ; les deux se modifient ensemble |
| `blocs`, `parametres`, `listes` | Blocs, paramètres du projet, listes de valeurs |
| `ensembles`, `ensembles_arbre`, `ensembles_copie` | Ensembles et affectations, arborescence et budgets, duplication |
| `calendrier`, `planning_pauses`, `planning_periodes`, `planning_chemin` | Pauses du dossier : passage des dates enregistrées aux dates réelles et retour, aperçu d'une pause sur chaque projet (copie en mémoire, rien n'est écrit), périodes des projets en double de celles du dossier, chemin critique et marges |
| `registre_achats` | Commandes de tous les projets d'un dossier et commandes communes en une seule liste, avec les totaux repris par l'accueil et l'organisme |
| `planning`, `planning_taches`, `planning_lecture`, `planning_dossier` | Planning : structure (membres, pôles, lots, périodes, jalons), identifiants, archivage et synchronisation des membres avec les comptes ; tâches, sous-tâches, intervenants, enchaînement sans cycle, pièces attendues et décalage des suivantes ; lecture en arbre avec tout ce qui dépend de la date du jour (retard, conflit, pièces attendues, réceptions prévues), la date étant un paramètre ; `planning_dossier` pose le cadre du dossier (périodes `D-PER-n` et jalons `D-JAL-n` écrits dans la référence, numérotés par un compteur de la base commune, recopiés dans les projets par `propagation` hors des quatre familles et de leur interrupteur, contrôles de la référence : date d'un jalon figée quand un projet a pris l'instantané, case d'instantané seulement pour une date future) et marque dans la lecture du planning ce qui vient du dossier |
| `commandes`, `receptions`, `mouvements`, `demandes_devis` | Achats, réceptions et retours de pièces (`receptions.retour_ligne`), stock, préparation des demandes de devis ; `commandes.check_modif_ligne` et `_check_recu_garde` protègent le reçu |
| `communes`, `communes_sync`, `communes_documents`, `suivi_communes` | Commandes communes d'un dossier : droits, en-tête, lignes, frais, réception ; parts de chaque projet et synchronisation des copies ; documents joints à chaque copie ; suivi du service achats |
| `catalogue` | Catalogue du dossier : références des autres projets proposées à la création d'un composant (lues dans leurs bases, gardées en mémoire tant que leurs fichiers n'ont pas changé), reprise avec copie des fiches techniques |
| `fournisseurs`, `fournisseurs_liste` | Fournisseurs, comparaison avec une liste Excel |
| `documents`, `corbeille` | Fichiers joints, corbeille et accord des fichiers après restauration |
| `import_lecture`, `import_colonnes`, `import_analyse`, `import_doublons`, `import_application`, `import_depots`, `modeles` | Travail en équipe par Excel |
| `export_excel`, `export_composants` | Export complet automatique, export de la liste filtrée |
| `pilotage`, `sante` | Indicateurs du projet, état du serveur |
| `tableau_bord`, `tableau_bord_a_traiter` | Écran d'accueil du projet : `get_tableau_bord` en déduit la phase (démarrage, chiffrage, achats, montage) et réunit en un appel pilotage, blocs, avancement, planning et dépenses cumulées ; la liste « À traiter » est dans le second fichier. Aucun montant n'y est calculé : les vues font foi |
| `historique`, `journal` | Frise d'un composant, journal global, écriture journalisée |
| `recherche` | Recherche globale |
| `authentification`, `comptes`, `droits` | Mots de passe et sessions, comptes et invitations, table des droits et vérifications |
| `jetons_api`, `mcp`, `mcp_outils` | Assistant IA : ouverture par projet et jetons personnels ; protocole MCP (JSON-RPC, appel d'une route dans le processus sous l'identité du jeton) ; liste des outils, qui sert aussi de liste blanche de routes ; une sauvegarde du projet précède chaque série d'écritures de l'assistant (une série s'arrête après 30 minutes sans écriture) |
| `tableur` | Outils communs aux classeurs produits (aucune cellule exportée n'est une formule) |
| `instantanes`, `instantanes_comparaison`, `instantanes_export` | Instantané d'un jalon : demande, prise (copie par l'API de sauvegarde, date de référence fixée, table `instantane_contexte`), prise du jour venu au démarrage et à la première requête de la journée, ouverture en lecture seule avec copie de travail migrée pour un schéma plus ancien, inventaire des empreintes de documents citées, rapprochement des fichiers et des jalons, nouvelle prise d'un instantané (`refaire`, l'ancien fichier part dans `jalons/anciennes/`) ; comparaison de deux états, chacun lu dans sa propre base ; export de la comparaison en classeur Excel (`instantanes_export`, trois feuilles, arrondi à l'écriture) |
| `nettoyage`, `suppressions`, `sauvegardes` | Contrôles de qualité, suppressions physiques, sauvegardes (rotation : 20 dernières et la dernière de chacun des 30 derniers jours) et archive |

Une fonction de service dépasse rarement cinquante lignes. Quand elle grossit, on la
découpe ; plusieurs domaines sont déjà répartis sur plusieurs fichiers pour cette raison.

## Les calculs

La règle est de calculer dans la base. `v_composant` produit, pour chaque composant, la
quantité à acheter, le PU HT, le total, les quantités commandées et reçues, le stock,
l'avancement. Les autres vues s'appuient sur elle : `v_bloc`, `v_ensemble`,
`v_ensemble_cumul`, `v_commande`, `v_pilotage`… Aucune vue n'arrondit. L'arrondi à deux
décimales se fait une seule fois, par `round_output()` au moment de renvoyer la réponse,
ou dans l'export. Arrondir un PU HT avant de le multiplier fausse les totaux de quelques
centimes, et c'est exactement ce que les tests vérifient sur le jeu d'essai.

`v_composant` est aussi la seule vue qui passe des lots aux pièces. Une ligne de commande
compte des lots et garde la taille du lot qu'elle avait à sa création ; la vue multiplie
ses quantités par cette taille, sans toucher à son montant, et arrondit le nombre de lots à
acheter en entiers, sans dépendre de la fonction `ceil()` de SQLite. Tout le reste lit des
pièces, et tout pré-remplissage d'une ligne lit `prix_lot_ht` et `reste_a_commander_lots`.

Trois calculs font exception et vivent en Python, parce qu'ils s'expriment mal en SQL : la
répartition récursive des budgets d'ensemble (`ensembles_arbre`), l'assemblage de la frise
d'un composant (`historique`) et la détection des doublons à l'import
(`import_doublons`, qui compare des libellés). Ils ne stockent rien et sont recalculés à
chaque lecture.

Deux montants ne se comparent jamais avec `==` : on tolère 0,01 €.

## Le journal

Toute modification passe par `journal.write_journal()` ou `journal.update_with_journal()`.
`journal.unarchive()` remet une ligne archivée en service (409 si elle ne l'est pas) et
`journal.get_archivage()` relit au journal la date et l'auteur de son dernier archivage,
pour le bandeau des fiches archivées.
La seconde compare champ par champ l'état actuel et les valeurs demandées, n'écrit que ce
qui change réellement, et laisse une ligne de journal par champ modifié avec l'ancienne et
la nouvelle valeur. Chaque ligne porte l'horodatage local, la table et la clé concernées,
l'origine (`interface` ou `import`), l'auteur et, pour un import, le lot qui l'a produite.
L'auteur n'est pas passé en paramètre : `write_journal()` le lit sur la connexion
(`db.auteur(conn)`), où `get_conn` l'a posé.

Certaines clés sont composées, et la frise d'un composant s'appuie sur ces formats :

| Table journalisée | Clé | Exemple |
|---|---|---|
| `affectation` | `ENSEMBLE:COMPOSANT` | `CHASSIS:ROB-ALI-003` |
| `composant_attribut` | `COMPOSANT:ATTRIBUT` | `ROB-ALI-003:tension` |
| `valeur_liste` | `LISTE:CODE` | `criticite:Bloquant` |
| `commande`, champ `ligne N` | numéro de commande, valeur = composant | `CMD-004` |
| `commande` ou `composant`, champ `document N` | cible, valeur = nom du fichier | `CMD-004` |

Une suppression physique écrit une ligne au champ `suppression`, dont l'ancienne valeur est
un résumé JSON de ce qui a été supprimé. Le journal se lit dans la fiche d'un composant et
dans Paramètres › Historique.

## Le schéma et ses migrations

Le schéma est construit par les fichiers `backend/migrations/NNN_nom.sql`, appliqués dans
l'ordre au démarrage, chacun dans sa propre transaction avec l'enregistrement de son numéro
dans `schema_version`. Une migration appliquée n'est jamais modifiée : toute évolution est
un nouveau fichier.

Une migration qui reconstruit une table (SQLite ne sait pas tout faire par `ALTER TABLE`)
commence par la ligne `-- nomentrace: reconstruction`. Les clés étrangères sont alors
suspendues le temps du script, puis vérifiées avant la validation. Elle doit supprimer et
recréer les vues qui dépendent de la table.

Les valeurs des listes paramétrables sont contrôlées par des déclencheurs qui refusent une
valeur absente de `valeur_liste`. Les listes figées (statuts de commande, de ligne, de
montage, base de prix, sens d'un mouvement) sont des contraintes `CHECK`. Une expression
`WITH` est interdite dans un déclencheur SQLite : c'est pourquoi le refus des cycles dans
l'arbre des ensembles est fait par le service, la base ne refusant que le cas d'un
ensemble parent de lui-même.

## Les fichiers

Les documents joints sont écrits sous `echange/documents/commandes/<numéro>/` ou
`echange/documents/composants/<identifiant>/`, sous un nom nettoyé, avec leur taille et
leur empreinte SHA-256 en base. Un même fichier ne peut pas être joint deux fois à la même
cible. Retirer un document l'archive, le fichier reste. Seule la suppression d'une
commande supprime des fiches de document ; leurs fichiers partent alors dans
`_corbeille/`, nommés `<empreinte>_<nom>`. Après une restauration,
`corbeille.verifier_documents()` compare la base et le disque, remet en place ce qui
manque et range ce qui est de trop. Les empreintes citées par les instantanés de jalon
(`instantanes.empreintes_citees`) échappent à « Vider la corbeille », et `documents.get_fichier`
retrouve par son empreinte, à la corbeille, le fichier d'une fiche supprimée depuis la prise.

Les instantanés de jalon sont rangés à côté de la base, dans `data/projets/<code>/jalons/` :
`JAL-n.db`, lecture seule sur le disque, `anciennes/` pour un fichier mis de côté (sans prise enregistrée, ou remplacé par « Refaire l'instantané »), et `cache/`
pour les copies de travail migrées (`JAL-n_<schéma>.db`), écrites dans un fichier temporaire
renommé sous un verrou par fichier et régénérables à volonté. `instantanes.rapprocher` accorde
au démarrage, et après la restauration d'une sauvegarde, les fichiers et les jalons : un fichier
sans prise enregistrée et à la même date que son jalon lui est rattaché, sinon il est mis de côté ;
une ligne sans fichier reprend le fichier de `anciennes/` qui porte sa prise enregistrée (`_remettre` ; le résultat du rapprochement la liste sous la clé `remis`), sinon elle est gardée et journalisée ; les copies de travail d'un autre schéma ou d'un
instantané disparu sont effacées.

`sauvegardes.build_archive()` construit l'archive d'un projet : copie cohérente de sa
base par l'API de sauvegarde de SQLite, documents, corbeille et instantanés de jalon (`jalons/` et
`jalons/anciennes/`, pas `cache/`). `build_archive_serveur()`,
appelée par la ligne de commande du serveur, y ajoute la base commune et range chaque
projet sous `projets/<code>/`. `restauration.restore_archive()` remet en place l'un ou
l'autre format, application arrêtée : elle refuse une archive au chemin suspect, sans base,
mêlant les deux formats ou à la base illisible avant de rien toucher, sauvegarde les bases
en place, met de côté les dossiers de documents et d'instantanés au lieu de les effacer, et garde inscrits
les projets absents de l'archive.

L'export Excel complet est confié à `PlanificateurExport`, un fil unique qui attend deux
secondes de calme après la dernière écriture avant d'exporter, pour ne pas réécrire le
classeur à chaque frappe. Si le fichier est verrouillé par Excel, il réessaie toutes les
trente secondes. L'écriture passe par un fichier temporaire renommé à la fin.

## L'import Excel

Le travail en équipe par Excel passe par quatre étapes, chacune dans son service.
`modeles` génère un classeur par bloc ou par ensemble, avec les valeurs actuelles et des
listes déroulantes. `import_lecture` lit un classeur déposé et reconnaît ses colonnes
(`import_colonnes`). `import_analyse` compare chaque ligne à la base et la classe
(nouveau, modifié, identique, doublon, affectation, entité inconnue, invalide) ; il
n'écrit que dans `import_lot` et `import_ligne`. `import_application` applique ce que
l'utilisateur a retenu, en une transaction, après une sauvegarde, et refuse une ligne dont
un champ a changé en base depuis l'analyse.

## L'interface

Le front est fait de modules ES natifs chargés directement par le navigateur. Quelques
règles le structurent.

Tous les appels réseau passent par `static/js/api.js` ; aucun `fetch` ailleurs. Une erreur
de l'API y devient une exception `ErreurApi` dont le message est celui du serveur, affiché
dans le bandeau d'erreur par `ui.afficherErreur()`. Par défaut, le chemin d'une requête reçoit
le préfixe `/p/<code>` du projet affiché ; l'option `nu` de `requete` l'envoie tel quel, pour
une route du dossier appelée depuis une page de projet (`getCommuneDuDossier` et
`patchCommuneDuDossier`, utilisées par la page d'une commande commune vue d'un projet).

Sur la page d'un instantané, `instantane.js` pose le mode de consultation : classe
`mode-instantane` sur `body` (fond teinté), bandeau collé sous l'en-tête, pastille dans le menu,
« au JJ/MM/AAAA » à la fin du titre de chaque écran, écrans Imports et Jalons retirés du menu.
La session n'y accorde aucun droit d'écriture. Les écrans des jalons sont `pages/jalons.js`
(frise, liste, fiche, nouveau jalon) et `pages/jalons_comparaison.js` ; `api.js` y exporte
`INSTANTANE` (le jalon lu dans l'adresse, vide sur le projet vivant) et `PREFIXE_VIVANT`, qui sert
aux liens vers le projet actuel depuis un instantané.

Le routage se fait par le hash de l'adresse (`#/composants?bloc=ALI`), dans
`router.js`. `app.js` associe chaque chemin à la fonction d'affichage d'une page de
`static/js/pages/`. Une page reçoit un conteneur et les paramètres de l'adresse, et
reconstruit son contenu ; l'état qui mérite d'être partagé (filtres, tri, fiche ouverte,
onglet) est écrit dans l'adresse par `remplacerRoute()`.

Les éléments se construisent avec `el(balise, attributs, ...enfants)` de `ui.js`, sans
gabarit HTML. `format.js` centralise le format français : espace fine insécable comme
séparateur de milliers, virgule décimale, euro après le nombre, dates JJ/MM/AAAA, libellés
accentués des valeurs stockées sans accents. `edition.js` gère l'édition d'une cellule sur
place, `panneau.js` le panneau latéral unique, `formulaire.js` les champs et la lecture
d'un formulaire.

`session.js` charge une fois l'utilisateur connecté (`GET /api/session`) avant le premier
affichage. Il pose sur `body` des classes (`peut-ecrire`, `est-admin`, `peut-achats`,
`peut-ensembles`, `peut-planning`) qui masquent par CSS les éléments marqués `si-ecriture`,
`si-admin`, `si-achats`, `si-ensembles` ou `si-planning`, et fournit `ecritBloc()` pour ce qui dépend du bloc d'un
composant. Masquer n'est qu'un confort : le serveur refuse de toute façon. Une réponse 401
ramène à `connexion.html`, page à part qui sert aussi à choisir son mot de passe depuis
un lien d'invitation (le jeton est placé après `#`, donc jamais envoyé au serveur ni
écrit dans ses journaux). Une adresse saisie par un utilisateur ne devient un lien que si
elle est en http ou https (`ui.lienExterne()`).

La base fait foi : aucune donnée métier n'est gardée dans le navigateur. `localStorage` ne
sert qu'à retenir l'état du menu latéral. Le CSS est un seul fichier, dont les couleurs et
les espacements sont des variables, et le HTML ne porte pas de style en ligne.

## Les tests

`pytest` couvre la logique métier : calculs, conversions HT et TTC, écarts d'affectation,
moteur d'import, identifiants, arborescence et budgets, historique, sauvegardes et
corbeille. Il n'y a pas de test d'interface. Chaque test travaille sur une base temporaire
créée par les fixtures de `tests/conftest.py`, jamais sur `data/`.

Les fixtures `client` et `client_essai` lancent l'application en mode local, avec les
en-têtes d'un navigateur du poste. `tests/test_comptes.py` la lance en mode connecté pour
éprouver la connexion, les invitations, chaque rôle sur chaque famille de routes, le
contrôle d'origine et les en-têtes ; le coût de scrypt y est abaissé pour la vitesse.

Les scripts de `deploiement/` ne sont pas couverts par pytest. L'intégration continue les
passe à `shellcheck` ; leur comportement (mise à jour, retour arrière, sauvegarde chiffrée,
restauration) a été éprouvé dans un conteneur Linux, et le guide se valide sur une vraie
machine.

Les tests qui ont besoin d'une base remplie utilisent `tests/jeu_essai.py` : un projet de
robot fictif de soixante composants répartis en neuf blocs, dont le total estimé vaut
3 184,98 € HT pour un budget de 3 000 €. Les fixtures `conn_essai` et `client_essai`
donnent une connexion ou un client HTTP sur cette base. Ce jeu n'est jamais chargé par
l'application.

## Ajouter une fonctionnalité

Le chemin habituel, du bas vers le haut :

1. Si le schéma change, écrire une nouvelle migration numérotée, et mettre à jour
   [MODELE.md](MODELE.md).
2. Écrire le calcul dans une vue si c'est possible, sans arrondi.
3. Écrire le service : transaction explicite, journal de chaque modification, erreurs
   métier en français.
4. Ajouter le modèle Pydantic du corps de requête et la route, qui arrondit sa réponse,
   puis sa règle d'accès dans `REGLES` (`services/droits.py`).
5. Écrire les tests pytest, sur le jeu d'essai si une base remplie est utile.
6. Ajouter l'appel dans `api.js`, puis l'écran ou la section dans `static/js/pages/`.
7. Vérifier `ruff check`, `ruff format` et `pytest`.

## Pour les évolutions prévues

Le multi-projet est décrit dans [FEUILLE_DE_ROUTE.md](FEUILLE_DE_ROUTE.md), l'hébergement
dans [deploiement/README.md](../deploiement/README.md).

Une connexion par un compte externe (Microsoft, GitHub) s'ajoutera comme un fournisseur de
plus dans la table `identite`, rattaché à un utilisateur existant : le reste des comptes
et des droits n'en dépend pas.

SQLite en mode WAL supporte bien une quinzaine d'utilisateurs, à condition que les
écritures restent courtes, ce qu'elles sont. Le planificateur d'export est un fil unique
dans le processus : l'application doit tourner en un seul processus Uvicorn, sans
plusieurs workers.

Plusieurs projets sur un même serveur ont chacun leur base et leur dossier d'échange,
plutôt qu'une colonne de projet dans chaque table : le code des services reste mono-base,
et aucune donnée ne peut passer d'un projet à l'autre par un filtre oublié. Les comptes
sont dans la base commune, où les rôles sont attribués projet par projet
(`acces.projet`).
