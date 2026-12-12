-- 040 : structure qui achète, neutre quel que soit le projet.
-- Trois coordonnées facultatives rejoignent la structure (ex-« établissement ») et sa demande
-- de devis : SIRET, numéro de TVA intracommunautaire, mentions pour la facture. Le suivi des
-- achats tenu par un service achats (classeur en aller-retour) devient une option,
-- `suivi_service_achats` : absente, elle vaut activée, pour ne rien retirer aux bases
-- existantes ; un projet créé ensuite l'écrit à '0' (services/projets.py). Ces quatre
-- paramètres suivent la famille de la structure : imposés par le dossier sauf si elle y est
-- libre (034). Aucune valeur n'est écrite ici.

DROP TRIGGER impose_parametre_insertion;
DROP TRIGGER impose_parametre_modification;
DROP TRIGGER impose_parametre_suppression;

CREATE TRIGGER impose_parametre_insertion BEFORE INSERT ON parametre
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND (NEW.cle = 'prefixe_id'
          OR (NEW.cle IN ('taux_tva_defaut', 'champs_obligatoires',
                      'champs_obligatoires_portee', 'etablissement_nom', 'adresse_livraison',
                      'adresse_facturation', 'contact_achats_nom', 'contact_achats_mail',
                      'contact_achats_tel', 'siret', 'numero_tva', 'mentions_facture',
                      'suivi_service_achats')
              AND (SELECT etablissement_libres FROM reglages_imposes) = 0)
          OR (NEW.cle = 'nom_projet' AND (SELECT nom_impose FROM reglages_imposes) = 1)
          OR (NEW.cle = 'budget_ht' AND (SELECT budget_impose FROM reglages_imposes) = 1))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : il se règle au niveau du dossier');
END;

CREATE TRIGGER impose_parametre_modification BEFORE UPDATE ON parametre
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND (OLD.cle = 'prefixe_id'
          OR (OLD.cle IN ('taux_tva_defaut', 'champs_obligatoires',
                      'champs_obligatoires_portee', 'etablissement_nom', 'adresse_livraison',
                      'adresse_facturation', 'contact_achats_nom', 'contact_achats_mail',
                      'contact_achats_tel', 'siret', 'numero_tva', 'mentions_facture',
                      'suivi_service_achats')
              AND (SELECT etablissement_libres FROM reglages_imposes) = 0)
          OR (OLD.cle = 'nom_projet' AND (SELECT nom_impose FROM reglages_imposes) = 1)
          OR (OLD.cle = 'budget_ht' AND (SELECT budget_impose FROM reglages_imposes) = 1))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : il se règle au niveau du dossier');
END;

CREATE TRIGGER impose_parametre_suppression BEFORE DELETE ON parametre
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND (OLD.cle = 'prefixe_id'
          OR (OLD.cle IN ('taux_tva_defaut', 'champs_obligatoires',
                      'champs_obligatoires_portee', 'etablissement_nom', 'adresse_livraison',
                      'adresse_facturation', 'contact_achats_nom', 'contact_achats_mail',
                      'contact_achats_tel', 'siret', 'numero_tva', 'mentions_facture',
                      'suivi_service_achats')
              AND (SELECT etablissement_libres FROM reglages_imposes) = 0)
          OR (OLD.cle = 'nom_projet' AND (SELECT nom_impose FROM reglages_imposes) = 1)
          OR (OLD.cle = 'budget_ht' AND (SELECT budget_impose FROM reglages_imposes) = 1))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : il se règle au niveau du dossier');
END;
