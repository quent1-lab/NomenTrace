# API

L'interface de Nomentrace ne fait rien que l'API ne permette : tout passe par des routes
JSON sous `/api/`, qu'on peut appeler depuis un script. Ce document les liste par domaine.
Le détail exact des champs acceptés est dans les modèles Pydantic de `backend/models.py`.
En mode local, FastAPI publie une description interactive sur
<http://127.0.0.1:8000/docs> ; en mode connecté, elle n'est pas publiée.

## Conventions

Chaque route se demande aussi sous l'adresse de son projet, `/p/<code>/api/...`, où
`<code>` est le code d'adresse du projet : c'est ainsi que l'interface les appelle. Le
préfixe est retiré avant tout traitement, si bien que les routes, les droits et le contrôle
d'origine sont ceux décrits ici. Un code inconnu ou mal formé (autre chose que des
minuscules, des chiffres et des tirets) reçoit 404. Une adresse sans préfixe vise le projet
de l'instance (`NOMENTRACE_PROJET`). Hors de l'API, `/` renvoie vers `/p/<code>/`.

Les corps de requête et les réponses sont en JSON, sauf les dépôts de fichiers
(`multipart/form-data`) et les téléchargements (classeurs Excel, archive zip, documents).
Un champ inconnu dans un corps est refusé. Les montants sont en euros, hors taxes sauf
mention contraire, arrondis à deux décimales dans les réponses, sauf le prix d'un lot (`prix_lot_ht`, `pu_ht_devis`), à six décimales parce qu'il se multiplie par les lots ; les taux de TVA sont des
fractions (0,2 pour 20 %). Une ligne de commande compte des lots (`qte_commandee`, `qte_recue`, `pu_ht_devis` au prix
d'un lot, `qte_par_lot` figé à sa création) ; un composant compte ses quantités en pièces.
Changer `qte_par_lot` d'un composant chiffré sans `pu_releve` dans la même requête est
refusé (400). Les dates sont au format `AAAA-MM-JJ`, les horodatages en
`AAAA-MM-JJTHH:MM:SS`, heure locale.

Les valeurs énumérées circulent sans accents, telles qu'elles sont stockées (`Recu`,
`Non commence`) ; c'est l'interface qui les accentue.

Un PATCH ne modifie que les champs présents dans le corps. Un composant, un ensemble, une
commande ou un fournisseur s'archive par `POST …/archiver` et se remet en service par
`POST …/desarchiver` ; il n'y a pas de DELETE sur ces éléments, et les suppressions
physiques passent par les routes de nettoyage.

Une erreur renvoie `{"erreur": "message en français"}` avec un code adapté : 400 pour un
refus métier, 404 pour un élément introuvable ou archivé, 409 pour un conflit avec l'état
de la base (code déjà pris, cycle, contrainte), 422 pour des données invalides, 500 pour
un cas imprévu. Les caractères de contrôle (hors tabulation et retour à la ligne) sont retirés des
textes d'un corps de requête, et un entier hors de ce que la base stocke (plus de 2^63 - 1 en
valeur absolue) est refusé en 422.

## Connexion et droits

En mode connecté, l'API s'utilise avec la session ouverte par `POST /api/session`, portée
par le cookie `nomentrace_session` (HttpOnly, SameSite=Lax, Secure en HTTPS). Sans session
valide, une route répond 401 ; avec une session mais sans le droit demandé, 403. Seules
`/api/sante`, l'ouverture et la fermeture de session et les routes d'invitation sont
accessibles sans connexion ; `/api/sante` ne donne alors ni le nom du projet ni l'état de
l'export.

La condition de chaque route (lecture, écriture, permission « achats », « ensembles »,
« attributs » ou « planning », bloc du composant concerné, administrateur) est écrite dans la table `REGLES` de
`backend/services/droits.py`, qui fait référence. Une route absente de cette table est
réservée à l'administrateur.

Toute écriture (POST, PATCH, PUT, DELETE) doit porter un en-tête `Origin` égal à l'adresse
du serveur, comme le fait un navigateur ; un script qui appelle l'API l'ajoute lui-même.
Sinon la requête est refusée en 403. En mode local, seules les requêtes émises depuis le
poste et adressées à `127.0.0.1` ou `localhost` sont servies.

En mode connecté, le déposant d'un import est l'utilisateur, quoi que dise le champ
`depose_par` ; `demande_par` (commande, demandes de devis) et `par_qui` (réception,
mouvement) valent l'utilisateur quand ils sont absents.

Le PATCH d'un composant accepte `modifie_le`, la date de modification lue avant l'édition :
si le composant a changé depuis, rien n'est écrit et la réponse est un 409 qui nomme
l'auteur de la dernière modification.

## Session et comptes

