# Guide d'utilisation

Ce guide suit l'ordre dans lequel on se sert de Nomentrace sur un projet réel : on règle le
projet, on saisit la nomenclature, on la range dans des ensembles, on achète, on reçoit, on
monte. L'installation est décrite dans [EXPLOITATION.md](EXPLOITATION.md), le vocabulaire
et les formules de calcul dans [MODELE.md](MODELE.md).

## L'idée de départ

Chaque composant reçoit un identifiant qui ne change plus, par exemple `ROB-ALI-003` : le
préfixe du projet, le code du bloc, un numéro. Tout ce qui arrive ensuite au
composant se rattache à cet identifiant : son prix relevé, le devis où il figure, la
commande, la réception, le stock, l'ensemble où il est monté. Les écrans de l'outil ne
sont que des lectures différentes de cette même histoire.

Deux découpages coexistent et ne se remplacent pas. Le bloc range un composant dans le
découpage de suivi du projet, qu'il soit fonctionnel (alimentation, perception…), par
métier ou par lot ; il est unique et figé dans l'identifiant, il porte un budget. L'ensemble dit où le composant est monté physiquement
(châssis, coffret, roue gauche) ; un même composant peut entrer dans plusieurs ensembles,
avec une quantité pour chacun. Ce lien s'appelle une affectation.

Un composant sans affectation n'est pas une anomalie. Tant que le travail de montage n'est
pas préparé, c'est l'état normal, et l'outil ne le signale jamais comme une alerte.

## L'interface en général

Le menu de gauche mène aux écrans ; son bouton en haut à gauche le réduit à une colonne
d'icônes ou le masque. L'en-tête rappelle le nom du projet et l'état de l'export Excel.

La recherche globale, au centre de l'en-tête, trouve à la fois des composants (identifiant,
désignation, référence, fonction), des commandes, des fournisseurs, des ensembles et des
blocs. Ctrl+F ou la touche « / » y placent le curseur, les flèches parcourent les
résultats, Entrée ouvre le résultat surligné, Échap referme. Comme Ctrl+F est pris par
l'outil, la recherche du navigateur dans la page s'obtient en appuyant une seconde fois sur
Ctrl+F quand le curseur est déjà dans le champ.

Les fiches et les formulaires s'ouvrent dans un panneau à droite, fermé par la croix ou
par Échap. Dans les tableaux, une colonne soulignée se modifie sur place : un clic sur la
cellule, la saisie, puis Entrée ou un clic ailleurs pour enregistrer, Échap pour annuler.
Une erreur (valeur refusée, conflit) s'affiche dans un bandeau rouge sous l'en-tête, avec
un message en français ; rien n'est enregistré dans ce cas. Un message de réussite, en vert,
s'efface seul après quelques secondes ; un avertissement ou une erreur, en orange ou en
rouge, reste jusqu'à ce qu'on le ferme. Dans un formulaire de
modification, le bouton « Enregistrer » reste grisé tant qu'aucune valeur n'a changé, et le
redevient si l'on revient aux valeurs de départ.

Sur un téléphone, le menu devient un tiroir que le même bouton ouvre par-dessus la page ;
il se referme dès qu'on choisit un écran. Son pied porte le compte, le retour à vos projets et
la déconnexion. Les filtres de la liste des composants se déplient d'un bouton « Filtres »,
la recherche restant visible, et les onglets des paramètres défilent sur une ligne. Les fiches occupent tout l'écran, chaque libellé
au-dessus de sa valeur, et les tableaux larges défilent de côté dans leur cadre, la
première colonne de la liste des composants restant visible. La saisie reste plus
confortable sur un ordinateur.

Les montants s'affichent en euros, au format français, hors taxes sauf mention contraire.
Les filtres, le tri et la fiche ouverte sont gardés dans l'adresse de la page : on peut
la mettre en favori ou l'envoyer à quelqu'un qui a accès au même serveur.

## Se connecter

Sur un serveur partagé, on entre avec son adresse mail et son mot de passe. Le premier
accès passe par le lien d'invitation reçu d'un administrateur : il ouvre une page où l'on
choisit son mot de passe, puis l'outil s'ouvre directement. Sous le champ, les exigences se
cochent au fil de la saisie : douze caractères au moins, avec minuscule, majuscule, chiffre
et caractère spécial, ou bien une phrase de vingt caractères ou plus ; ni son nom ni son
adresse ; pas un mot de passe courant. Si plusieurs personnes se connectent au même
instant, l'outil peut demander de patienter quelques secondes. Le lien ne sert qu'une fois et
expire au bout de trois jours. Un mot de passe oublié se règle de la même manière, en
demandant un nouveau lien. En bas de la page de connexion, une ligne présente l'outil et
mène à son code source.

L'en-tête affiche son nom, son rôle et le bouton de déconnexion. Lancé en double-clic sur
un poste (`lancer.bat`), l'outil tourne en mode local : pas de connexion, l'en-tête
indique « Mode local » et tout est permis.

La connexion est la même pour tous les projets du serveur. Celui qui n'a accès qu'à un
projet arrive directement sur son tableau de bord. Les autres arrivent sur l'accueil, qui
range leurs projets par organisme puis par dossier, une ligne par projet : son nom, son montant
engagé et son budget ; tant que rien n'est engagé, la ligne montre à la place le coût estimé des
composants. Qui a accès à la page d'un dossier voit aussi ses achats : engagé sur l'enveloppe,
commandes en retard et à réceptionner. Les dossiers qui ont une commande en retard passent en
premier, puis ceux qui ont une commande à réceptionner. Le fournisseur concerné s'affiche à côté
de l'équipe, et une commande commune a sa propre ligne sous les projets. Un clic sur un chiffre ouvre les
commandes concernées ; le bouton « Commandes » d'une équipe ouvre les siennes. À partir de huit
projets, deux boutons s'ajoutent : la loupe cherche un dossier ou un projet, et « Résumer les
dossiers » masque les projets pour ne garder que les achats de chaque dossier. Le compte et la
déconnexion sont dans le menu de l'en-tête. Le bouton « Vos projets » y ramène depuis n'importe quel projet.
Pour les administrateurs d'un organisme et le profil « Achats et stock », la ligne de
l'organisme indique « N fournisseur(s) à valider » quand des fournisseurs
ajoutés par les projets attendent leur validation ; elle mène à la page de l'organisme.

Trois rôles se partagent le travail. Le lecteur consulte tout et télécharge les exports
Excel, sans rien modifier. Le contributeur modifie les composants des blocs
qui lui sont attribués (champs, caractéristiques, affectations, documents, imports), fait
les mouvements de stock et peut proposer un nouveau fournisseur, qui restera « à valider ».
Quatre permissions s'ajoutent au cas par cas : « achats » ouvre les commandes, les
réceptions, les demandes de devis et la modification des fiches fournisseurs ;
« ensembles » ouvre la création et la modification de l'arborescence des ensembles ;
« attributs » ouvre Paramètres › Attributs, pour créer et modifier les attributs et leurs
listes de valeurs ; « planning » ouvre la structure du planning (pôles, lots, tâches,
périodes, jalons, membres), alors que sans elle un contributeur ne règle que ses propres
tâches. L'administrateur a tout le reste : paramètres, blocs, listes, budgets,
validation des fournisseurs, nettoyage, sauvegardes et comptes.

Ce qui n'est pas permis n'apparaît pas : la fiche d'un composant d'un autre bloc s'ouvre
en lecture seule, les boutons de commande disparaissent sans la permission « achats ».

Sur un serveur partagé, l'outil sait qui agit. Le dépôt d'un fichier Excel est signé du
nom de la personne connectée, sans case « Déposé par » à remplir. Les champs « Demandée
par » d'une commande et « Par qui » d'une réception ou d'un mouvement de stock sont
préremplis avec son nom ; on peut les changer quand on agit pour quelqu'un d'autre, par
exemple un colis reçu par un encadrant. En mode local, sans compte, ces champs restent à
saisir. Dans tous les cas, l'historique garde l'auteur réel de chaque modification.

Deux personnes peuvent travailler en même temps. Si quelqu'un modifie un composant pendant
que vous remplissez sa fiche, votre enregistrement est refusé avec le nom de l'autre
personne et l'heure de sa modification : recharger la fiche, puis refaire la vôtre. Rien
n'est écrasé sans qu'on le sache.

## Régler le projet

Paramètres › Projet reçoit le nom du projet, le préfixe des identifiants, le budget HT
total, le taux de TVA par défaut et la taille maximale d'un document joint (20 Mo par
défaut), qu'on relève pour de grosses fiches techniques sans dépasser le plafond d'envoi du
serveur, indiqué sous le champ. Le préfixe est obligatoire avant de créer le premier
composant ; le changer plus tard ne renomme pas les composants existants. La section
Structure reçoit le nom de la structure qui achète (école, association, entreprise), son SIRET,
son numéro de TVA intracommunautaire, les adresses de livraison et de facturation, le contact
achats et des mentions pour la facture (code service, numéro de commande, exonération de TVA :
ce que le fournisseur doit reporter sur sa facture), repris dans l'en-tête des demandes de
devis envoyées aux fournisseurs, en PDF comme en Excel. Une dernière option, « Suivi du service
achats », est décrite plus bas, à la section du même nom. Dans un projet rangé
dont le dossier ne donne pas de nom ou de budget à ses projets, ces réglages restent modifiables dans le panneau « Réglages propres au projet », au-dessus
des réglages imposés. Si l'organisme fait saisir les budgets en TTC, le champ s'appelle « Budget TTC » : le montant est converti en HT au taux de TVA par défaut. Un logo,
image PNG ou JPEG de 2 Mo au plus, s'y ajoute : il se place en haut à droite du PDF et du
classeur Excel de chaque demande.

La même page règle les champs obligatoires des composants : lien produit, fournisseur,
référence fabricant, fabricant, prix relevé, au choix. Par défaut, la règle ne vaut que pour
les composants en mode Achat ; elle peut s'étendre à tous. Un attribut se rend obligatoire
dans Paramètres › Attributs. La règle s'applique à la création d'un composant, à l'import et
à toute modification qui vide un champ obligatoire ou fait passer le composant en mode
Achat. Un composant créé avant la règle reste modifiable sur ses autres champs ; l'écran
Nettoyage le signale par « Champ obligatoire manquant ».

Paramètres › Blocs crée les blocs, chacun avec un code de deux à quatre
lettres majuscules, un nom, un ordre d'affichage et, si on le souhaite, un budget cible.
Le code d'un bloc ne se modifie plus après sa création. Un bloc archivé n'accepte plus de
nouveau composant.

Paramètres › Listes de valeurs porte le vocabulaire propre au projet : modes
d'approvisionnement (Achat, Fourni par un partenaire, Fabrication atelier…), statuts
d'approvisionnement et de choix, criticités, types de mouvement de stock. Renommer une
valeur ne change que son libellé ; une valeur désactivée n'est plus proposée à la saisie
mais reste valable sur les composants qui la portent. Quelques valeurs dont dépendent les
calculs (Achat, Bloquant, Réception achat…) sont marquées système, d'un cadenas : on peut les renommer,
pas les supprimer.

Paramètres › Attributs crée des caractéristiques libres pour les composants : une tension,
un matériau, un indice de protection. Chaque attribut a un type (texte, nombre, liste de
valeurs, oui ou non) et éventuellement une unité ; son code et son type sont figés à la
création. Les attributs actifs apparaissent partout : fiche composant, colonnes et filtres
de l'écran Composants, exports, modèles Excel. Un attribut marqué obligatoire est demandé
dès la création d'un composant.

Un nombre se saisit avec son unité : « 0,35 kg » dans un attribut en grammes est rangé 350. Les
unités se convertissent à l'intérieur d'une même grandeur (masse, puissance, tension,
courant, énergie) ; une unité d'une autre grandeur, « 25 W » dans une masse, est refusée avec
un message. Les listes et les graphiques affichent la valeur à l'unité la plus grande qui
laisse au moins 1 : 920 g, 1,68 kg, 2,3 t. Changer l'unité d'un attribut nombre convertit les
valeurs déjà saisies (g en kg, W en kW) et laisse une ligne de journal par composant ; passer à
l'unité d'une autre grandeur est refusé tant que des valeurs sont saisies. Le même contrôle
vaut quand un dossier modifie l'unité d'un attribut qu'il impose. Un projet qui démarre peut
ajouter en un clic les attributs d'exemple, Masse (g), Puissance (W) et Tension nominale (V),
par le bouton de cette page. Le bouton n'ajoute
que ceux qui manquent, un attribut du même nom sous un autre code compte comme présent, et il
disparaît quand le dossier impose les attributs.

Un attribut peut être « sans objet » pour un composant : une plaque d'acier n'a ni puissance ni
tension. Dans le formulaire de la fiche comme dans celui de création, le bouton « Sans objet » vide le
champ, et « Rétablir » le rend à saisir ; taper « - » dans un champ a le même effet. Un
attribut sans objet compte comme rempli pour un attribut obligatoire, il n'entre dans aucune
somme et n'est pas signalé comme manquant. La modification en masse accepte aussi « sans
objet », l'export écrit « sans objet » dans la cellule et l'import le relit, quel que soit le
type de l'attribut. Un reclassement le recopie, mais la reprise d'un composant du catalogue du
dossier ne le reprend pas, car il dépend du projet.

