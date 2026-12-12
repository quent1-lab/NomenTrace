# Nomentrace

Nomentrace suit la nomenclature d'un projet technique, de la première ligne de la liste de pièces jusqu'au montage. Chaque composant garde son identifiant, et tout ce qui lui arrive (devis, commande, réception, ensemble où il est monté) reste rattaché à lui.

*A self-hosted web app to track a hardware project's bill of materials, purchasing and
assembly. The interface and documentation are in French.*

![Le tableau de bord d'un projet](docs/images/tableau-de-bord.png)

## Pour qui

Pour les équipes qui montent un projet technique avec un budget et des fournisseurs : une école, un club, une association, un laboratoire, une petite entreprise. Un tableur suffit au début ; l'outil sert quand la liste de pièces grossit, que plusieurs personnes y touchent et qu'il faut savoir à tout moment ce qui est commandé, reçu et monté.

L'outil est générique. Le nom du projet, le préfixe des identifiants (`ROB-ALI-003`, par exemple), le budget, le vocabulaire et les fournisseurs sont des données saisies dans l'écran Paramètres. Un dépôt cloné démarre sur une base vide.

## Ce que fait l'outil

La nomenclature se tient dans un tableau filtrable, modifiable sur place, exportable en Excel, avec des caractéristiques libres (tension, matériau…). Chaque composant appartient à un bloc, qui porte un budget, et peut être affecté à plusieurs ensembles physiques rangés en arbre.

![La liste des composants](docs/images/composants.png)

La liste des composants, avec son avancement d'achat.

Côté achats, l'outil prépare les demandes de devis par fournisseur à partir de ce qu'il reste à commander, suit les devis et les commandes, enregistre les réceptions partielles ou complètes, et permet de rendre des pièces au fournisseur. Une pièce vendue par lot s'achète en lots entiers et se compte en pièces partout ailleurs.

![Une commande et ses lignes](docs/images/commande.png)

Une commande : lignes, frais, documents, réception.

Les pièces reçues entrent au stock, puis se montent dans les ensembles.

![La page de montage d'un ensemble](docs/images/montage.png)

La page de montage d'un ensemble : ce qui est monté, ce qui reste.

Un planning en diagramme de Gantt relie les tâches aux pièces attendues et aux réceptions prévues.

![Le planning](docs/images/planning.png)

Le planning du projet.

L'interface se consulte aussi au téléphone, à l'atelier.

<img src="docs/images/telephone.png" alt="L'interface sur un téléphone" width="260">

Pour travailler avec une équipe qui n'ouvre pas l'outil, Nomentrace génère des modèles Excel, puis présente chaque différence du fichier rempli pour qu'on l'accepte ou la refuse. L'historique de toutes les modifications se consulte par composant ou pour tout le projet. La base est sauvegardée automatiquement, et un fichier joint n'est jamais effacé : il passe par une corbeille. Un assistant IA compatible MCP peut lire le projet et y écrire avec les droits d'un compte.

## Démarrer

Il faut Python 3.14 et un navigateur récent ; aucun accès Internet n'est nécessaire.

```
git clone https://github.com/quent1-lab/NomenTrace.git nomentrace
cd nomentrace
```

Sous Windows, double-cliquer sur `lancer.bat` : le script prépare l'environnement au
premier lancement, démarre le serveur en mode local (sans connexion, sur ce poste seul) et
ouvre <http://127.0.0.1:8000>. Sous Linux ou macOS :

```
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
NOMENTRACE_MODE_LOCAL=1 .venv/bin/python -m backend
```

Dans l'outil, commencer par Paramètres › Projet (nom, préfixe des identifiants, budget),
puis Paramètres › Blocs. On peut ensuite saisir les composants. Le parcours complet est décrit
dans [docs/PRISE_EN_MAIN.md](docs/PRISE_EN_MAIN.md).

Pour partager l'outil avec une équipe, on le lance sans mode local : chacun entre alors
avec un compte, créé par un administrateur, et un rôle (lecteur, contributeur de certains
blocs, administrateur). Exposé au-delà du poste, l'outil doit être servi en HTTPS :
[deploiement/README.md](deploiement/README.md) explique pas à pas comment l'installer sur un
serveur, avec sauvegardes chiffrées et mises à jour.

## Documentation

| Document | Pour qui, pour quoi |
|---|---|
| [docs/PRISE_EN_MAIN.md](docs/PRISE_EN_MAIN.md) | Le manuel par parcours : notions, installation, monter le projet, acheter, monter, suivre, travailler en équipe, limites |
| [docs/UTILISATION.md](docs/UTILISATION.md) | Le guide d'utilisation, écran par écran |
| [deploiement/README.md](deploiement/README.md) | L'hébergement sur un serveur : installation, HTTPS, sauvegarde nocturne, restauration, mises à jour |
| [docs/EXPLOITATION.md](docs/EXPLOITATION.md) | Installation, emplacement des données, export Excel, sauvegardes et restauration, mises à jour, problèmes courants |
| [docs/MODELE.md](docs/MODELE.md) | Le modèle de données, les vues, les valeurs autorisées et toutes les formules de calcul |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Comment le code est construit, et comment y ajouter une fonctionnalité |
| [docs/API.md](docs/API.md) | Les routes de l'API JSON |
| [docs/CONTRIBUER.md](docs/CONTRIBUER.md) | Les règles de code, de tests et de documentation |
| [docs/SECURITE.md](docs/SECURITE.md) | Les protections, l'audit de sécurité et les points qui restent à régler |
| [docs/FEUILLE_DE_ROUTE.md](docs/FEUILLE_DE_ROUTE.md) | Ce qui est fait et ce qui est prévu |

## Licence

Nomentrace est un logiciel libre, distribué sous la licence
[GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only).
Copyright © 2026 Quentin Cunha. Le lien « Code source » en bas du menu de l'application
renvoie à ce dépôt ; une version modifiée et hébergée doit pointer vers son propre code.

Vous pouvez utiliser, étudier, modifier et redistribuer Nomentrace, y compris dans un cadre
commercial. Si vous distribuez une version modifiée, ou si vous la mettez à disposition
d'autres personnes à travers un réseau (hébergée sur un serveur, par exemple), vous devez
en fournir le code source complet à ses utilisateurs, sous la même licence. Le texte de la
licence fait foi.

Les données que vous saisissez dans l'outil (base, exports, documents) vous appartiennent :
la licence porte sur le code, pas sur elles. Les bibliothèques utilisées (FastAPI,
Uvicorn, Pydantic, openpyxl, fpdf2) gardent leurs propres licences, compatibles.
