# Modèle de données de Nomentrace

Ce document décrit la base SQLite d'un projet (`data/projets/<code>/nomentrace.db`) : les
tables, les vues de calcul
et les définitions des indicateurs. Le schéma est construit par les migrations numérotées
de `backend/migrations/` ; la table `schema_version` retient la dernière appliquée.
L'usage des écrans est décrit dans [UTILISATION.md](UTILISATION.md), l'organisation du
code dans [ARCHITECTURE.md](ARCHITECTURE.md).

## Bloc et ensemble : deux découpages différents

Un composant est rangé de deux façons indépendantes.

- **Bloc** : le découpage de suivi du projet (par fonction, par métier, par lot, selon le
  projet). Un seul bloc par composant, choisi à la création et figé dans l'identifiant (`ROB-ALI-003` appartient au bloc `ALI`). Le
  bloc porte un budget cible et sert au suivi budgétaire.
- **Ensemble** : où le composant est monté physiquement. Un composant peut entrer dans
  plusieurs ensembles, ou dans aucun ; le lien, appelé **affectation**, porte une
  quantité.

Exemple : un robot avec un bloc `ALI` (alimentation) et deux ensembles physiques,
« Châssis avant » et « Châssis arrière ».

| Composant | Bloc | Besoin | Affectations |
|---|---|---|---|
| `ROB-ALI-003` Fusible 10 A | ALI | 6 | Châssis avant : 2, Châssis arrière : 4 |
| `ROB-ALI-007` Convertisseur 24→12 V | ALI | 1 | Châssis arrière : 1 |
| `ROB-ALI-009` Batterie de rechange | ALI | 1 | aucune (rangée en stock) |

Le bloc ALI totalise les trois composants et leur coût. Chaque ensemble ne voit que ce
qui y est affecté. L'écart d'affectation du fusible est 6 − (2 + 4) = 0. La batterie sans
affectation n'est pas une anomalie : c'est un état normal.

## Tables

