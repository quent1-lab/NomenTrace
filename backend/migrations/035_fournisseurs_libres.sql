-- 035 : fournisseurs libres dans un organisme (ACH-11b).
-- Organisme libre : chaque projet a sa liste, sous-ensemble de la base de l'organisme. Une
-- fiche n'entre dans un projet que copiée de la base, par un service qui lève le verrou ;
-- seul l'archivage (retrait de la liste du projet) et la suppression d'un fournisseur jamais
-- cité restent propres au projet. Organisme imposé : verrou de 024 inchangé.

ALTER TABLE reglages_imposes ADD COLUMN fournisseurs_libres INTEGER NOT NULL DEFAULT 0
    CHECK (fournisseurs_libres IN (0, 1));

DROP TRIGGER impose_fournisseur_modification;
DROP TRIGGER impose_fournisseur_suppression;

-- Libre : seul l'archivage est propre au projet ; le reste de la fiche vient de la base.
CREATE TRIGGER impose_fournisseur_modification BEFORE UPDATE ON fournisseur
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND ((SELECT fournisseurs_libres FROM reglages_imposes) = 0
          OR NEW.nom IS NOT OLD.nom OR NEW.type IS NOT OLD.type
          OR NEW.base_prix_defaut IS NOT OLD.base_prix_defaut OR NEW.pays IS NOT OLD.pays
          OR NEW.site_web IS NOT OLD.site_web OR NEW.numero_compte IS NOT OLD.numero_compte
          OR NEW.categorie IS NOT OLD.categorie OR NEW.contact IS NOT OLD.contact
          OR NEW.delai_moyen_j IS NOT OLD.delai_moyen_j OR NEW.commentaire IS NOT OLD.commentaire
          OR NEW.statut IS NOT OLD.statut)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les fournisseurs se règlent dans la liste de l''organisme');
END;

CREATE TRIGGER impose_fournisseur_suppression BEFORE DELETE ON fournisseur
WHEN (SELECT actif = 1 AND propagation = 0 AND fournisseurs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les fournisseurs se règlent dans la liste de l''organisme');
END;
