-- 049 : une commune au statut commandé, livré en partie ou livré est de type Commande.
-- La migration 027 l'avait fait pour les commandes ordinaires, pas pour les communes : passer
-- une commune de type « Devis » à « Commande » ne l'engageait pas, et les composants de ses
-- projets restaient à commander. Seul l'en-tête est corrigé ici, dans la référence du dossier ;
-- sa version augmente, si bien que la reprise du démarrage (services/communes.py) resynchronise
-- la copie de chaque projet et passe ses lignes « A commander » à « Commandee ».

INSERT INTO journal (table_cible, cle_cible, champ, ancienne_valeur, nouvelle_valeur, origine)
SELECT 'commune', numero, 'type', 'Devis', 'Commande', 'interface' FROM commune
WHERE type = 'Devis' AND statut IN ('Commande', 'Livre partiel', 'Livre');

UPDATE commune SET type = 'Commande', version = version + 1
WHERE type = 'Devis' AND statut IN ('Commande', 'Livre partiel', 'Livre');
