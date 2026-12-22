# Audens Pass

Audens Labs · Developer preview 0.2.0 · [Product site](https://audens-pass.robust-reed-0627.chatgpt.site)

Let a local MCP client ask whether a sample release passed. Sign in to the [QA portal](https://audens-pass-qa.aaronzach11.workers.dev/) in your own browser and decide whether to share the release result for up to five minutes. Only build number, readiness and test counts are available.

This preview supports one hosted sandbox. Use the passkey provider offered by your browser, which may include Bitwarden or Google Password Manager. Provider availability depends on your browser, device and settings. The preview cannot inspect your password manager or sign agents into other websites.

## Signing into other websites

Use the browser’s normal owner handoff and existing password manager. The MCP tools authenticate only to the QA portal. The [optional Chrome companion](extension/README.md) does not communicate with MCP or autofill any credentials. See [the cross-agent handoff contract](docs/website-signin-handoff.md) before testing ChatGPT or Claude.

## Setup

Use Python 3.12 and a private virtual environment. Linux is the reference platform. Windows pipe support is experimental. Keep both terminals and the MCP client on the same OS and user account. WSL and Windows use different local channels.

Download `audens-pass-0.2.0.zip` from the product site, verify the published SHA-256 and review the source. From the download directory, run the following in terminal A.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ./audens-pass-0.2.0.zip
audens-pass
```

On Windows PowerShell, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` for the first two steps. Leave the broker running in your private terminal. Never share this terminal with an agent or record its output.

In terminal B, activate the same environment and run `audens-pass-check status`. The initial response should be `status locked`.

| Where | Action | Expected result |
|---|---|---|
| A | `unlock` | Ready to receive requests |
| B | `audens-pass-check request` | Approval required |
| A | `approve` | Grants the displayed scope to **all** attached clients |
| B | `audens-pass-check signin` | Owner sign-in required |
| A | Read your private code | Use it only at the QA portal on the exact domain printed in terminal A |
| Browser | Create a QA passkey or sign in. Enter your own code, review the scope and approve | The portal shows the time remaining |
| B | `audens-pass-check signin read signin read` | Verified release, then reuse and the same result |
| B | `audens-pass-check release read` | Both calls report revoked |
| A | `quit` | Local broker closes and requests remote revocation |

The operator may also type `status`, `deny`, `lock` or `revoke` in terminal A. Pending local requests expire after 90 seconds. The five-minute local grant starts at approval, including time used to pair. A fresh grant requires a fresh code. Expired grants never renew automatically. If the portal still shows active access after early revocation, refresh the page and revoke there if necessary.

## Connect your MCP client

Use an absolute path to the installed `audens-pass-mcp` executable. Find it with `command -v audens-pass-mcp` in the activated environment or `(Get-Command audens-pass-mcp).Source` on Windows. Only give clients the adapter command. Keep the owner console under your control.

```json
{
  "mcpServers": {
    "audens-pass": {
      "command": "/absolute/path/to/.venv/bin/audens-pass-mcp"
    }
  }
}
```

For Windows use the full path to `.venv\Scripts\audens-pass-mcp.exe` with JSON escaping. The default channel is `qa`. If you change `ASI_CHANNEL`, use the same short lower-case channel name for the owner and clients. Channel names are public.

Ask the client to check access, request sandbox permission once if idle, then wait for approval. After the owner pairs, retry sign-in and read the release. The available tools are `access_status`, `request_access`, `ensure_sign_in`, `check_release` and `relinquish`. The last one stops access for everyone on the channel.

## Finish

While signed in, choose **Delete QA account** to delete the account and end access. Remove the matching passkey separately in your manager. To keep the account, choose **Sign out and revoke** instead. Uninstall with `python -m pip uninstall audens-pass` in the virtual environment after closing the broker and clients. See [security and data handling](SECURITY.md) for the limits of this preview.
