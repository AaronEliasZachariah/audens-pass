# Audens Pass: website sign-in handoff

**The MCP connector is for the Audens QA sandbox only.** It cannot open a website, unlock a vault, autofill an account, or sign into a third-party site. The optional Chrome popup is a separate experiment: an owner opens it, confirms the current site/account, and may authorize one supported step. It is neither a browser connector nor a credential relay.

## Host-neutral behavior

If your client discovers the Audens MCP connector, call `website_sign_in_help` with no arguments for a machine-readable handoff result. The result is guidance, not a request sent to the browser or proof of login. If that tool is absent, follow the same steps below.

1. Open only the expected website in the intended browser profile. If a site-appropriate signed-in screen is already visible, continue without requesting authentication. Do not infer success from a filled form or a dispatched click.
2. If the login form or an identity-provider challenge appears, request the host's normal browser takeover. If no takeover is available, ask the owner to finish directly in that browser and wait. Do not call the QA connector for website authentication.
3. The owner checks the site and account and uses the password manager or passkey provider the browser offers. The owner completes unlocking, autofill, submission and any additional verification in place. Never ask for a secret in chat or copy it from the form. Do not change password-manager or browser security settings.
4. Resume in the same tab/profile and verify the expected signed-in landing page without collecting credentials. Report a clear outcome: signed in, owner action still needed, or unavailable. Respect denial; do not automatically retry a rejected login.

| Host | Today |
| --- | --- |
| ChatGPT computer use | Use its supported browser handoff where available. [Cloud browser guidance](https://help.openai.com/en/articles/20001280-using-cloud-browser-in-chatgpt). Local password managers are not assumed to exist in a cloud profile. |
| Claude computer use | Use the owner's normal takeover flow if the host provides one, or pause for the owner. See [Claude in Chrome](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome). Validate the exact integration before advertising support. |
| Other agents | Same manual handoff path if they can resume in that browser. No universal unattended capability is claimed. |

Local HTTP router pages, unknown origins, multi-step sign-in, and password-only forms remain owner-managed. Use an authorised local session; do not expose router management to the internet or change transport/security settings for this workflow.

## Release gate

Test owner takeover and return for both host products with a disposable account on an HTTPS fixture, first with Google Password Manager and then with Bitwarden if the host/profile supports it. Confirm the agent resumes in the same browser and positively verifies a signed-in page. Also test wrong origin, denial, locked provider, rejection and MFA. None may yield a secret in output or a false success. Report each host/provider combination individually; a mock, filled form or a signed-in session started by an unrelated tool is not evidence. Treat the local router as a separate owner-handoff compatibility check, not as a production release gate for autonomous login.