| Table | Rôle | Clé |
|---|---|---|
| `parametre` | Réglages de l'instance : `nom_projet`, `prefixe_id`, `budget_ht`, `taux_tva_defaut`, `champs_obligatoires` (champs de base séparés par des virgules), `champs_obligatoires_portee` (`achat` ou `tous`), `taille_max_document_mo` (taille maximale d'un document joint en Mo, 20 si absent), stockés en texte. La structure qui achète (migration 040) s'y range sous `etablissement_nom` (clé d'origine, gardée), `adresse_livraison`, `adresse_facturation`, `contact_achats_nom`, `contact_achats_mail`, `contact_achats_tel`, `siret`, `numero_tva` et `mentions_facture`, reprises dans l'en-tête des demandes de devis. `suivi_service_achats` (`1` activé, `0` désactivé) dit si le suivi d'un service achats est offert : clé absente, il vaut activé (bases antérieures à la migration 040, qui n'écrit aucune valeur) ; un projet créé ensuite l'écrit à `0`. | `cle` |
| `valeur_liste` | Listes paramétrables : `mode_appro`, `statut_appro`, `statut_choix`, `criticite`, `type_mouvement`, `type_frais`. `systeme = 1` : valeur utilisée par les calculs, ni supprimable ni désactivable. `sens` : sens imposé d'un type de mouvement (`Entree`, `Sortie` ou NULL = libre). | `liste`, `code` |
| `bloc` | Blocs, avec `budget_cible_ht` ; `archive` ferme le bloc aux nouveaux composants. | `code` (2 à 4 lettres) |
| `ensemble` | Ensembles physiques, avec `statut_montage` ; `parent_code` désigne l'ensemble parent (un seul, ou aucun pour un ensemble de premier niveau) ; `budget_cible_ht` et `budget_verrouille` pour le budget d'ensemble. | `code` |
| `fournisseur` | Fournisseurs : catégorie, contact pour les devis, numéro de compte client, site, délai, `statut` (`Valide` ou `A valider` : trouvé par l'équipe, à compléter et valider). Le renommage se propage (`ON UPDATE CASCADE`). | `nom` |
| `composant` | Le cœur : quantités, taille du lot (`qte_par_lot`), prix relevé (celui du lot), statuts ; `emplacement` (migration 045) dit où sont rangées les pièces ; `remplace_par` désigne le remplaçant d'un composant reclassé. | `id` (`PREFIXE-BLOC-NNN`) |
| `attribut` | Caractéristiques paramétrables des composants (tension, matériau…) : `libelle`, `type` (`texte`, `nombre`, `liste`, `booleen`), `unite`, `ordre`, `actif`, `obligatoire`. Code dérivé du libellé et type figés à la création. | `code` |
| `attribut_valeur` | Valeurs possibles d'un attribut de type liste ; renommer ne change que le libellé. | `attribut_code`, `code` |
| `composant_attribut` | Valeur d'un attribut pour un composant : `valeur_nombre` pour le type nombre, `valeur_texte` sinon (texte, code de liste, `1`/`0` pour un booléen). Une seule valeur par couple. `sans_objet` (migration 046) vaut 1 quand l'attribut ne concerne pas le composant : la ligne ne porte alors aucune valeur, et la contrainte de la table interdit une ligne qui porte à la fois une valeur et `sans_objet`. Les déclencheurs de typage ignorent une ligne sans objet. | `composant_id`, `attribut_code` |
| `affectation` | Composant × ensemble, avec la quantité. | `id` ; unique (`ensemble_code`, `composant_id`) |
| `commande` | Devis et commandes, avec `taux_tva`. `port_ht` est obsolète et vaut toujours 0 : le port est devenu un frais (migration 018). | `numero` (`CMD-NNN`) |
| `commande` (suivi) | Champs appris du suivi du service achats ou saisis (`montant_commande_ht`) : `date_transmission_suivi`, `montant_commande_ht` (montant réel, frais compris), `date_commande_confirmee`, `livraison_confirmee`, `date_reception_annoncee`, `commentaire_suivi`. | |
| `frais_commande` | Frais d'une commande : `type_frais` (liste paramétrable), `montant_ht`, `commentaire`. | `id` |
| `ligne_commande` | Lignes d'une commande : quantités commandée et reçue en lots, `pu_ht_devis` (prix d'un lot), `qte_par_lot` figée à la création de la ligne, sauf sur un devis encore « à demander », qui suit le lot du composant à pièces égales. | `id` |
| `mouvement_stock` | Entrées et sorties de stock, montages (avec `ensemble_code`). | `id` |
| `visa` | Visa d'un composant par un responsable : `vise_par` (nom affiché), `vise_le`, `modifie_le_vise` (date de modification du composant quand le visa a été posé). Le visa vaut tant que `modifie_le_vise` égale `composant.modifie_le` ; un composant sans visa valable est « à voir ». | `composant_id` |
| `logo` | Logo de la structure repris dans les demandes de devis : une ligne au plus (`id = 1`), `type_mime` (`image/png` ou `image/jpeg`), `contenu` (l'image, gardée en base pour partir avec les sauvegardes), `largeur` et `hauteur` en pixels. | `id` |
| `document` | Fichiers joints (devis, factures…) rangés dans `echange/documents/`, rattachés à une commande et/ou un composant. | `id` |
| `import_lot`, `import_ligne` | Dépôts de fichiers d'équipe et leurs lignes analysées, en attente ou appliquées ; `import_lot.utilisateur` nomme qui a déposé le fichier dans l'outil. | `id` |
| `journal` | Historique de toutes les modifications : table, clé, champ, ancienne et nouvelle valeur, origine (`interface` ou `import`), lot d'import éventuel, `utilisateur` (nom affiché de l'auteur au moment de l'écriture, `local` en mode local, vide avant la migration 015). | `id` |
| `membre` | Personne du planning (migration 036) : `nom`, `compte_id` (compte de la base commune, sans clé étrangère puisque les bases sont distinctes, ou vide pour une personne sans compte). Les comptes du projet y entrent seuls à l'ouverture du planning. | `id` (`MEM-001`) |
| `pole` | Pôle du planning : `nom`, `code_bloc` (bloc repris, facultatif), `ordre`. | `id` (`POL-001`) |
| `lot_planning` | Lot d'un pôle : `pole_id`, `nom`, `ordre`. | `id` (`LOT-001`) |
| `tache` | Tâche d'un lot, ou sous-tâche quand `parent_id` cite une tâche de premier niveau (un seul niveau, garanti par des déclencheurs) : `debut`, `fin`, `avancement` (0 à 100), `responsable_id`, `ordre`. | `id` (`TAC-0001`) |
| `tache_intervenant` | Intervenants d'une tâche, parmi les membres. | `tache_id`, `membre_id` |
| `tache_dependance` | « Commence après » : la tâche ne commence qu'une fois la précédente finie. Le service refuse les cycles ; un déclencheur refuse un lien entre une tâche et sa propre sous-tâche. | `tache_id`, `precedente_id` |
| `tache_piece` | Pièces attendues par une tâche : un composant (`composant_id`) ou un ensemble (`ensemble_code`), l'un ou l'autre. | `id` |
| `periode` | Période nommée du projet, qui sert de zoom au planning : `nom`, `debut`, `fin`. | `id` (`PER-01`) |
| `pause` | Jours sans travail posés par le dossier (migration 050) : `nom`, `debut`, `fin` (dernier jour, inclus), `dossier`. Saisie dans la référence du dossier et recopiée dans ses projets ; un projet n'en crée pas. | `id` (`PAU-<dossier>-01`) |
| `jalon` | Date repère du projet (`nom`, `date`), rattachée ou non à un pôle : c'est un jalon du projet, pas seulement du planning. Depuis la migration 042 il peut porter un instantané : `instantane` (0 ou 1, demandé), `instantane_le` (horodatage réel de la prise, vide tant qu'elle est seulement prévue), `instantane_schema` (version du schéma de la copie) et `instantane_synthese` (chiffres du jour de la prise, en JSON, pleine précision). Depuis la migration 043, `instantane_premier_le` garde l'horodatage de la toute première prise quand l'instantané a été refait, et reste vide sinon. Les deux tables `periode` et `jalon` portent depuis la migration 048 une colonne `dossier` (code du dossier d'origine, vide pour un élément du projet) : les éléments posés par le dossier y sont recopiés sous les codes `D-PER-01` et `D-JAL-001`. | `id` (`JAL-001`) |
| `date_reference` | Une seule ligne (migration 041) : `jour`, vide dans la base d'un projet. Un instantané de jalon y inscrit sa date de prise, à laquelle ses calculs datés sont évalués. | `id` (1) |

Composants, blocs, ensembles, commandes et fournisseurs portent une colonne `archive` qui
les retire des listes et des calculs ; l'historique reste. Un bloc archivé n'accepte plus
de nouveau composant. Les membres, pôles, lots, tâches, périodes et jalons du planning
s'archivent aussi, et rien ne s'y supprime : un pôle ou un lot ne s'archive que vide, une
tâche archivée sort du planning et des calculs, et un lot ou une tâche ne se désarchive que
si son pôle, ou sa tâche mère, est actif. Dans la base commune, `projet.archive = 1` marque un projet retiré
qui portait des traces : il n'est plus servi ni affiché, sa base reste intacte.

La suppression physique est réservée à ce qui n'a laissé aucune trace (écran Nettoyage) :

| Élément | Supprimable si | Part avec lui |
|---|---|---|
| Composant | aucune ligne de commande, aucun mouvement de stock, aucun document, aucun reclassement | ses affectations et ses liens avec les tâches du planning (les tâches concernées figurent au résumé du journal, sous `taches_planning`) |
| Commande | aucune ligne reçue, aucun mouvement de stock lié | ses lignes et ses documents ; leurs fichiers vont à la corbeille (`echange/documents/_corbeille/`) |
| Fournisseur | cité par aucun composant ni aucune commande, archivés compris | — |
| Bloc | aucun composant, archivés compris, et cité par aucun pôle du planning | — |
| Ensemble | aucune affectation, aucun mouvement de montage, aucun sous-ensemble, et cité par aucune tâche du planning | — |

Chaque suppression prend d'abord une sauvegarde de la base et laisse une ligne de journal
(champ `suppression`, ancienne valeur = résumé JSON de la ligne supprimée). Vider le
journal (après sauvegarde) le laisse avec une seule ligne, qui trace la purge.

**Reclassement.** Le bloc est figé dans l'identifiant : reclasser un composant dans un
autre bloc crée un nouveau composant (nouvel identifiant, mêmes données). L'ancien est
archivé et sa colonne `remplace_par` désigne le nouveau. Ses affectations et ses documents
propres (fiche technique, plan, photo) passent au nouveau, le fichier restant où il est ;
ses commandes et son stock lui restent. La migration 016 a rattaché de même les documents
des composants reclassés auparavant.

Des déclencheurs refusent, sur `composant` et `mouvement_stock`, une valeur absente de
`valeur_liste`. Les listes figées (statuts de commande, de ligne, de montage, base de
prix HT/TTC, sens) sont des contraintes `CHECK`.

## Vues

Les calculs métier vivent dans des vues, en pleine précision : **aucune vue n'arrondit**.
L'arrondi à deux décimales se fait une seule fois, dans la réponse de l'API ou dans
l'export. Seul le prix d'un lot (`prix_lot_ht`, `pu_ht_devis`) sort de l'API à six décimales :
repris dans une ligne de commande, il se multiplie par le nombre de lots.

Aucune vue ne lit non plus la date du jour directement : celles qui comparent une date à aujourd'hui (`en_retard` de `v_commande`, `nb_commandes_retard` de `v_pilotage`, `a_receptionner` de `v_reception_attendue`) lisent `v_aujourdhui` (migration 041), qui vaut `date_reference.jour` s'il est renseigné, la date du jour sinon. Les services qui datent un calcul (tableau de bord, planning) partent de la même date.

| Vue | Contenu |
|---|---|
| `v_aujourdhui` | Une ligne, `jour` : la date de référence des calculs datés. |
| `v_composant` | Chaque composant non archivé avec ses quantités calculées, prix HT/TTC, totaux, avancement et statut d'appro calculé (`statut_appro`, avec la saisie dans `statut_appro_saisi` ; migration 037), puis l'estimation finale (`engage_ht`, `recu_ht`, `reste_a_commander_ht`, `estimation_finale_ht`, `sans_prix_a_commander` ; migration 038). |
| `v_ligne_engagee` | Lignes non annulées des commandes engagées. |
| `v_bloc` | Par bloc : nombre de composants, à chiffrer, coût HT/TTC, engagé, écart au budget cible, avancement, et l'estimation finale (`engage_ht`, `reste_a_commander_ht`, `estimation_finale_ht`, `marge_prevue_ht`, `nb_sans_prix_a_commander` ; migration 038). |
| `v_ensemble` | Par ensemble : composants distincts, pièces, coût, avancement d'appro et de montage, sur ses affectations seules (indicateurs « propres »). |
| `v_ensemble_descendant` | Chaque ensemble face à lui-même et à tous ses descendants non archivés (requête récursive). |
| `v_ensemble_cumul` | Mêmes indicateurs que `v_ensemble`, « cumulés » : l'ensemble et tous ses descendants, plus le nombre de sous-ensembles. |
| `v_ensemble_bloc_cumul` | Répartition par bloc d'un ensemble et de ses descendants. |
| `v_ensemble_composant` | Chaque affectation avec coût matière de ligne, prix moyen prévu d'une pièce (`pu_achat_prevu_ht`, migration 044), part à dépenser, quantité montée, reste à monter. |
| `v_ensemble_bloc` | Répartition de chaque ensemble par bloc. |
| `v_incoherence` | Signalements : sur-affectation, affecté non commandé, monté au-delà de l'affectation, monté sans affectation. |
| `v_commande` | Commandes avec montant des articles, totaux HT/TTC, indicateurs `engagee` et `en_retard`. |
| `v_reception_attendue` | Par commande de type Commande (migration 033) : `nb_lignes_a_recevoir` (lignes non annulées dont la quantité reçue est inférieure à la quantité commandée) et `a_receptionner`, à 1 quand il reste de telles lignes et que la livraison est acquise : statut Livré, ou statut Commandé ou Livré partiel avec `date_reception_annoncee` atteinte (date posée par le suivi du service achats). Une commande qui attend seulement son colis n'est pas à réceptionner. |
| `v_stock` | Composants dont le stock n'est pas nul, avec leur valeur et leur emplacement (`composant.emplacement`, depuis la migration 045). Un composant à stock nul qui a un emplacement reste listé : le comptage de son emplacement le propose. |
| `v_repartition_liste` | Nombre de composants et coût par valeur de liste. |
| `v_pilotage` | Une ligne : tous les indicateurs du projet, lus par le tableau de bord, dont l'estimation finale et la marge prévue (migration 038). |
| `v_attribut_composant` | Chaque composant non archivé face à chaque attribut, avec sa valeur, `sans_objet` (0 ou 1, migration 046), ou rien : base de la répartition des valeurs (route `/api/attributs/{code}/repartition` et outils MCP ; plus d'écran dédié). Un composant sans ligne est « à remplir », un composant sans objet n'est ni à remplir ni compté dans les sommes. |
| `v_ensemble_attribut` | Migration 047 : pour chaque ensemble et chaque attribut de type nombre, la somme cumulée sur l'ensemble et ses descendants non archivés (`v_ensemble_descendant`), `nb_pieces_sans_valeur`, `nb_pieces_sans_objet` et `nb_pieces`. |
| `v_attribut_projet` | Migration 047 : pour chaque attribut de type nombre, la somme sur le besoin du projet, la part hors ensemble et les pièces sans valeur, pour le projet et pour la part hors ensemble. |
| `v_qualite_composant` | Chaque composant, archivés compris : contrôles de qualité (désignation trop courte, fonction vide, achat sans prix ou sans fournisseur, besoin nul, lien invalide, valeur de liste désactivée, fournisseur archivé) et traces qui interdisent sa suppression. Les doublons probables sont repérés à part, par le moteur de l'import. |
| `v_pause_reunie` | Migration 050 : pauses actives, celles qui se chevauchent ou se touchent réunies en une, avec leur longueur et `indice`, première date enregistrée qu'elles repoussent (numéro de jour julien). |
| `v_tache_feuille` | Feuilles du planning (migration 036, refaite en 050 et 051) : tâches non archivées sans sous-tâche non archivée, c'est-à-dire une tâche seule ou une sous-tâche. `debut` et `fin` sont les dates réelles, pauses comprises ; `duree` est la durée prévue en jours, bornes comprises et pauses exclues, avec `duree_faite`. |
| `v_tache` | Chaque tâche non archivée avec ses dates et son avancement : les siens si c'est une feuille, ceux de ses sous-tâches sinon (`a_sous_taches`). Les valeurs saisies restent lisibles (`debut_saisi`, `fin_saisie`, `avancement_saisi`) mais ne comptent plus pour une tâche à sous-tâches. |
| `v_lot_planning`, `v_pole`, `v_planning` | Début, fin, durée et avancement d'un lot, d'un pôle et de tout le projet, sur les feuilles des lots et des pôles non archivés. |

## Valeurs autorisées

Deux sortes de listes.

**Listes figées**, qui pilotent le fonctionnement de l'outil (contraintes CHECK) :

```
base_prix_releve  HT | TTC
commande.type     Devis | Commande
commande.statut   A demander | Devis demande | Devis recu | Devis valide | Commande |
                  Livre partiel | Livre | Refuse
statut_ligne      A commander | Commandee | Recue partiel | Recue | Annulee
sens              Entree | Sortie
statut_montage    Non commence | En cours | Monte | Valide
```

**Listes paramétrables**, propres au projet suivi, dans la table `valeur_liste` et gérées
depuis l'écran Paramètres : `mode_appro`, `statut_appro`, `statut_choix`, `criticite`,
`type_mouvement` (avec son sens imposé, ou libre), `type_frais`. Des déclencheurs refusent une valeur
absente de la liste ; l'API refuse en plus une valeur désactivée pour une nouvelle saisie.
Le code stocké ne change jamais : renommer une valeur ne modifie que son libellé.

Valeurs **système**, dont dépendent les calculs et les vues : ni supprimables ni
désactivables, code figé.

```
mode_appro        Achat
statut_appro      Non lance (défaut, = automatique) | Devis demande | Devis recu |
                  A commander | Commande | Recu partiel | Recu | Couvert stock
                  (calculés par v_composant depuis la migration 037 ; toute autre valeur
                  est un choix manuel qui prime)
criticite         Bloquant
type_mouvement    Reception achat (Entree) | Sortie montage (Sortie) |
                  Retour montage (Entree) | Inventaire (sens libre) |
                  Stock initial (Entree) | Retour fournisseur (Sortie)
```

Le mouvement « Stock initial » (migration 031) n'est jamais saisi à la main : la base le tient
depuis `composant.qte_disponible`, par des déclencheurs, quel que soit le chemin d'écriture
(fiche, import, reclassement, assistant). Il y a au plus un mouvement de ce type par composant.
Il est créé quand la quantité déjà disponible devient positive, sa quantité suit celle du
composant quand elle change, il est retiré quand elle revient à 0, et il part avec le
composant quand celui-ci est supprimé. La migration reprend l'existant : chaque composant,
archivé compris, dont la quantité déjà disponible est positive reçoit son mouvement, daté du
jour de la migration. Ce mouvement ne compte pas parmi les traces qui interdisent la
suppression d'un composant (`nb_mouvements` de `v_qualite_composant` l'exclut). Le calcul de
`qte_a_acheter` ne change pas : la quantité déjà disponible reste retranchée du besoin.

Un stock ne devient jamais négatif (migration 032). Le serveur refuse en 400 toute sortie
au-delà du stock du composant (`mouvements.insert_mouvement`), et la baisse de la quantité
déjà disponible qui le ferait passer sous zéro (`composants.check_disponible`). En dernier
recours, trois déclencheurs de `mouvement_stock` refusent l'écriture : l'insertion d'une
sortie, la réduction d'une entrée et la suppression d'une entrée, quand la somme des
mouvements du composant deviendrait négative. Une écriture qui fait monter le stock reste
permise, même sur une base ancienne qui porte déjà un stock négatif : c'est elle qui le
corrige.

L'emplacement est une propriété du composant, un seul par composant (migration 045). Avant elle,
il n'existait que sur les mouvements et l'état du stock reprenait celui du dernier mouvement qui
en portait un, ce que le stock initial, qui n'en a jamais, ne pouvait pas fournir. La migration
ajoute la colonne `composant.emplacement` et la remplit avec le dernier emplacement non vide des
mouvements du composant, dans l'ordre de l'ancienne vue (date, puis identifiant). Les règles sont
simples. Seule une entrée de stock qui porte un emplacement met celui du composant à jour (une
réception, une entrée saisie à l'écran Stock) ; une sortie, même saisie avec un emplacement, ne le
déplace pas. La dernière saisie fait foi. À la réception, l'emplacement d'une ligne range le
composant, alors que celui de la livraison entière ne range qu'un composant qui n'en a pas.
« Ranger dans… » change l'emplacement sans écrire de mouvement, et un emplacement vide le retire.
Chaque changement laisse une ligne du journal (champ `emplacement`, ancienne et nouvelle valeur),
d'où l'onglet Mouvements tire la liste des rangements.

Aucune valeur propre à un projet n'est écrite dans le code : le vocabulaire d'une instance
est une donnée, saisie dans l'écran Paramètres.

## Définitions de calcul communes

Quantités et prix d'un composant (`v_composant`). Besoin, stock, affectations et montage
se comptent en pièces. Un composant vendu par lot porte la taille du lot (`qte_par_lot`,
1 pour une vente à l'unité) et son prix relevé est celui du lot ; on achète des lots
entiers, le surplus entre au stock. Une ligne de commande compte des lots, au prix d'un lot,
avec la taille du lot figée à sa création.

```
qte_a_acheter      = MAX(0, qte_besoin + qte_rechange - qte_disponible)      (pièces)
prix_lot_ht        = pu_releve / (1 + taux_tva)   si base_prix_releve = 'TTC'
                     pu_releve                    sinon
pu_ht              = prix_lot_ht / qte_par_lot                              (une pièce)
pu_ttc             = pu_ht * (1 + taux_tva)
nb_lots_a_acheter  = qte_a_acheter / qte_par_lot, arrondi à l'entier supérieur
total_ht           = nb_lots_a_acheter * prix_lot_ht si mode_appro = 'Achat', sinon 0
qte_commandee      = somme des qte_commandee * qte_par_lot des lignes engagées (pièces)
qte_recue          = somme des qte_recue * qte_par_lot des lignes engagées     (pièces)
reste_a_commander_lots = reste_a_commander / qte_par_lot, arrondi au supérieur
stock_actuel       = somme des mouvements (Entree en +, Sortie en -)
qte_affectee       = somme des quantités d'affectation (ensembles non archivés)
ecart_affectation  = qte_besoin - qte_affectee
reste_a_commander  = MAX(0, qte_a_acheter - qte_commandee)
reste_a_recevoir   = MAX(0, qte_commandee - qte_recue)
a_chiffrer         = mode_appro = 'Achat' et pu_releve absent
```

Avancement d'un composant, évalué dans cet ordre :

```
'Hors achat'   si mode_appro <> 'Achat' ou qte_a_acheter = 0
'Recu'         si qte_recue >= qte_a_acheter
'Commande'     si qte_commandee > 0
'A commander'  sinon
```

Statut d'appro d'un composant (migration 037). La colonne `composant.statut_appro` garde la
saisie ; `v_composant` rend dans `statut_appro` le statut affiché, et dans
`statut_appro_saisi` la saisie. Les huit valeurs système de la liste (`Non lance`,
`Devis demande`, `Devis recu`, `A commander`, `Commande`, `Recu partiel`, `Recu`,
`Couvert stock`) sont calculées : saisies, elles valent « automatique » et le serveur les
enregistre comme `Non lance`. Toute autre valeur de la liste (hors périmètre, abandonné, ou
une valeur propre au projet) est un choix manuel. Le statut affiché s'évalue dans cet ordre :

```
la saisie                    si elle n'est pas l'une des huit valeurs calculées
mode_appro                   si mode_appro <> 'Achat'
'Couvert stock'              si qte_a_acheter = 0
'Recu'                       si qte_recue >= qte_a_acheter
'Recu partiel'               si qte_recue > 0
'Commande'                   si qte_commandee > 0
'A commander'                si une commande non archivée au stade 'Devis valide'
                             porte une ligne non annulée du composant
'Devis recu'                 de même au stade 'Devis recu'
'Devis demande'              de même au stade 'Devis demande'
'Non lance'                  sinon
```

Pour les étapes de devis, la plus avancée de toutes les lignes non annulées du composant
compte. Les quantités commandée et reçue sont celles de `v_composant`. L'avancement
ci-dessus ne change pas : il reste calculé à part et ne tient pas compte du statut d'appro.

Commandes :

```
commande engagée   = non archivée, type 'Commande', statut 'Commande', 'Livre partiel'
                     ou 'Livre' ; ses lignes 'Annulee' sont exclues. Un de ces trois
                     statuts fait le type 'Commande', communes comprises
                     (services, migrations 027 et 049)
commande en cours  = non archivée, statut 'Devis demande', 'Devis recu', 'Devis valide',
                     'Commande' ou 'Livre partiel'
commande en retard = non archivée, livraison_annoncee dépassée, pas de date de
                     réception réelle, statut ni 'Livre' ni 'Refuse'
```

Budget et pilotage (`v_pilotage`, `v_bloc`) :

```
cout_ht              = somme des total_ht                  (coût estimé)
montant_engage_ht    = global  : par commande engagée, montant_commande_ht s'il est connu
                       (montant réel, lu dans le suivi du service achats ou saisi à la main), sinon lignes + frais
                       par bloc : lignes engagées seules (les frais ne sont pas ventilés,
                       la somme des blocs peut donc être inférieure au global)
reste_a_engager_ht   = budget_ht - montant_engage_ht       (peut être négatif)
consommation_pct     = cout_ht / budget_ht * 100           (estimé, pas engagé)
ecart_budget_ht      = cout_ht - budget_ht                 (positif = dépassement)
ecart_budget_pct     = ecart_budget_ht / budget_ht * 100
                       (l'interface n'affiche plus cet écart mais la marge prévue sur
                        l'estimation finale, définie plus bas)
bloquant ouvert      = criticite 'Bloquant' et avancement 'A commander' ou 'Commande'
valeur_stock         = somme de MAX(stock_actuel, 0) * pu_ht
avancement_appro_pct = nb 'Recu' / nb dont avancement <> 'Hors achat' * 100
```

Estimation finale (migration 038, vues `v_composant`, `v_bloc` et `v_pilotage`). Le coût de la
nomenclature (`cout_ht`) suppose tout acheté au prix relevé ; l'estimation finale prend le prix
du devis pour ce qui est commandé et le prix relevé pour le reste :

```
engage_ht (composant)   = montant des lignes engagées au prix du devis
                          + pièces commandées sans prix de devis * pu_ht
recu_ht (composant)     = même calcul sur les quantités reçues
reste_a_commander_ht    = nb de lots du reste à commander (arrondi au supérieur) * prix_lot_ht
                          si mode_appro = 'Achat', sinon 0 ; sans prix relevé : 0
estimation_finale_ht    = engage_ht + reste_a_commander_ht
sans_prix_a_commander   = 1 si achat sans pu_releve dont il reste des pièces à commander
                          (nb_sans_prix_a_commander : leur nombre ; ils sont comptés pour 0)
marge_prevue_ht (bloc)  = budget_cible_ht - estimation_finale_ht
global :
engage_sans_devis_ht    = lignes engagées sans prix de devis d'une commande dont le
                          montant réel n'est pas saisi, au prix relevé de la pièce
                          (composants archivés compris)
estimation_finale_ht    = montant_engage_ht + engage_sans_devis_ht + reste_a_commander_ht
marge_prevue_ht         = budget_ht - estimation_finale_ht
marge_prevue_pct        = marge_prevue_ht / budget_ht * 100          (NULL si budget nul)
non_reparti_ht          = montant_engage_ht + engage_sans_devis_ht - somme des engage_ht
                          des composants (frais, écart au montant réel, composants archivés)
nb_commandes_engagees   = commandes engagées ayant au moins une ligne engagée
```

Comme `montant_engage_ht` retient le montant réel quand il existe,
la marge prévue ne peut pas dépasser le reste à engager (`budget_ht - montant_engage_ht`) :
l'ancien écart sur le coût de la nomenclature pouvait la dépasser. Les colonnes `cout_ht`,
`ecart_budget_ht` et `consommation_pct` sont conservées.

Dernier prix d'achat d'un composant (`services/prix_achat.py`, champ `dernier_achat` de la fiche ;
calculé en Python, pleine précision, arrondi à la réponse) : la ligne retenue est la ligne engagée
(`v_ligne_engagee`) du composant la plus récente qui porte un `pu_ht_devis`, par date de commande
décroissante (commande sans date en dernier) puis par ligne décroissante. Rien pour un composant
archivé ou sans telle ligne.

```
pu_piece_ht    = pu_ht_devis de la ligne / qte_par_lot de la ligne
ecart_piece_ht = pu_piece_ht - pu_ht du composant           (NULL sans prix relevé)
releve_propose = pu_piece_ht * qte_par_lot du composant, * (1 + taux_tva) si base_prix_releve = 'TTC'
```

Le prix relevé ne change que par une modification ordinaire confirmée de la fiche.

Coût et dépense d'un ensemble (`v_ensemble_composant`, sommés dans `v_ensemble`,
`v_ensemble_cumul` et les répartitions par bloc) :

```
cout_ligne_ht        = qte_affectee * pu_ht              (coût matière, stock compris)
part_achetee         = 0 si mode_appro <> 'Achat'
                       sinon MAX(0, qte_besoin - qte_disponible) / qte_besoin
                       (besoin nul : 0 s'il y a du stock, 1 sinon)
pu_achat_prevu_ht    = estimation_finale_ht du composant
                       / (qte_commandee + reste_a_commander_lots * qte_par_lot)
                       (pu_ht si ce diviseur est nul)    (prix moyen prévu d'une pièce)
depense_ligne_ht     = qte_affectee * pu_achat_prevu_ht * part_achetee   (NULL sans prix)
                       (0 hors mode Achat ; besoin nul : qte_affectee * pu_achat_prevu_ht
                       s'il n'y a pas de stock)
cout_ht, depense_ht  = sommes des lignes de l'ensemble (propre) ou de sa branche (cumul)
```

Le stock déjà disponible couvre d'abord le besoin, et chaque ensemble en profite au
prorata de ses pièces : un moteur à 20 € HT, besoin 10, 4 disponibles, affecté 6 à A et 4
à B, coûte 120 € et 80 € en matière, et fait dépenser 72 € et 48 €, soit les 120 € achetés.
Depuis la migration 044, la dépense d'une ligne n'est plus valorisée au prix relevé mais au prix moyen
prévu d'une pièce : l'estimation finale du composant, divisée par les pièces achetées prévues
(déjà commandées, plus le reste à commander en lots entiers), c'est-à-dire le prix du devis pour
la part commandée et le prix relevé pour le reste. Tant qu'un achat sans prix relevé reste à
commander, ce prix est inconnu et la ligne reste à chiffrer. Sans commande, ce prix est le prix relevé et la dépense ne change pas.
Le coût matière, lui, reste au prix relevé. Exemple : un composant relevé à 20 € HT, besoin 10,
dont 4 commandés à 26 € : l'estimation finale est 4 * 26 + 6 * 20 = 224 €, soit 22,40 € la pièce ; un
ensemble qui en reçoit 6 dépense 134,40 € et un ensemble qui en reçoit 4 dépense 89,60 €. Le surplus de lot, la surcommande et la
rechange restent au projet : la somme des ensembles retombe sur l'estimation finale moins ces
parts.

La rechange n'est affectée à aucun ensemble : elle reste dans la dépense du projet
(`total_ht`), pas dans celle des ensembles. Il en va de même du surplus d'un lot : des vis vendues par 100 à 12 € HT, besoin 230,
coûtent 36 € au projet (3 lots), et un ensemble qui en reçoit 50 compte 6 € (50 pièces à
0,12 €). La différence entre le projet et la somme de ses ensembles vient de la rechange,
du surplus des lots, de la surcommande et des composants non affectés.

Montage (`v_ensemble_composant`, `v_ensemble`) :

```
qte_montee           = mouvements 'Sortie montage' - 'Retour montage' vers l'ensemble
reste_a_monter       = qte_affectee - qte_montee
nb_pieces_montees    = somme de MIN(MAX(qte_montee, 0), qte_affectee)
```

Toute division par zéro (budget nul, rien à acheter) donne NULL, affiché « — », jamais 0.

Somme d'un attribut de type nombre (`v_ensemble_attribut`, `v_attribut_projet`, migration 047) :

```
par ensemble   = somme de qte_affectee * valeur, sur l'ensemble et tous ses descendants non
                 archivés (v_ensemble_descendant) ; un composant affecté à un parent et à son
                 enfant compte pour chacune de ses affectations
projet         = somme de qte_besoin * valeur, composants non archivés
hors ensemble  = somme de MAX(0, qte_besoin - pièces affectées à un ensemble non archivé) * valeur
pièces sans valeur = pièces dont la valeur manque et qui ne sont pas sans objet
```

Une valeur manquante compte zéro ; ses pièces sont comptées à part. Un attribut sans objet ne
compte nulle part, ni dans la somme ni dans les pièces sans valeur. Un ensemble dont le parent
est archivé reste dans l'arbre, remonté en racine : ses pièces sont donc dans un ensemble. Ces
vues ne font aucun arrondi. Par bloc, la somme est celle du projet restreinte au bloc, sans
vue dédiée.

Unités d'un attribut de type nombre. La valeur est toujours rangée dans l'unité de l'attribut ;
une saisie qui porte son unité est convertie à l'enregistrement, avec 12 chiffres significatifs
pour éviter 85,00000000000001. Les unités se convertissent dans leur famille : mg, g, kg, t ;
mW, W, kW, MW ; mV, V, kV ; µA, mA, A ; mWh, Wh, kWh, MWh ; mAh, Ah. Une unité hors famille ne
s'accepte que telle quelle, et une unité tapée d'une autre famille que celle de l'attribut est
refusée. Changer l'unité d'un attribut convertit les valeurs saisies en les multipliant par le
rapport des deux unités (g en kg : 0,001), avec une ligne de journal par composant ; d'une famille
à une autre, le changement est refusé dès qu'une valeur est saisie et que l'une des deux
unités est connue. L'affichage à l'unité la plus grande (12 000 g affichés 12 kg) ne change
pas la valeur stockée.

## Arborescence et budgets d'ensemble

Un ensemble a au plus un parent. La racine de l'arbre n'est pas stockée : c'est un nœud
virtuel qui porte le nom du projet (`parametre.nom_projet`) et rassemble les ensembles de
premier niveau. La profondeur est libre. Le service refuse un cycle (un ensemble ne peut
pas devenir le descendant de lui-même) et un parent archivé ; un ensemble qui a des
sous-ensembles non archivés ne peut pas être archivé.

Les affectations restent propres à chaque ensemble. Ses indicateurs sont donnés deux
fois : « propres » (`v_ensemble`, ses affectations seules) et « cumulés »
(`v_ensemble_cumul`, lui et tous ses descendants). Dans le cumul, un composant affecté à
plusieurs nœuds de la branche compte une fois parmi les composants distincts, mais toutes
ses pièces et tout son coût comptent.

Le budget d'un ensemble est un découpage du budget du projet parallèle aux budgets de
bloc : les deux découpent le même budget total, l'un par partie physique, l'autre par
fonction. Il est réparti à chaque niveau, en partant de la racine (budget de la racine =
`parametre.budget_ht`) :

```
1. un enfant verrouillé (budget_verrouille = 1) garde son budget_cible_ht ;
2. les composants affectés directement au parent prennent leur coût estimé (cout_ht
   propre), rien de plus ;
3. reste = budget du parent - budgets verrouillés - coût propre, partagé à parts égales
   entre les enfants non verrouillés, qu'ils portent des composants ou non ; sans
   enfant non verrouillé, le reste demeure au parent ;
4. si verrouillés et coût propre dépassent le budget du parent (tolérance 0,01 €), les
   non verrouillés reçoivent 0 et le dépassement est signalé sur le parent.
part propre du budget = coût propre (+ le reste s'il n'y a aucun enfant non verrouillé)
ecart_depense_ht      = dépense cumulée - budget de l'ensemble   (positif = dépassement)
ecart_budget_ht       = coût matière cumulé - budget de l'ensemble
```

La répartition s'appuie sur le coût matière ; l'interface compare le budget d'abord au
montant à dépenser, puis au coût matière.

Sans budget de projet, seuls les ensembles verrouillés ont un budget, et leurs
descendants. Un budget verrouillé exige un montant saisi ; déverrouillé, le montant saisi
est conservé mais ignoré.

**Exception à la règle des vues** : ce budget n'est pas calculé par une vue SQL, parce
qu'une répartition récursive s'y exprime mal. Il est recalculé à chaque
lecture, sans arrondi et sans rien stocker, par `backend/services/ensembles_arbre.py`.

## Base commune

Les comptes et le registre des projets vivent dans une base SQLite séparée
(`data/comptes.db`), avec ses propres migrations dans `backend/migrations_comptes/`. Aucune
clé étrangère ne la relie aux bases des projets : le journal garde le nom de l'auteur tel
qu'il était, en texte. Plusieurs projets partagent ainsi les mêmes comptes, et la
restauration de la base d'un projet ne touche pas aux comptes.

| Table | Rôle | Clé |
|---|---|---|
| `utilisateur` | Identité interne : `identifiant` (adresse mail, jamais utilisée pour écrire), `nom` affiché, unique, `actif`, `derniere_connexion`. | `id` |
| `identite` | Moyens de connexion d'un utilisateur. Seul `mot_de_passe` existe : `secret` est l'empreinte scrypt `scrypt$N$r$p$sel$hash`. Une connexion par un compte externe s'ajoutera ici. | `id` ; unique (`fournisseur`, `sujet`) |
| `acces` | Rôle d'un utilisateur dans un projet (`lecteur`, `contributeur`, `administrateur`). Sans ligne, le projet lui est fermé. | `utilisateur_id`, `projet` |
| `utilisateur_bloc` | Blocs dont un contributeur modifie les composants. | `utilisateur_id`, `projet`, `bloc_code` |
| `utilisateur_permission` | Permissions en plus d'un contributeur : `achats`, `ensembles`, `attributs`, `planning` (migration 013 de la base commune). | `utilisateur_id`, `projet`, `permission` |
| `invitation` | Liens d'invitation : empreinte SHA-256 du jeton, `expire_le` (72 heures), `utilisee_le`. | `id` |
| `session` | Sessions ouvertes : empreinte SHA-256 du jeton du cookie, `expire_le` (14 jours), adresse IP. | `empreinte` |
| `projet` | Registre des projets servis : `code` (minuscules, chiffres et tirets, 40 au plus), `dossier` (vide : hors dossier), `nom_equipe`, `mcp_acces` (`ferme` par défaut, `admin` ou `membres` : qui peut brancher un assistant IA), `cree_le`, `archive`. Chaque projet inscrit a sa base `data/projets/<code>/nomentrace.db` et son dossier `echange/projets/<code>/`. | `code` |
| `jeton_api` | Jeton personnel d'un compte pour un seul projet, pour l'accès d'un assistant IA : `utilisateur_id`, `projet`, `nom` (celui de l'ordinateur, par exemple), `empreinte` SHA-256 du jeton (le jeton en clair n'est jamais gardé), `cree_le`, `dernier_usage`, `revoque_le`, `expire_le` (migration 016 ; vide pour un jeton créé avant elle, qui n'expire pas). Supprimé avec son compte. | `id` |
| `organisme` | Organisme : `code` d'adresse (`/o/<code>/`), `nom`, `saisie_budget`, `fournisseurs_libres` (0 : liste imposée, recopiée entière dans chaque projet ; 1 : chaque projet tient sa liste, puisée dans la base de l'organisme ; migration comptes 012), `archive`. | `code` |
| `dossier` | Dossier d'un organisme : `code` d'adresse (`/d/<code>/`), `organisme`, `nom`, `nom_projet` (donné aux projets créés dans le dossier ; vide, chaque projet choisit le sien), `partage_composants` (0 ou 1, 0 par défaut : références proposées d'un projet à l'autre à la création d'un composant), `blocs_libres`, `listes_libres`, `attributs_libres`, `etablissement_libres` (la famille « Structure » ; 0 : famille imposée par le dossier, 1 : libre dans chaque projet ; migration comptes 011), `compteur_periode` et `compteur_jalon` (dernier numéro donné à une période `D-PER-n` et à un jalon `D-JAL-n` du dossier, jamais décrémenté ; migration comptes 014), `archive`. | `code` |
| `acces_organisme` | Profil d'un compte dans un organisme : `gestion`, `lecture` ou `achats_stock`. | `utilisateur_id`, `organisme` |
| `acces_dossier` | Rôle d'un compte dans un dossier : `responsable_achats`. | `utilisateur_id`, `dossier` |

Le code d'un projet est celui de son adresse, `/p/<code>/`, et celui que portent `acces`,
`utilisateur_bloc` et `utilisateur_permission`. Il est figé à la création ; le nom du
projet, qui peut changer, reste dans la base du projet. Le projet de l'instance vient de
`NOMENTRACE_PROJET` et est inscrit au premier lancement.

`utilisateur.admin_serveur` désigne l'administrateur du serveur, nommé en ligne de commande.
Le rôle d'un compte dans un projet est le plus fort de son rôle direct (`acces`) et de son
profil dans l'organisme du dossier du projet : `gestion` vaut administrateur, `lecture`
lecteur, `achats_stock` contributeur de tous les blocs avec la permission achats. Blocs et
permissions s'additionnent. L'administrateur du serveur est administrateur partout. Un
projet hors dossier n'hérite d'aucun profil.

`projet.reference` marque le projet de référence d'un dossier, `ref-<dossier>`, créé avec
le dossier : une base au schéma complet, sans composants, absente de l'accueil, qui porte
les réglages communs. Le code d'un dossier compte 30 caractères au plus et le préfixe `ref-`
est réservé.

`projet.organisme` rattache à son organisme la référence `org-<organisme>`, créée avec lui,
qui porte la liste commune des fournisseurs (code d'organisme : 36 caractères au plus,
préfixe `org-` réservé). Dans chaque base, `renommage_fournisseur` journalise, dans une
référence, chaque renommage avec un identifiant aléatoire, et `renommage_applique` garde,
dans un projet, les renommages déjà rejoués chez lui ; la table `fournisseur` d'un projet
rangé est verrouillée par déclencheurs comme les autres réglages imposés.

Dans chaque base de projet, la table `reglages_imposes` (une ligne) porte le verrou des
réglages imposés : `actif` (projet rangé dans un dossier), `propagation` (synchronisation en
cours, posé et retiré dans la même transaction), `dossier`, `nom_impose` (1 quand le dossier donne un nom à ses projets, 0 sinon ; migration 029), `budget_impose` (1 quand le dossier a fixé le budget du projet, 0 quand le projet règle le sien ; migration 030), `empreinte` (empreinte SHA-256
du contenu imposé de la référence appliqué au projet), les drapeaux `blocs_libres`, `listes_libres`, `attributs_libres`, `etablissement_libres` (migration 034) et `fournisseurs_libres` (migration 035), tenus par la synchronisation depuis la base commune, et, dans une référence,
`initialisee`. Des déclencheurs refusent toute écriture d'un réglage imposé quand le verrou
est posé hors synchronisation : blocs (code, nom, ordre, description, archive), valeurs des
listes `mode_appro`, `criticite`, `type_mouvement`, `type_frais`, attributs et leurs
valeurs, paramètres de la structure (dont `suivi_service_achats`), TVA, champs obligatoires, nom du projet (seulement quand `nom_impose` vaut 1), budget (seulement quand `budget_impose` vaut 1),
préfixe, logo. Un déclencheur ne verrouille plus une famille dont le drapeau vaut 1 : pour les
fournisseurs libres, l'insertion et la modification de la fiche restent refusées en base (une
fiche n'entre dans un projet que copiée de la base de l'organisme, par un service qui lève le
verrou), seuls `archive` et la suppression restent au projet. Un projet est à jour quand son
empreinte égale celle de la référence, relue à chaque contrôle ; l'empreinte ne porte que les
familles imposées et les drapeaux, et, pour une liste de fournisseurs libre, pas la base.

Règles de synchronisation d'une famille libre. La synchronisation ne copie ni ne retire rien
d'une famille libre, sauf à l'entrée d'un projet dans le dossier : les lignes absentes du
projet lui sont alors copiées, une fois. Pour les fournisseurs libres, les fiches que le
projet détient sont accordées à la base (colonnes de fiche et statut, `archive` restant au
projet) et les renommages rejoués, sans ajout ni retrait. Le retour d'une famille à
« imposé » passe seulement par la page du dossier ou de l'organisme : une synchronisation à
blanc (transaction annulée) compte les lignes existantes que l'alignement retirerait,
désactiverait ou modifierait, et le retour est refusé (409) si ce compte n'est pas nul, sans
écriture dans aucun projet.

## Commandes communes

Une commande commune d'un dossier a son en-tête et ses frais dans la référence du dossier,
ses lignes dans les projets. Les tables `commune`, `commune_projet` et `frais_commune`
existent dans toute base mais ne sont remplies que dans une référence de dossier.

| Table | Rôle | Clé |
|---|---|---|
| `commune` | En-tête : `numero` (`CC-NNN`), mêmes champs qu'une commande, `version` (augmentée à chaque écriture, ligne comprise), `statut_deduit` et `estime_ht` (recalculés) | `numero` |
| `commune_projet` | Projets présents, numéro local (`CMD-NNN`) de leur copie, et `reel_lignes_ht`, somme des montants lus ligne par ligne dans le suivi du service achats | `numero`, `projet` |
| `frais_commune` | Frais de la commune, typés comme `frais_commande` | `id` |

Dans chaque projet présent, une commande ordinaire, sa copie, porte `commune` (le numéro
`CC-NNN`) et `version_commune`. Ses lignes sont les seules lignes de ce projet dans la
commune. Tout le reste s'en déduit et y est réécrit par la synchronisation : l'en-tête
recopié, le statut, une ligne de `frais_commande` par frais de la commune pour la part du
projet, et `montant_commande_ht` pour sa part du montant réel. Les vues du projet comptent
la copie comme toute commande, sans changement.

```
n                  = nombre de projets ayant au moins une ligne non annulée
part de frais      = montant du frais / n pour ces projets, 0 pour les autres
estime_projet      = somme(qte_commandee * pu_ht_devis) des lignes non annulées
                     (prix absent : 0) + ses parts de frais
part du réel       = mode_reel 'total' : reel * estime_projet / somme des estimés,
                     ou reel / n si la somme des estimés est nulle ;
                     le dernier projet prend le reste : la somme des parts vaut le réel
                     mode_reel 'lignes' : reel_lignes_ht du projet + ses parts de frais
statut de la copie = statut de la commune, sauf une fois la commune passée (Commande,
                     Livre partiel, Livre) : Livre si toutes ses lignes non annulées sont
                     reçues, Livre partiel si une réception a eu lieu, Commande sinon
```

`commune.mode_reel` vaut `lignes` quand le suivi du service achats donne un montant sur
chaque ligne non annulée de la commune, `total` sinon ; un montant saisi à la main est un
total. Les documents d'une commune sont des documents ordinaires de chaque copie (même
empreinte), écrits sous le verrou levé.

