# The local Crane server's memory: where it goes and what would make it smaller

Measured on this PC, 2026-12-25 (Beta 1 packages, the server up 2.5 hours, chats run in between).
Proportional memory (shared libraries counted once):

| Process | What it is | Private memory |
|---|---|---|
| crane-server | the server at 127.0.0.1:8888 | 148 MB (76 MB right after starting) |
| crane-app | the desktop app's window | 72 MB, plus the GTK/WebKit libraries |
| crane-app --service | the app's background part, for the bar and notifications | 54 MB |
| luxos-crane-bar | the Crane bar | 18 MB |
| luxos-crane-corner | the corner card | 17 MB |

About 375 MB in all. Small next to the model (16–20 GB), but it's always there, and the server grows.

## The server

**Startup: 76 MB and 1.35 s, mostly libraries.** Imported alone (each includes Python's 9 MB):
openai 53 MB, fastapi 41 MB, uvicorn / httpx / requests 33 MB each, pydantic 27 MB,
duckduckgo_search 24 MB, ddgs 12 MB. They share pydantic and httpx, so they don't add up.
`openai` costs the most for what it does here: it loads every type of OpenAI's whole API (graders,
evals, batches, responses) to make chat completions against llama-server, and takes 0.6 s of
the 1.35 s start.

**Growth: 76 → 148 MB over a few hours.** Not measured in detail (the live server wasn't touched).
The usual causes in a threaded Python server: glibc's memory pool per thread keeping freed memory,
and chat histories or tool results kept in memory after a run ends.

## What LuxOS does (Beta 2)

- `MALLOC_ARENA_MAX=2` in crane-server.service: two memory pools instead of one per thread. Freed
  memory goes back sooner. Starts working the next time the server starts.

## For the Crane agent (Crane's own code)

In order of what each saves for its effort:

1. **Stop on idle.** The server is started by its socket (crane-server.socket), so it can exit
   after, say, 20 minutes with no chat running and no request, and systemd starts it again on the
   next connection in about 1.5 s. That frees all of it when it isn't used. What keeps it busy
   now: the app's background part and the bar keep a connection open for state. The state they
   need could come from a small file or a cheap endpoint that doesn't count as activity.
2. **Load `openai` only when a chat runs, or talk to llama-server with httpx directly.** It's used
   in six files (app/main.py, app/context_manager.py, app/utils/completion.py, app/agent/helpers.py,
   worker.py, crew.py). Moving the import inside the functions saves its 0.6 s at every start;
   replacing it with the few httpx calls Crane needs (chat completions, streaming, tool calls)
   saves its memory too.
3. **Search libraries on first use:** `duckduckgo_search` and `ddgs` both load at start (24 + 12 MB,
   partly shared); load the one used when the web search tool is first called.
4. **Let go of finished runs:** check that a chat's messages, tool results and the run's objects are
   dropped from memory when the run ends (they're in the database already). `tracemalloc`
   snapshots before and after a few long chats show what stays.

## For LuxOS (later)

- **One process for the bar and the corner card:** both are small GTK programs that each load GTK
  and Crane's client (about 20 MB each). One process with both windows saves about 15 MB.
- **The app's background part (54 MB)** is worth a look too: it only relays state and notifications.