| Méthode | Chemin | Rôle |
|---|---|---|
| POST | `/api/session` | Connexion : `identifiant`, `mot_de_passe` ; 401 si refusée, 429 après trop d'échecs, 503 si trop de connexions sont en cours |
| GET | `/api/session` | Utilisateur connecté et ses droits effectifs dans le projet de l'adresse (`tous_blocs`, `admin_serveur` compris), nom du projet, nom d'équipe, mode local ; `nom_libre` dit si le projet choisit son nom (hors dossier, ou dossier qui n'en donne pas) ; dans un projet rangé, `libres` liste les familles que le dossier laisse libres (`blocs`, `listes`, `attributs`, `etablissement`, qui s'affiche « Structure ») et `fournisseurs_libres` dit si l'organisme laisse libre la liste des fournisseurs |
| DELETE | `/api/session` | Déconnexion : la session est supprimée côté serveur |
| POST | `/api/invitation/verifier` | Validité d'un jeton d'invitation (`jeton`) : compte concerné, ou 410 |
| POST | `/api/invitation` | Choix du mot de passe (`jeton`, `mot_de_passe`), puis session ouverte ; 400 qui cite les exigences non remplies |
| GET, POST | `/api/utilisateurs` | Comptes du projet ; création (renvoie le jeton d'invitation, une seule fois) |
| PATCH | `/api/utilisateurs/{id}` | Nom, rôle, blocs, permissions, actif |
| POST | `/api/utilisateurs/{id}/invitation` | Nouveau lien : efface le mot de passe et ferme les sessions |
| DELETE | `/api/utilisateurs/{id}` | Retire le compte du projet, sans toucher au compte |

Les routes `/api/utilisateurs` sont réservées à l'administrateur et répondent 409 en mode
local, où il n'y a pas de comptes. La création avec l'adresse d'un compte existant lui
ouvre le projet sans invitation (`existant` vrai). Le nom, l'activation et le nouveau lien
d'un compte qui a des droits hors du projet répondent 403, sauf pour l'administrateur du
serveur.

La connexion est commune à tous les projets : `POST /api/session` accepte tout compte qui a
au moins un accès (projet, dossier, organisme, serveur) et n'ouvre la base d'aucun projet.

## Organismes, dossiers et accueil

Ces routes n'appartiennent à aucun projet : sans préfixe `/p/<code>`, elles contrôlent
l'organisme ou le dossier visé. Elles répondent 401 sans session et 403 hors de son
périmètre.

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/accueil` | Projets visibles, rangés par organisme et dossier, avec accès et résumé ; `alertes` : avertissements sur la sauvegarde nocturne, pour l'administrateur du serveur seul (liste vide sinon) ; `destination` quand le compte n'a qu'un projet ; `achats` par dossier dont le compte ouvre la page : totaux du registre des commandes, `complet` et `alertes` (commandes en retard ou à réceptionner, la livraison la plus ancienne d'abord, une commune comptée une fois avec les équipes concernées), `null` sinon ou si le dossier est hors ligne ; `enveloppe_ht` du dossier pour ces mêmes comptes ; `a_valider` par organisme : nombre de fournisseurs « à valider » de sa liste, pour la gestion de l'organisme et le profil « Achats et stock » (`null` pour les autres) |
| POST | `/api/organismes` | Nouvel organisme (`code`, `nom`) ; administrateur du serveur |
| GET, PATCH | `/api/organismes/{code}` | Dossiers, budget cumulé, administrateurs (pour la gestion) ; `enveloppe_ht` et `achats` (comme `/api/accueil`) de chaque dossier ; PATCH : `nom`, `saisie_budget` (`HT` ou `TTC`, unité de saisie des budgets) et `fournisseurs_libres` (booléen : liste de fournisseurs propre à chaque projet ou imposée ; gestion de l'organisme) ; la lecture donne `fournisseurs_libres` et `a_valider` (même règle que l'accueil) ; passer à `false` répond 409 si la liste de l'organisme, recopiée, changerait une ligne existante d'un projet, avec le détail par projet ; une réponse réussie porte aussi `propagation`, le rapport de l'accord des projets |
| DELETE | `/api/organismes/{code}?confirmation=<code>` | Suppression de l'organisme entier : ses dossiers, leurs projets et sa liste de fournisseurs `org-<code>` ; administrateur du serveur seul (403 sinon), `confirmation` égale au code (400 sinon) ; tout part à la corbeille |
| POST | `/api/organismes/{code}/dossiers` | Nouveau dossier (`code`, `nom`, `nom_projet`) ; gestion de l'organisme |
| POST | `/api/organismes/{code}/membres` | Profil d'organisme (`identifiant`, `nom`, `profil`) ; compte créé au besoin, avec son jeton d'invitation |
| PATCH, DELETE | `/api/organismes/{code}/membres/{id}` | Changement de profil ; retrait |
| GET, PATCH | `/api/dossiers/{code}` | Projets du dossier avec leur résumé (`budget_impose`, `budget_ttc`), responsables achats, candidats, `budget_ht` (enveloppe), `budget_reparti_ht` (somme des budgets connus de ses projets), `budget_reste_ht` (négatif : dépassement) et leurs équivalents `*_ttc` avec `taux_tva` ; PATCH : nom, nom du projet, `partage_composants`, `budget_ht` ou `budget_ttc` (enveloppe, `null` pour l'effacer ; les deux ensemble sont refusés), `libres` (objet `{famille: booléen}` sur `blocs`, `listes`, `attributs`, `etablissement` : `true` laisse la famille libre dans chaque projet ; gestion de l'organisme) ; la lecture donne `libres` pour les quatre familles. Repasser une famille à `false` répond 409 si l'alignement sur le dossier modifierait ou retirerait une ligne d'un projet, ou si un projet est hors ligne : le message nomme les projets et le nombre de lignes, et rien n'est écrit |
| DELETE | `/api/dossiers/{code}?confirmation=<code>` | Suppression du dossier, de tous ses projets archivés compris et de ses paramètres communs `ref-<code>` ; mêmes règles de droit et de confirmation |
| POST | `/api/dossiers/{code}/projets` | Nouveau projet (`code`, `nom_equipe`, `prefixe_id`, `nom_projet`, `admin_identifiant`, `modele`) : base créée et en ligne sans redémarrage ; `nom_projet`, facultatif, n'est pris que si le dossier ne donne pas de nom à ses projets ; `modele`, un projet du même dossier dont il reprend les listes locales et les ensembles |
| POST | `/api/dossiers/{code}/responsables` | Responsable achats (`utilisateur_id`), choisi parmi les membres des projets du dossier |
| DELETE | `/api/dossiers/{code}/responsables/{id}` | Retrait d'un responsable achats |
| PATCH | `/api/projets/{code}` | Rangement dans un dossier (administrateur du serveur), avec le rapport de la synchronisation ; nom d'équipe ; `budget_ht` ou `budget_ttc` (administrateur de l'organisme ; les deux ensemble sont refusés ; `null` rend le budget au projet, qui garde le dernier montant) |
| DELETE | `/api/projets/{code}` | Retrait d'un projet : gestion de l'organisme du dossier, administrateur du serveur pour un projet hors dossier ; une référence ne se retire pas (403), un projet hors ligne répond 503. Sans composant, commande, mouvement de stock ni document, le projet est supprimé (sauvegarde, dossiers à la corbeille, lignes de la base commune effacées) ; sinon il est archivé. Avec `?confirmation=<code>`, réservé à l'administrateur du serveur (403 sinon, 400 si la confirmation n'est pas le code), le projet est supprimé même non vide. Réponse `{code, action, traces}` : `action` vaut `supprime` ou `archive`, `traces` liste ce que le projet contient (vide si supprimé) |

Les réglages communs d'un dossier se règlent par les routes ordinaires des blocs, listes,
attributs et paramètres, sous l'adresse de sa référence, `/p/ref-<dossier>/`. Toute
écriture réussie y est aussitôt recopiée dans chaque projet du dossier. Sous cette adresse,
seules ces routes, les limites d'envoi, la session, la santé, le journal et l'historique répondent ; les autres
donnent 404. Dans un projet rangé, une écriture d'un réglage imposé répond 409, quelle que
soit la route. `GET /api/dossiers/{code}` donne, pour l'administrateur de l'organisme, le
code de la référence et l'état à jour de chaque projet. `GET /api/session` dit si la page est
une référence (`reference`, `type_reference` : `dossier` ou `organisme`) ou un projet rangé
(`imposes`), avec le nom du dossier ou de l'organisme. Dans un projet rangé dont le dossier ne donne pas de nom, le nom du projet reste modifiable par `PATCH /api/parametres`.

Le planning n'y ouvre que sa lecture (`GET /api/planning`), les périodes, les jalons, les pauses et les archives : `POST` et `PATCH` sur `periodes`, `jalons` et `pauses`, `archiver`, `desarchiver` et, pour un jalon, `instantane` et `instantane/annuler`. Toute autre route du planning (tâches, pôles, lots, membres, comparaison, `instantane/refaire`) répond 403 ou 404 selon le cas. Les éléments créés prennent les codes `D-PER-n`, `D-JAL-n` et `PAU-<dossier>-n`. Un jalon du dossier ne se rattache pas à un pôle (`pole_id` refusé). Sur la référence, `instantane` coche seulement la case : chaque projet prendra l'instantané à la date du jalon, et la demande est refusée pour une date qui n'est pas après aujourd'hui ; `instantane/annuler` est refusé une fois la date arrivée. Changer la date d'un jalon dont l'instantané est pris dans au moins un projet répond 409 avec la liste des projets (un projet hors ligne compte comme l'ayant pris). Dans un projet rangé, modifier, archiver ou désarchiver une période, un jalon ou une pause posé par le dossier répond 409, et créer une pause répond 403.

La liste des fournisseurs d'un organisme se règle par les routes `/api/fournisseurs` et la
suppression `/api/nettoyage/entites/fournisseur/{nom}`, sous l'adresse de sa référence
`/p/org-<organisme>/` ; les listes s'y lisent, le reste répond 404. Les profils « gestion »
et « achats et stock » y sont administrateurs, « lecture » lecteur. `GET
/api/organismes/{code}` donne le code de cette référence (`fournisseurs`). La suppression
d'un fournisseur de cette base répond 409 quand un projet d'un organisme aux fournisseurs
libres le détient dans sa liste : il faut l'archiver.

Dans un projet rangé, `POST /api/fournisseurs` ne crée pas sur place : il propose le nom à
l'organisme, au statut « A valider », puis l'ajoute à la liste du projet (permission
« achats », 403 sinon ; 409 si le nom existe déjà dans le projet, ou, quand l'organisme
impose sa liste, dans celle de l'organisme ; quand elle est libre, un nom déjà dans la base
y est simplement repris). `PATCH /api/fournisseurs/{nom}` y répond 409 quand l'organisme impose sa liste ;
quand elle est libre, il écrit la fiche dans la base de l'organisme (permission « achats »)
puis l'accorde dans les projets qui la détiennent. Un changement de `statut` y est refusé
(403) : il se règle sur la page de l'organisme. `GET /api/fournisseurs?base=true` renvoie, pour
un organisme aux fournisseurs libres, les noms (`[{nom}]`) de la base que le projet n'a pas
encore, et une liste vide sinon. L'application d'un import (`POST /api/imports/{depot}/appliquer`)
dans un projet rangé propose de même à l'organisme les fournisseurs absents dont la création
est retenue.

## Commandes communes

Routes communes, hors de tout projet. Toutes demandent de voir le dossier ; les écritures,
d'être responsable achats du dossier ou administrateur de l'organisme au profil « gestion »
ou « achats et stock » (403 sinon). Une écriture répond la commune relue, avec le rapport de
la synchronisation (`synchronisation` : projets écrits, projets hors ligne, `perimee`).

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/dossiers/{code}/commandes` | Registre des achats du dossier : commandes propres de chaque projet et communes (une seule ligne, `projets` porte la part de chacun), alertes `en_retard` et `a_receptionner`, `montant_ht` et sa nature (`Reel`, `Estime`, `Devis`), `totaux` ; `hors_ligne` et `fermes` nomment les projets non lus, `complet` est alors faux |
| POST | `/api/dossiers/{code}/planning/pauses/apercu` | Gestion de l'organisme. Effet d'une pause à poser (`debut`, `fin`), à déplacer (`id`, `debut`, `fin`) ou à retirer (`id`, `retirer`), sans rien écrire : par projet, `taches` qui bougent (`avant`, `apres`), `terminees_gardees`, `fin_avant`, `fin_apres`, `jalons_depasses` ; `hors_ligne` nomme les projets non lus |
| GET, POST | `/api/dossiers/{code}/planning/periodes-en-double` | Gestion de l'organisme. GET : par projet, les périodes propres au projet qui font double emploi avec une période du dossier (`a_archiver`, `raison` `nom` ou `dates`, `remplacee_par`) et celles qui restent (`gardees`). POST (`periodes` : liste de `projet`, `id`) : archive celles acceptées qui font encore double emploi ; les autres reviennent dans `ignorees` |
| GET, POST | `/api/dossiers/{code}/communes` | Communes actives avec projets, statut, estimé et réel, `acheteur`, `suivi_actif` (option du suivi d'un service achats, lue dans les paramètres communs du dossier) ; nouvelle commune (`fournisseur_nom` de la liste de l'organisme, champs d'une commande, `lignes` facultatives : contrôlées avant toute écriture : une ligne fausse, ou un projet qui ne peut pas avoir ce fournisseur (409), refuse la création) |
| GET | `/api/dossiers/{code}/communes/candidats` | Mêmes besoins que `…/{numero}/candidats`, avant de créer la commune |
| GET | `/api/dossiers/{code}/communes/fournisseurs` | Fournisseurs validés de l'organisme |
| GET, PATCH, DELETE | `/api/dossiers/{code}/communes/{numero}` | Commune, lignes par projet, part de chaque projet, frais, projets hors ligne ; modification de l'en-tête (Livré et Livré partiel refusés, 400 ; refus ou archivage d'une commande passée, 503 si un de ses projets est hors ligne ; fournisseur absent d'un projet, 409) ; archivage, copies comprises. La page Achats d'un projet appelle aussi GET et PATCH, sans le préfixe `/p/<code>`, pour le responsable achats (`acheteur`) |
| GET | `/api/dossiers/{code}/communes/{numero}/candidats` | Composants achetés de chaque projet en ligne, avec fournisseur, reste à commander et lien produit ; `prix_lot_ht` à six décimales, pour ne pas fausser un total de plusieurs lots |
| POST | `/api/dossiers/{code}/communes/{numero}/lignes` | Lignes (`projet`, `composant_id`, `qte_commandee`, `pu_ht_devis`, `commentaire`), chacune dans la copie de son projet, créée au besoin |
| PATCH, DELETE | `/api/dossiers/{code}/communes/{numero}/lignes/{projet}/{id}` | Quantité, prix, commentaire, statut (À commander, Commandée, Annulée) ; suppression d'une ligne sans réception |
| POST | `/api/dossiers/{code}/communes/{numero}/frais` | Nouveau frais |
| PATCH, DELETE | `/api/dossiers/{code}/communes/{numero}/frais/{id}` | Modification, retrait d'un frais |
| POST | `/api/dossiers/{code}/communes/{numero}/reception` | Réception (`date`, `emplacement`, `par_qui`, `lignes` : `projet`, `id`, `qte`, `qte_recue_lue`, `emplacement` facultatif par ligne) ; écart avec la quantité lue : 409, rien n'est écrit ; la réponse porte `entrees` (voir la réception d'une commande) avec le `projet` de chaque entrée |
| POST | `/api/dossiers/{code}/communes/{numero}/documents` | Dépôt (multipart, comme pour une commande) : joint à la copie de chaque projet |
| DELETE | `/api/dossiers/{code}/communes/{numero}/documents/{empreinte}` | Retrait du document de toutes les copies (archivé) |
| GET | `/api/dossiers/{code}/communes/{numero}/documents/{projet}/{id}/fichier` | Fichier d'un document, lu dans la copie d'un projet |
| GET | `/api/dossiers/{code}/communes/{numero}/demande-devis.{pdf,xlsx}` | Demande de devis, articles de tous les projets regroupés ; `avant` |
| POST | `/api/dossiers/{code}/communes/suivi/analyse` | Classeur du service achats : propositions pour les communes, lignes à ajouter |
| POST | `/api/dossiers/{code}/communes/suivi/appliquer` | Applique les changements retenus et renvoie le classeur complété |

Dans un projet, la copie se lit par les routes des commandes (`commune` donne son numéro) ;
seule sa réception y est permise, avec `qte_recue_lue` sur chaque ligne (400 sans, 409 sur
écart). Toute autre écriture sur elle répond 409. Pour toute commande, `qte_recue_lue` est
accepté et vérifié de la même façon. `GET /api/session` dit si le compte voit le dossier du
projet (`voit_dossier`). Le suivi du service achats d'un projet ignore les copies et les
lignes des communes. L'analyse d'un classeur de suivi donne aussi
`nb_lignes_a_completer` : lignes déjà présentes dont des cases vides seront remplies.
Les lignes d'une commande commune portent `emplacement_connu`, lu dans le projet de chaque ligne.

## Projet, pilotage et historique

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/sante` | État du serveur, nom du projet, export en attente |
| GET | `/api/pilotage` | Indicateurs du projet (vue `v_pilotage`), dont l'estimation finale et la marge prévue |
| GET | `/api/tableau-bord` | Tout ce que lit l'écran d'accueil du projet, en un appel : `phase` (`demarrage`, `chiffrage`, `achats` ou `montage`), `pilotage`, `blocs` (vue `v_bloc`), `achats` (comptes par avancement, devis demandés et reçus, réceptions sous 7 jours), `a_traiter` (points non nuls, du plus grave au moins grave, avec leurs premières lignes et le lien de la liste filtrée), `planning` (prochaines échéances, tâches en retard ou en attente de pièces), `depenses` (commandé cumulé par date), et selon la phase `plus_gros`, `devis_attente`, `montage` ou `demarrage`. Lecture seule, ouverte à tout rôle |
| GET, PATCH | `/api/parametres` | Paramètres du projet : nom, préfixe, budget (`budget_ht` ; `budget_ttc` accepté en saisie, converti en HT au taux par défaut, refusé avec `budget_ht`, et renvoyé en lecture), TVA par défaut, champs obligatoires et leur portée, taille maximale d'un document (`taille_max_document_mo`, entier de 1 au plafond d'envoi), coordonnées de la structure qui achète (`etablissement_nom`, adresses, contact achats, `siret`, `numero_tva`, `mentions_facture`) et option `suivi_service_achats` (`"1"` activé, `"0"` désactivé) |
| GET | `/api/envoi` | Limites d'un envoi, que l'interface vérifie avant d'envoyer : `envoi_max_octets` (plafond du serveur, tous fichiers compris), `document_max_octets` (réglage du projet), `extensions` acceptées pour un document |
| GET, POST, DELETE | `/api/parametres/logo` | Logo de la structure : l'image ; envoi (`fichier`, PNG ou JPEG, 2 Mo au plus) ; retrait |
| GET | `/api/parametres/logo/infos` | Présence du logo, dimensions en pixels, date de modification |
| GET | `/api/journal` | Dernières lignes du journal, filtrables par `table_cible` et `cle_cible` |
| GET | `/api/historique` | Journal filtré et paginé : `table`, `origine`, `du`, `au`, `texte`, `page`, `taille` |
| GET | `/api/historique/tables` | Tables présentes dans le journal |
| GET | `/api/historique/export` | Classeur Excel du journal filtré |
| GET | `/api/recherche?q=` | Recherche globale, deux caractères au moins |

## Blocs, listes et attributs

| Méthode | Chemin | Rôle |
|---|---|---|
| GET, POST | `/api/blocs` | Blocs ; création avec un code de 2 à 4 lettres |
| PATCH | `/api/blocs/{code}` | Modification (nom, ordre, budget cible, archivage…) |
| GET | `/api/blocs/{code}/prochain-id` | Identifiant que recevra le prochain composant du bloc |
| GET | `/api/listes` | Toutes les listes de valeurs paramétrables |
| POST | `/api/listes/{liste}` | Nouvelle valeur dans une liste |
| PATCH, DELETE | `/api/listes/{liste}/{code}` | Renommer, désactiver, supprimer une valeur non système |
| GET, POST | `/api/attributs` | Attributs de composant |
| PATCH | `/api/attributs/{code}` | Libellé, unité, ordre, activation. Changer l'unité d'un nombre convertit les valeurs saisies ; refusé si l'autre unité n'est pas de la même famille et que des valeurs existent |
| POST | `/api/attributs/{code}/valeurs` | Valeur d'un attribut de type liste |
| PATCH | `/api/attributs/{code}/valeurs/{valeur}` | Libellé, ordre, activation d'une valeur |
| GET | `/api/attributs/{code}/repartition` | Répartition des composants par valeur, avec `non_renseigne` et `sans_objet` (nombre de composants, de pièces, coût HT) |
| GET | `/api/attributs/{code}/calcul` | Somme et moyenne d'un attribut numérique ; `nb_sans_objet` compte les composants sans objet, qui ne sont comptés ni dans la somme ni dans `nb_non_renseignes` |
| GET | `/api/attributs/{code}/ensembles` | Somme d'un attribut de type nombre par ensemble non archivé, dans l'ordre de l'arbre, cumulée avec les sous-ensembles : `attribut`, `projet` (`somme`, `nb_pieces_sans_valeur`, `somme_hors_ensemble`, `nb_pieces_sans_valeur_hors_ensemble`) et `ensembles` (`code`, `nom`, `parent_code`, `niveau`, `somme`, `nb_pieces_sans_valeur`, `nb_pieces_sans_objet`, `nb_pieces`). 400 si l'attribut n'est pas de type nombre. Aucun arrondi |
| GET | `/api/attributs/{code}/blocs` | Même lecture par bloc non archivé : `projet` et `blocs` (`code`, `nom`, `somme`, `nb_pieces_sans_valeur`, `nb_pieces`) |
| POST | `/api/attributs/exemples` | Crée ceux des attributs Masse (g), Puissance (W) et Tension nominale (V) qui manquent, un libellé déjà présent sous un autre code comptant comme présent ; réponse 201, `{crees: [codes]}`. Même permission que la création d'un attribut |

## Composants

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/composants` | Liste filtrée et triée (voir ci-dessous) |
| GET | `/api/composants/export` | Classeur Excel de la liste filtrée, colonnes choisies par `cols` |
| GET | `/api/composants/createurs` | Personnes qui ont créé des composants : `{createurs: [{nom, nb}], inconnus}` (`inconnus` : composants sans auteur connu, créés avant les comptes) |
| POST | `/api/composants/lot/modification` | Modification en masse : `{ids, modifications, attributs, simuler}`. `modifications` n'accepte que `mode_appro`, `statut_appro`, `statut_choix`, `criticite`, `fournisseur_nom`, `taux_tva`, `base_prix_releve` (`null` efface un champ facultatif, un champ absent ne change pas) ; `attributs` ({code: valeur}). Réponse : `changent`, `a_jour`, `refuses` ([{id, raison}]), `detail` ([{id, champ, avant, apres}]), `applique`. 400 si une valeur de liste est inconnue ou désactivée, 422 pour un champ hors liste |
| POST | `/api/composants/lot/affectation` | Affectation en masse à un ensemble : `{ids, ensemble_code, qte, simuler}` (`qte` à `null` : le besoin de chaque composant). Réponse : `nouvelles`, `deja`, `refuses` ([{id, raison}]), `applique` |
| GET | `/api/composants/catalogue` | Catalogue du dossier pour la saisie en cours (`designation`, `ref_fabricant`, `fonction`, 3 caractères au moins) : `actif` (le dossier met ses composants en commun), `propositions` des autres projets (trois au plus : `projet`, `id`, `equipe`, désignation, référence, fabricant, fournisseur, `recu`, `nb_fiches`, `motif`), `dans_le_projet` (doublons sûrs du projet) |
| GET | `/api/composants/catalogue/reprise` | Ce qu'une reprise recopie du composant `id` du projet `source` : `composant` (champs repris), `attributs`, `date_prix`, `fiches` ; 403 si le dossier ne partage pas |
| POST | `/api/composants` | Création, caractéristiques comprises (`attributs`) ; l'identifiant est attribué par le serveur ; refus si un champ obligatoire manque. `reprise` (`projet`, `id`) copie en plus les fiches techniques du composant repris, dans la même transaction |
| GET | `/api/composants/{id}` | Fiche complète : composant, attributs, visa, actions à faire (`code`, `texte`, `onglet`), `dernier_achat` (voir le modèle ; `null` sans ligne engagée à prix de devis, ou si le composant est archivé), affectations, lignes de commande, mouvements, historique |
| PATCH | `/api/composants/{id}` | Modification ; `statut_appro` : une valeur calculée (`Non lance`, `Devis demande`…) est enregistrée comme `Non lance`, c'est-à-dire « automatique », et seules les autres valeurs de la liste sont des choix manuels (`statut_appro_saisi` rend la saisie, `statut_appro` le statut affiché) ; 400 si `qte_disponible` descend sous ce que le stock en a déjà consommé ; `attributs` ({code: valeur}) enregistre les caractéristiques dans la même transaction, `modifie_le` refuse en 409 si le composant a changé |
| POST | `/api/composants/{id}/archiver` | Archivage ; mêmes droits que la modification (contributeur du bloc) |
| POST | `/api/composants/{id}/desarchiver` | Remise en service, mêmes droits ; 409 si le composant a été reclassé, si son bloc est archivé ou s'il n'est pas archivé. La fiche d'un composant archivé porte `archive_le` et `archive_par`, lus au journal |
| POST | `/api/composants/{id}/reclasser` | Reclassement dans un autre bloc (`bloc_code`) |
| PUT | `/api/composants/{id}/attributs` | Valeurs des caractéristiques, `null` efface, `{"sans_objet": true}` marque l'attribut sans objet pour ce composant. Un nombre peut porter son unité (`"0,35 kg"` dans un attribut en g) ; une unité d'une autre grandeur est refusée. Réponse : les valeurs, sans les attributs sans objet |
| POST | `/api/visas` | Visa de la personne connectée sur une liste de composants (`composants`), tout ou rien ; renvoie le nombre visé |
| GET | `/api/visas/compte` | Nombre de composants sans visa valable (`a_voir`) |

La liste accepte les filtres `q` (texte), `bloc`, `ensemble` (avec ses sous-ensembles,
sauf si `ensemble_seul=true`), `mode_appro`, `statut_appro`, `statut_choix`,
`criticite`, `fournisseur`, `a_chiffrer`, `a_commander` (avancement « A commander » : achat ni commandé ni reçu), `non_affecte`, `ecart_affectation`, `a_voir`
(sans visa valable), `cree_par` (nom du créateur) et `cree_par_inconnu` (composants sans
auteur connu), filtres que l'export accepte aussi, et le tri `tri` avec `ordre` (`asc` ou `desc`). Le paramètre `attr`, répétable, filtre sur un
attribut : `attr=tension:egal:24`, `attr=materiau:vide`, `attr=materiau:renseigne`,
`attr=tension:entre:12:48`, `attr=tension:sans_objet`. `vide` ne retient que les composants sans aucune ligne (à remplir), `renseigne` ceux qui ont une valeur, `sans_objet` ceux pour qui l'attribut ne concerne pas le composant. Le
tri `tri=attr:tension` trie sur un attribut. Un code d'attribut inconnu est refusé.
Chaque composant de la liste porte `cree_par`, et l'export une colonne du même code. La liste et la fiche portent `attributs` (les valeurs) et `sans_objet` (les codes des attributs sans objet). La modification en masse et la création ou la modification d'un composant acceptent `{"sans_objet": true}` comme valeur d'attribut ; l'export écrit « sans objet » dans la cellule.

Les deux routes `lot` exigent le droit d'écriture, puis le droit par bloc est vérifié
composant par composant : un composant d'un bloc non autorisé est refusé sans empêcher
l'aperçu des autres. Avec `simuler` à vrai (valeur par défaut), rien n'est écrit. Avec
`simuler` à faux, tout est écrit en une transaction, sauf si un seul composant est refusé,
auquel cas rien ne l'est et `applique` vaut faux.

## Ensembles et affectations

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/ensembles` | Ensembles dans l'ordre de l'arbre, indicateurs propres et cumulés, budgets |
| GET | `/api/ensembles/arbre` | Racine du projet et ensembles, pour les vues Arbre et Schéma |
| GET | `/api/ensembles/repartition` | Répartition par bloc ; `cumul=true` pour inclure les sous-ensembles |
| GET | `/api/ensembles/incoherences` | Écarts entre affectations, commandes et montage |
| POST | `/api/ensembles` | Création, avec parent et budget éventuels |
| GET | `/api/ensembles/{code}` | Un ensemble, avec son chemin depuis la racine et ses enfants. Un ensemble archivé est rendu aussi : sa ligne seule, avec `archive = 1`, `archive_le` et `archive_par` lus au journal |
| PATCH | `/api/ensembles/{code}` | Modification ; cycle ou parent archivé refusés |
| POST | `/api/ensembles/{code}/archiver` | Archivage (permission ensembles), refusé s'il reste des affectations ou des sous-ensembles |
| POST | `/api/ensembles/{code}/desarchiver` | Remise en service (permission ensembles) ; 409 si le parent est archivé ou si l'ensemble n'est pas archivé |
| GET | `/api/ensembles/{code}/copie?nouveau=` | Codes proposés pour les sous-ensembles d'une copie |
| POST | `/api/ensembles/{code}/copie` | Duplication, avec ou sans affectations et sous-ensembles |
| GET | `/api/ensembles/{code}/composants` | Composants affectés directement |
| POST | `/api/ensembles/{code}/affectations` | Affecter un composant avec une quantité |
| POST | `/api/ensembles/{code}/montage` | Monter des pièces (corps `composant_id`, `qte`) : crée une sortie de montage. Droit d'écriture, comme `POST /api/mouvements`. Refus en 400 si le composant n'est pas affecté à l'ensemble, ou si `qte` dépasse le reste à monter ou le stock |
| POST | `/api/ensembles/{code}/demontage` | Annuler un montage (même corps) : crée un retour de montage. Refus en 400 si `qte` dépasse les pièces montées ou si le composant n'est pas affecté |
| PATCH, DELETE | `/api/affectations/{id}` | Modifier la quantité, retirer l'affectation |
| GET | `/api/ensembles/{code}/modele` | Modèle Excel de l'ensemble pour l'équipe |

Verrouiller le budget d'un ensemble se fait par PATCH avec `budget_cible_ht` et
`budget_verrouille: true` ; le déverrouiller avec `budget_verrouille: false`, et
éventuellement `budget_cible_ht: null`.

## Planning

Le planning se lit en un appel, calculé à la date du jour ; les écritures se partagent entre
la structure (membres, pôles, lots, périodes, jalons) et les tâches. Les calculs sont décrits
dans [MODELE.md](MODELE.md#planning). Rien ne se supprime : un élément s'archive.

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/planning` | Tout le planning non archivé, en arbre (pôles, lots, tâches, sous-tâches) avec dates, avancement pondéré, retard, conflit « commence trop tôt », pièces attendues, puis périodes, jalons, membres et réceptions prévues. `jour=AAAA-MM-JJ` recalcule à une autre date. `moi` donne le membre du compte appelant. Hors mode local, les comptes du projet sont d'abord synchronisés en membres. Chaque période et chaque jalon porte `du_dossier` (posé par le dossier du projet) et `doublon_dossier` (élément du projet de même nom qu'un élément du dossier) ; `dossier_planning` donne le code du dossier dont le projet reçoit le cadre, vide sinon. `pauses` liste les pauses actives. `chemin_critique` donne `etat` (`trace`, `sans_lien` ou `boucle`), `taches`, `liens` (`de`, `vers`, `marge`), `fin`, `plus_tard` (tâches sans lien qui finissent après) ; chaque tâche porte `critique` et `marge_jours` |
| GET | `/api/planning/archives` | Éléments archivés du planning, en lecture, tout rôle : `membres`, `poles`, `lots`, `taches`, `periodes`, `jalons`, chacun une liste de `id`, `nom`, `parent` (pôle d'un lot, lot ou tâche mère d'une tâche) et, selon la sorte, les dates (`debut`, `fin`, `date`, `instantane_le`). Sert au bouton « Désarchiver » de l'écran. La référence d'un dossier y ajoute ses `pauses`, liste vide dans un projet |
| POST | `/api/planning/taches` | Crée une tâche dans un lot (`lot_id`) ou une sous-tâche (`parent_id`), avec responsable, intervenants, tâches précédentes et pièces attendues ; permission planning |
| GET | `/api/planning/taches/{id}` | Une tâche avec ses listes ; `debut` et `fin` sont les dates réelles, `debut_saisi` et `fin_saisie` celles d'avant les pauses |
| PATCH | `/api/planning/taches/{id}` | Modification. Permission planning : tous les champs. Sans elle, un contributeur ne change que `debut`, `fin`, `avancement` et `intervenants` d'une tâche dont il est responsable ou intervenant, sinon 403. Dates et avancement d'une tâche à sous-tâches sont refusés (400), comme une date qui tombe un jour de pause. `debut_lu` et `fin_lue`, facultatifs : dates affichées à l'ouverture, 409 si elles ont changé |
| POST | `/api/planning/taches/{id}/archiver` | Archive la tâche ; elle sort du planning et des calculs (permission planning) |
| POST | `/api/planning/taches/{id}/desarchiver` | Remise en service ; 409 si le lot ou la tâche mère est archivé |
| GET | `/api/planning/taches/{id}/decalage` | Aperçu : nouvelles dates des tâches suivantes, en chaîne, sans rien écrire (`jour` possible) |
| POST | `/api/planning/taches/{id}/decalage` | Applique ce décalage, tout ou rien (permission planning) |
| POST | `/api/planning/{chemin}` | Crée un élément ; `chemin` vaut `membres`, `poles`, `lots`, `periodes` ou `jalons`. Champs obligatoires : `nom` (et `pole_id` pour un lot, `debut` et `fin` pour une période, `date` pour un jalon) ; un champ sans objet pour l'élément est refusé (permission planning) |
| PATCH | `/api/planning/{chemin}/{id}` | Modifie un élément |
| POST | `/api/planning/{chemin}/{id}/archiver` | Archive ; 409 si un pôle contient encore des lots ou un lot des tâches non archivés |
| POST | `/api/planning/{chemin}/{id}/desarchiver` | Remise en service ; 409 si le pôle du lot est archivé |
| POST | `/api/planning/jalons/{id}/instantane` | Demande l'instantané d'un jalon (administrateur du projet) : pris tout de suite si la date du jalon est arrivée, prévu sinon. Renvoie le jalon, avec `instantane_le` renseigné s'il est pris. 409 si le jalon est archivé ou son instantané déjà pris |
| POST | `/api/planning/jalons/{id}/instantane/annuler` | Retire un instantané prévu (administrateur du projet) ; 409 une fois pris |
| GET | `/api/planning/comparaison` | Compare l'instantané `avant` (identifiant de jalon) à l'instantané `apres`, ou à l'état actuel s'il est omis. Renvoie `avant` et `apres` (les deux états), `synthese` (par indicateur : valeur avant, valeur après, écart), `composants` et `taches` (nouveaux, retirés, modifiés champ par champ). Lecture, sans droit particulier ; introuvable sous l'adresse d'un instantané |
| POST | `/api/planning/jalons/{id}/instantane/refaire` | Remplace l'instantané pris d'un jalon par une nouvelle prise de l'état actuel (administrateur du projet). La date du jalon ne change pas ; l'ancien fichier est rangé dans `jalons/anciennes/` ; `instantane_premier_le` garde l'horodatage de la toute première prise. Renvoie le jalon. 409 si le jalon est archivé ou n'a pas d'instantané pris |
| GET | `/api/planning/comparaison/export` | Classeur Excel de la comparaison, mêmes paramètres `avant` et `apres` que la route de comparaison, nommé `nomentrace_comparaison_<jalon>_AAAAMMJJ_HHMM.xlsx`. Trois feuilles : Synthèse, Composants, Tâches. Lecture, sans droit particulier ; introuvable sous l'adresse d'un instantané |