Paramètres › Fournisseurs tient la liste des fournisseurs avec leur catégorie, leur site,
un contact pour les devis et un numéro de compte client. Chaque nom mène à une fiche qui
récapitule les composants et les commandes du fournisseur. Le bouton « Comparer avec une
liste… » lit un classeur Excel de fournisseurs de référence et propose, ligne par ligne,
ce qui peut être créé ou complété ; rien n'est écrit avant « Appliquer ». Un fournisseur
ajouté par l'équipe au fil de l'eau arrive avec le statut « à valider », signalé sur le
tableau de bord jusqu'à ce qu'on complète sa fiche.

Dans un projet rangé dans un organisme, cette liste vient de l'organisme. Le bouton
« Proposer un fournisseur » (« Ajouter un fournisseur » quand l'organisme laisse les
fournisseurs libres, voir « Organismes, dossiers et projets ») est ouvert à
l'administrateur du projet et à qui a la permission « achats » : le nom saisi est ajouté
« à valider » à la liste de l'organisme, puis apparaît dans le projet. L'import Excel fait
de même : un fournisseur absent, que l'on accepte de créer à la revue, est ajouté « à
valider » à l'organisme. Sans la permission « achats », la ligne est refusée. Le statut ne
se change jamais depuis un projet rangé : la validation se fait sur la page de l'organisme.

## Saisir les composants

L'écran Composants est une table de toute la nomenclature. Le bouton « + Ajouter un
composant » ouvre la création, en deux étapes. La première demande l'essentiel : on
choisit le bloc, et l'identifiant suivant de ce bloc s'affiche en aperçu ; la fonction, la
désignation, le mode d'approvisionnement et la quantité besoin sont obligatoires. « Créer
et continuer » enregistre le composant et lui attribue son identifiant. La seconde étape,
facultative, propose toutes les caractéristiques, l'affectation aux ensembles et le dépôt
de documents, pour que rien ne soit oublié ; « Passer » la saute, et fermer le panneau garde
le composant créé.

Un composant vendu par lot (vis par sachet de 100, câble en bobine) porte la quantité par
lot, 1 pour une vente à l'unité, et son prix relevé est celui du lot. Le besoin, le stock et
les affectations restent comptés en pièces ; la quantité à acheter est arrondie au lot
entier, et le surplus entre au stock à la réception. Pour 230 vis vendues par 100 à 12 € HT,
la fiche montre « 12,00 € HT le lot de 100, soit 0,12 € HT la pièce » et un total de 36 €
pour 3 lots ; un ensemble qui reçoit 50 vis compte 6 €. Changer la taille du lot d'un
composant chiffré demande de saisir en même temps le prix du nouveau lot. Une demande de
devis encore « à demander » suit la nouvelle taille, au même nombre de pièces arrondi au lot
supérieur (3 lots de 100 deviennent 6 lots de 50) ; une demande déjà envoyée et les
commandes passées gardent la taille du lot qu'elles avaient.

