# Sécurité

Ce document dit comment Nomentrace se protège, ce qu'un audit a vérifié, et ce qui reste à
régler. Les réglages d'une instance sont dans [EXPLOITATION.md](EXPLOITATION.md), les
droits de chaque rôle dans [UTILISATION.md](UTILISATION.md) et le fonctionnement du code
dans [ARCHITECTURE.md](ARCHITECTURE.md).

## Ce que l'outil protège, et comment

Deux choses comptent : que personne ne lise ni ne modifie les données sans en avoir le
droit, et que l'outil reste disponible pour l'équipe.

La confidentialité et l'intégrité reposent sur les comptes. En mode connecté, chaque
requête est rattachée à une session gardée en base, et la règle de la route demandée est
vérifiée par le serveur (table `REGLES` de `backend/services/droits.py`) ; une route
oubliée dans cette table est réservée à l'administrateur. Les mots de passe sont hachés par
scrypt aux paramètres de l'OWASP, les jetons de session et d'invitation ne sont gardés que
par leur empreinte. Toute écriture doit venir d'une page de l'outil (contrôle de l'en-tête
`Origin`). La politique de sécurité du contenu interdit tout script qui ne vient pas de
l'outil. Le SQL passe par des paramètres liés, et les rares noms de colonne insérés dans
une requête sont d'abord comparés à une liste écrite dans le code.

Le planning suit la même règle. Les routes de sa structure (pôles, lots, périodes, jalons,
membres) et la création, l'archivage et le décalage des tâches demandent la permission
« planning » d'un contributeur, ou l'administrateur. Sans elle, un contributeur ne modifie
que les dates, l'avancement et les intervenants des tâches dont il est responsable ou
intervenant ; tout autre champ, ou une tâche qui n'est pas la sienne, est refusé en 403. La
vérification se fait dans la route, le serveur faisant foi : l'interface ne fait que masquer
les boutons. L'assistant IA passe par les mêmes routes, avec les mêmes limites.

Le projet d'une requête vient de son adresse (`/p/<code>/`). Le code est comparé à un motif
strict et à la liste des projets connus avant toute autre chose ; refusé, il reçoit 404 et
aucun fichier n'est ouvert ni créé. Chaque projet a sa propre base : une requête n'atteint
que celle du projet de son adresse, ouverte sans jamais pouvoir la créer.

L'instantané d'un jalon (`/p/<code>/j/<JAL-n>/`) est en lecture seule, garantie par le serveur
et non par l'interface. L'aiguillage refuse toute méthode autre que GET et HEAD en 403, avant les
contrôles d'origine et de droits ; la base de l'instantané est ouverte en fichier immuable avec
`query_only`, quel que soit le service qui l'ouvre, et ses fichiers sont en lecture seule sur le
disque, si bien qu'une route de lecture qui tenterait d'écrire échoue. Un test appelle toutes les
routes de lecture de `REGLES` sur un instantané en lecture seule. L'assistant IA (`/api/mcp`),
les sauvegardes, les imports, le catalogue et la liste des utilisateurs n'y existent pas : ils
lisent des données vivantes hors de l'instantané. Les droits de lecture restent ceux du compte.
Les fichiers joints cités par un instantané échappent à « Vider la corbeille » : ils s'y
retrouvent par leur empreinte, même si la fiche a été supprimée depuis.

Un profil d'organisme ne vaut que dans les projets rangés dans un dossier de cet
organisme ; les routes des organismes et des dossiers vérifient le périmètre du compte sur
le code visé, et un test les appelle toutes avec le code d'un autre organisme. Un
responsable achats voit le résumé des projets de son dossier, jamais leur détail. Un
administrateur de projet ne peut ni effacer le mot de passe, ni désactiver, ni renommer un
compte qui a des droits hors de son projet : il ne règle que son rôle dans le projet, ce
qui l'empêche de prendre la main sur un compte d'organisme ou de serveur.

Les réglages imposés par un dossier sont protégés dans la base même du projet : des
déclencheurs refusent toute écriture qui ne vient pas d'une synchronisation avec la
référence, si bien qu'une route ou un import ne peut pas les contourner. La référence d'un
dossier ne sert que ses réglages, et seuls l'administrateur du serveur et les
administrateurs de l'organisme y écrivent. La liste des fournisseurs d'un organisme ne se
modifie que dans sa référence, par ses profils « gestion » et « achats et stock ». Une famille que le dossier laisse
libre n'est plus verrouillée en base ; le choix « imposé » ou « libre » ne se règle que par la
gestion de l'organisme. Pour les fournisseurs libres, la base garde le verrou sur l'insertion
et sur la fiche : un projet n'y reçoit une fiche que par le service qui la copie de la base de
l'organisme. Depuis un projet rangé, proposer un fournisseur ou modifier sa fiche demande
l'administrateur du projet ou la permission « achats », et le statut d'un fournisseur ne se
règle que sur la page de l'organisme.

