# Feuille de route

Nomentrace est né comme un outil local, pour une personne qui tient la nomenclature d'un
projet sur son poste. Il se partage désormais avec l'équipe du projet, sur un serveur.
Ce document dit où en est l'outil, ce qui est prévu ensuite, et dans quel ordre ;
les choix techniques qui en découpent déjà la forme sont dans la dernière partie
d'[ARCHITECTURE.md](ARCHITECTURE.md).

## Ce qui est fait

La nomenclature, les deux découpages (blocs et ensembles en arbre), les
budgets, les achats de la demande de devis à la réception, le stock et le montage, les
attributs paramétrables, le travail en équipe par modèles Excel, le nettoyage de la base,
l'historique complet, la recherche globale, les sauvegardes avec leur corbeille de
documents.

Les comptes et les droits aussi. Les comptes sont internes à l'outil : un administrateur
crée chaque utilisateur et lui transmet un lien d'invitation, par lequel la personne
choisit son mot de passe. Le lecteur voit tout ; le contributeur modifie les composants de
ses blocs, avec en plus, au cas par cas, les achats, l'arborescence des ensembles, les attributs ou le planning ;
l'administrateur a le reste. Chaque modification porte son auteur dans le journal, et une
modification faite sur un composant changé entre-temps est signalée au lieu d'écraser
l'autre. Le mode local, sans connexion, reste celui du double-clic sur `lancer.bat`. Le
détail est dans [UTILISATION.md](UTILISATION.md) et [EXPLOITATION.md](EXPLOITATION.md) ;
un audit de sécurité a suivi, consigné dans [SECURITE.md](SECURITE.md).

Et l'hébergement. Le dossier [deploiement/](../deploiement/README.md) installe l'outil sur
une petite machine virtuelle, éprouvée sur l'offre gratuite d'Oracle Cloud : un service
systemd fait tourner Uvicorn, Caddy le sert en HTTPS avec un certificat automatique, un
projet par serveur. Chaque nuit, l'archive complète, base des comptes comprise, est
chiffrée pour une clé que seul l'administrateur détient, puis envoyée dans un stockage
objet hors de la machine, gardée trente jours. Les mises à jour suivent les versions
publiées par étiquette, après le passage de l'intégration continue ; une version qui ne
répond pas est défaite d'elle-même, bases comprises. Installation, rôles, sauvegarde,
restauration, mise à jour et retour arrière ont été vérifiés sur une vraie machine.

Depuis, l'usage en équipe a apporté sa part. La fiche d'un composant montre son suivi, du
chiffrage au montage, et les actions qui restent à faire ; la création se fait en deux
étapes, la seconde pour les caractéristiques, les ensembles et les documents. Les
responsables visent les composants qu'ils ont vus. La forme des champs est contrôlée, les
demandes de devis portent le logo de la structure qui achète, et chaque ensemble distingue son
coût matière de ce qu'il reste réellement à dépenser une fois le stock déduit. Une équipe
peut partir de son propre Excel : un modèle vierge et une consigne pour un outil d'IA,
qui reprend le vocabulaire du projet, guident la conversion.

Le tableau de bord a été refait autour d'une question, « le budget tient-il ? ». Il se
règle sur l'état du projet (démarrage, chiffrage, achats, montage), répond en une phrase et une
barre sur l'estimation finale (le commandé au prix du devis, plus le reste à commander au prix
relevé), liste ce qui est à traiter et les prochaines échéances, et trace le commandé cumulé
face au budget, avec une projection jusqu'à l'estimation finale. Il n'emploie plus aucune
bibliothèque de graphiques.

