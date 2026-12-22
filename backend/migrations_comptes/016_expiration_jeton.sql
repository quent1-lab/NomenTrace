-- 016 : durée de vie des jetons d'assistant IA. Les jetons déjà créés gardent NULL (sans
-- expiration) pour ne pas couper un assistant en service ; tout nouveau jeton a une date.
ALTER TABLE jeton_api ADD COLUMN expire_le TEXT;