Changer la date d'un jalon dont l'instantané est pris est refusé (409), et l'archiver ou le
désarchiver est réservé à l'administrateur du projet (403 sinon, même avec la permission
« planning »). L'assistant IA n'a
aucun outil pour les instantanés.

### Lire un instantané

L'instantané d'un jalon se lit sous `/p/<code>/j/<JAL-n>/api/...`, avec les mêmes routes de
lecture que le projet : `GET /p/<code>/j/JAL-3/api/composants` renvoie les composants tels qu'ils
étaient à la prise. Le préfixe entier est retiré avant tout traitement, et la page elle-même est
servie à `/p/<code>/j/<JAL-n>/`. Les règles sont celles de la lecture du projet, avec ces
différences.

- Seules les méthodes GET et HEAD passent ; toute autre reçoit 403, avant même les règles de
  droits.
- Introuvables (404) : l'assistant IA (`/api/mcp`), les sauvegardes, les imports, le catalogue
  des composants, la liste des utilisateurs, la comparaison, et toute route d'une référence de
  dossier.
- Un jalon sans instantané pris, ou un identifiant mal formé, reçoit 404.
- Un instantané pris par une version plus récente de Nomentrace reçoit 409.
- `/api/session` y renvoie le nom d'équipe, le dossier et le mode de saisie du budget
  enregistrés à la prise.
