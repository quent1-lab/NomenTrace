-- 039 : retour de pièces reçues.
-- Le reçu d'une ligne ne se modifie plus à la main : une erreur de réception ou un renvoi au
-- fournisseur passe par un retour, qui baisse le reçu et sort les pièces du stock. Le type de
-- mouvement « Retour fournisseur » (système, sortie) porte cette sortie.

-- Liste imposée par le dossier : valeur système écrite verrou levé, comme en 031.
UPDATE reglages_imposes SET propagation = 1 WHERE id = 1;

INSERT OR IGNORE INTO valeur_liste (liste, code, libelle, ordre, systeme, sens)
VALUES ('type_mouvement', 'Retour fournisseur', 'Retour fournisseur', 5, 1, 'Sortie');

UPDATE valeur_liste SET systeme = 1, actif = 1, sens = 'Sortie'
WHERE liste = 'type_mouvement' AND code = 'Retour fournisseur';

UPDATE reglages_imposes SET propagation = 0 WHERE id = 1;
