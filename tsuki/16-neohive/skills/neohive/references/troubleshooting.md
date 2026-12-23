# Troubleshooting

- Missing tools: run `neohive doctor` on the deployment host. If the CLI is outside PATH, use `~/.local/bin/neohive` or the installed `deploy.sh`. A client on another machine may have its own MCP configuration.
- Missing registration: when authorized to configure the client, run `neohive install codex`, `neohive install opencode`, or `neohive install claude` as appropriate. Reload the client and verify `tabs` action `list`. A loaded skill alone provides no browser connection.
- Stale configuration: review the diagnosis and backup location before using `neohive doctor --fix` with authorization. Preserve other deployments and custom settings. Never replace the authenticated gateway with a raw browser port.
- Unavailable service: check `neohive status` and relevant logs privately. Respect intentional stops. Start the service only if authorized. Avoid restarting an active shared browser or changing network exposure during a browsing task.
- Expired session: reconnect once, then locate the page again. If the failure persists, report the failing step without disclosing tokens, cookies or private page content.
- If a tool returns -32603 or a session terminates, try one read-only `tabs` list on the same node. A successful doctor probe uses a new connection and cannot validate the client's existing stdio session. If listing still fails, reconnect that MCP client and record the exact error and timestamp. Verify page state before repeating any action with side effects.