- Un instantané d'un schéma plus ancien se lit sur une copie de travail migrée (voir
  [ARCHITECTURE.md](ARCHITECTURE.md)) ; la réponse est la même.

Un bloc cité par un pôle, et un ensemble cité par une tâche, ne se suppriment pas (écran
Nettoyage) ; supprimer un composant retire ses liens avec les tâches et le journalise.

## Achats et stock

| Méthode | Chemin | Rôle |
|---|---|---|
| GET, POST | `/api/commandes` | Commandes et devis, filtrables par `statut` et `fournisseur` ; création |
| POST | `/api/commandes/{numero}/archiver` | Archivage (permission achats) |
| POST | `/api/commandes/{numero}/desarchiver` | Remise en service (permission achats) ; 409 pour une commande issue d'une commande commune (elle se gère depuis le dossier) ou non archivée |
| GET, PATCH | `/api/commandes/{numero}` | Détail, modification ; une commande qui a reçu des pièces ne peut plus être refusée ni repasser en devis (400). `POST …/archiver` la refuse aussi. Une commande archivée est rendue aussi : sa ligne seule, avec `archive = 1`, `archive_le` et `archive_par`. Chaque commande porte `nb_lignes_a_recevoir` et `a_receptionner` (vue `v_reception_attendue`). Passer le statut à « Livré » alors que des lignes non annulées restent à recevoir : 400, la réception seule le fait |
| GET, POST | `/api/commandes/{numero}/lignes` | Lignes d'une commande ; ajout |
| POST | `/api/commandes/{numero}/lignes/lot` | Ajout de plusieurs lignes (`lignes`, comme pour une ligne), toutes ou aucune |
| GET | `/api/commandes/{numero}/candidats` | Composants en mode Achat du fournisseur de la commande qui restent à commander et n'y figurent pas (`reste_a_commander` en pièces, `reste_a_commander_lots`, `qte_par_lot`, `pu_ht` d'une pièce, `prix_lot_ht`, `lien_produit`, `demandes_ouvertes` : autres devis en cours) |
| GET, POST | `/api/commandes/{numero}/frais` | Frais d'une commande (livraison, douane…) ; ajout |
| PATCH, DELETE | `/api/frais/{id}` | Type, montant, commentaire d'un frais ; retrait |
| GET | `/api/commandes/{numero}/demande-devis.pdf` | Demande de devis à envoyer au fournisseur ; `avant` : date de réponse souhaitée |
| GET | `/api/commandes/{numero}/demande-devis.xlsx` | La même demande, en Excel |
| POST | `/api/suivi-achats/analyse` | Lit le classeur du service achats (`fichier`) ; 400 si le suivi n'est pas activé (`suivi_service_achats`) : changements proposés, `associations` des lignes saisies à la main (`numero`, `complete`, `lignes` avec `ligne`, `designation`, `ecarts`, `manquantes`), lignes inconnues décrites, lignes à ajouter |
| POST | `/api/suivi-achats/appliquer` | 400 si le suivi du service achats n'est pas activé. Associe les lignes des commandes retenues (`associations`, JSON `[numéro]`, facultatif), applique les changements retenus (`retenues`, JSON `{numéro: [champs]}`) et renvoie le classeur complété |
| PATCH, DELETE | `/api/commandes/{numero}/lignes/{id}` | Modifier une ligne (`qte_commandee`, `pu_ht_devis`, `date_reception`, `statut_ligne`, `commentaire`), supprimer une ligne sans réception. Le reçu (`qte_recue`) ne se saisit plus ici, et le statut « Recue » ou « Recue partiel » non plus (400). Une ligne qui a reçu des pièces ne change pas de statut et sa `qte_commandee` ne descend pas sous le reçu ; la ramener au reçu passe la ligne « Recue » et recalcule la commande |
| POST | `/api/commandes/{numero}/reception` | Réception, partielle ou complète, avec entrée en stock. Chaque ligne du corps porte `id`, `qte`, `qte_recue_lue` (obligatoire : 422 sans elle, 409 si la ligne a changé depuis la lecture) et un `emplacement` facultatif, à défaut celui de la livraison (`emplacement`). La réponse porte `commande`, `avertissements` et `entrees` : par ligne reçue, `composant_id`, `designation`, `pieces`, `stock_actuel` et `emplacement`. Les lignes d'une commande (`/lignes`) portent `emplacement_connu`, le dernier emplacement d'un mouvement du composant |
| POST | `/api/commandes/{numero}/lignes/{identifiant}/retour` | Retour de pièces reçues (permission achats) : `qte` (en lots, au moins 1 et au plus le reçu), `qte_recue_lue` (obligatoire, 409 si périmée), `date` et `motif` facultatifs. Baisse le reçu de la ligne, écrit une sortie de stock « Retour fournisseur », recalcule le statut de la ligne et celui de la commande. Refusé en 400 si les pièces ne sont plus en stock, ou sur la copie d'une commande commune. Répond `commande` et `lignes` |
| GET, POST | `/api/demandes-devis` | Composants à commander par fournisseur ; création des demandes |
| GET | `/api/stock` | État du stock : les composants en stock et ceux à stock nul qui ont un emplacement, avec `emplacement` |
| POST | `/api/stock/ranger` | Range des composants dans un emplacement, sans mouvement de stock. Corps : `composants` (liste d'identifiants, de 1 à 2 000) et `emplacement` (120 caractères au plus ; vide ou absent pour le retirer). Tout ou rien : un composant introuvable ou archivé refuse toute la demande en 404. Répond `{"emplacement", "modifies"}`, où `modifies` ne liste que les composants dont l'emplacement a changé ; chaque changement est journalisé. Droit d'écriture, comme `POST /api/mouvements` |
| GET | `/api/stock/rangements` | Les changements d'emplacement lus au journal, du plus récent au plus ancien (500 au plus), regroupés par saisie (même seconde, même auteur, même emplacement) : `horodatage`, `utilisateur`, `emplacement`, `composants`. Paramètre facultatif `composant`. Droit de lecture |
| POST | `/api/stock/inventaire` | Comptage d'un emplacement, en 201. Corps : `date`, `par_qui` facultatif (par défaut l'auteur de la session) et `comptes`, de 1 à 2 000 lignes `composant_id`, `qte_comptee` (entier, 0 au moins) et `stock_lu`, le stock lu à l'écran au début du comptage. Chaque écart devient un mouvement « Inventaire » (entrée pour un excédent, sortie pour un manque, commentaire « Comptage », emplacement du composant) ; un composant sans écart n'écrit rien. Répond `{"mouvements", "avertissements"}`. Tout ou rien : 409 si le stock d'un composant n'est plus `stock_lu`, 400 si un composant est compté deux fois. Droit d'écriture, comme `POST /api/mouvements` |
| GET, POST | `/api/mouvements` | Journal des mouvements ; saisie d'un mouvement (le type « Stock initial », tenu par la base, est refusé en 400, de même qu'une sortie au-delà du stock du composant) ; une entrée qui porte un `emplacement` y range le composant ; un mouvement de montage remet à jour le statut de montage de son ensemble |