Dans un dossier qui met ses composants en commun, la création cherche, pendant qu'on tape
la désignation ou la référence fabricant, les références qui ressemblent chez les autres
équipes du dossier. Une pastille « 2 références dans le dossier » s'affiche sous la
référence, dépliée ; elle se replie d'un clic. Chaque proposition montre la désignation, la
référence, le fabricant, le fournisseur, l'équipe qui l'a saisie, si elle l'a déjà reçue et
combien de fiches techniques elle porte. « Reprendre » préremplit le formulaire avec la
fonction, la désignation, la référence, le fabricant, le fournisseur, le lien, la quantité par lot, le prix (« relevé
par l'Équipe Bêta », à vérifier), la base du prix, la TVA, les caractéristiques et le bloc
s'il fait partie des vôtres. Les quantités, les statuts, la criticité et les notes restent à
saisir. Le composant reçoit son propre identifiant et son propre prix, sans lien avec
l'original, et ses fiches techniques sont copiées avec lui ; l'historique note la reprise.
La même pastille signale un composant du projet qui porte déjà la même référence, sans
empêcher la création. Une copie par « Dupliquer » ne cherche pas.

La forme des champs texte est contrôlée. Une adresse web collée dans la fonction, la
désignation, la référence fabricant ou le fabricant est refusée (elle va dans Lien produit),
de même qu'un retour à la ligne dans une référence ; le refus vaut aussi pour l'import, ligne
par ligne. Une référence seulement inhabituelle, de plus de 40 caractères ou qui ressemble à
une phrase, est acceptée mais signalée dans l'écran Nettoyage par « Saisie à vérifier », comme
les erreurs saisies avant ce contrôle. Celles-ci ne bloquent pas la modification des autres
champs du composant.

Les caractères de contrôle invisibles, souvent collés depuis un PDF, sont retirés des textes à
la saisie : ils faisaient échouer tout l'export Excel du projet. Un nombre entier trop grand
pour la base est refusé avec un message, au lieu d'une erreur du serveur.

Le prix se saisit tel qu'on l'a relevé, en HT ou en TTC. L'outil en déduit le PU HT avec le
taux de TVA du composant. Les quantités se lisent ainsi : on achète le besoin plus la
rechange, moins ce qui est déjà disponible sans achat (un stock existant, un prêt). Cette
quantité déjà disponible entre aussi au stock : l'écran Stock la montre comme un mouvement
« Stock initial », qui suit la fiche quand on la modifie et disparaît quand on la remet à 0. Comme ce mouvement fait partie du stock, la quantité déjà
disponible ne peut pas descendre sous ce que le stock en a déjà consommé : le serveur refuse
et indique le minimum. Un
composant en mode Achat sans prix apparaît « à chiffrer » ; son coût manque au total, et
le tableau de bord le compte.

Au-dessus de la table, les filtres se cumulent : texte libre, bloc, ensemble, mode
d'approvisionnement, statuts, criticité, fournisseur, composants à chiffrer, composants à commander (achats ni commandés ni reçus), composants
non affectés. Filtrer sur un ensemble qui a des sous-ensembles les inclut ; la case « avec ses
sous-ensembles » permet de s'en tenir à ses affectations directes. La ligne des
caractéristiques ajoute des filtres sur les attributs (égal à, vide, renseigné, intervalle
pour un nombre, sans objet) et le choix des colonnes d'attributs à afficher. Un clic sur un
en-tête trie la colonne. La ligne de total en pied de table suit les filtres.

Le filtre « Créé par » liste les personnes qui ont créé des composants, chacune avec leur
nombre, et « Auteur inconnu » pour les composants d'avant les comptes. L'auteur est celui de
la ligne de création du journal : un import compte pour la personne qui l'a appliqué, et le
nom est celui qui s'affichait au moment de la création. La colonne « Créé par » se coche dans
le bouton « Colonnes » ; elle est masquée par défaut et figure dans l'export par défaut.

Le statut d'appro n'a pas à être tenu à la main. Il suit les devis, les commandes, les
réceptions et le stock : « Non lancé », « Devis demandé », « Devis reçu » (puis « À
commander » quand le devis est validé), « Commandé », « Reçu partiel », « Reçu », et « Couvert
par le stock » quand rien n'est à acheter. Un composant qui n'est pas en mode Achat affiche
son mode d'appro. Dans la cellule de la liste comme dans la fiche, le choix « Automatique »
(suivi du statut calculé du moment) est la valeur par défaut. Une autre valeur de la liste,
comme « Hors périmètre » ou « Abandonné », est un choix manuel qui prime sur le calcul ;
revenir à « Automatique » le rend. Les règles exactes sont dans
[MODELE.md](MODELE.md#définitions-de-calcul-communes).

### Remplir les attributs

Au-dessus de la liste, deux onglets : « Consulter » et « Remplir les attributs » (réservé à qui
peut écrire). Le second sert à compléter les caractéristiques de nombreux composants d'un
coup, sur les composants que les filtres retiennent. Au bureau, c'est une grille : une ligne par
composant, une colonne par attribut, et une dernière colonne « À remplir » qui compte les
cellules vides de la ligne. Chaque cellule s'enregistre en la quittant, Tab passe à la
suivante, une coche confirme l'enregistrement et un message d'erreur s'affiche dans la cellule
si la valeur est refusée. Une liste propose « Sans objet » ; dans un champ texte ou nombre, on
tape « - », et Suppr ou Retour arrière sur une cellule sans objet la rend à
remplir. Au téléphone, la grille devient une carte par composant : ses attributs sont les uns
sous les autres, chacun avec ce qui est attendu (« nombre, en g », « liste : Acier, Inox »,
« oui ou non »), et le bouton « Sans objet » à côté du champ. Une barre de progression donne le
nombre de composants complets.

La case « À compléter seulement » (cochée par défaut) ne garde que les composants qui ont
encore au moins un attribut à remplir ; un composant reste affiché le temps qu'on le complète,
puis disparaît au prochain affichage. Les colonnes sont les attributs choisis dans le bouton
« Colonnes », sinon tous les attributs actifs. L'onglet choisi et la case sont gardés dans
l'adresse de la page.

Dans la colonne des cases, un clic sur une case puis un Maj + clic sur une autre coche ou
décoche toutes les lignes affichées entre les deux, comme la dernière case l'a fait.

Le bouton « Exporter » produit un classeur Excel de la liste exactement telle qu'elle est
affichée : mêmes filtres, même tri, mêmes colonnes, avec le total.

#### Modifier plusieurs composants à la fois

Chaque ligne a une case, et la case en tête de colonne prend tous les composants filtrés.
Dès qu'une sélection existe, une barre (en bas de l'écran au téléphone) propose « prendre les
N » composants filtrés, « Modifier… », « Affecter à un ensemble… » et « Tout désélectionner ».
Quand le filtre change, la sélection ne garde que les composants encore affichés.

« Modifier… » ouvre un panneau latéral où chaque champ est à « Ne pas changer ». On peut
poser le mode d'approvisionnement, le statut d'approvisionnement, le statut de choix, la
criticité, le fournisseur, la base du prix (HT ou TTC), le taux de TVA en pourcentage et les
caractéristiques (une valeur, « sans objet », ou la case « effacer »). « Effacer » vide un champ facultatif.
Les quantités, les prix et le bloc ne se modifient pas en masse : ils restent propres à
chaque composant.

« Voir l'aperçu » ne change rien. Il compte ce qui changerait, ce qui est déjà à jour et ce
qui est refusé avec sa raison (bloc d'un autre contributeur, champ obligatoire manquant
…) ; « voir le détail » montre l'avant et l'après de chaque champ. « Appliquer »
écrit tout ou rien et n'est possible que s'il n'y a aucun refus. Changer un champ après
l'aperçu oblige à le relancer.

« Affecter à un ensemble… » demande l'ensemble et la quantité : le besoin de chaque
composant, ou une quantité fixe pour tous. Un composant déjà affecté à cet ensemble garde son
affectation, et un composant au besoin nul est refusé tant qu'aucune quantité fixe n'est
donnée. L'aperçu et l'application fonctionnent comme pour « Modifier… ». Chaque modification
est journalisée comme une modification faite sur la fiche.

### La fiche d'un composant

Un clic sur une ligne ouvre la fiche. Son en-tête donne la désignation, le bloc et la
fonction, puis des pastilles : la criticité Bloquant, le visa, et le nombre d'actions qui
restent à faire. Un clic sur cette dernière déroule la liste : champs obligatoires à
remplir, prix à relever, saisie à vérifier, pièces du besoin restées hors de tout ensemble
alors que l'affectation est commencée, fiche technique absente pour un composant acheté.
Chaque action mène à l'endroit où la faire. Un composant affecté à aucun ensemble n'a pas
d'action pour autant : c'est un état normal.

Sous les boutons, le suivi montre où en est le composant en cinq étapes : chiffré,
commandé, reçu, affecté, monté. Chaque étape a sa valeur et une fine barre, verte quand
l'étape est faite, orange quand elle est en cours, grise sinon ; la réception indique la
prochaine livraison annoncée et le stock. Au-dessus, une ligne rappelle le calcul de la
quantité à acheter. Viennent ensuite le prix et le fournisseur, puis des onglets :
Détails (statuts, caractéristiques renseignées, note technique), Ensembles (quantités
modifiables, affectation à un nouvel ensemble), Achats, Stock (le stock, l'emplacement du
composant et ses mouvements), Documents et Historique. Un
clic sur une étape du suivi ouvre l'onglet correspondant. « Modifier » ouvre les champs et
toutes les caractéristiques, même vides, dans un même formulaire enregistré en une fois.
Reclasser et Archiver sont rangés sous « Plus ».

Sous le prix relevé, quand le composant a déjà été commandé à un prix de devis, la fiche montre « Dernier achat … HT la pièce » avec le numéro et la date de la commande, puis l'écart à la pièce par rapport au prix relevé (ou « Égal au prix relevé »). Le lien « Reporter sur la fiche », offert à qui peut modifier le composant, remplace le prix relevé par ce dernier prix après confirmation ; la confirmation montre l'ancienne et la nouvelle valeur, ramenées au lot et à la base de saisie du composant (HT ou TTC). Rien ne se reporte sans ce geste.

Un responsable, administrateur ou contributeur qui a la permission achats, vise le
composant en ouvrant sa fiche : il l'a vu tel qu'il est. Le visa se perd dès qu'un champ
ou une caractéristique du composant change ; les affectations, les commandes, le stock et
les documents ne le retirent pas. La case « À voir (sans visa) » de la liste ne garde que
les composants à viser, avec un bouton qui vise toute la liste affichée, et le menu
Composants porte pour les responsables le nombre de composants à voir. Chaque visa entre
dans l'historique du composant.

« Dupliquer » ouvre la création d'un nouveau composant, préremplie avec les champs et les
caractéristiques de celui-ci, dans le même bloc : il reste à changer ce qui diffère. Les
affectations, les documents, la quantité déjà disponible et le statut d'appro ne sont pas
repris, et le nouveau composant reçoit son propre identifiant.

L'historique est une frise, la plus récente en haut, qui rassemble tout ce qui concerne le
composant, où que ce soit écrit : champs modifiés, caractéristiques, ajout à un devis,
changements de statut de la commande, quantités reçues, mouvements de stock, affectations
et montages, documents joints. Une pastille renvoie vers la source de chaque événement
(la commande CMD-004, l'ensemble CHASSIS…), et des cases masquent une catégorie. Une
modification venue d'un import Excel renvoie vers le fichier qui l'a apportée. Les
mouvements de stock n'ont qu'une date, sans heure : ils se placent au jour où ils ont eu
lieu, pas au moment où ils ont été saisis.

Les documents propres au composant (fiche technique, plan, photo) se déposent dans la
section Documents. La même section montre aussi, en lecture, les documents des commandes
où le composant figure. Pendant un envoi, une barre donne l'avancement, puis signale
l'enregistrement sur le serveur ; on peut changer d'écran sans l'interrompre, un bandeau
annonce alors la fin. Fermer ou recharger l'onglet demande confirmation tant qu'un envoi
est en cours. Il en va de même pour les commandes et pour les fichiers Excel de l'équipe.
Un fichier d'un type non accepté, ou plus lourd que la taille permise, est signalé dès le
clic sur « Joindre » et rien n'est envoyé : on n'attend pas la fin d'un envoi voué au refus.

« Archiver » retire le composant des listes et des calculs sans rien effacer. « Reclasser »
le déplace dans un autre bloc : comme le bloc fait partie de l'identifiant, l'outil crée
un nouveau composant avec les mêmes données, y reporte les affectations et les documents
(fiche technique, plan, photo), et archive l'ancien en pointant vers le nouveau. Les
commandes et le stock restent à l'ancien identifiant, qui garde ainsi son histoire d'achat.

La recherche globale atteint aussi les éléments archivés. La fiche d'un composant, d'un
ensemble, d'une commande ou d'un fournisseur archivé s'ouvre avec un bandeau « Archivé le
… » et un bouton « Désarchiver », masqué à qui n'en a pas le droit ; l'auteur de
l'archivage s'ajoute à la date, sauf en mode local. Un composant reclassé ou dont le bloc
est archivé ne se désarchive pas, ni un ensemble dont le parent est archivé, ni une commande
issue d'une commande commune. Une commande ou un ensemble archivé n'affiche que son en-tête.

## Organiser les ensembles

L'écran Ensembles présente les ensembles physiques de trois façons, par ses onglets.

Chaque ensemble porte deux montants. Le coût matière vaut toutes les pièces affectées à
leur prix, y compris celles qu'on a déjà en stock : c'est ce que vaut l'ensemble. Le
montant à dépenser en retire le stock déjà disponible : c'est ce que l'ensemble coûtera
réellement en achats, au prix moyen prévu d'une pièce (celles déjà commandées au prix du
devis, les autres au prix relevé). Quand le prix moyen prévu diffère du prix relevé, la
cellule de dépense d'une ligne, dans la fiche d'un ensemble, l'indique en bulle. Quand un composant en stock sert à plusieurs ensembles, chacun
profite du stock au prorata de ses pièces. Un composant fabriqué, prêté ou donné n'a rien
à dépenser, et les pièces de rechange restent comptées au niveau du projet seulement.

L'onglet Cartes montre une carte courte par ensemble et par sous-ensemble : montant à
dépenser, budget et marge, avancement de l'approvisionnement et du montage, statut de
montage modifiable directement. La carte d'un ensemble qui a des sous-ensembles donne des
chiffres cumulés. Le reste, coût matière, part propre et répartition du coût par bloc, est
sur la page de l'ensemble.

L'onglet Arbre donne la hiérarchie complète dans un tableau, depuis la ligne du projet :
coût matière et montant à dépenser cumulés, part propre, budget cible, budget calculé,
marges sur la dépense et sur le coût matière, avancement. C'est l'endroit où l'on arbitre
les budgets (voir plus bas).

L'onglet Schéma dessine le même arbre de gauche à droite, un cadre par ensemble relié à son
parent. Un sélecteur change ce que racontent les couleurs : la dépense face au budget,
l'avancement de l'approvisionnement, celui du montage ou le statut de montage. Un cadre
rouge signale un parent dont le budget est dépassé par ce qu'on y a verrouillé. Un clic
ouvre l'ensemble.

Le sélecteur « Afficher : » propose aussi, sous « Attributs », chaque attribut de type nombre
actif, la masse par exemple. Chaque cadre donne alors la somme de l'attribut sur la quantité
affectée, cumulée avec les sous-ensembles, et sa part dans le parent, que la jauge dessine ; la
couleur de la bande est celle de la branche. Le cadre du projet compte tout le besoin et dit
ce qui est hors ensemble. Les pièces dont la valeur manque sont signalées dans chaque cadre,
alors que celles dont l'attribut est sans objet ne comptent nulle part. Au téléphone, le
schéma est remplacé par une liste en retrait, une teinte par branche de premier niveau, qui
montre les mêmes chiffres en défilant.

Le bouton « + Nouvel ensemble » demande un code (majuscules, chiffres et tirets, figé
ensuite), un nom, l'ensemble parent éventuel et un ordre d'affichage parmi ses frères. Un
ensemble a au plus un parent. L'outil refuse de ranger un ensemble sous l'un de ses propres
sous-ensembles, et refuse d'archiver un ensemble qui a encore des affectations ou des
sous-ensembles.

### La page d'un ensemble

Elle donne tous les chiffres de l'ensemble, liste les sous-ensembles, puis les composants
affectés directement, groupables par bloc. Une quantité affectée se modifie en cliquant
dessus ; la croix retire le composant. La liste de montage, en bas, montre ce qu'il reste à
monter avec l'état du stock : prêt à monter, en partie en stock, en attente de livraison,
pas encore commandé.

Le bouton « Monter », en tête de page, ouvre la page de montage de l'ensemble (voir plus bas) ;
le même accès existe sous la liste de montage (« Ouvrir la page de montage ») et sur chaque
sous-ensemble.

« + Affecter un composant » ouvre un sélecteur avec recherche. Pour chaque composant, il
montre son besoin, la quantité déjà affectée ailleurs et celle affectée ici, ce qui fait
voir tout de suite une sur-affectation. Les composants déjà présents dans l'ensemble sont
en tête : leur quantité s'enregistre dès qu'on quitte le champ, et « Retirer » les enlève
(saisir 0 revient au même). La case « Masquer les composants entièrement affectés »,
cochée par défaut, retire de la liste ceux dont tout le besoin est déjà affecté ; ceux de
l'ensemble restent visibles. Un composant qui n'existe pas encore se crée depuis le même
panneau.

« Dupliquer » copie l'ensemble sous un nouveau code, avec ou sans ses affectations et, au
choix, avec tous ses sous-ensembles. Les codes des sous-ensembles copiés sont proposés
d'après le nouveau code (`ROUE-G` sous `ROUE` devient `ROUE2-G` sous `ROUE2`) et restent
modifiables. La copie repart au statut « Non commencé » et ne reprend pas de budget
verrouillé. Si un seul des codes est déjà pris, rien n'est créé.

L'encadré Cohérence, en bas de l'écran Ensembles, liste sans dramatiser les composants
affectés au-delà de leur besoin, ceux qui sont affectés mais pas encore commandés, et les
montages qui dépassent l'affectation ou qui n'ont pas d'affectation.

### La page de montage

La page `#/ensembles/CODE/montage` sert à monter les pièces d'un ensemble au fur et à mesure.
Elle ne traite que les composants affectés directement à l'ensemble, rangés en quatre groupes.
« Prêt à monter » réunit ceux dont le stock couvre tout le reste à monter. « Partiel » réunit
ceux dont le stock n'en couvre qu'une part. « En attente » réunit ceux qui n'ont rien en stock,
avec la raison : pas encore commandé, en attente de livraison, ou pas en stock. « Monté »
réunit ceux dont toutes les pièces sont montées ; ce groupe est replié, un lien l'affiche.
Chaque ligne donne le reste à monter, le stock et, quand il est renseigné, l'emplacement du
stock.

Sur une ligne prête ou partielle, on règle la quantité (au plus le reste à monter et le stock),
puis « Monter » enregistre une sortie de montage vers l'ensemble. Un bandeau « Annuler » reste
affiché pendant 10 secondes et défait ce montage par un retour de montage. Dans le groupe
« Monté », « Démonter » remet des pièces au stock, par un retour de montage également.

Le serveur refuse de monter une pièce qui n'est pas en stock, de monter plus que le reste à
monter, ou de monter un composant qui n'est pas affecté à l'ensemble ; il refuse aussi de
démonter plus de pièces qu'il n'en a été montées. La saisie libre de l'écran Stock refuse elle
aussi toute sortie au-delà du stock du composant : le stock ne devient jamais négatif.

Le statut de montage de l'ensemble suit ces mouvements, qu'ils viennent de la page de montage
ou de l'écran Stock. Il passe à « En cours » dès la première pièce montée, à « Monté » quand
toutes les pièces affectées directement le sont, et revient à « Non commencé » quand il n'en
reste aucune. « Validé » se pose à la main et tient tant que tout est monté : démonter une pièce d'un
ensemble validé le repasse « En cours ».

### Les budgets d'ensemble

Le budget du projet descend l'arbre. À chaque niveau, un sous-ensemble verrouillé garde le
montant qu'on lui a donné ; les composants affectés directement à l'ensemble parent
prennent leur coût estimé ; le reste est partagé à parts égales entre les sous-ensembles
non verrouillés, qu'ils portent déjà des composants ou non. Un sous-ensemble encore vide
reçoit donc sa part, ce qui montre ce qu'il reste à dépenser pour lui.

Exemple : un ensemble reçoit 1 000 €, ses propres composants coûtent 100 €, un de ses
trois sous-ensembles est verrouillé à 300 €. Les deux autres reçoivent chacun 300 €.

Dans l'onglet Arbre, un clic sur la case « Budget cible » d'un ensemble permet d'y saisir un
montant : l'ensemble est alors verrouillé, ce qu'indique un cadenas. Vider la case le
déverrouille et son budget redevient calculé. Le budget du projet lui-même se modifie dans
Paramètres › Projet. Si les montants verrouillés et les composants propres dépassent le
budget d'un parent, ses autres sous-ensembles reçoivent zéro et une alerte s'affiche sur
lui.

Ces budgets d'ensemble ne remplacent pas les budgets de bloc. Les deux découpent le même
budget total, l'un par partie physique, l'autre par bloc, et ne s'additionnent pas.

## Acheter

L'écran Achats liste les devis et les commandes, filtrables par statut, par fournisseur et
par retard de livraison. Une commande a un type (Devis ou Commande) et un statut qui suit
son cycle : à demander, devis demandé, devis reçu, devis validé, commandé, livré en partie,
livré, refusé. Seules les commandes de type Commande au statut commandé ou livré comptent
dans le montant engagé ; un devis n'engage rien. Passer un devis au statut commandé, livré
en partie ou livré en fait une commande : son type change avec son statut.

Le statut « livré » ne se pose pas à la main tant qu'une ligne non annulée reste à recevoir :
le serveur le refuse, car le stock n'entre que par la réception. Choisir « Livrée » dans la
fiche d'une commande ouvre donc à la place la réception des lignes restantes, et c'est sa
validation qui passe la commande à « Livrée ».

Une commande est à réceptionner quand sa livraison est acquise et que des lignes ne sont pas
reçues : statut livré, ou statut commandé ou livré en partie avec une date de réception
annoncée atteinte (posée par le suivi du service achats). Une commande qui attend
seulement son colis ne l'est pas. L'écran Achats la marque d'un badge « à réceptionner » et
propose la case « À réceptionner uniquement » (adresse `#/achats?recevoir=1`). Sur la page
de la commande, un bandeau dit d'où vient la livraison. Le bouton « Réceptionner » indique
le nombre de lignes restantes. L'adresse `#/achats/NUMERO?reception=1` ouvre directement la saisie.

Une ligne de commande compte des lots, au prix d'un lot : 3 lots de 100 vis à 12 € font
36 €. Le document envoyé au fournisseur ne donne que le nombre de lots. La réception se
saisit aussi en lots, l'unité rappelée sous chaque case, et chaque lot reçu fait entrer ses
pièces au stock.

« + Nouvelle commande » crée une commande vide chez un fournisseur. Sa page permet d'ajouter
des lignes (composant, quantité, PU HT du devis), des frais (livraison, douane, frais de
facturation…, selon la liste Types de frais des paramètres), de renseigner les dates et le
taux de TVA, de joindre les documents (devis, bon de commande, facture, bon de livraison).
Les frais entrent dans le total de la commande et, une fois celle-ci passée, dans le
montant engagé ; ils ne sont pas répartis entre les blocs. Un fournisseur peut recevoir
autant de commandes que nécessaire, chacune avec son numéro.

Des composants peuvent arriver chez ce fournisseur après la demande de devis. Tant que la
commande n'est ni livrée ni refusée, une pastille orange le signale dans le cadre des lignes,
par exemple « 2 composants Mouser restent à commander hors de cette commande ». Elle déplie
la liste de ces composants en mode Achat, avec le reste à commander et le prix connu,
modifiables, et un bouton qui les ajoute tous en une fois. Un composant déjà présent dans un
autre devis en cours est signalé et décoché d'office. Sur une commande déjà passée, les lignes
ajoutées sont « commandées » et un rappel invite à prévenir le fournisseur ou
le service achats ; transmise au suivi, la commande y reçoit ces lignes au passage suivant.

Dès qu'une commande a des lignes, sa page propose le document à envoyer au fournisseur, en
PDF ou en Excel : la liste des articles à chiffrer (référence, désignation, fabricant,
quantité, lien produit), sans prix, avec une date de réponse souhaitée facultative. L'en-tête
reprend la structure (nom, SIRET, numéro de TVA intracommunautaire, mentions pour la
facture), ses adresses et son contact achats, saisis dans Paramètres › Projet, la personne connectée comme demandeur et le numéro de compte client noté sur la
fiche du fournisseur.

« Préparer les demandes de devis » part de l'autre bout. Le panneau rassemble les
composants en mode Achat dont il reste des pièces à commander, dans un cadre par
fournisseur, avec la quantité restante et le prix connu. On coche ce qu'on veut demander ;
un composant déjà présent dans une demande en cours est signalé et décoché d'office, pour
ne pas le demander deux fois. Le bouton crée une demande de devis « à demander » par
fournisseur, dont les lignes portent le reste à commander et un PU HT vide, à remplir quand
le devis arrive. Les composants sans fournisseur sont listés à part, avec un lien vers
leur fiche.

Cliquer l'identifiant d'un composant ouvre sa fiche dans le panneau latéral, sans quitter
l'écran où l'on est : lignes, ajout et réception d'une commande, détail d'un ensemble, page de
montage, stock et mouvements, tableau de bord, fiche d'un fournisseur, nettoyage, revue d'un
import et récapitulatif de réception. Une modification faite dans la fiche se voit aussitôt
sur les lignes d'une commande, le détail d'un ensemble, la page de montage et le stock.
Hors de l'écran Composants, la fiche ouverte ainsi n'a pas de bouton « Dupliquer ». Ctrl+clic ou
clic du milieu sur l'identifiant l'ouvrent dans un nouvel onglet. Dans les listes qui se
trouvent déjà dans un panneau (composants à ajouter à une demande de devis, affectation à un
ensemble, création) et dans les commandes communes, l'identifiant ouvre toujours un nouvel
onglet : ce qui est en cours reste intact. Une petite icône à côté de l'identifiant ouvre
directement la page produit, quand le composant en a une et que la liste la connaît, la grille
« Remplir les attributs » comprise.

### Le suivi du service achats

Quand un service achats passe lui-même les commandes, il tient souvent son propre suivi dans
un classeur imposé, partagé avec l'équipe. Nomentrace le complète et le relit sans en
changer la forme.

C'est une option du projet : Paramètres › Projet, section Structure, champ « Suivi du service
achats », Activé ou Désactivé. Les bases qui existaient avant cette option l'ont activée, pour
que rien ne disparaisse ; un projet créé ensuite l'a désactivée. Désactivée, l'option masque
les boutons « Suivi du service achats » et « Transmettre au suivi », ainsi que le cadre de
suivi des fiches de commande, et le serveur refuse l'analyse et l'application d'un classeur.
Le champ « Montant réel HT » d'une commande reste visible dans tous les cas : un montant
facturé se saisit sans suivi. Dans un projet rangé, l'option suit la famille Structure du
dossier.

Sur la page d'une commande, « Transmettre au suivi » marque un devis reçu comme envoyé au
service achats. Dans l'écran Achats, « Suivi du service achats » reçoit la dernière
version du fichier. Nomentrace y repère les colonnes par leur titre (fournisseur,
référence, désignation, quantité, montant HT, date du devis, puis les colonnes du
service achats) et la légende des couleurs de l'en-tête. Il propose alors, commande par
commande, ce que le service achats a rempli : passage en commande d'après la couleur de la
ligne, dates de commande et de livraison prévue (confirmées si elles sont en bleu,
estimées sinon), date de réception, montant de la commande, commentaire. Chaque changement
se coche ou se décoche. « Appliquer » enregistre ce qui est retenu et rend le fichier
complété, sous le même nom, à reposer sur l'espace partagé.

Chaque devis transmis y ajoute une ligne par composant (quantité, montant de la ligne,
date du devis) et une par frais. Une colonne masquée à droite du modèle porte la
référence Nomentrace de chaque ligne : c'est elle qui retrouve la ligne au retour, et
une ligne n'est jamais ajoutée deux fois. Quand les lignes prévues par le modèle ne
suffisent pas, des lignes s'insèrent avant le total, dont les sommes s'étendent.

Une ligne saisie à la main, sans référence, peut appartenir à un devis transmis ensuite :
Nomentrace la reconnaît au fournisseur (majuscules, accents et espaces mis à part), puis à
la référence fabricant, à une désignation très proche ou, pour un frais, au montant. Le
panneau propose « Associer 8 lignes à CMD-003 », coché d'office quand chaque ligne de la
commande a trouvé la sienne, et signale les écarts de quantité ou de montant sans jamais
corriger le fichier. Retenue, l'association écrit la référence dans la colonne masquée et la
commande n'est pas ajoutée une seconde fois. Décochée, ses lignes sont ajoutées en bas
du fichier et ce que le service achats y a noté n'est pas repris : le panneau barre les
propositions de cette commande et recompte aussitôt les lignes à ajouter et à compléter.
Une ligne qui ne correspond à rien est listée
avec son fournisseur et sa désignation, et laissée telle quelle. Les cases que
le service achats fusionne sur toutes les lignes d'une commande (fournisseur, dates, montant)
se lisent une fois et ne sont jamais réécrites. À chaque passage, les cases
encore vides d'une ligne déjà écrite sont complétées de ce que Nomentrace sait depuis, par
exemple une date de devis saisie après la transmission ; une case remplie, par
le service achats ou à la main, n'est jamais réécrite.

La date du devis vient du champ « Réception du devis » de la commande. Elle se pose d'elle-même,
à la date du jour, quand la commande passe au statut « Devis reçu » ou quand un document de
type Devis y est joint, si elle était vide. Transmettre au suivi une commande sans date de
devis demande confirmation.

Le montant réel de la commande, lu dans le suivi du service achats ou saisi à la main, frais compris, remplace l'estimation
dans le montant engagé. Une ligne colorée « livré » ne réceptionne rien : elle note une
réception annoncée, et la réception réelle, avec ses quantités, se saisit dans Nomentrace.
Après l'application d'un fichier, un panneau « Livrées, à réceptionner » liste les commandes
lues dont l'arrivée est acquise et qui ont encore des lignes à recevoir, avec un bouton
« Réceptionner » par commande ; « Plus tard » le ferme sans rien écrire.

### Recevoir

« Réceptionner » affiche les quantités attendues en pièces ou en lots. Aucune quantité
n'est saisie d'avance. « Tout reçu » indique que la ligne est complète. Pour une livraison
partielle, toucher la ligne, saisir la quantité ou utiliser « − » et « + », puis
« Enregistrer ». Choisir « Rien reçu » pour un article absent. Le panneau indique les
quantités commandées, déjà reçues et restantes, et les pièces qui entreront en stock.
L'identifiant ouvre la fiche du composant.

« Tout est arrivé » remplit les lignes vides avec le reste attendu. Après une première
saisie, le bouton indique combien de lignes il va remplir. « Annuler le remplissage »
conserve les corrections et les quantités saisies individuellement. « À saisir » montre
les lignes à compléter ou à corriger. « Toutes les lignes » rétablit la liste.

Toucher la date pour modifier la date, « Reçu par » ou l'emplacement commun. Chaque ligne
propose l'emplacement connu du composant. L'emplacement commun s'applique aux lignes sans
emplacement et ne déplace pas un composant déjà rangé. « Remplir les emplacements vides »
copie ce lieu dans chaque champ vide. Un emplacement inscrit sur la ligne prime et range
le composant à cet endroit.

La barre du bas indique le nombre de pièces à ajouter. « Vérifier » ouvre le récapitulatif.
Toucher une ligne pour la corriger. « Valider » exige une quantité entière sur chaque ligne,
entre zéro et le reste attendu, et au moins une pièce reçue. Quitter une réception commencée
demande confirmation.
Une réception partielle est normale. Chaque réception crée un mouvement d'entrée en stock,
et le statut de la commande passe tout seul à « livré en partie » ou « livré ». Une fois la
réception validée, un panneau « Ajouté au stock » liste chaque composant entré, les pièces
ajoutées, le stock obtenu et l'emplacement ; il signale les composants sans emplacement,
que la page Stock ne saurait pas situer, et reste affiché jusqu'à « Fermer ». Le reçu d'une ligne ne se saisit pas à la main : il ne bouge que par une réception ou un
retour, et le statut « Reçue » d'une ligne ne se choisit pas non plus. La saisie de réception
exige la quantité déjà reçue lue à l'ouverture : si la ligne a changé entre-temps (un double
envoi, un autre poste), le serveur refuse la réception en 409 au lieu de la compter deux fois.

