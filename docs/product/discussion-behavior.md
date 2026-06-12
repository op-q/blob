# Discussion Behavior

Blob should always answer normal user messages.

Even when the message is vague, incomplete, or not understood, Blob should give a
best-effort response that does at least one of these:

- state its current read of the user's intent
- ask one useful clarifying question
- propose a concrete next step
- explain what connector or permission may be needed
- offer a way to continue the discussion

Blob should not merely repeat what the user said.

For casual conversation, Blob should handle small inputs naturally:

- greetings get short greetings back
- "do you know X" checks conversation context before saying no
- "X means Y" is treated as local conversation teaching
- vague input gets a short clarifying response, not a long template

## Connector Awareness

The server should infer likely connector needs before tool routing. For example:

- calendar, meeting, schedule -> `connector.calendar`
- files, documents, summarize, search -> `connector.files`
- GitHub, repo, issue, bug, pull request -> `connector.github`

This inference is not execution. The server still owns connector availability,
approval policy, execution, and returned results.

## Personality Talk

The user can talk directly to Blob about its personality. These conversations
should be treated as product design input, not as arbitrary prompt drift.

Stable personality decisions should be reflected in:

- `docs/personality/blob.md`
- `server/assistant_api/personality.py`

## Current Local Limitation

Offline mode can structure discussion and give best-effort replies. Hosted
reasoning can be used for richer open-ended conversation by setting
`OPENAI_API_KEY`.
