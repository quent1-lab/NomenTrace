-- 014 : compteurs des codes du planning d'un dossier (PLA-04).
-- Dernier numéro attribué à une période (`D-PER-n`) et à un jalon (`D-JAL-n`) du dossier. Gardé
-- ici plutôt que dans la référence : restaurer la référence ne fait jamais redonner un code
-- déjà recopié dans les projets.

ALTER TABLE dossier ADD COLUMN compteur_periode INTEGER NOT NULL DEFAULT 0
    CHECK (compteur_periode >= 0);
ALTER TABLE dossier ADD COLUMN compteur_jalon INTEGER NOT NULL DEFAULT 0
    CHECK (compteur_jalon >= 0);
