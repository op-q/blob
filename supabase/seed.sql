insert into public.connector_definitions
    (name, display_name, description, auth_type, status, icon)
values
    ('calendar', 'Calendar Connector', 'Connect and use calendar.', 'oauth', 'available', 'calendar'),
    ('codex_cloud', 'Codex Cloud', 'Connect your OpenAI account to use Codex for coding tasks.', 'api_key', 'available', 'codex_cloud'),
    ('elevenlabs', 'ElevenLabs', 'Server-owned Blob voice text-to-speech provider.', 'manual', 'available', 'elevenlabs'),
    ('files', 'Files Connector', 'Connect and use files.', 'manual', 'available', 'files'),
    ('github', 'GitHub', 'Connect GitHub with a personal access token so Blob can open branches and pull requests.', 'api_key', 'available', 'github'),
    ('local_tts', 'Local Voice', 'Keyless self-hosted Blob voice text-to-speech (piper).', 'manual', 'available', 'local_tts'),
    ('notes', 'Notes Connector', 'Create, search, list, append, and update Blob notes.', 'manual', 'available', 'notes'),
    ('rss', 'RSS News', 'Connect public RSS or Atom feeds for read-only briefing news.', 'manual', 'available', 'rss'),
    ('web_search', 'Web Search Connector', 'Connect and use web_search.', 'api_key', 'available', 'web_search')
on conflict (name) do update set
    display_name = excluded.display_name,
    description = excluded.description,
    auth_type = excluded.auth_type,
    status = excluded.status,
    icon = excluded.icon,
    updated_at = now();

insert into public.connector_actions
    (connector_name, name, description, requires_approval)
values
    ('calendar', 'list_events', 'Read upcoming calendar events.', false),
    ('calendar', 'create_event', 'Create a new calendar event.', true),
    ('codex_cloud', 'ask_code', 'Ask Codex a coding question and get an immediate answer.', false),
    ('codex_cloud', 'submit_task', 'Submit a coding task to Codex for full implementation.', true),
    ('codex_cloud', 'check_key', 'Check whether the stored OpenAI key is live (free API probe).', false),
    ('elevenlabs', 'synthesize_speech', 'Generate spoken audio from Blob speech text.', false),
    ('files', 'search', 'Search readable files.', false),
    ('files', 'summarize', 'Summarize a selected file.', false),
    ('github', 'read_repo', 'Read repository metadata and the default branch.', false),
    ('github', 'open_pr', 'Create a branch, commit proposed file changes, and open a pull request.', true),
    ('local_tts', 'synthesize_speech', 'Generate spoken audio from Blob speech text with the local voice engine.', false),
    ('notes', 'create', 'Create a standalone note.', false),
    ('notes', 'search', 'Search notes.', false),
    ('notes', 'list', 'List recent notes.', false),
    ('notes', 'append', 'Append text to an existing note.', false),
    ('notes', 'update', 'Replace an existing note title or body.', false),
    ('rss', 'read_feed', 'Read recent items from one public RSS or Atom feed.', false),
    ('web_search', 'search_pages', 'Search public web pages with Brave Search.', false)
on conflict (connector_name, name) do update set
    description = excluded.description,
    requires_approval = excluded.requires_approval;