### Rendre des pièces reçues

Une ligne dont des pièces ont été reçues ne se supprime pas, ne s'annule pas et ne descend pas
sous son reçu. Sur sa ligne, le bouton « Retour » remplace la croix : on y saisit la quantité
rendue (en lots, de 1 jusqu'au reçu) et un motif facultatif, par exemple une pièce
défectueuse ou une erreur de saisie. Le reçu de la ligne baisse, les pièces sortent du stock
par un mouvement de type « Retour fournisseur » (une valeur système de la liste des types de
mouvement), et le statut de la ligne et celui de la commande se recalculent : une ligne
entièrement rendue redevient « Commandée », la commande repasse « Commandé » si plus rien
n'est reçu. Le retour est refusé quand les pièces ne sont plus au stock, par exemple
parce qu'elles sont déjà montées ; il faut d'abord les démonter. Pour renoncer au reste d'une
ligne qui n'est pas arrivée, on ramène sa quantité commandée au reçu : la ligne passe « Reçue »
et la commande peut se clore. Une commande qui a reçu des pièces ne se refuse pas, ne repasse
pas en devis et ne s'archive pas (le bouton Archiver disparaît) : elle reste dans la liste,
filtrable par statut. La protection du reçu vaut aussi pour les commandes communes, refus et archivage compris.
Le retour, lui, se fait sur la commande du projet : le serveur le refuse sur la copie d'une
commande commune et renvoie au dossier.

## Stock et montage

L'écran Stock a deux onglets, État et Mouvements. Le titre rappelle le nombre de composants
en stock et leur valeur HT.

### L'état du stock

L'onglet État range les composants par emplacement. Le groupe « Sans emplacement » passe en
tête, pour qu'on voie d'abord ce qui n'est pas rangé ; les autres suivent par ordre
alphabétique. Chaque groupe indique son nombre de composants, et chaque ligne la désignation,
l'identifiant (un lien vers la fiche), le bloc et la quantité en stock. « Par bloc » regroupe
les mêmes lignes par bloc, avec l'emplacement sous chaque désignation ; « Par emplacement »
revient à la vue de départ. La recherche filtre sur l'identifiant, la désignation, l'emplacement
et le bloc. Au bureau, les groupes se placent sur deux colonnes ; quand un seul groupe est
affiché (une recherche qui n'en garde qu'un, par exemple), il se centre sur une colonne, et la
barre de sélection prend sa largeur. Un composant dont le stock est nul n'est pas listé, sauf
pendant le comptage de son emplacement.

Chaque ligne porte deux boutons. « − » sort des pièces, « + » en ajoute : une petite fenêtre
(une feuille en bas d'écran au téléphone) demande la quantité, avec des boutons pour
la changer de un en un et la phrase « il en restera 7 » ou « il en aura 12 » qui se met à jour
à la frappe, en rouge quand le stock deviendrait négatif. Le type du mouvement se choisit sur
des puces : pour une sortie, les types qui la fixent (par exemple montage ou prêt, selon la liste des types du projet) puis les
types libres comme l'inventaire ; pour une entrée, de même. Un type de montage demande
l'ensemble. Le repli « Date, emplacement, commentaire… » ouvre la date (aujourd'hui), l'emplacement
(celui du composant, modifiable), la personne et le commentaire. Un emplacement saisi sur une
entrée range le composant à cet endroit ; sur une sortie, il reste écrit au mouvement mais ne
déplace pas le composant. Le bouton « Formulaire complet », en haut à droite, ouvre le formulaire
d'un mouvement dans le panneau latéral, avec tous les champs et le choix du composant ; il est
masqué sur un écran étroit (moins de 800 px), où les gestes de chaque ligne suffisent.

Le bouton « Compter » d'un groupe lance l'inventaire de cet emplacement (il n'existe pas pour
« Sans emplacement »). Chaque ligne du groupe montre alors la quantité attendue et un champ de
saisie, avec l'écart écrit à côté : « ✓ » quand le compte tombe juste, « +2 » ou « −3 » sinon,
« ? » si la valeur n'est pas un entier. Une ligne laissée vide n'est pas comptée : rien n'est
écrit pour elle. Le bilan sous le groupe donne le nombre de lignes comptées, d'écarts et de
saisies illisibles. « Valider l'inventaire » écrit un mouvement de type « Inventaire » par
écart, une entrée pour un excédent, une sortie pour un manque, daté d'aujourd'hui et
commenté « Comptage » ; sans écart, rien n'est écrit. L'inventaire est tout ou rien. Il retient
le stock lu à l'ouverture du comptage : si un mouvement est passé entre-temps (une sortie de
montage faite depuis un autre poste), le serveur refuse toute la saisie, et il faut recharger la
page et recompter, faute de quoi le comptage effacerait ce mouvement.

