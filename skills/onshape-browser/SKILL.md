---
name: onshape-browser
description: How the Onshape agent verifies work in the real browser. Use whenever a change touches the viewer, admin UI, sync flow or Chrome extension, whenever you need to look at real Onshape data, or before claiming a slice is verified.
---

# Onshape Browser Verification

A long-lived Chrome runs with CDP at `http://127.0.0.1:9223`, in an isolated
profile at `~/.hermes/chrome-onshape`, holding a signed-in Onshape session. Your
browser tools are already bound to it.

## Never close it

- Do not call any browser close/quit tool.
- Do not `pkill`, `killall` or otherwise kill Chrome.
- Do not launch a second Chrome on port 9223.
- Leave tabs open when you finish. The window must survive across iterations.

If the browser is unreachable, report it as a blocker and stop. Do not start one
yourself — the port binding and the signed-in session are set up outside your
run, and a second instance will conflict.

## When to use it

After the narrow validation for any slice that changes viewer, admin, sync or
extension behaviour: start or reuse the local dev server, drive the actual UI,
and confirm the behaviour you are about to claim.

A slice is `VERIFIED` only when what you observed in the browser matches the
claim. If it does not match, report `BLOCKED` with what you actually saw. Never
infer UI behaviour from source code alone.

## Real Onshape data

The session is signed in, so you may read from `https://cad.onshape.com`.

- **Strictly read-only.** Never create, modify, delete or share anything there.
- Never print credentials, and do not print the account email either.
- If a CAPTCHA, 2FA prompt, re-authentication, terms acceptance or consent
  screen appears, stop and report exactly which screen it is. Never bypass it,
  never create an account.

## Screenshots

For a significant user-visible milestone, capture one screenshot and check it
before sending: it must visibly show the relevant page, not a blank viewport or
an error screen. Send it to the project topic:

```bash
hermes send --to telegram:-1003931407018:387 "[Onshape UI evidence] <brief result> MEDIA:<absolute-path>"
```

Send nothing when no UI changed.