## Fournisseurs

| Méthode | Chemin | Rôle |
|---|---|---|
| GET, POST | `/api/fournisseurs` | Liste ; création |
| GET, PATCH | `/api/fournisseurs/{nom}` | Fiche, modification (renommage propagé) ; un fournisseur archivé porte `archive_le` et `archive_par` |
| POST | `/api/fournisseurs/{nom}/archiver` | Archivage ; administrateur |
| POST | `/api/fournisseurs/{nom}/desarchiver` | Remise en service ; administrateur, 409 si le fournisseur n'est pas archivé |
| POST | `/api/fournisseurs/comparaison` | Compare un classeur Excel déposé à la liste existante |
| POST | `/api/fournisseurs/comparaison/appliquer` | Applique les créations et compléments choisis |

## Documents

| Méthode | Chemin | Rôle |
|---|---|---|
| GET, POST | `/api/commandes/{numero}/documents` | Documents d'une commande ; dépôt |
| GET, POST | `/api/composants/{id}/documents` | Documents d'un composant, et ceux de ses commandes ; dépôt |
| POST | `/api/commandes/{numero}/documents/contenu` | Dépôt d'un document en JSON (`nom`, `type_document`, `contenu_base64`, `commentaire`), pour un client qui n'envoie pas de formulaire ; permission achats |
| POST | `/api/composants/{id}/documents/contenu` | Même dépôt pour un composant ; contributeur du bloc. 400 au-delà de 5 Mo (`documents.TAILLE_MAX_CONTENU_MO`) ou si le base64 est invalide |
| GET | `/api/documents/{id}/fichier` | Le fichier, ouvert dans le navigateur ou téléchargé selon son type |
| GET | `/api/documents/{id}/contenu` | La fiche du document et `contenu_base64` |
| PATCH, DELETE | `/api/documents/{id}` | Type et commentaire ; retrait (le fichier reste) |