Ranger des composants ne touche pas aux quantités. Une case à cocher par ligne les
sélectionne ; « Ranger… » sur « Sans emplacement » les sélectionne tous d'un geste. La barre de
sélection propose « Ranger dans… » : on y saisit l'emplacement (la liste des emplacements déjà
utilisés est proposée), et tous les composants choisis y vont, sans mouvement de stock. Laisser
le champ vide retire l'emplacement. Le changement est tracé au journal du composant.

### Les mouvements

L'onglet Mouvements est le journal, groupé par jour (« Aujourd'hui », « Hier », puis la date).
Chaque ligne donne la quantité signée, la désignation, le type, l'ensemble (un lien, avec
une flèche vers lui pour une sortie, depuis lui pour une entrée), la commande liée, l'emplacement
et le commentaire, puis l'auteur. Les rangements y figurent aussi, sous la mention « rangé »,
avec l'emplacement ou « Emplacement retiré » ; les composants rangés d'un même geste sont
regroupés sur une ligne. Le journal se filtre par composant, par type et par ensemble. Un
rangement n'a ni type ni ensemble : il n'apparaît que lorsqu'aucun filtre de type ni d'ensemble
n'est posé. Une adresse du journal qui porte un filtre ouvre directement cet onglet.

### Les règles de saisie

Le type « Stock initial » n'est pas proposé à la saisie, ni « Retour fournisseur », qui se pose par le bouton « Retour » d'une ligne de commande : le premier se règle par la quantité déjà disponible, sur la fiche du composant. Une sortie (montage, perte, casse,
inventaire en sortie) qui dépasse le stock du composant est refusée, avec le stock restant
dans le message : il faut d'abord enregistrer l'entrée qui manque, réception ou inventaire.
Une entrée est toujours permise. Une sortie de montage vers un
ensemble compte comme une pièce montée dans cet ensemble ; c'est elle qui fait avancer la
barre de montage et le statut de montage de l'ensemble. Pour monter pièce par pièce, la page de
montage de l'ensemble est plus commode, et elle borne en plus au reste à monter (voir « La page de montage »).

## Planifier

L'écran Planning range le travail en pôles, en lots et en tâches, et les montre sur un
Gantt. Un pôle regroupe des lots, un lot regroupe des tâches, et une tâche peut porter des
sous-tâches, sur un seul niveau. Un pôle peut reprendre un bloc : il en prend alors la
couleur, et « Créer un pôle par bloc » en ouvre un pour chaque bloc qui n'en a pas. Le
titre de l'écran rappelle l'avancement du projet entier.

### Lire le Gantt

Chaque tâche est une barre nommée, remplie de la couleur de son pôle
jusqu'à son avancement. Une ligne de pôle ou de lot repliée porte une seule barre de
synthèse, du début de sa première tâche à la fin de sa dernière, remplie selon l'avancement
pondéré par la durée ; un clic sur cette barre déplie la ligne. Dépliée, la ligne n'a plus de
barre et ses enfants apparaissent sur leurs propres lignes. Les pôles alternent deux fonds
pour se distinguer. Une ligne d'en-tête
« Réceptions prévues » porte une boîte à la date de chaque commande attendue, et « Jalons du
projet » un losange par jalon, dont le nom se range sur trois rangs pour que les noms
voisins ne se chevauchent, raccourci au besoin (le nom complet apparaît au survol, et l'export
en image suit la même disposition) ; une ligne marque la date du jour. Glisser la souris sur le Gantt, hors d'une barre, déplace la vue dans le temps ; la molette
horizontale, ou la molette avec Maj, fait de même. Le bouton « Recentrer » apparaît alors et
ramène la vue à celle du zoom. Changer de zoom ou de période repart de la vue d'origine, et le
décalage n'est pas mémorisé. Trois boutons règlent le
dépliage : « Pôles », « Pôles et lots » (le réglage par défaut) et « Jusqu'aux tâches ».
Quatre zooms règlent l'échelle de temps : « Semaine », « Mois », « Période » (une des
périodes du projet, choisie à côté ; le zoom reste fermé tant qu'aucune n'existe) et
« Projet entier ».

