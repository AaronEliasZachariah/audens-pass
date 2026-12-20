# Audens Pass · optional Chrome companion

This experimental Manifest V3 popup helps the owner confirm one sign-in step after their browser or extension fills the form. It has no access to the local MCP broker. This version never reads field contents. It cannot approve an agent request or establish whether the site has signed the owner in.

## Operation

Use a dedicated, authorized, normal Chrome profile with one password manager. For a controlled test, package only `manifest.json`, `popup.html`, `popup.css`, `popup.js` and `step.js` together at the root. No build is needed. An operator can load that folder as an unpacked extension in a dedicated development profile where policy permits it. This release has no Chrome Web Store listing. Avoid installing a development build in a personal profile.

1. Sign in through the site's normal form using the intended profile and password manager. The owner handles matching, unlocking and any requested second factor in place. For Bitwarden, prefer the matching inline item. For Google Password Manager, use the intended suggestion. Never share account details with the agent.
2. Before submitting, check the foreground tab, exact site and intended account. Invoke Audens Pass from the extensions toolbar. The popup uses [activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab) and [scripting](https://developer.chrome.com/docs/extensions/reference/api/scripting) for that invocation. It checks only the top-level form at one of the exact addresses below.
3. If available, confirm the displayed account yourself with the checkbox and click the named step once. The companion rechecks the tab, document and form before one click. A dispatched click may lead to a normal site request, challenge, error or navigation. Verify the outcome directly on the site. Reuse and revocation require a separate, authorized broker integration.

| Exact HTTPS address | Decision |
|---|---|
| `https://monkeytype.com/login` | One visible sign-in form with an email field and a current-password field. Both must report native Chrome autofill and valid state. The form must have a single matching **Sign in** submit button. Registration forms stay untouched. |
| `https://login.mathworks.com/embedded-login/signin.html` | One visible email step with native autofill and a valid, non-empty signal. **Next** only. A password step always requires separate site interaction. |
| `https://app.utrsports.net/login` | Owner handoff only. The password-only step cannot establish the account. No script injection or submission. |

No other URLs, including query or fragment variants, are eligible. A native submit requires POST to the same origin without URL parameters. If the page relies on a JavaScript submit handler and leaves the form's native method at GET, use the website directly. Unsupported controls, disabled actions, ambiguous forms, invisible controls, extra steps and missing autofill flags also need the owner. An extension can fill successfully without triggering Chrome's `:autofill` signal. The popup cannot infer a locked vault, identify the provider or certify the account from that signal.

## Boundaries

The manifest requests no persistent host permissions, background worker, storage or cookie access. The extension makes no independent network requests, has no credential fields, reads no input contents, and never fills or exports data. It compares button labels and structural field state. Browser permissions are technically broader than these checks. Use reviewed code and an isolated, test-only profile. A compromised website can change a form after inspection. Never use an unexpected account or page.

The normal browser and the owner remain the trust boundary. Keep the broker's Playwright traffic interception away from the password manager. In our isolated test, a blanket route block also prevented this popup's own CSS and scripts from loading. An extension worker starting is insufficient evidence of a usable popup.

## Test coverage

We checked popup behavior and form guards in a disposable Chrome for Testing profile with synthetic pages. Native autofill, real toolbar activation and the result of a real sign-in through this helper remain unverified. This experiment is independent of the broker.
