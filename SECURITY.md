# Audens Pass developer preview security

## Scope

One grant covers all clients on one local channel. Clients with access can request sign-in, read a sample release and terminate the shared grant. There is no separate identity check for each client. The owner must know which clients are attached. The adapter cannot select another origin, run a browser, inspect saved passwords, change permissions or publish a build.

The operator account, computer, Python environment and installed software must be trustworthy. A local shell with the operator's privileges may inspect processes, read terminal contents or change the code. Never give an untrusted agent shell or desktop access under the operator's identity. Keep the owner terminal private even when sharing a screen.

## What travels where

- Sign in through your own browser at [the QA portal](https://audens-pass-qa.aaronzach11.workers.dev/). Check the exact hostname. Never approve a code sent by someone else, a website or an agent.
- Your passkey provider handles the private key and prompts. The portal receives the public verification details and stores a random QA alias and credential record. The account expires after seven days without a sign-in. Later requests trigger cleanup in batches. To remove your account immediately, choose **Delete QA account** while signed in and then remove the saved passkey in your manager. Cloudflare processes connection information including IP addresses for delivery and rate limiting.
- The local broker connects by HTTPS to this one portal. It holds a temporary device authorization in memory. A private pairing code appears in your terminal. Neither the device authorization nor the pairing code is an MCP output.
- The broker requests a fresh release result each time and verifies the approved account, tenant, environment and output fields. The public result contains only a decision or the release state, build and test counts. Your MCP client can retain those results under its own settings.
- Local access lasts up to five minutes and can end sooner. Revocation cannot undo a request already sent. If sign-out or revocation fails, stop your clients and use **Revoke access** and **Sign out** at the portal. A crash can leave remote access active until expiry.

## Report a problem

Use [private security reporting](https://github.com/AaronEliasZachariah/audens-pass/security/advisories/new) for security concerns. Avoid posting sensitive information in public issues. Share only the step, platform and public result category. Never send a pairing code, passkey, password, clipboard, browser profile, session, terminal dump or protocol trace. Disable debug logging during use.