La ligne d'une tâche en retard, dont la fin est passée sans qu'elle soit à 100 %, porte la
puce « En retard ». La puce « Trop tôt » signale une tâche qui commence avant la fin de l'une
de ses tâches précédentes, avec le nombre de jours de chevauchement ; une tâche en retard
compte comme finissant aujourd'hui. La puce « Pièces » signale une tâche à sept jours ou
moins de son début, ou déjà commencée, dont les composants attendus sont encore « À
commander » ou « Commandé ». L'avancement d'un pôle, d'un lot ou d'une tâche à sous-tâches
n'est pas saisi : il se calcule sur les tâches qu'il contient, au prorata de leur durée (voir
[MODELE.md](MODELE.md#planning)).

### Les pauses

Une pause posée par le dossier (vacances, fermeture) barre le Gantt d'une bande hachurée à son
nom. Le travail s'arrête à son premier jour et reprend après : tout ce qui suit est repoussé de
sa longueur, que les tâches soient liées ou non, et une tâche en cours se coupe en deux
morceaux, le second marqué de sa date de reprise. Les durées et les écarts ne changent pas ; les
jalons et les périodes gardent leur date. La fiche d'une tâche repoussée rappelle ses dates
d'avant la pause. Une date saisie un jour de pause est refusée, avec les deux jours possibles.
Une tâche déjà terminée garde ses dates. Un projet ne pose pas de pause lui-même.

### Le chemin critique

Le bouton « Chemin critique » montre la chaîne de tâches qui fixe la date de fin : un retard sur
l'une d'elles, au-delà de sa marge, repousse la fin. La vue passe à « Projet entier », sans
filtre, la chaîne
ressort en violet avec un triangle devant chaque tâche et une flèche entre elles, et le reste
s'estompe. Un bandeau la résume dans l'ordre, avec la marge entre deux tâches ou « commence trop
tôt » ; chaque tâche s'y ouvre d'un clic. Le calcul suit les liens « Commence après » : sans
lien, il n'y a pas de chemin, et le bandeau le dit. Une tâche sans lien qui finit plus tard que la
chaîne y est signalée, car elle mérite souvent d'être reliée. Un second clic rend la vue
précédente, filtres compris.

### L'onglet « Tâches »

À côté du Gantt, « Tâches » présente le même travail en trois colonnes : les lots, les tâches du
lot choisi, et la fiche de la tâche choisie, qui se règle sur place. Toute la zone d'une tâche
s'ouvre au clic. Les personnes y tiennent en initiales, leur nom complet au survol.

### Filtrer

Les filtres « Pôle » et « Personne » restreignent le Gantt et l'onglet « Tâches ». « Mes tâches »
retient celles dont vous êtes responsable ou intervenant. « À surveiller » garde les tâches
en retard, qui commencent trop tôt ou qui attendent des pièces. « Masquer les terminées »
cache les tâches à 100 %. « Tout afficher » remet tous les filtres à zéro. Le dépliage, le
zoom et les filtres sont gardés dans l'adresse de la page.

### Exporter en image

Le bouton « Exporter » enregistre la vue affichée en image : mêmes lignes, même dépliage,
même zoom et mêmes filtres qu'à l'écran. On choisit le format, PNG pour un message ou une
présentation, SVG pour une image nette à toute taille qu'on peut retoucher, puis la taille :
« A4 paysage » ou « A3 paysage » cadrent la largeur sur la page imprimée (le PNG est alors
tiré à 300 points par pouce), « Écran » garde la largeur de la fenêtre. La hauteur suit le
nombre de lignes : un planning long donne une image plus haute que la page. L'image porte en
tête le nom du projet, la date du jour, l'avancement, la plage de dates, le dépliage et les
filtres actifs, et la légende au pied. Les noms trop longs y sont coupés avec des points de
suspension. L'image est dessinée dans le navigateur, sans passer par le serveur ; le fichier
se nomme `planning-<projet>-<date>-<taille>`.

### La fiche d'une tâche

Un clic sur une barre ou sur un nom ouvre la fiche, dans le
panneau de droite : nom, dates, avancement, responsable, intervenants, « Commence après »
(les tâches précédentes), la marge avant de repousser la fin de la chaîne, « Pièces attendues » (des composants, ou des ensembles : un
ensemble compte ses composants et ceux de ses sous-ensembles), les sous-tâches, et
l'historique des modifications. La fiche ne montre que le responsable et les intervenants
choisis ; pour en ajouter un, taper quelques lettres de son nom ou ses initiales. Les dates et l'avancement d'une tâche à sous-tâches s'y
affichent mais ne se modifient pas : on règle ses sous-tâches. « Décaler les suivantes »
montre d'abord, dans une confirmation, la nouvelle date de chaque tâche suivante, en
chaîne, pour qu'aucune ne commence avant la fin de ses précédentes ; rien n'est écrit
avant l'accord, et l'opération est tout ou rien. « Archiver » retire la tâche du planning et
des calculs.

### Organiser

Le bouton « Organiser » ouvre les pôles, les lots, les périodes et les
membres : on y crée, renomme, réordonne et archive. Les membres se remplissent seuls à partir
des comptes du projet ; en mode local ou pour une personne sans compte, « + Membre » ajoute
un nom. « Nouveau jalon » date un jalon, rattaché ou non à un pôle, et « Nouvelle tâche » en
crée une dans un lot, ou une sous-tâche depuis la fiche de sa tâche mère. Un pôle ou un lot
ne s'archive que vide. Il n'y a pas de suppression dans le planning : tout s'archive, et un
élément archivé se remet en service depuis la section « Archivés » du panneau « Organiser le planning » : elle liste les pôles, lots, tâches, périodes, jalons et membres archivés, avec leur parent et leurs dates, et un bouton « Désarchiver » par ligne. Un lot ou une tâche ne revient que si son pôle ou sa tâche mère est en service. Un jalon dont l'instantané est pris ne se désarchive que par un administrateur du projet.

Quand le projet est rangé dans un dossier, le panneau « Organiser » ouvre ses périodes par un groupe « Posées par le dossier », sur fond gris et marqué d'un cadenas, au-dessus du groupe « Du projet ». Les périodes du groupe du dossier se lisent mais ne se modifient ni ne s'archivent ici : elles se règlent dans les paramètres communs du dossier (voir plus bas). Le projet ajoute librement les siennes. Les jalons du dossier portent la mention « Dossier » avec un cadenas dans la liste, et la colonne « Origine » les distingue de ceux du projet ; un jalon du dossier est toujours rattaché au projet, jamais à un pôle. Si une période ou un jalon du projet porte le même nom qu'un élément du dossier, la page le signale (« Même nom qu'un jalon du dossier. Si c'est le même, archivez le vôtre. ») et ne fusionne rien : l'administrateur du projet archive le sien. Un élément que le dossier archive n'est pas listé dans les archives du projet.

### Les liens avec le reste

Un bloc cité par un pôle et un ensemble cité par une tâche ne
se suppriment pas depuis l'écran Nettoyage. Supprimer un composant retire son lien avec les
tâches, et le journal le garde.

### Droits

Sans la permission « planning », un contributeur ne voit pas les boutons de
structure et ne règle, sur la fiche, que les dates, l'avancement et les intervenants des
tâches dont il est responsable ou intervenant ; le serveur refuse le reste. Le lecteur
consulte seulement.

### Au téléphone

Le Gantt complet s'ouvre sur ordinateur. Sur un écran étroit, l'écran
devient « Mes tâches » : les tâches non terminées de la personne choisie (la vôtre par
défaut), groupées en « En retard », « Dans les 7 jours », « De 8 à 31 jours » et « Ensuite ».
Toute la carte ouvre la fiche, et cinq boutons au pied règlent l'avancement sans l'ouvrir. Le
choix de la personne, « Tout le monde » compris, reste dans l'adresse de la page.

## Garder l'état du projet à une date : les jalons

L'écran Jalons (`#/jalons`, dans le menu) montre les jalons du projet sur une frise, puis en
liste avec leur date et leur instantané. Un jalon est une date repère ; il peut en plus garder
un instantané, c'est-à-dire une copie figée du projet tel qu'il est ce jour-là : composants,
prix, commandes, stock, ensembles, planning. Le projet continue ensuite sans rien remettre à
zéro, et l'instantané ne bougera plus. Sur la frise, un losange plein marque un jalon dont
l'instantané est pris, un losange vide un jalon sans instantané ou dont l'instantané est à
venir ; au téléphone, seul le nom du jalon choisi s'affiche.

### Créer un jalon et prendre l'instantané

« Nouveau jalon » demande un nom et une date. L'administrateur du projet voit en plus la case
« Prendre un instantané du projet à cette date ». Si la date est déjà arrivée, la case devient
« Prendre un instantané du projet maintenant » et la copie est faite tout de suite, avec le
projet tel qu'il est aujourd'hui. Si la date est à venir, l'instantané est prévu : il est pris
le jour venu, au démarrage du serveur ou à la première requête de la journée, sans que
personne n'ait rien à faire. Sur la fiche d'un jalon sans instantané, l'administrateur peut le
demander après coup (« Prendre un instantané maintenant » ou « du projet à cette date »), et
annuler un instantané prévu tant qu'il n'est pas pris. Une fois pris, il ne s'annule plus, et
la date du jalon ne se change plus : le serveur refuse la modification.

Un jalon posé par le dossier ne se crée ni ne se modifie ici, et son menu n'offre pas « Archiver le jalon ». Si le dossier a coché l'instantané, le projet le prend le jour de la date, comme pour un jalon ordinaire, sans que personne n'ait à le demander, et l'administrateur peut ensuite le refaire. Le dossier ne coche l'instantané que pour une date après aujourd'hui. Un projet entré dans le dossier après la date d'un jalon reçoit ce jalon sans prise automatique, et sa fiche dit « Pas d'instantané prévu dans ce projet à ce jalon ».

### La fiche d'un jalon

La fiche affiche la date de prise et l'écart avec la date du jalon, par exemple « 3 jours après
la date du jalon » quand l'instantané a été pris en retard : l'instantané montre alors le
projet de la prise, pas celui de la date du jalon. Elle donne aussi les chiffres du jour de la
prise : nombre de composants, estimation finale (le coût estimé pour un instantané pris avant que l'estimation finale existe), achats reçus, avancement du planning. Si les règles
de calcul de l'outil ont changé depuis, une phrase le dit, et la comparaison montre alors les
chiffres recalculés avec les règles d'aujourd'hui. Le menu « ⋯ » archive le jalon (réservé à l'administrateur quand l'instantané est pris) ; son
instantané est gardé. Pour l'administrateur, il propose aussi « Refaire l'instantané » sur un jalon dont l'instantané est pris, après confirmation : l'instantané montre alors le projet tel qu'il est maintenant, la date du jalon ne change pas, et la fiche ajoute « (refait ; première prise le JJ/MM/AAAA) ». L'ancien instantané n'est plus consultable à l'écran ; il reste dans les sauvegardes. Un jalon archivé ne se refait pas : on le désarchive d'abord. Deux liens ouvrent l'instantané (« Voir le projet au JJ/MM/AAAA ») et la
comparaison avec aujourd'hui.

### Consulter un instantané

L'instantané s'ouvre à l'adresse `/p/<code>/j/JAL-<n>/`, avec tous les écrans habituels
(composants, achats, ensembles, planning, tableau de bord) qui lisent la copie au lieu du
projet vivant. Rien ne s'y modifie : les boutons d'écriture n'existent pas et le serveur
refuse toute écriture. Pour ne jamais confondre avec le projet actuel, un bandeau reste collé
en haut (« Vous regardez le projet tel qu'il était le JJ/MM/AAAA »), le fond est teinté, le
menu porte la pastille « Instantané du JJ/MM/AAAA » et chaque titre d'écran se termine par
« au JJ/MM/AAAA ». L'en-tête garde le nom d'équipe du jour de la prise. Les écrans Imports et Jalons sont retirés du menu. Le bandeau propose
« Comparer à aujourd'hui » et « Revenir au projet actuel ». Les documents joints se lisent
comme dans le projet, même si leur fiche a été supprimée depuis, et les exports se téléchargent.

### Comparer deux états

La comparaison (`#/jalons/<id>/comparaison`) met en regard l'instantané d'un jalon, « Avant »,
et l'état actuel du projet, « Maintenant » ; le paramètre `apres` d'un autre jalon compare deux
instantanés. En tête, une synthèse donne pour chaque indicateur sa valeur avant, sa valeur
après et la différence : nombre de composants, coût estimé, engagé, reçu, estimation finale,
achats reçus, avancement du planning. Suivent les composants et les tâches classés en trois
groupes. Les nouveaux n'existaient pas dans l'état de départ. Les retirés n'existent plus dans
l'état d'arrivée ; pour un composant, le motif est donné : archivé ou supprimé. Les modifiés listent chaque champ
changé, avec l'ancienne et la nouvelle valeur. Pour un composant, les champs comparés sont la
désignation, le besoin, la rechange, le prix unitaire HT (un écart de moins d'un centime n'est
pas une modification), le fournisseur, le mode d'approvisionnement, le statut d'appro et
l'avancement ; pour une tâche, le nom, le début, la fin et l'avancement. Un composant dont
l'identifiant a changé par un reclassement apparaît à la fois retiré et nouveau.

Le bouton « Exporter » télécharge la comparaison en classeur Excel, nommé `nomentrace_comparaison_<jalon>_AAAAMMJJ_HHMM.xlsx`. Il contient trois feuilles. La feuille Synthèse donne le projet, les deux états comparés, la date de l'export, puis chaque indicateur avec ses colonnes Avant, Maintenant (ou Après, si deux instantanés sont comparés) et Différence. Les feuilles Composants et Tâches portent l'identifiant, la désignation ou le nom, le changement (Nouveau, Retiré (archivé), Retiré (supprimé) ou Modifié), puis le champ, sa valeur avant et sa valeur après : une ligne par champ changé, une seule pour un élément nouveau ou retiré. Tout est exporté, quels que soient l'onglet et les filtres affichés ; aucune cellule n'est une formule.

## Analyser les caractéristiques

Il n'existe pas d'écran dédié aux attributs. Les caractéristiques se lisent là où l'on travaille
déjà. L'écran Composants filtre et trie sur un attribut, affiche ses colonnes (bouton
« Colonnes ») et propose l'onglet « Remplir les attributs » pour la saisie. Le schéma des
ensembles donne, pour un attribut de type nombre choisi dans « Afficher : », la somme de chaque ensemble : elle se fait
sur la quantité affectée, cumule les sous-ensembles et se termine par le total du projet. Un
composant pour lequel l'attribut est sans objet n'entre pas dans la somme.

## Travailler avec l'équipe par Excel

Tout le monde n'a pas besoin d'ouvrir l'outil. L'écran Imports génère un modèle Excel par
bloc ou par ensemble : il reprend les composants existants avec leurs valeurs
actuelles, des listes déroulantes pour les champs à valeurs fixes, et des lignes vides pour
les ajouts. Le modèle d'ensemble ajoute une colonne « Qté dans cet ensemble » ; c'est celui
qu'on donne à la personne qui monte cette partie.

Les fichiers remplis se redéposent sur le même écran, un ou plusieurs à la fois. L'analyse
ne modifie rien. Elle classe chaque ligne : composant nouveau, modifié, identique,
doublon probable d'un existant, affectation à créer ou à changer, fournisseur ou valeur de
liste inconnus à créer, ligne invalide. La page de revue présente ces propositions, champ
par champ pour les modifications ; on coche ce qu'on accepte, puis on applique.
L'application se fait en une seule transaction, après une sauvegarde. Si la base a changé
entre l'analyse et l'application sur un champ concerné, la ligne est refusée plutôt
qu'écrasée. Une fois appliqué, le bilan (nombre de propositions appliquées, composants créés)
s'affiche en vert ; l'orange ne reste que s'il y a des propositions refusées, listées avec leur
raison. Au téléphone, la page de revue reste lisible : les deux fiches d'un doublon
s'empilent sur une colonne, les textes libres (raison d'un rejet, valeur proposée) passent
à la ligne au lieu d'élargir le tableau, et la barre d'application se replie sur deux lignes.

### Partir de son propre Excel

Une équipe qui tient déjà sa nomenclature dans son propre classeur n'a pas à la recopier à
la main. L'encadré « Partir de votre propre Excel, avec une IA », en haut de l'écran
Imports, guide la conversion en quatre temps.

1. Les blocs du projet doivent exister (Paramètres › Blocs) : l'import refuse un composant
   sans bloc. Fournisseurs et valeurs de liste inconnus, eux, sont proposés à la création.
2. « Télécharger le modèle vierge » donne un modèle sans composant, valable pour tous les
   blocs : la colonne Bloc de chaque ligne dit où ranger le composant.
3. On ouvre l'outil d'IA conversationnel de son choix, on lui joint son Excel et le modèle
   vierge, et on colle la consigne que donne « Copier la consigne ». Elle reprend les
   blocs, les listes de valeurs, les fournisseurs et les caractéristiques actuels du
   projet, et des règles : une ligne par composant, ne rien inventer, laisser la colonne
   ID vide, une adresse web seulement dans Lien produit, le prix tel qu'il est écrit avec
   sa base HT ou TTC. Elle demande d'abord à l'IA d'analyser le fichier sans rien remplir :
   correspondance des colonnes, répartition proposée des composants entre les blocs du
   projet (le fichier d'une équipe les nomme rarement ainsi), informations manquantes et
   questions. On répond, puis l'IA rend le classeur complété et la liste des lignes qu'elle
   a ignorées, trouvées douteuses ou regroupées.
4. On dépose le classeur rendu comme n'importe quel fichier d'équipe. Rien n'est écrit
   avant la revue : c'est là qu'on corrige ce que l'IA a mal compris, en refusant une ligne
   ou une valeur à créer.

Si le classeur a déjà été déposé, on ne le redépose pas pour corriger des composants :
l'encadré le rappelle en orange. Le modèle vierge n'a pas d'identifiants, et chaque ligne
serait prise pour un nouveau composant ou un doublon, dont la fusion ajoute sa quantité au
besoin existant. Pour corriger, on exporte la liste depuis Composants (bouton « Exporter »), on
la corrige en gardant la colonne ID, puis on la dépose : l'import ne propose alors que les
changements. La consigne le dit à l'IA, qui demande d'abord si le classeur a déjà été déposé et
garde les ID d'un export. Elle lui demande aussi de laisser vide le statut d'appro, que
Nomentrace calcule, sauf pour un composant hors périmètre ou abandonné.

À la relecture, un classeur sans ID d'au moins trois lignes, dont la moitié au moins retrouve
sûrement un composant existant (même référence fabricant ou libellé quasi identique), affiche
en tête de page l'alerte « Ce fichier ressemble à un import déjà fait », avec le nombre de
lignes concernées et la marche à suivre ci-dessus. Il suffit d'abandonner le dépôt pour ne
rien écrire.

Un export de la liste et un modèle de bloc ou d'ensemble portent leur date de création, dans
une feuille cachée. Si l'on redépose un fichier ancien, un champ modifié dans Nomentrace
depuis cette date n'est pas coché d'office : la valeur du fichier est l'ancienne, et
l'accepter déferait la modification. La carte du composant le signale, et la valeur actuelle
porte la date de sa modification. On peut tout de même cocher le champ. La ligne de total en
bas d'un export est ignorée.

La consigne dépend du projet : la recopier après avoir ajouté un bloc, une valeur de liste
ou une caractéristique. Mieux vaut convertir un premier extrait d'une vingtaine de lignes,
le relire dans l'écran de revue, puis le fichier entier.

Les doublons sont repérés en trois temps : même référence fabricant une fois normalisée,
référence de l'un citée dans le texte de l'autre, puis ressemblance des libellés. Deux
libellés qui ne diffèrent que par un nombre (« convertisseur 12 V » et « convertisseur
24 V ») ne sont jamais proposés à la fusion, seulement signalés.

## Suivre le projet

Le tableau de bord ne se saisit pas, il se lit. Il change d'allure selon l'état du projet, que
l'outil déduit des données. Tant qu'aucun composant n'existe, c'est un pas à pas : découper
le projet en blocs, fixer le budget, ajouter les composants, créer les ensembles, inviter
l'équipe, chaque étape cochée quand elle est faite. Dès qu'il y a des composants mais
aucune commande passée, c'est l'état de chiffrage ; dès qu'une commande est passée, l'état
des achats ; quand plus aucun composant n'est à commander ni en commande, l'état de
montage.

Le premier panneau, « Budget », répond d'une phrase et d'une barre : combien reste sous le
budget, ou combien le dépasse, si tout se passe comme prévu. La barre montre ce qui est
commandé, puis ce qui reste à commander, estimé au prix relevé (en hachuré), face au trait
du budget. Dessous, le montant reçu, le reste à commander estimé, le nombre de composants
encore sans prix et, s'il y en a, les frais et écarts engagés mais qui ne se rattachent à
aucun bloc. En chiffrage, rien n'est commandé : la phrase parle de l'estimation, et le
panneau compte les devis demandés et reçus.

Cette marge se calcule sur l'estimation finale : ce qui est commandé, au prix du devis, plus
ce qui reste à commander, au prix relevé et en lots entiers. Une ligne commandée sans prix de
devis compte au prix relevé de la pièce. Les composants sans prix relevé ne sont pas
comptés, d'où l'alerte qui les dénombre : la marge est celle de ce qui est chiffré. Elle ne
peut plus dépasser le reste à engager, ce que faisait l'ancienne marge calculée sur le coût
de toute la nomenclature. Elle est en rouge quand le budget est dépassé, et sur les cartes
de bloc en orange sous 10 % du budget cible. Dans les tableaux, où la colonne garde un titre
fixe, « Marge » est signée : positive en vert, négative en rouge. Le reste à engager, lui,
compare le budget aux seules commandes passées : il dit combien on peut encore commander.

Le panneau « À traiter » (« Pour avancer » en chiffrage) ne liste que ce qui n'est pas à
zéro, du plus grave au moins grave : commandes en retard, composants bloquants pas encore
reçus, réceptions à valider, écarts d'affectation, composants sans prix relevé, composants à
commander, fournisseurs à valider, devis reçus. Chaque point donne ses premières lignes et
un lien vers la liste filtrée. Un composant sans ensemble n'y figure pas : c'est un état
normal. « Prochaines échéances » range dans l'ordre les jalons du planning et les
réceptions annoncées, avec le nombre de tâches en retard ou qui attendent des pièces.

Le troisième panneau suit l'état : « Avancement des achats » (reçus, en commande, à commander,
pris au stock, hors achat, puis la part reçue de chaque bloc), « Avancement du chiffrage »
(composants chiffrés, sans prix, rattachés à un ensemble, devis en attente, avec les plus
gros postes pour chercher une économie) ou « Avancement du montage » (statut et part des
pièces montées de chaque ensemble). « Dépenses dans le temps » trace le commandé cumulé par
date de commande, avec la ligne du budget et, en pointillé, la projection jusqu'à l'estimation
finale. « Par bloc » met chaque bloc face à son budget cible : commandé, à commander, marge
ou dépassement. Sur téléphone, le tableau de bord se réduit à quatre cartes dans une seule
colonne (budget, à traiter, échéances, avancement) ; le reste se lit sur un écran large.

L'écran Blocs donne une carte par bloc avec son estimation finale, la part déjà commandée,
son budget cible modifiable sur place, sa marge restante ou son dépassement, et l'avancement
des achats. La liste des composants affiche, au-dessus de la table, la même estimation
finale et la même marge.

Paramètres › Historique lit tout le journal du projet, cent lignes par page, les plus
récentes en haut. La colonne « Par » donne l'auteur de chaque modification (les lignes
antérieures aux comptes n'en ont pas). On filtre par type d'élément, par origine
(interface ou import), par période et par texte. Chaque clé mène à l'élément concerné, et « Exporter la sélection »
produit un classeur Excel des lignes filtrées.

## Nettoyer la base

Le bouton « Nettoyage de la base », dans Paramètres, ouvre un écran de contrôle. Il liste
les composants mal remplis (désignation trop courte, fonction vide, achat sans prix ou sans
fournisseur, besoin nul, lien invalide, valeur de liste désactivée, fournisseur archivé,
doublon probable) et permet de les archiver ou de les supprimer en lot. Il fait de même
pour les commandes et devis, et pour les blocs, ensembles et fournisseurs inutilisés.

La règle est simple : on archive tout, et on ne supprime que ce qui n'a laissé aucune
trace. Un composant qui figure sur une commande, qui a bougé en stock ou qui porte un
document ne se supprime pas. Chaque suppression prend d'abord une sauvegarde et laisse
dans le journal un résumé de ce qui a été supprimé. Les fichiers joints d'une commande
supprimée partent dans la corbeille des documents, d'où une restauration peut les
ramener.

Le même écran permet de vider le journal, pour repartir d'un historique propre après une
phase d'essais. Une sauvegarde est prise avant, et une ligne trace la purge.

## Organismes, dossiers et projets

Un serveur suit plusieurs projets, rangés sur trois niveaux : l'organisme (une école, une
association, une entreprise), le dossier (une édition d'une épreuve, par exemple « Épreuve 2027 ») et le
projet (le robot d'une équipe). Organismes et dossiers se créent dans l'application : leur
code d'adresse, choisi à la création, ne change plus ; leur nom, si.

L'administrateur du serveur crée les organismes depuis le menu de l'accueil (« Nouvel organisme ») et
range les projets « hors dossier », par exemple le projet d'une instance d'avant cette
version. La page d'un organisme compare d'abord ses dossiers (commandes en
retard, à réceptionner, engagé, enveloppe et budgets des projets), puis présente ses réglages en
lignes : chacune rappelle l'état actuel et s'ouvre d'un clic. Ses administrateurs ont l'un
de trois profils, valables dans tous les projets de l'organisme : « Gestion complète »
(administrateur partout, crée dossiers et projets), « Lecture de tous les projets », et
« Achats et stock » (commandes, réceptions, stock, prix et imports, dans tous les blocs).
Un profil ne remplace pas le rôle qu'on a déjà dans un projet : le plus fort des deux
s'applique.

Le premier panneau de la page d'un dossier montre l'engagé sur son enveloppe budgétaire HT, la somme des budgets déjà connus de ses projets (« Budgets des projets ») et ce qui reste à répartir, ou le dépassement, en rouge. L'enveloppe se règle dans la ligne « Enveloppe du dossier » des réglages et peut rester vide. La page de l'organisme reprend l'enveloppe et les budgets connus des projets de chaque dossier. Quand l'organisme saisit en TTC, la page du dossier affiche ses budgets en TTC (enveloppe, réparti, reste, budget de chaque projet), avec le taux employé. Sur la page de l'organisme, la ligne « Saisie des budgets » choisit l'unité de saisie des budgets des dossiers et des projets, HT ou TTC : ils restent stockés et calculés en HT, et un montant saisi en TTC est converti au taux de TVA par défaut (celui des paramètres communs du dossier).

La page d'un dossier commence par les achats (engagé, budgets, en retard, à réceptionner), présente
ensuite ses projets, une ligne chacun, puis les commandes communes. « Réglages du dossier », en
dernier, ouvre les réglages dans un panneau. La ligne d'un projet porte l'avancement de son
approvisionnement, son budget et son engagé (le coût estimé, marqué comme tel, tant que rien n'est engagé). « Nouveau projet » demande le nom d'équipe, le code d'adresse et le préfixe
des identifiants (proposés à partir du nom d'équipe, figés ensuite) et, si l'on veut,
l'adresse de l'administrateur du projet, qui reçoit un lien d'invitation. « Reprendre de »
part d'un autre projet du dossier : le nouveau reçoit ses statuts d'appro et de choix et son
arborescence d'ensembles, sans ses composants, ses commandes, son stock ni ses responsables.
Le nom du projet vient du dossier quand celui-ci en donne un ; sinon la fenêtre demande aussi le nom du projet, que son administrateur pourra changer ensuite dans Paramètres › Projet. Le projet est aussitôt en ligne.

Qui gère l'organisme trouve à droite de chaque projet un menu « … », avec « Renommer ou retirer » et le
budget. Il y
change le nom d'équipe (le code d'adresse, lui, ne change pas) et y trouve « Retirer le
projet », après confirmation. Un projet sans composant (archivés compris), sans commande,
sans mouvement de stock et sans document est supprimé : une sauvegarde de sa base est prise,
ses fichiers vont à la corbeille du serveur (voir l'exploitation) et son code redevient
libre. Un projet qui porte l'une de ces traces est seulement archivé : il disparaît de la
page et se met hors ligne, mais sa base reste intacte, et aucun écran ne permet de le
désarchiver. Le message qui suit dit lequel des deux s'est produit et, pour un archivage,
ce que le projet contient encore. Une référence de dossier ne se retire pas, et un projet
hors ligne ne peut pas l'être tant qu'il n'est pas revenu en ligne. L'administrateur du serveur trouve en plus, dans le panneau du projet, une zone « Supprimer définitivement » qui supprime même un projet non vide ; il confirme en tapant le code du projet. Il dispose de la même zone, « Supprimer le dossier » dans les réglages du dossier (le dossier, tous ses projets archivés compris et ses paramètres communs) et « Supprimer l'organisme » sur la page de l'organisme (ses dossiers, leurs projets et sa liste de fournisseurs). Tout part à la corbeille du serveur. Les responsables achats du dossier se
choisissent parmi les membres de ses projets : ils voient le résumé de tous les projets du
dossier, sans pouvoir ouvrir ceux dont ils ne sont pas membres.

Un dossier impose par défaut à ses projets une partie de leurs réglages : les blocs (code, nom, ordre,
description), les listes « modes d'approvisionnement », « criticités », « types de
mouvement » et « types de frais », les attributs et leurs valeurs, les champs obligatoires,
la TVA par défaut, la taille maximale d'un document, la structure, ses adresses, son contact achats et son logo, et le nom
du projet. Ces réglages communs se modifient depuis la page du dossier, ligne
« Paramètres communs », dans les mêmes écrans que ceux d'un projet ; chaque modification est
aussitôt recopiée dans tous les projets du dossier. Dans un projet rangé, ils restent
visibles mais ne se modifient plus. Le budget global de chaque projet est un cas à part : tant que le dossier n'en
a pas fixé, le projet règle le sien dans Paramètres › Projet, panneau « Réglages propres au
projet » (avec le nom, quand le dossier le laisse libre), et le menu du projet, sur la page du
dossier, indique « Budget fixé par le projet ». Fixé depuis ce menu, par « Fixer le budget »,
le budget s'impose au projet. Effacé de la page du dossier, il est rendu au projet, qui garde
le dernier montant. Restent propres à chaque projet : le budget cible et
le responsable de chaque bloc, les statuts d'appro et de choix, les ensembles et le préfixe
des identifiants, choisi à la création. Les fournisseurs viennent de l'organisme (voir plus
bas).

Le dossier peut aussi poser un cadre de planning commun à ses projets : des pauses, des périodes et des jalons, par exemple une « Fin du projet » ou une revue annuelle. La gestion de l'organisme les saisit dans l'onglet « Planning » des paramètres communs, qui reprend les deux listes du planning d'un projet. Chaque élément reçoit un code propre au dossier, `D-PER-01` pour une période et `D-JAL-001` pour un jalon, identique dans tous les projets ; un code déjà donné n'est jamais redonné, même si l'élément est archivé. Une création ou une modification est recopiée aussitôt dans chaque projet du dossier, où l'élément ne se règle plus (voir « Organiser » plus haut). Archiver un élément le retire des projets sans rien y supprimer. Pour un jalon, la case « Prendre un instantané de chaque projet à cette date » ne se coche que pour une date à venir, et le tableau affiche « Prévu le JJ/MM/AAAA » puis « Pris le JJ/MM/AAAA » une fois la date passée, sans compter les projets. Tant qu'un projet a pris l'instantané d'un jalon, la date de ce jalon ne change plus : le serveur refuse, nomme les projets concernés (un projet hors ligne compte comme l'ayant pris, faute de pouvoir le vérifier) et propose de créer un autre jalon. Un projet qui quitte le dossier garde ses périodes et ses jalons, qui redeviennent modifiables.

Une pause se pose dans le même onglet, avec son premier et son dernier jour. Avant d'écrire,
« Voir l'effet » montre pour chaque projet les tâches qui bougent, la nouvelle date de fin et les
jalons dépassés ; de même pour déplacer ou retirer une pause. Retirer une pause rend aux tâches
leurs dates d'avant.

« Remplacer les périodes des projets » cherche les périodes créées par les projets qui font
double emploi avec celles du dossier : même nom, ou mêmes dates à un jour près. La liste s'affiche
projet par projet, chaque ligne se décoche, et les périodes acceptées sont archivées, pas
supprimées. Les autres périodes des projets ne sont pas touchées.

Les réglages du dossier tiennent en lignes, une par famille : enveloppe, autonomie des projets,
partage des composants, responsables achats, paramètres communs, planning du dossier, noms. Chaque
ligne résume l'état actuel ; un clic n'importe où sur elle l'ouvre, et elle reste ouverte après un
enregistrement.

Le panneau « Autonomie des projets » laisse la gestion de
l'organisme choisir, pour quatre familles, si elle reste imposée ou devient libre dans
chaque projet : les blocs, les listes de valeurs (modes d'approvisionnement, criticités,
types de mouvement et de frais), les attributs, et la structure (TVA, coordonnées, logo,
suivi du service achats, champs obligatoires, taille des documents). Les autres membres le voient en lecture seule.
Passer une famille en « libre » est toujours permis : chaque projet garde sa copie du
moment, qu'il peut alors modifier, et plus rien ne la défait quand les paramètres communs
changent. Dans un projet, l'onglet d'une famille libre redevient modifiable (par exemple
« Nouveau bloc » dans Paramètres › Blocs) et le bandeau ne cite plus que les familles
restées imposées. Dans les paramètres communs du dossier, une famille libre est signalée :
elle ne sert plus que de modèle aux projets créés ensuite, qui en reçoivent une copie à leur
entrée dans le dossier. Revenir à « imposé » est refusé si l'alignement sur le dossier
modifierait ou retirerait une ligne d'un projet ; le message nomme les projets et le nombre
de lignes concernés. Il faut alors aligner d'abord les projets sur les paramètres communs,
ou laisser libre. Le nom du projet, son budget et son préfixe gardent leurs règles propres.

Le premier projet existant rangé dans un dossier lui donne ses réglages, sans rien changer
chez lui. Les projets créés ou rangés ensuite reçoivent ceux du dossier. Rien ne se perd
dans un projet : une valeur que le dossier retire mais que le projet utilise est désactivée,
pas supprimée, et un bloc qui porte encore des composants reste en place. Un projet qui a
un attribut de même code mais d'un autre type que celui du dossier ne peut pas y être rangé
tant que la différence n'est pas réglée. Sorti d'un dossier, un projet garde ses réglages,
redevenus les siens. Sur la page du dossier, un projet dont les réglages communs ne sont pas à
jour porte l'étiquette « Réglages communs en retard ».

La case « Mettre en commun les composants », dans le panneau Dossier, autorise chaque équipe
du dossier à se voir proposer, à la création d'un composant, les références des autres
équipes (voir « Saisir les composants »). Seuls les administrateurs de l'organisme au profil
« Gestion complète » la règlent ; elle est décochée à la création d'un dossier. Aucune liste
n'est montrée en entier, et quantités, commandes et identifiants restent propres à chaque
équipe. Quand les blocs ou les attributs sont libres, la reprise laisse vide un bloc que le projet
n'a pas, et ne garde une caractéristique que si le projet a un attribut de même code et de
même type. Les membres des projets voient sur la page du dossier si elle est active.

Les fournisseurs sont communs à tout l'organisme. Leur liste se tient depuis la page de
l'organisme, ligne « Fiches fournisseurs », par ses administrateurs aux profils « Gestion
complète » et « Achats et stock » : création, fiches, validation, renommage, archivage,
comparaison avec un classeur. Chaque modification est recopiée dans tous les projets de
l'organisme, où la liste se consulte sans se modifier ; un fournisseur nouveau s'ajoute donc
d'abord à la liste de l'organisme, ou est proposé « à valider » depuis un projet (voir
« Régler le projet »). Un renommage suit les composants et les commandes de
chaque projet. Un fournisseur retiré de la liste reste archivé dans les projets qui le
citent. Au rangement d'un projet, ses fournisseurs absents de la liste la rejoignent ; pour
un nom déjà présent, majuscules et accents mis à part, la fiche de l'organisme fait foi.

La page de l'organisme règle aussi, à la ligne « Liste des fournisseurs » :
« Liste imposée à tous les projets » (le fonctionnement décrit ci-dessus) ou « Liste propre
à chaque projet ». Dans ce second cas, la liste de l'organisme devient une base : chaque
projet n'y garde que les fournisseurs dont il a besoin. Dans un projet, « Ajouter un
fournisseur » propose en saisie les noms de la base que le projet n'a pas encore ; un nom de
la base en reprend la fiche, un nom nouveau est ajouté à la base « à valider » puis au
projet. Modifier la fiche d'un fournisseur depuis un projet (permission « achats ») l'écrit
dans la base et dans les projets qui ont ce fournisseur ; archiver reste propre au projet.
Un renommage de la base suit les composants et les commandes de chaque projet. Un
fournisseur de la base présent dans la liste d'un projet ne peut pas être supprimé de la
base, seulement archivé. Le statut, lui, se règle toujours sur la page de l'organisme. Revenir à une liste
imposée est refusé si elle changerait la liste d'un projet (fournisseur retiré, fiche
différente), avec le détail par projet.

Quand des fournisseurs attendent leur validation, la page de l'organisme affiche, pour la
gestion et le profil « Achats et stock », un bouton « N fournisseur(s) à valider »
en tête, qui mène à la liste. Le même compte est repris sur
l'accueil.

### Les commandes communes

Une commande commune regroupe chez un même fournisseur les besoins de plusieurs projets du
dossier, pour ne payer qu'une fois le port ou atteindre un minimum de commande. Elle se
gère depuis la page du dossier, panneau « Commandes communes », par les responsables
achats du dossier et les administrateurs de l'organisme aux profils « Gestion complète » et
« Achats et stock ». Les autres la consultent.

Le bouton « + » (« Nouvelle commande commune ») demande le fournisseur, pris dans la liste de l'organisme, et montre
aussitôt ce que chaque équipe a encore à lui commander. Tout est coché : on décoche, on ajuste les
lots et les prix, et la part de chaque équipe se recalcule à côté. La commande se crée en une fois
avec ses lignes ; si une ligne est refusée, rien n'est créé et la saisie reste. Si
l'organisme laisse les fournisseurs libres et qu'un projet participant ne l'a pas (ou l'a
archivé), la fiche lui est remise dans sa liste au moment de la copie de la commande. Si
des listes sont libres dans le dossier, un projet qui n'a pas un type de frais choisi refuse
la commande, avec un message : il faut l'ajouter à ses listes avant de synchroniser. Sur
la page de la commande, « Ajouter des composants » rouvre le même écran. Un composant d'un autre fournisseur s'ajoute à la main, en choisissant le
projet puis le composant. Un projet rejoint la commande avec sa première ligne. Les lignes
se modifient, s'annulent ou se suppriment depuis la même page ; les frais (livraison,
douane…) s'y ajoutent aussi.