Les parts sont stockées en pleine précision. Une écriture augmente d'abord la version de la
commune, puis écrit dans le projet, puis synchronise ; une synchronisation n'écrit une
copie que si la version n'a pas bougé depuis sa lecture. Une copie de version inférieure
est rattrapée à l'ouverture de la commune et au démarrage. La table `commune_ecriture` (une
ligne, `ouverte`) porte le verrou : des déclencheurs refusent toute écriture locale sur une
copie, ses lignes, ses frais, ses documents et ses mouvements de stock, hors des écritures
de la commune et de la réception de ses lignes depuis le projet. Le renommage d'un fournisseur passe, par `ON UPDATE CASCADE`.

## Planning

Le planning (migration 036 du projet) range le travail en pôles, lots, tâches et sous-tâches.
Les identifiants sont stables et propres à chaque table : `POL-001`, `LOT-001`, `TAC-0001`,
`PER-01`, `JAL-001`, `MEM-001`, le suivant étant le plus grand numéro de la table plus un.
Une copie du planning les garde tels quels. Un pôle peut reprendre un bloc (`code_bloc`),
mais le planning ne dépend pas du découpage en blocs.

**Cadre posé par le dossier.** Un dossier peut poser des périodes et des jalons communs à ses
projets (migration 048 du projet, migration 014 de la base commune). Ils sont saisis dans la
référence `ref-<dossier>`, sous les codes `D-PER-n` (deux chiffres au moins) et `D-JAL-n` (trois),
puis recopiés tels quels dans chaque projet du dossier, avec leur code. La colonne `dossier` de
`periode` et de `jalon` porte le code du dossier d'origine et reste vide pour un élément du
projet. Le numéro suivant est le plus grand entre `dossier.compteur_periode` ou `compteur_jalon`
(base commune) et les numéros présents dans la référence, plus un : restaurer la référence ne
fait donc jamais redonner un code déjà recopié. Les déclencheurs `impose_periode_insertion`,
`impose_periode_modification`, `impose_periode_suppression` et leurs équivalents
`impose_jalon_*` refusent d'écrire une ligne dont `dossier` est celui où le projet est rangé,
quand le verrou de `reglages_imposes` est posé hors synchronisation. Pour un jalon, ils laissent
écrivables les colonnes de l'instantané (`instantane_le` et suivantes), que le projet remplit en
le prenant ; le rattachement à un pôle (`pole_id`) reste verrouillé. Un projet sorti du dossier garde ces lignes, sans
verrou. La synchronisation recopie nom, dates, case `instantane` et `archive` ; une ligne retirée
de la référence est archivée dans les projets, jamais supprimée, puisqu'un jalon peut porter un
instantané. Un jalon dont l'instantané est pris dans un projet y garde sa date et sa case. Un
jalon déjà passé arrive sans instantané prévu. Si le projet porte déjà le même code pour un
élément venu d'un autre dossier ou pour un élément à lui, la synchronisation est refusée et rien
n'est recopié. L'empreinte des réglages imposés n'inclut le planning que si le dossier en pose.

