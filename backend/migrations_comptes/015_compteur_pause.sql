-- 015 : compteur des codes de pause d'un dossier (PLA-05), même rôle que ceux de la 014.
ALTER TABLE dossier ADD COLUMN compteur_pause INTEGER NOT NULL DEFAULT 0
    CHECK (compteur_pause >= 0);
