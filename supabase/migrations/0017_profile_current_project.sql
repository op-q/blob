-- Active project pointer for assistant profiles.
--
-- Mirrors users.current_project_id in local SQLite so Blob can restore the
-- current project across server restarts.

alter table public.profiles
    add column if not exists current_project_id uuid;