**Ce que calculent les vues.** Elles ne lisent pas la date du jour et ne font aucun arrondi.

```
duree (jours)          = fin - debut + 1               (calendrier, bornes comprises)
avancement d'un parent = Σ(duree × avancement) / Σ(duree) sur les feuilles qu'il contient
                         (sous-tâches d'une tâche, tâches d'un lot, lots d'un pôle, projet)
debut, fin d'un parent = plus petit début et plus grande fin de ses feuilles
```

Un parent sans feuille (un lot vide) a des dates et un avancement NULL, pas 0. Le poids
est la durée : 10 jours à 50 % et 30 jours à 0 % donnent 12,5 %.

**Ce que calcule le service.** Tout ce qui dépend de la date du jour est fait par
`services/planning_lecture.py`, qui reçoit la date en paramètre (le paramètre `jour` de la
route permet de relire le planning à une autre date ; par défaut, la date de référence de
`v_aujourdhui`) :

```
en retard            = fin < aujourd'hui et avancement < 100
fin effective        = aujourd'hui si la tâche est en retard, sa fin prévue sinon
commence trop tôt    = début <= plus grande fin effective de ses tâches précédentes ;
                       chevauchement = (cette fin - début) + 1, en jours
pièces attendues     = composants liés à la tâche, directement ou par un ensemble cité
                       (ses composants affectés et ceux de ses sous-ensembles), dont
                       l'avancement est « A commander » ou « Commande »
tâche qui attend     = pièces attendues non vides, début - aujourd'hui <= 7 jours
                       et avancement < 100
réception prévue     = commande non archivée de type « Commande », au statut « Commande »
                       ou « Livre partiel », sans réception réelle, avec au moins une ligne
                       non annulée encore à recevoir, à la date
                       COALESCE(date_reception_annoncee, livraison_annoncee)
```

