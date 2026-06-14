insert into public.connector_definitions
    (name, display_name, description, auth_type, status, icon)
values
    ('calendar', 'Calendar Connector', 'Connect and use calendar.', 'oauth', 'available', 'calendar'),
    ('files', 'Files Connector', 'Connect and use files.', 'manual', 'available', 'files'),
    ('github', 'Github Connector', 'Connect and use github.', 'oauth', 'available', 'github'),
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
    ('files', 'search', 'Search readable files.', false),
    ('files', 'summarize', 'Summarize a selected file.', false),
    ('github', 'list_issues', 'Read repository issues.', false),
    ('github', 'create_issue', 'Create a repository issue.', true),
    ('web_search', 'search_pages', 'Search public web pages with Brave Search.', false)
on conflict (connector_name, name) do update set
    description = excluded.description,
    requires_approval = excluded.requires_approval;