## Imports

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/modeles/vierge` | Modèle vierge, sans composant, tous blocs |
| GET | `/api/modeles/consigne-ia` | Consigne de conversion d'un Excel d'équipe au modèle vierge, avec le vocabulaire du projet (`consigne`) |
| GET | `/api/blocs/{code}/modele` | Modèle Excel d'un bloc |
| GET, POST | `/api/imports` | Dépôts passés ; dépôt et analyse de fichiers |
| GET | `/api/imports/{depot}` | Propositions d'un dépôt |
| POST | `/api/imports/{depot}/appliquer` | Applique les propositions retenues |
| POST | `/api/imports/{depot}/abandonner` | Abandonne le dépôt sans rien appliquer |

## Assistant IA (MCP)

Un assistant IA se branche sur un projet par le protocole MCP. L'accès est fermé par
défaut : l'administrateur du projet l'ouvre aux administrateurs seuls ou à tous les membres,
puis chaque compte autorisé crée son jeton. Ces routes n'existent pas sous l'adresse d'une
référence.

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/mcp/reglage` | Réglage d'accès (`acces` : `ferme`, `admin` ou `membres`), `autorise` pour le compte, jetons non révoqués, avec `expire_le` (`null` : sans expiration) et `expire` (les siens, tous pour l'administrateur ; aucun en mode local) |
| PATCH | `/api/mcp/reglage` | Change l'accès (`acces`) ; administrateur. Fermer l'accès révoque tous les jetons du projet |
| POST | `/api/mcp/jetons` | Nouveau jeton personnel (`nom`, `duree_jours` de 1 à 365, 90 par défaut), valable pour ce seul projet jusqu'à `expire_le` ; le jeton en clair n'est rendu que dans cette réponse. 409 en mode local |
| DELETE | `/api/mcp/jetons/{identifiant}` | Révoque un jeton : le sien, ou n'importe lequel pour l'administrateur |
| POST | `/api/mcp` | Point d'entrée MCP (JSON-RPC : `initialize`, `ping`, `tools/list`, `tools/call`), authentifié par `Authorization: Bearer <jeton>` et non par la session ; 401 si le jeton est absent, inconnu, expiré, révoqué ou sans accès au projet. En mode local, pas de jeton mais l'accès doit être ouvert (403 sinon) |

