-- 043 : instantané refait (PLA-02, fin du chantier).
-- « Refaire l'instantané » remplace l'instantané d'un jalon par une nouvelle prise ; l'ancien
-- fichier part dans jalons/anciennes/, jamais effacé. `instantane_premier_le` garde
-- l'horodatage de la toute première prise, vide tant que l'instantané n'a jamais été refait.
ALTER TABLE jalon ADD COLUMN instantane_premier_le TEXT;