La suppression d'un projet non vide, d'un dossier ou d'un organisme entier est réservée à l'administrateur du serveur. Le serveur exige une confirmation égale au code visé (400 sinon) et refuse tout autre compte (403) ; l'écran ne fait que demander de taper ce code. Rien n'est effacé du disque : les dossiers partent à la corbeille, après une sauvegarde.

Le mode local, sans compte, n'accepte que les requêtes émises depuis le poste et adressées
à `127.0.0.1` ou `localhost`.

## Exigences du mot de passe

Le mot de passe se choisit par le lien d'invitation. Il doit compter 12 caractères au
moins et mêler minuscule, majuscule, chiffre et caractère spécial ; une phrase de 20
caractères ou plus en est dispensée, parce que sa longueur la protège mieux qu'un mélange
de symboles. Il ne doit reprendre ni le nom ni le début de l'adresse mail, compter au moins
six caractères différents, et ne pas être un mot de passe courant à peine décoré
(« Motdepasse2026! » est refusé). La page coche ces règles pendant la saisie ; c'est le
serveur qui décide (`exigences_mot_de_passe` dans `backend/services/authentification.py`).

## Audit du 25 septembre 2026

L'audit a combiné une relecture du code et des attaques réelles contre une instance en
mode connecté, peuplée du jeu d'essai, avec un compte de chaque rôle, un compte désactivé
et un compte rattaché à un autre projet.

Ce qui a tenu. Aucune route non publique ne répond sans session. Les cookies forgés (vide,
aléatoire, injection SQL, très long) sont refusés. Les injections SQL par le tri, les
filtres d'attribut, la recherche et l'historique sont rejetées, et la base reste intacte.
Un contributeur ne touche pas aux composants d'un autre bloc, même en passant par le
reclassement, la création ou les affectations. Un contributeur « achats » ne valide pas un
fournisseur, un contributeur « ensembles » ne fixe pas de budget. Le dernier
administrateur ne peut pas se rétrograder. Un administrateur ne gère pas les comptes d'un
autre projet. Un lien d'invitation ne sert qu'une fois. Une écriture venue d'une autre
origine est refusée. Les tentatives de traversée de répertoire sur les fichiers statiques
échouent. Le temps de réponse d'une connexion ne dit pas si le compte existe.

Une faille critique a été trouvée et corrigée. Toutes les routes s'exécutent dans un pool
de quarante fils, et chaque connexion y calcule un scrypt volontairement lent. Le compteur
d'échecs n'étant incrémenté qu'après ce calcul, une rafale de connexions, même sans compte,
passait le contrôle, occupait tous les fils et gelait le reste de l'application. Avec 240
connexions simultanées, une simple requête attendait près de cinquante secondes, et l'outil
restait inutilisable trois minutes. N'importe qui pouvant joindre le serveur pouvait donc
le rendre indisponible pour toute l'équipe. Désormais, au-delà de six connexions ou
invitations traitées en même temps, la requête suivante est refusée aussitôt (503), sans
occuper de fil. Refait après correctif, le même essai laisse l'outil répondre en une
seconde.

Un assistant IA se branche par le protocole MCP sur un projet dont l'administrateur a ouvert
l'accès (fermé par défaut). Le jeton est lié à un compte et à un projet, sa seule empreinte
SHA-256 est gardée, il n'est montré qu'à sa création et se révoque à tout moment ; fermer
l'accès au projet révoque tous les jetons. Il n'est lu que par `/api/mcp`, pas par les autres
routes. Les outils appellent les routes existantes dans le processus, avec l'identité du
compte posée dans la portée ASGI (clé `nomentrace.mcp`, qu'aucune requête du réseau ne peut
remplir) : les droits de la table `REGLES` s'appliquent comme pour une session. Une liste
blanche de routes (`mcp_outils.ROUTES`), vérifiée par `verifier_acces`, borne ce qu'un
assistant atteint : aucune suppression, aucune route d'administrateur, pas de budget
d'ensemble. Le journal signe ses écritures « Nom (IA) ». Le contrôle d'origine, qui protège le
cookie de session, est levé pour `/api/mcp` seulement quand la requête n'a pas d'en-tête
`Origin` (un client hors navigateur, authentifié par son jeton) ; une origine présente reste
contrôlée. En mode local, aucun jeton n'est demandé, mais l'ouverture du projet reste exigée.

## Points restants

Un jeton d'assistant IA expire un an au plus après sa création, 90 jours par défaut. Ceux créés
avant cette règle n'ont pas de date : ils vivent jusqu'à leur révocation, et l'onglet Assistant
IA les signale par « n'expire pas ». La connexion par OAuth, pour claude.ai ou une application, reste à venir. Et une donnée lue par
l'assistant (une désignation, une note) peut contenir une consigne que le modèle suivrait :
les droits du compte et la liste blanche limitent les dégâts, sans supprimer ce risque.