Chaque réception prévue porte les tâches qu'elle sert, celles qui attendent un de ses
composants, et un état : « retard » si sa date est passée, « apres_debut » si elle tombe
après le début de la première tâche servie, « a_temps » sinon.

**Décaler les suivantes.** À partir d'une tâche, le décalage reprend ses suivantes en
chaîne. Chaque suivante dont le début est avant ou à la fin effective de ses précédentes
est repoussée du nombre de jours de chevauchement, début et fin ensemble, et pousse à son
tour les siennes. Une tâche à sous-tâches n'est pas décalée elle-même. L'aperçu n'écrit
rien ; l'application est tout ou rien et journalisée.

**Pauses.** Une pause du dossier (vacances, fermeture) retire ses jours du planning : tout ce
qui suit son premier jour est repoussé de sa longueur, que les tâches soient liées ou non.
Durées, ordre et écarts ne changent pas ; jalons et périodes ne bougent pas. Avec une pause du 9
au 14, une tâche du 5 au 14 va du 5 au 20 et une tâche du 16 au 20 va du 22 au 26. Les dates
enregistrées (`tache.debut`, `tache.fin`) ignorent les pauses et ne sont jamais réécrites par
l'une d'elles : la vue `v_tache_feuille` les projette, et retirer la pause rend les dates
d'avant. À l'écriture, une date tapée est convertie dans l'autre sens
(`services/calendrier.py`) ; un jour de pause est refusé, avec les deux jours possibles. Une
tâche déjà terminée quand la pause arrive garde les dates qu'elle affichait (`tache.hors_pauses`
à 1, ses dates enregistrées sont alors ses dates réelles) et ses jours travaillés
(`tache.duree_figee`, migration 051), donc son poids dans l'avancement ; rouverte, elle rejoint
le calendrier commun. Un projet qui entre dans un autre dossier voit les pauses de l'ancien archivées. Hors de la référence, une pause
ne se modifie ni ne se désarchive ; un projet sorti du dossier peut archiver celles qu'il garde.

