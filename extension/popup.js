"use strict";

const sites = new Map([
  ["https://monkeytype.com/login", ["monkeytype.com", "Sign in"]],
  ["https://login.mathworks.com/embedded-login/signin.html", ["login.mathworks.com", "Next"]],
  ["https://app.utrsports.net/login", ["app.utrsports.net", null]]
]);
const byId = id => document.getElementById(id);
const match = byId("match");
const go = byId("go");
let pending = null;

function show(title, message) {
  byId("site").textContent = "";
  pending = null;
  go.disabled = true;
  match.checked = false;
  byId("confirm").hidden = true;
  byId("heading").textContent = title;
  byId("status").textContent = message;
}
function manual() {
  show("Continue on the site", "This page does not match the supported form. Check the address and finish the sign-in yourself.");
}
function changed() {
  show("Check the active tab", "The tab changed or access is unavailable. Open Audens Pass again on the intended sign-in page.");
}
async function active() {
  const tabs = await chrome.tabs.query({active:true, currentWindow:true});
  const tab = tabs[0];
  if (tabs.length !== 1 || tab.pendingUrl || tab.status !== "complete" ||
      tab.incognito || tab.discarded || !tab.active) return null;
  const win = await chrome.windows.get(tab.windowId);
  return win.focused && win.type === "normal" && win.state !== "minimized" ? tab : null;
}

async function check(prior = null) {
  const tab = await active();
  if (!tab || (prior && (prior.tabId !== tab.id || prior.url !== tab.url ||
      prior.windowId !== tab.windowId))) return changed();
  const entry = sites.get(tab.url);
  if (!entry) {
    show("Sign-in needs the owner", "Audens Pass cannot operate this page. Use the tab’s normal sign-in with your existing password manager, then return control to the agent. The agent should verify the signed-in page; never send it your password or verification code.");
    return;
  }
  const [host, action] = entry;
  if (!action) {
    show("Check the account yourself", "UTR Sports can show a password-only step. Audens Pass cannot confirm the account here. Finish directly on the site.");
    return;
  }
  const rows = await chrome.scripting.executeScript({
    target: prior ? {tabId: tab.id, documentIds:[prior.documentId]} : {tabId:tab.id, frameIds:[0]},
    world:"ISOLATED", func:audensStep, args:[tab.url, !!prior]
  });
  const row = rows[0];
  if (rows.length !== 1 || row.frameId !== 0 || !row.documentId ||
      (prior && row.documentId !== prior.documentId)) return changed();
  if (row.result === "owner") {
    show("Finish with your password manager", "Chrome could not confirm autofill for this step. Check the account, then continue on the site. You can also reopen this popup after filling.");
    return;
  }
  if (!prior && row.result === "ready") {
    show(action === "Next" ? "Confirm the email step" : "Confirm sign-in",
      "This will click “" + action + "” once. Complete any further prompts on the site.");
    byId("site").textContent = host;
    byId("confirm").hidden = false;
    go.textContent = action;
    pending = {tabId:tab.id, windowId:tab.windowId, documentId:row.documentId, url:tab.url};
    return;
  }
  if (prior && row.result === "attempted") {
    show("Step requested", "Check the result on the site. Audens Pass has not verified a completed login.");
    return;
  }
  if (row.result === "changed") return changed();
  manual();
}

match.addEventListener("change", event => {
  go.disabled = !event.isTrusted || !match.checked || !pending;
});
go.addEventListener("click", event => {
  if (!event.isTrusted || !match.checked || go.disabled || !pending) return;
  const prior = pending;
  show("Checking again", "Verifying the same tab, document and form.");
  check(prior).catch(changed);
});
check().catch(changed);
