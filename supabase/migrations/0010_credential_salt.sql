-- Per-credential salt for key derivation.
--
-- Each stored credential is now encrypted with a key derived from:
--   BLOB_ENCRYPTION_KEY + random 16-byte salt + user_id  (PBKDF2-SHA256)
--
-- The salt is stored here (not secret — its job is uniqueness, not secrecy).
-- Without the server's BLOB_ENCRYPTION_KEY the salt is useless.
-- Existing rows have NULL salt; the server falls back to legacy decryption for those.

alter table public.user_connector_connections
    add column if not exists credential_salt text;