Chaque outil correspond à une route existante (lecture du pilotage, des composants, des
ensembles, des commandes, des fournisseurs et du stock ; écriture des composants, des
affectations, des ensembles hors budgets, des fournisseurs, des commandes et de leurs lignes,
frais, réceptions et retours de pièces, des mouvements de stock, du rangement
(`ranger_composants`), de l'inventaire (`inventorier_stock`, avec le stock lu) et des
demandes de devis ; les rangements se lisent par `list_rangements`) que le serveur appelle
lui-même avec l'identité du compte : mêmes validations, mêmes droits, même journal. Le
schéma d'entrée d'un outil est tiré de la description OpenAPI de sa route. La liste fait
foi dans `backend/services/mcp_outils.py` ; aucune suppression et aucune route réservée à
l'administrateur n'y figure. L'archivage, réversible, est permis pour les composants, les
ensembles et les commandes (`archive_composant`, `unarchive_composant`, `archive_ensemble`,
`unarchive_ensemble`, `archive_commande`, `unarchive_commande`) ; un fournisseur ne
s'archive pas par l'assistant, la route étant réservée à l'administrateur. L'assistant lit
les documents (`list_documents_composant`, `list_documents_commande`, `get_document`, rendu
comme image ou comme ressource jointe) et en joint (`create_document_composant`,
`create_document_commande`) par les routes de contenu en base64. Il monte des pièces dans un
ensemble et annule un montage (`create_montage`, `create_demontage`, routes de la page de
montage) ; `list_composants_ensemble` donne le monté et le reste à monter.

