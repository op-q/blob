-- Durable autopilot activity log.
--
-- Blob writes one row per supervised improvement task so "what happened while
-- I was away" can be answered from durable state instead of chat history.

create table if not exists public.autopilot_activity_log (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    task text not null,
    reason text not null default '',
    files_changed text not null default '',
    checks_run text not null default '',
    review_result text not null default '',
    commit_hash text not null default '',
    push_pr_link text not null default '',
    next_planned_task text not null default '',
    created_at timestamptz not null default now()
);

create index if not exists autopilot_activity_user_created_idx
on public.autopilot_activity_log (user_id, created_at);

alter table public.autopilot_activity_log enable row level security;

create policy "Users can read their autopilot activity"
    on public.autopilot_activity_log for select
    using (auth.uid() = user_id);

create policy "Users can insert their autopilot activity"
    on public.autopilot_activity_log for insert
    with check (auth.uid() = user_id);