Le verrouillage d'un compte pouvait servir à nuire : cinq mauvais mots de passe, tapés par
n'importe qui, bloquaient le titulaire lui-même. Il est corrigé depuis l'audit. Les cinq
échecs sont comptés par couple compte et adresse IP, si bien qu'un tiers ne bloque que sa
propre adresse ; une limite de cinquante échecs par compte, toutes adresses confondues,
arrête une attaque répartie. Reste un cas : un tiers qui partage l'adresse du titulaire,
comme deux collègues derrière le réseau de la même structure, peut encore le bloquer quinze minutes.

Sous Windows, un fichier statique se lit aussi sous un nom détourné (`/js/api.js::$DATA`,
flux de données NTFS). Seuls des fichiers déjà publics sont concernés et le phénomène
n'existe pas sous Linux, où tournera le serveur.

Caddy, tel qu'il est distribué, ne sait pas limiter le débit des requêtes : il faudrait
une version recompilée avec un module tiers. La connexion n'a donc pas de limite de débit
au niveau du proxy. Elle reste protégée par l'application : six traitements simultanés au
plus, verrouillages par compte et par adresse.

Une sauvegarde nocturne qui échoue, ou une adresse d'envoi qui va expirer, s'affiche sur l'accueil
de l'administrateur du serveur. Aucun courriel ne part : qui n'ouvre pas l'accueil n'en sait rien.

## L'hébergement

Le dossier `deploiement/` sert l'outil derrière Caddy, qui chiffre les échanges en HTTPS
avec un certificat Let's Encrypt et redirige http vers https. Nomentrace n'écoute que sur
`127.0.0.1` ; seul Caddy est exposé, et le pare-feu de la machine n'ouvre que les ports 22,
80 et 443. SSH n'accepte que les clés.

L'adresse IP d'un visiteur, dont dépendent la limite par adresse et l'adresse enregistrée
dans les sessions, est lue dans l'en-tête `X-Forwarded-For`. En mode connecté, Uvicorn ne
croit cet en-tête, et `X-Forwarded-Proto`, que s'ils viennent de `127.0.0.1`, donc de
Caddy, qui remplace celui qu'envoie le visiteur par sa vraie adresse. En mode local, ces
en-têtes sont ignorés. La limite par adresse reste secondaire : derrière le réseau d'une
structure, école ou entreprise, tout le monde sort par la même adresse.

Le contrôle d'origine compare désormais le schéma en plus de l'hôte et du port : une page
servie en `http` ne peut pas écrire sur l'instance servie en `https`. Uvicorn refuse
aussitôt (503) les connexions au-delà de `NOMENTRACE_CONCURRENCE`, cent par défaut, et
Caddy les requêtes de plus de 100 Mo (413), sans rien transmettre. L'application refuse de
même, dès l'en-tête, un envoi au-delà de `NOMENTRACE_ENVOI_MAX_MO`, et coupe à ce plafond un
corps envoyé sans longueur annoncée.

Le service tourne sous un utilisateur système sans shell et, par les protections de
systemd, ne peut écrire que dans ses données ; le code appartient à root. Chaque nuit,
l'archive complète, base des comptes comprise, est chiffrée par `age` pour une clé publique
avant de quitter la machine ; la clé privée n'est jamais sur le serveur. L'adresse d'envoi
vers le bucket ne permet que d'écrire, et une règle de conservation interdit d'écraser ou
de supprimer une sauvegarde pendant trente jours : un intrus sur la machine ne peut ni lire
ni détruire les sauvegardes déjà envoyées.

Une mise à jour ratée revient d'elle-même à la version précédente, bases comprises. Une
version antérieure refuse de démarrer sur une base migrée par une version plus récente.

Ubuntu installe seul ses correctifs de sécurité, mais un nouveau noyau n'est actif qu'après
un redémarrage, et deux paquets viennent d'autres dépôts que le système ne met pas à jour
seul : Python 3.14 (dépôt deadsnakes) et Caddy (dépôt de Caddy). Ils se mettent à jour à la
main, comme le décrit le guide de déploiement. Les bibliothèques Python sont figées dans
`requirements.txt` et se vérifient contre la base de failles OSV avant chaque version.

Le logo de la structure, seule image que l'outil décode, ne passe que par les décodeurs
PNG et JPEG de Pillow : les autres formats, d'où viennent la plupart de ses failles, ne
sont pas atteignables par un envoi.

## Signaler une faille

Le dépôt est public : une faille se signale par un message privé à son propriétaire plutôt
que par un ticket, le temps de la corriger.