La page de la commande montre en tête les cinq étapes (besoins, devis, validation, commande,
réception) et un seul bouton, la prochaine action : marquer le devis demandé, puis reçu, le
valider, passer commande, réceptionner. Passer commande annonce d'abord combien de lignes de
combien d'équipes sont commandées. Chaque ligne se règle par « Modifier » : lots, prix, commentaire, et de quoi l'annuler ou la
supprimer tant que rien n'est reçu. « Modifier l'en-tête » donne accès à tout le reste (statut choisi
librement, dates, références, montant réel). Dans la liste, toute la ligne ouvre la commande, et
des filtres séparent les devis, les livraisons attendues et les commandes terminées.

Les actions du suivi d'un service achats n'apparaissent sur ces pages que si l'option est activée
dans les paramètres communs du dossier.

Chaque projet présent a dans ses achats sa propre commande, marquée « Commune CC-003 ». Elle
porte ses seules lignes, sa part des frais et sa part du montant réel, et compte dans son
engagé comme toute commande. Elle s'y consulte sans se modifier. Les frais se partagent à
parts égales entre les projets qui ont au moins une ligne non annulée. Le montant réel, saisi
dans « Modifier l'en-tête » une fois connu, se répartit au prorata de l'estimé de chaque projet, ses
lignes plus sa part des frais : avec 300 € de lignes pour un projet, 100 € pour l'autre et
20 € de port, un réel de 410 € donne 302,62 € et 107,38 €. Une ligne sans prix compte pour
zéro dans l'estimé et la page la signale. Le statut « Livré » se déduit des réceptions et ne
se choisit pas. Passer la commande au statut « Commandé » lui donne le type Commande et
commande ses lignes dans chaque projet, même si elle avait été créée comme devis.

