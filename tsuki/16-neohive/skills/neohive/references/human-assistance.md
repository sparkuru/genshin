# Human assistance

When a website needs the user's input, keep its tab open. Remember the selected node, page, expected outcome and next step. Pause automation on that page. Avoid capturing screenshots or reading sensitive fields during the handoff.

For a local browser on a graphical host, run `neohive assist` once if opening the desktop is appropriate. Otherwise tell the user how to run it. For a remote node, direct the user to that node's trusted desktop or existing secure access path. A loopback address belongs to the machine running NeoHive. Do not expose a port to solve a handoff.

The desktop uses noVNC authentication. If the user needs credentials, tell them to run `neohive assist --password` themselves in a private terminal on the browser host. Never run that option for them or request secrets in chat. Dashboard access uses a separate login.

Ask in the user's language. For example, “Please finish signing in on the GitLab tab in NeoHive, then tell me when you're done. Keep your password and verification code in the browser.”

Wait for the user's reply. If they cancel, stop. After confirmation, list tabs again and inspect the intended page for the expected result. Resume from the first unfinished action. Check whether the user already submitted anything. If verification is still pending, describe the remaining obstacle without retrying the challenge automatically.