Douze outils couvrent le planning. `get_planning` lit l'arbre calculé (avec `jour` pour une
autre date) et `get_tache` une tâche telle que saisie. `create_tache`, `update_tache`,
`archive_tache` et `unarchive_tache` écrivent les tâches ; `get_decalage_suivantes` montre le
décalage des suivantes sans rien écrire et `apply_decalage_suivantes` l'applique.
`create_element_planning`, `update_element_planning`, `archive_element_planning` et
`unarchive_element_planning` prennent un `chemin` (`membres`, `poles`, `lots`, `periodes`,
`jalons`). Les droits sont ceux du compte : la permission « planning » pour la structure, et
pour un contributeur sans elle, ses propres tâches seulement.

## Nettoyage, export et sauvegardes

| Méthode | Chemin | Rôle |
|---|---|---|
| GET, POST | `/api/nettoyage/composants` | Contrôles de qualité ; archivage ou suppression en lot (simulable) |
| GET, POST | `/api/nettoyage/commandes` | Idem pour les commandes et devis |
| GET | `/api/nettoyage/entites` | Blocs, ensembles, fournisseurs supprimables |
| DELETE | `/api/nettoyage/entites/{type}/{cle}` | Suppression physique d'une entité sans trace |
| POST | `/api/nettoyage/journal/purge` | Vide le journal, après sauvegarde |
| POST | `/api/export` | Réécrit tout de suite l'export Excel |
| GET | `/api/export/classeur` | Télécharge l'export Excel complet |
| GET, POST | `/api/sauvegardes` | Liste des sauvegardes ; nouvelle sauvegarde |
| POST | `/api/sauvegardes/{nom}/restaurer` | Restauration, avec accord des fichiers joints |
| GET | `/api/sauvegardes/archive` | Archive complète : base et documents |
| GET | `/api/sauvegardes/corbeille` | Nombre et taille des fichiers de la corbeille |
| POST | `/api/sauvegardes/corbeille/vider` | Efface la corbeille, sauf les fichiers encore nécessaires |