**Chemin critique** (`services/planning_chemin.py`). C'est la chaîne de tâches liées qui fixe la
fin : on part de la tâche liée non terminée qui finit le plus tard et on remonte, à chaque pas, à
la ou aux précédentes qui finissent le plus tard. Une tâche en retard compte comme finissant
aujourd'hui, comme pour le conflit « commence trop tôt ». Un lien sur une tâche mère vaut pour ses
sous-tâches. La marge d'un lien compte les jours travaillés libres entre la fin d'une tâche et le
début de la suivante ; celle d'une tâche, les jours dont elle peut glisser sans repousser la fin
de la chaîne. Une tâche sans lien qui finit plus tard est signalée à part.

**Droits.** La permission `planning` d'un contributeur ouvre la structure et les tâches.
Sans elle, il règle seulement les dates, l'avancement et les intervenants des tâches dont
il est responsable ou intervenant. Les dates et l'avancement d'une tâche à sous-tâches ne
se saisissent pas : le serveur refuse (400) et demande de modifier ses sous-tâches. Quand
les intervenants, les tâches précédentes ou les pièces attendues d'une tâche changent, le
journal garde l'ancienne et la nouvelle liste.

**Instantané d'un jalon.** Un jalon peut garder une copie de la base du projet (migrations 041
et 042). La copie est rangée à côté de la base, dans `jalons/<id>.db`, en journal `DELETE` et en
lecture seule sur le disque. À la prise, la date de référence de la copie (`date_reference`) est
fixée au jour de la prise : les retards et les réceptions attendues y restent évalués à cette
date, quel que soit le jour où on la lit. Une table `instantane_contexte`, présente seulement
dans le fichier d'instantané, garde une ligne : le jalon (identifiant, nom, date), l'horodatage
de la prise, ce que le projet lit dans la base commune (nom d'équipe, dossier, organisme, mode de
saisie du budget) et la synthèse du jour. Le jalon de la base vivante reçoit en plus `instantane_le`,
`instantane_schema` et `instantane_synthese`. Une fois l'instantané pris, la date du jalon ne se
modifie plus et la demande ne s'annule plus. L'administrateur peut le refaire (migration 043) : une nouvelle prise de l'état actuel remplace l'ancienne, dont le fichier est rangé dans `jalons/anciennes/` ; `instantane_le`, `instantane_schema` et `instantane_synthese` prennent les valeurs de la nouvelle prise, la date du jalon ne change pas, et `instantane_premier_le` retient la première prise. Un instantané d'un schéma plus ancien que le code
n'est jamais modifié : il est lu sur une copie de travail migrée par les mêmes migrations que la
base vivante, avec la même date de référence.