Un responsable achats du dossier n'a pas à quitter la page Achats d'un projet pour régler la
commande commune : en haut de sa commande « Commune CC-003 », un bandeau rappelle qu'elle
concerne aussi d'autres projets et propose « Statut et dates ». Le panneau règle le statut
(sauf Livré et Livré partiel, qui suivent les réceptions) et les dates de demande, de
réception du devis, de commande et de livraison annoncée ; la modification vaut pour tous les
projets de la commande. Les lignes, les frais et les documents se règlent sur la page de la
commande commune. Les autres membres du projet voient le bandeau sans le bouton et ne peuvent
que réceptionner leurs lignes.

La page d'un dossier porte un bouton « Commandes » : toutes les commandes de ses projets et ses
commandes communes, sur un seul écran. En tête, les commandes en retard, à réceptionner et les
devis en cours filtrent la liste d'un clic, à côté du montant engagé ; on filtre aussi par
équipe, par statut, sur les communes, ou par numéro et fournisseur. Une commande commune tient
sur une ligne, à son montant total, avec la part de l'équipe choisie. Au téléphone, les commandes sont
groupées par date de livraison, les retards d'abord, et le bouton « Filtres » ouvre les choix d'équipe, de statut et de communes. Un clic n'importe où sur la
ligne ouvre la commande ; les responsables achats y changent le statut et les dates, valident un
devis, déposent un document et réceptionnent, sans passer par la page du projet. Un projet hors
ligne, ou dont les commandes ne vous sont pas ouvertes, est nommé en tête et les totaux sont
annoncés partiels.

Une commande commune passée se reçoit des deux côtés. Sur sa page, « Réceptionner » montre
les lignes de tous les projets ; chacune entre dans le stock de son projet. Dans un projet,
« Réceptionner » sur sa propre commande reçoit ses seules lignes. Sur la commune, les lignes
sont groupées par équipe. Toucher la date pour renseigner « Reçu par » et l'emplacement
commun. Le panneau « Ajouté au stock » indique
le projet de chaque entrée. Une ligne reçue d'un côté
ne peut pas l'être une seconde fois de l'autre : si une réception est passée entre
l'ouverture de la saisie et sa validation, Nomentrace la refuse et demande de recharger la
page. La commande d'un projet passe à « Livré » quand ses lignes sont reçues ; la commande
commune, quand toutes le sont.

Les documents (devis, bon de commande, facture) se joignent sur la page de la commune. Chacun
est joint à la commande de chaque projet présent, où il se consulte avec elle et depuis la
fiche de ses composants ; un projet qui rejoint la commande plus tard le reçoit aussi. La
demande de devis, en PDF ou en Excel, reprend les articles de tous les projets, un même
article regroupé avec la somme des quantités.

Une commande commune se transmet au suivi du service achats depuis sa page, puis passe par
le bouton « Suivi du service achats » du panneau des commandes communes, sur la page du
dossier : on y envoie le classeur, comme pour un projet. La commune y figure par ses lignes de
composants, une par ligne de chaque projet, et par ses frais ; les commandes des projets n'y
figurent pas, pour que le service achats ne voie pas deux fois la même ligne. Au retour, si
le service achats a mis un montant sur chaque ligne de la commune, la part de chaque projet est
la somme de ses lignes, plus sa part des frais ; sinon, le montant lu est un total, réparti au
prorata de l'estimé. La page de la commune dit quelle règle s'applique.

Un projet qui a des lignes dans une commande commune active ne peut pas quitter son
dossier : annuler ses lignes ou archiver la commande d'abord. Si un projet présent est hors
ligne, la page le signale et la répartition attend son retour.

## Brancher un assistant IA

Paramètres › Assistant IA permet de relier au projet un assistant compatible avec le
protocole MCP, comme Claude Code. L'accès est fermé tant que l'administrateur ne l'a pas
ouvert, aux administrateurs seuls ou à tous les membres du projet. Fermer l'accès révoque
d'un coup tous les jetons : le rouvrir plus tard ne les ressuscite pas.

Un compte autorisé crée son jeton en lui donnant un nom, celui de l'ordinateur par exemple, et une
durée : 30 jours, 90 jours ou un an. Passé ce délai, l'assistant est refusé et il faut un nouveau
jeton. Un jeton créé avant l'arrivée des durées n'expire pas : la liste le dit.
Le jeton s'affiche une seule fois, avec un bouton pour le copier ; il vaut pour ce projet
seul, au nom de ce compte. Il se révoque à tout moment, par son propriétaire ou par un
administrateur, qui voit tous les jetons du projet avec leur dernier usage. Dans Claude
Code, la commande suivante déclare le projet auprès de l'assistant :

```
claude mcp add --transport http nomentrace <adresse>/p/<code>/api/mcp --header "Authorization: Bearer <jeton>"
```

L'adresse est celle du serveur et le code celui du projet. L'assistant lit le projet
(pilotage, composants, ensembles, commandes, fournisseurs, stock) et peut y créer ou modifier
composants, affectations, ensembles, fournisseurs, commandes, réceptions et mouvements de stock, range des composants dans un emplacement et
enregistre un inventaire, avec les droits exacts du compte : un lecteur n'écrit pas, un contributeur reste
limité à ses blocs. Il monte des pièces dans un ensemble ou annule un montage, comme la
page de montage. Il lit le planning, crée et modifie les pôles, lots, tâches, périodes,
jalons et membres, règle l'avancement, archive ou désarchive, et décale les tâches
suivantes, avec la permission « planning » du compte. Il lit et joint des documents (5 Mo au plus) et peut archiver ou
désarchiver un composant, un ensemble ou une commande, mais pas un fournisseur. Il ne
supprime rien et n'a pas accès aux budgets d'ensemble, aux comptes ni aux sauvegardes. Ses modifications sont signées « Nom (IA) » dans l'historique.
En mode local, aucun jeton n'est nécessaire, mais l'accès doit avoir été ouvert.

## Gérer les comptes

Paramètres › Utilisateurs, réservé à l'administrateur, liste les comptes avec leur rôle,
leurs blocs, leurs permissions et leur état : invitation en attente, dernière connexion,
désactivé. « Nouvel utilisateur » crée un compte à partir de son adresse mail et d'un nom
affiché, qui apparaîtra dans l'historique à chacune de ses modifications et doit donc
rester distinctif. Le lien d'invitation s'affiche alors une seule fois, avec un bouton pour
le copier ; il faut le transmettre soi-même.

« Modifier » change le nom, le rôle, les blocs et les permissions ; l'effet est immédiat,
même pour une session ouverte. Un compte ne se supprime pas, il se désactive, ce qui ferme
ses sessions et garde son nom dans l'historique. « Nouveau lien » efface le mot de passe
actuel et en donne un nouveau à choisir : c'est la réponse à un mot de passe oublié. Le
dernier administrateur actif ne peut être ni désactivé ni rétrogradé.

« Nouvel utilisateur » avec l'adresse d'un compte qui existe déjà, dans un autre projet ou
un organisme, lui ouvre simplement le projet : il garde son mot de passe. « Retirer » lui
ferme le projet sans toucher à son compte. Le nom, le mot de passe et l'activation d'un
compte qui a des droits ailleurs ne se règlent pas depuis un projet, mais par
l'administrateur du serveur.

## Exporter, sauvegarder, restaurer

L'export Excel de toute la base, les sauvegardes, l'archive complète et la corbeille des
documents se gèrent dans Paramètres › Export et sauvegardes. Seul l'administrateur y voit
les sauvegardes, l'archive et la corbeille, qui contiennent toute la base ; les autres y
trouvent l'Excel global. Leur fonctionnement, et la restauration depuis une archive, sont
décrits dans [EXPLOITATION.md](EXPLOITATION.md).
