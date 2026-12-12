# Prise en main

Ce manuel suit un projet du premier jour au dernier boulon : on installe l'outil, on monte
le projet, on chiffre et on commande, on reçoit, on monte, on suit. Il va à l'essentiel de
chaque parcours et renvoie, pour le détail de chaque écran, au guide
[UTILISATION.md](UTILISATION.md), qui reste la référence. Les formules sont dans
[MODELE.md](MODELE.md).

## Les notions

Un composant est une ligne de la nomenclature : une pièce à acheter, à fabriquer ou à
recevoir d'un partenaire. Son identifiant, `ROB-ALI-003` par exemple, se compose du préfixe
du projet, du code de son bloc et d'un numéro. Il ne change plus : le prix relevé, le devis où
la pièce figure, la commande, la réception, le stock et l'ensemble où elle est montée se
rattachent à lui, et la fiche du composant les rassemble.

Deux découpages coexistent. Le bloc range le composant dans le découpage de suivi du projet
(une fonction, un métier, un lot, au choix de l'équipe) : chaque composant en a un seul, figé
dans son identifiant, et le bloc porte un budget cible. L'ensemble dit où la pièce est montée
physiquement, un châssis, un coffret, une roue ; un composant peut entrer dans plusieurs
ensembles, avec une quantité pour chacun, et ce lien s'appelle une affectation. Un composant
sans affectation n'est pas une anomalie : tant que le montage n'est pas préparé, c'est
l'état normal, et l'outil ne le signale jamais comme une alerte.

L'avancement d'un composant se déduit du reste. Il est « Hors achat » s'il n'est pas en mode
Achat ou si rien n'est à acheter, « Reçu » quand la quantité reçue couvre la quantité à
acheter, « Commandé » dès qu'une quantité est commandée, « À commander » sinon. Le détail du
calcul est dans MODELE.md.

Le budget se lit sur l'estimation finale : ce qui est commandé, au prix du devis, plus ce qui
reste à commander, au prix relevé et en lots entiers. La marge prévue est le budget moins
cette estimation. Elle ne peut jamais dépasser le reste à engager, qui compare le budget aux
seules commandes passées. Un composant sans prix relevé n'entre pas dans l'estimation : la
marge est celle de ce qui est chiffré, et le tableau de bord compte les composants qui
manquent.

## Installer

En local, sur un poste, il faut Python 3.14 et un navigateur récent. Sous Windows, un
double-clic sur `lancer.bat` prépare l'environnement au premier lancement, démarre le
serveur en mode local (sans connexion, sur ce poste seul) et ouvre l'outil à l'adresse
`http://127.0.0.1:8000`. Sous Linux ou macOS, les trois commandes sont dans le
[README](../README.md). Le mode local donne tous les droits à la personne devant l'écran :
il convient à une personne seule.

Pour une équipe, on lance l'outil sans mode local, et chacun entre avec un compte. Les
variables d'environnement, l'emplacement des données, la création du premier administrateur,
les sauvegardes et les mises à jour sont dans [EXPLOITATION.md](EXPLOITATION.md). Exposé au-delà
du poste, l'outil se sert en HTTPS ; [deploiement/README.md](../deploiement/README.md)
installe pas à pas un serveur, avec sauvegarde chiffrée et mises à jour qui reviennent
seules en arrière quand elles échouent.

## Monter le projet

On commence par Paramètres › Projet : le nom du projet, le préfixe des identifiants
(obligatoire avant le premier composant, et sans effet rétroactif quand on le change), le
budget HT total et le taux de TVA par défaut. La section Structure décrit la structure qui
achète (école, association, entreprise) : son nom, son SIRET, son numéro de TVA
intracommunautaire, ses adresses, son contact achats, des mentions pour la facture, et un
logo. Ces informations ouvrent l'en-tête des demandes de devis envoyées aux fournisseurs. La
même section porte l'option « Suivi du service achats », utile seulement quand un service
achats passe les commandes et tient son propre classeur ; sur un projet neuf, elle est
désactivée.

Viennent ensuite Paramètres › Blocs, qui crée chaque bloc avec un code de deux à quatre
lettres (figé après la création), un nom, un ordre et, si on le souhaite, un budget cible, puis
Paramètres › Listes de valeurs, où l'équipe adapte son vocabulaire (modes
d'approvisionnement, criticités, types de frais). Les attributs, caractéristiques libres
comme une tension ou un matériau, se créent dans Paramètres › Attributs, et les fournisseurs
dans Paramètres › Fournisseurs.

La nomenclature peut se saisir composant par composant, ou s'importer. Une équipe qui tient
déjà sa liste dans un classeur la dépose sur l'écran Imports : l'encadré « Partir de votre
propre Excel, avec une IA » donne un modèle vierge et une consigne qui reprend les blocs, les
listes et les fournisseurs du projet. Rien n'est écrit avant la revue : l'écran présente
chaque ligne comme nouvelle, modifiée, identique ou doublon probable, et on coche ce qu'on
accepte. Mieux vaut convertir d'abord un extrait d'une vingtaine de lignes, le relire, puis
le fichier entier.

Un composant vendu par lot (des vis par sachet de 100) porte la quantité par lot, et son prix
relevé est celui du lot. Pour 230 vis vendues par 100 à 12 € HT, la quantité à acheter est
arrondie à 3 lots, soit 36 € ; le surplus entre au stock à la réception.

## Chiffrer, commander, recevoir

Le bouton « Préparer les demandes de devis », dans l'écran Achats, rassemble les composants
en mode Achat dont il reste des pièces à commander, un cadre par fournisseur. On coche ce
qu'on veut demander, et l'outil crée un devis « à demander » par fournisseur. Sa page propose
le document à envoyer, en PDF ou en Excel : les articles à chiffrer, sans prix, sous l'en-tête
de la structure. Quand la réponse arrive, on saisit le prix de chaque lot, on passe le devis
à « Devis reçu » puis « Devis validé », et on joint le document du fournisseur.

Passer le devis au statut « Commandé » en fait une commande, et c'est alors qu'elle compte
dans le montant engagé : un devis n'engage rien. Les frais (livraison, douane) entrent dans le
total de la commande. Si le service achats tient son classeur, « Transmettre au suivi » puis
« Suivi du service achats » (écran Achats) font l'aller-retour des dates et des montants.

À l'arrivée du colis, « Réceptionner » ouvre la saisie : la date, la personne qui reçoit, la
quantité reçue de chaque ligne en lots et son emplacement de rangement. Chaque réception crée
une entrée en stock, et la commande passe d'elle-même à « Livré partiel » ou « Livré ». La
saisie garde la quantité déjà reçue lue à l'ouverture : si la ligne a changé entre-temps, le
serveur refuse (409) plutôt que de compter deux fois.

Le reçu ne se corrige pas à la main. Une pièce défectueuse ou une erreur de saisie passe par le
bouton « Retour » de la ligne reçue, qui baisse le reçu et sort les pièces du stock sous le
type « Retour fournisseur » ; le retour est refusé si les pièces ne sont plus en stock. Pour
renoncer au reste d'une ligne qui n'arrivera pas, on ramène sa quantité commandée au reçu :
la ligne passe « Reçue ». Une commande qui a reçu des pièces ne se refuse, ne s'annule ni ne
s'archive plus.

## Monter

Les ensembles se créent dans l'écran Ensembles, en arbre sous le projet, avec un code figé,
un nom et un parent éventuel. On y affecte les composants avec leur quantité, depuis la
fiche d'un composant ou depuis la page de l'ensemble. Chaque ensemble affiche son coût
matière et ce qu'il reste à dépenser une fois le stock déduit, et le budget du projet
descend l'arbre, avec des montants verrouillables.

La page de montage d'un ensemble (`#/ensembles/CODE/montage`) range ses composants en quatre
groupes : prêt à monter, partiel, en attente, monté. Sur une ligne prête, on règle la quantité
puis « Monter » enregistre une sortie de montage ; un bandeau « Annuler » défait le geste
pendant dix secondes, et « Démonter » remet des pièces au stock. Le serveur refuse de monter
une pièce qui n'est pas en stock. Le statut de montage de l'ensemble suit : « Non commencé »,
« En cours », « Monté » quand toutes les pièces affectées directement le sont, et « Validé » à
poser à la main.

## Suivre

Le tableau de bord ne se saisit pas, il se lit, et il change d'allure selon l'état du projet.
Sans composant, c'est un pas à pas (blocs, budget, composants, ensembles, équipe). Avec des
composants et aucune commande, c'est le chiffrage ; dès qu'une commande est passée, les
achats ; quand plus rien n'est à commander, le montage. Le premier panneau répond en une
phrase et une barre à la question du budget, le panneau « À traiter » liste ce qui coince, du
plus grave au moins grave, avec un lien vers la liste filtrée, et un libellé à un seul
élément s'écrit au singulier (« 1 commande en retard »).

L'écran Planning range le travail en pôles, lots et tâches sur un diagramme de Gantt, relie
les tâches aux pièces attendues et aux réceptions prévues, et signale les retards. La vue
s'exporte en image PNG ou SVG. Sur un téléphone, il devient une liste « Mes tâches ».
L'historique, enfin, garde chaque modification avec son auteur, par composant ou pour tout le
projet.

## Travailler en équipe et avec l'assistant IA

Trois rôles se partagent le travail : le lecteur consulte, le contributeur modifie les
composants de ses blocs, l'administrateur a le reste. Quatre permissions s'ajoutent au cas
par cas au contributeur : achats, ensembles, attributs et planning. L'administrateur crée
les comptes dans Paramètres › Utilisateurs et transmet à chacun un lien d'invitation, valable
une fois, par lequel la personne choisit son mot de passe. L'outil n'envoie aucun courriel :
le lien se transmet soi-même.

Sur un serveur qui suit plusieurs projets, ceux-ci se rangent par organisme et par dossier.
Un dossier impose à ses projets des réglages communs (blocs, listes, attributs, structure,
TVA), que la gestion de l'organisme peut laisser libres famille par famille. Les fournisseurs
sont communs à l'organisme, et plusieurs projets d'un dossier peuvent passer une commande
commune chez un même fournisseur. Le détail est dans la section « Organismes, dossiers et
projets » de UTILISATION.md.

Un assistant IA compatible avec le protocole MCP, comme Claude Code, se relie au projet par
un jeton personnel. L'administrateur ouvre d'abord l'accès dans Paramètres › Assistant IA ;
chaque compte autorisé crée ensuite son jeton, qui s'affiche une seule fois et ne vaut que
pour ce projet. L'assistant agit avec les droits exacts du compte, ne supprime rien, et ses
modifications sont signées « Nom (IA) » dans l'historique. Une sauvegarde du projet est prise
avant chaque série de ses écritures : restaurer cette copie défait toute la série.

## Limites connues

L'outil ne gère qu'une devise, l'euro. Les listes n'ont pas de pagination : à 3 000
composants, la liste s'affiche en 0,8 s, ce qui laisse de la marge pour un projet d'équipe
mais n'a pas été mesuré au-delà. Le journal, lui, est paginé.

Seul le composant est protégé contre deux modifications simultanées : si quelqu'un l'a
changé pendant que vous remplissez sa fiche, votre enregistrement est refusé avec le nom de
l'autre personne. Pour le reste, une commande par exemple, la dernière écriture gagne. La
réception et le retour échappent à cette règle grâce à la quantité lue à l'ouverture.

Un montant réel saisi sur une commande, ou lu dans le suivi du service achats, remplace
l'estimation des lignes et des frais dans le montant engagé global : il le fige, et ajouter une
ligne ensuite ne le change pas. Par bloc, seules les lignes comptent, les frais n'étant pas
ventilés : la somme des blocs peut donc être inférieure au global.

À l'import, une formule Excel sans valeur calculée enregistrée dans le fichier est lue vide : le
classeur doit avoir été enregistré par le tableur après le calcul. Enfin, l'outil exporte
des classeurs dont aucune cellule n'est une formule.