**Comparer deux états.** La comparaison lit chaque état dans sa propre base, par ses propres
vues, sans arrondi. La synthèse reprend, de `v_pilotage`, le nombre de composants, le coût HT,
l'engagé, le reçu, l'estimation finale et l'avancement des achats, et de `v_planning`
l'avancement ; l'écart est la valeur après moins la valeur avant, et reste vide si l'une des deux
manque. Les composants non archivés et les tâches (`v_tache`) sont rapprochés par identifiant :
nouveau s'il n'est que dans l'état d'arrivée, retiré s'il n'est que dans l'état de départ (pour un
composant, avec le motif « archive » s'il figure encore archivé dans l'état d'arrivée, « supprime »
sinon), modifié si l'un des champs
suivis diffère. Champs d'un composant : `designation`, `qte_besoin`, `qte_rechange`, `pu_ht`,
`fournisseur_nom`, `mode_appro`, `statut_appro`, `avancement` ; champs d'une tâche : `nom`,
`debut`, `fin`, `avancement`. Le prix unitaire HT se compare à 0,01 près, les autres champs à
l'identique. L'arrondi à deux décimales se fait une seule fois, dans la réponse.

## Historique

La frise de la fiche d'un composant est assemblée en Python (`backend/services/historique.py`)
à partir du journal (le composant, ses caractéristiques, ses affectations, ses lignes de
commande, les commandes et leurs documents) et des mouvements de stock ; chaque événement
porte une catégorie : modification, achat, stock, montage, document. L'onglet Paramètres ›
Historique lit le journal entier, filtré et paginé, exportable en Excel.

## Conventions

- Montants en euros, REAL ; budgets et prix de référence en HT, le TTC est toujours
  calculé. Un budget saisi en TTC (selon `organisme.saisie_budget`, `HT` ou `TTC`) est converti
  en HT au taux de TVA par défaut et seul le HT est stocké (`services/budgets.py`).
  Le budget d'un dossier est `dossier.budget_ht` (base commune) ; sa vue en tire
  `budget_reparti_ht`, somme des budgets connus de ses projets, et `budget_reste_ht`, l'enveloppe
  moins le réparti (négatif : dépassement). Taux de TVA en fraction (0.2 pour 20 %).
- Dates en texte ISO `AAAA-MM-JJ` ; horodatages ISO à la seconde, heure locale.
- Valeurs énumérées stockées sans accents (`Recu`, `Non lance`) ; l'interface affiche le
  libellé accentué.
- Une migration appliquée n'est jamais modifiée. Une migration qui reconstruit une table
  commence par `-- nomentrace: reconstruction` : les clés étrangères sont suspendues puis
  vérifiées, et les vues dépendantes recréées.