Le reçu est désormais protégé. Une commande ou une ligne qui a reçu des pièces ne se refuse,
ne s'annule, ne repasse pas en devis et ne s'archive pas, communes comprises ; la quantité
commandée ne descend pas sous le reçu, et la ramener au reçu renonce au reste. Le reçu et le
statut « Reçue » ne se saisissent plus à la main : un retour de pièces, sur la ligne, baisse le
reçu et sort les pièces du stock par un mouvement « Retour fournisseur » (migration 039,
`create_retour_ligne` pour l'assistant IA). Chaque réception exige la quantité déjà reçue lue
à l'ouverture, ce qui empêche de la compter deux fois. Les sauvegardes gardent les vingt
dernières et la dernière de chacun des trente derniers jours, une sauvegarde précède chaque série
d'écritures de l'assistant IA, et deux écritures identiques envoyées ensemble (double clic)
n'en font qu'une. L'export Excel de 3 000 composants passe de 30 s à 0,45 s, et la lecture
d'un classeur de 20 000 lignes à l'import tient en 16 Mo au lieu de 67.

L'outil se veut neutre : la section « Établissement » des paramètres devient « Structure »
(SIRET, numéro de TVA intracommunautaire et mentions pour la facture rejoignent l'en-tête des
demandes de devis), et le suivi tenu par un service achats devient une option du projet
(migration 040), activée sur les bases existantes, désactivée sur un projet neuf. Les libellés
du tableau de bord passent au singulier pour un seul élément.

Un serveur suit maintenant plusieurs projets, rangés par organisme et par dossier, chacun
avec sa base. On se connecte une fois ; l'accueil mène chacun à ses projets, la page d'un
dossier présente le résumé de ses projets et en crée de nouveaux sans redémarrage, celle
d'un organisme ses dossiers et ses administrateurs, avec trois profils hérités dans tous
ses projets. Un dossier impose à ses projets ses réglages communs, blocs, listes,
attributs, structure, logo et budget, recopiés dans chacun à chaque modification. Un
nouveau projet peut reprendre d'un autre ses statuts et son arborescence d'ensembles. Les
fournisseurs sont communs à l'organisme, tenus depuis sa page.

Chaque projet d'un dossier peut ensuite gagner en autonomie. La gestion de l'organisme
laisse libre, famille par famille, ce que le dossier imposait : blocs, listes de valeurs,
attributs, structure ; revenir à « imposé » reste refusé si un projet a ses propres
réglages. Pour les fournisseurs, l'organisme choisit entre une liste recopiée entière dans
chaque projet et une liste propre à chaque projet, puisée dans une base commune. Dans les
deux cas, un projet peut proposer un fournisseur, ajouté « à valider » à l'organisme, qui en
est averti sur l'accueil et sur sa page.

Les responsables achats d'un dossier passent des commandes communes à plusieurs projets
chez un même fournisseur. Chaque projet a sa commande, avec ses lignes, sa part des frais et
sa part du montant réel, et la reçoit lui-même ; documents, demande de devis et suivi du
service achats se font une fois pour toute la commune.

Un dossier peut mettre en commun les composants de ses projets : à la création d'un
composant, chaque équipe se voit proposer les références qui ressemblent chez les autres,
et en reprend une avec ses fiches techniques, sous son propre identifiant et à son propre
prix.

Les achats suivent enfin la façon dont les pièces se vendent. Un composant vendu par lot
s'achète en lots entiers, au prix du lot, et le surplus entre au stock ; le projet paie les
lots, l'ensemble compte ses pièces. Le classeur de suivi tenu par un service achats est relu
même quand ses cases sont fusionnées, et les lignes qu'il y a saisies à la main se
rattachent à leur commande. Un fichier trop lourd ou d'un type refusé est arrêté avant
d'être envoyé, et chaque projet règle la taille de ses documents sous le plafond du
serveur.

Un assistant IA se branche sur un projet par le protocole MCP, avec un jeton personnel et
les droits de son compte. Il lit la nomenclature, les achats et le stock, crée et modifie
composants, ensembles et commandes, enregistre réceptions et montages, archive et
désarchive, et lit ou joint des documents ; il ne supprime rien et ne touche ni aux budgets
ni aux comptes. Un élément archivé se remet en service depuis sa fiche.

Le planning du projet est fait. Un écran Planning présente un Gantt par pôle, lot, tâche et
sous-tâche, avec l'avancement pondéré par la durée des tâches, le retard, les tâches qui
commencent avant la fin de leurs précédentes, les pièces attendues, les réceptions prévues
des commandes et les jalons ; une tâche se décale avec ses suivantes, et au téléphone une
liste « Mes tâches » remplace le Gantt. Une permission « planning » ouvre la structure à un
contributeur, qui sans elle règle seulement ses propres tâches, et l'assistant IA lit et
écrit le planning par douze outils. La vue affichée s'exporte en image PNG ou SVG, en A4 ou
A3 paysage ou à la largeur de l'écran. Le détail est dans [UTILISATION.md](UTILISATION.md) et
les formules dans [MODELE.md](MODELE.md). Les branches d'un planning restent à venir (voir
« Plus tard »).

