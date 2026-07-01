---
type: Gap
title: Client-Supplied API Keys
description: The chat endpoint accepts a raw provider API key from the request body, and the frontend settings panel stores keys client-side.
resource: ../../../../dashboard/app/main.py
tags: [modernization, secrets-management, security]
timestamp: 2026-06-22T00:00:00Z
---

# Client-Supplied API Keys

```python
class ChatRequest(BaseModel):
    ...
    api_key: Optional[str] = Field(None, max_length=200)
```

A user can type an Anthropic/OpenAI/Kimi API key into the dashboard settings panel, and it is
sent to the server on every chat request as a fallback when no environment variable is set. This
is a reasonable shape for a single operator demoing the tool with their own personal key on
localhost. It is the wrong shape for an org:

- Keys typed into a browser field live in the browser (and in network logs, and potentially in
  this app's own request handling) — not something to ask pharma analysts to do with an org's
  paid LLM credentials.
- There's no per-environment or per-tenant key management; "the key" is effectively global to
  whoever has it.

## What to rebuild it into

Server-managed secrets (a secrets manager, scoped per environment) that the backend uses on the
caller's behalf once [no-authn-authz](no-authn-authz.md) gives it a caller to scope the key to.
The `api_key` request field and the settings-panel key entry should be removed entirely once an
org-managed key path exists — keeping both around "just in case" reopens the gap.
