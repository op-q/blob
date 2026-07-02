-- Encrypted credential storage for user connector connections.
--
-- User-owned API keys and OAuth tokens are encrypted by the server
-- (using BLOB_ENCRYPTION_KEY / Fernet) before storage. The raw credential
-- never appears in logs, API responses, or client payloads.
--
-- Column: credentials_encrypted — Fernet-encrypted JSON blob, server-side only.
-- Column: connect_url — the URL Blob opens in the browser to start the connect flow.

alter table public.user_connector_connections
    add column if not exists credentials_encrypted text,
    add column if not exists connect_url text,
    add column if not exists connected_account_label text;

-- RLS: the credential column must never be readable by the client.
-- We enforce this by serving credentials only through the server (service role),
-- not through the client-facing anon/authenticated role.
-- The SELECT policy already restricts rows; the credential column is an
-- additional layer — the API layer strips it from all responses.