Un dossier peut poser le cadre du planning de ses projets : des périodes et des jalons saisis une fois dans ses paramètres communs, recopiés en lecture seule dans chaque projet sous des codes propres (`D-PER-01`, `D-JAL-001`), avec un instantané pris le même jour par chaque projet pour un jalon à venir.

Le dossier pose aussi des pauses, vacances ou fermeture : tout ce qui suit est repoussé d'autant
dans chaque projet, avec un aperçu avant d'écrire, et retirer la pause rend les dates d'avant. Le
planning montre à la demande son chemin critique, la chaîne de tâches liées qui fixe la fin.

La page d'un dossier réunit les commandes de toutes ses équipes dans un registre, avec leurs
filtres, leurs documents et leur réception. Une commande commune se crée avec ses lignes, à partir
des besoins de chaque équipe chez le fournisseur choisi. L'accueil met les achats en avant et
prévient l'administrateur du serveur quand la sauvegarde nocturne échoue. Un jeton d'assistant IA
a désormais une durée de vie.

Les jalons gardent l'état du projet. Un jalon peut porter un instantané : une copie figée du
projet, prise le jour de sa date ou tout de suite si elle est passée, qu'on consulte ensuite en
lecture seule sur tous les écrans, à l'adresse `/p/<code>/j/<jalon>/`, avec un bandeau et une date
dans chaque titre. Une comparaison met l'instantané en regard du projet actuel, ou d'un autre
instantané : synthèse chiffrée, composants et tâches nouveaux, retirés ou modifiés champ par
champ. Les instantanés suivent les sauvegardes et les archives, et les fichiers joints qu'ils
citent échappent à « Vider la corbeille ». L'administrateur peut refaire un instantané déjà pris (l'ancien
fichier est gardé hors de l'écran), et la comparaison s'exporte en classeur Excel.

Le statut d'appro se calcule depuis les devis, les commandes, les réceptions et le stock ; un
choix manuel garde la main. Le planning se replie en barres de synthèse et se parcourt à la
souris, une commande commune se règle depuis la page Achats d'un projet, et l'import protège
contre un classeur redéposé deux fois ou un export trop ancien.

## Plus tard

Ces évolutions sont retenues, sans ordre ni date arrêtés.

Des rapports PDF : suivi de projet, fiche de montage imprimable d'un ensemble (ce qu'il
faut sortir du stock, avec une case à cocher par ligne), état des achats, bon de commande.

Les branches du planning restent à cadrer.

La modification en masse des composants depuis l'écran Composants. L'import Excel couvre ce
besoin pour l'instant.

Une vue par cartes de la liste des composants sur téléphone (identifiant, désignation,
bloc, avancement, prix), si l'équipe consulte la liste à l'atelier. Pour l'instant, le
tableau défile de côté.

Une fois l'outil hébergé : des étiquettes QR sur les bacs de stock qui ouvrent la fiche du
composant au téléphone, des commentaires sur un composant visibles par l'équipe, une page
« Mes composants » pour chaque responsable.

La proposition des références du dossier à l'import Excel, ligne par ligne, comme à la
création d'un composant.

Restent enfin quelques idées plus modestes : une alerte par courriel sur les livraisons en
retard, la ventilation du port d'une commande entre les blocs, et des sous-ensembles
réutilisables, montés plusieurs fois avec multiplication des quantités.
