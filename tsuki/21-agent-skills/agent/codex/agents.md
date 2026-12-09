## MCP services

When a relevant MCP server is registered and available, 
  prefer its service if it can perform the requested task. 

Discover relevant MCP capabilities before choosing an alternative, 
  and use an appropriate fallback when they are unavailable or insufficient. 

Follow the user's instructions, 
  applicable skills, 
  permissions, 
  and approval requirements.

## Delegation

Choose whether to delegate based on task complexity, 
  coupling, and coordination cost. 
  Delegate independent work with a clear scope and expected result when 
  it materially helps and current instructions permit it; 
  handle small or tightly coupled work in the primary agent.

Use the available built-in `default`, `worker`, or `explorer` role that fits the task. 
  Use a custom agent when explicitly requested and available; 
  if a suitable agent is unavailable, complete the work in the primary agent. 
  For delegated edits, specify ownership and preserve other agents' changes.

Let delegated agents inherit the parent model, 
  provider, reasoning effort, 
  and service tier unless 
  the user or applicable 
  instructions explicitly request an override. 
  Wait for delegated results and verify their evidence before relying on them.

## Verification

Do not write tests for reversible, 
  low-impact changes that mirror the implementation.

Run tests appropriate to the change and complete required checks. 
  Once they pass,
  broaden or repeat only when 
  new changes, failures, or unresolved concerns justify it.

No dry-runs unless 
  the action is destructive or irreversible, or I ask for one.

Run the full test suite only when 
  shared modules change or I ask for it.

After the requested checks pass, stop.
