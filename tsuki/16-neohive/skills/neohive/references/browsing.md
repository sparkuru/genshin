# Browsing

1. Check the server and profile. List tabs without exposing unrelated titles or private URLs in chat. Preserve the user's tabs and other agents' work.
2. Open the requested URL using `tabs` action `new`. For a search, navigate to the intended site or search engine, submit only the necessary query and inspect the destination pages. Avoid sending private material to a public search engine.
3. Read the returned snapshot. Use `read` for text and `grep` to locate passages. For interactive elements use fresh `snapshot` references and `act`. Use `wait` for specific asynchronous changes. A redirect, account switch or changed page invalidates assumptions about prior references.
4. Verify each result against visible page state. On an uncertain submission, inspect its outcome before retrying to prevent duplicates. Respect any required approval before an irreversible or externally visible step.
5. Cite relevant source pages without session parameters. Close only disposable tabs created for this task. Keep useful results and pages awaiting a human open.

During reconnection, list tabs again and locate the intended page by site and task context. Treat page IDs as session-specific. Check ownership before interacting.

## BrowserOS neo in hosted mode

Use the live BrowserOS tool descriptions for the precise API. These conventions adapt the native BrowserOS neo skill to a NeoHive connection.

- Label the task with two or three words. If supported, send the same `taskName` on each call. Only call `name_session` if advertised. Keep the group ID returned by `tabs` and reuse it after a reconnect when supported. Never close another task's group.
- Use `run` for multi-step navigation, extraction or form work. Keep each script bounded to a single goal. Resolve the page inside the script, read its snapshot, act on current references and verify the result. Use a single granular call for one action or debugging. Keep the group small, generally five tabs or fewer.
- The script sandbox is separate from both Node and the page. Use the provided page APIs such as `page.snapshot`, `page.read` and `page.grep`. Avoid sending secrets into page JavaScript. Prefer a site-specific wait over sleeps. Navigation and actions usually return after settling. Break long scripts into chunks within the advertised time limit.
- Use the returned snapshot diff to check an action. For canvas or visual ambiguity, inspect a screenshot when privacy allows. Use `read_output` for server-side results. A container file path may not be accessible on the host.
- If a call fails, inspect the reported step and fresh state. Never blindly replay a submission. Hosted NeoHive uses its own connection lifecycle. Use the troubleshooting guide here instead of launching an AppImage, configuring a second MCP connection or publishing port 9010.
