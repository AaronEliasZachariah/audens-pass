// Runs in Chrome's isolated world, in the selected main document only.
// Return categories exclusively. The popup never receives DOM nodes or page text.
function audensStep(expected, submit) {
  "use strict";
  const monkey = "https://monkeytype.com/login";
  const math = "https://login.mathworks.com/embedded-login/signin.html";
  if ((expected !== monkey && expected !== math) || window !== window.top ||
      location.href !== expected || document.visibilityState !== "visible" ||
      document.readyState === "loading") return "changed";

  function visible(node) {
    return node && node.isConnected &&
      !node.closest("[hidden], [inert], [aria-hidden=true]") &&
      !node.matches(":disabled") &&
      node.checkVisibility({checkOpacity:true, checkVisibilityCSS:true}) &&
      node.getClientRects().length > 0;
  }
  function unique(scope, selector) {
    const nodes = scope.querySelectorAll(selector);
    return nodes.length === 1 ? nodes[0] : null;
  }
  const anchor = unique(document, expected === monkey
    ? 'form input[autocomplete="current-password"]'
    : 'form input[type="email"][name="email"]');
  if (!visible(anchor) || !anchor.form) return "manual";
  const form = anchor.form;
  const email = unique(form, 'input[name="email"]');
  if (!visible(email) || email.form !== form || anchor.closest("form") !== form ||
      form.querySelector('input[autocomplete="new-password"]') ||
      document.querySelector("base[target],base[href]")) return "manual";

  if (expected === monkey) {
    if (anchor.type !== "password" || unique(form, 'input[type="password"]') !== anchor ||
        !["text", "email"].includes(email.type)) return "manual";
  } else if (anchor !== email || form.querySelector('input[type="password"]')) {
    return "manual";
  }

  const buttons = Array.from(form.querySelectorAll("button")).filter(button => {
    if (button.form !== form || !visible(button)) return false;
    const label = button.innerText.trim().replace(/\s+/g, " ").toLowerCase();
    return expected === monkey
      ? button.matches('button[type="submit"]') && label === "sign in"
      : label === "next";
  });
  if (buttons.length !== 1) return "manual";
  const button = buttons[0];
  const target = button.formTarget || form.target;
  const action = new URL(button.hasAttribute("formaction") ? button.formAction : form.action, location.href);
  const method = button.hasAttribute("formmethod") ? button.formMethod : form.method;
  if (action.origin !== location.origin || action.href !== action.origin + action.pathname ||
      (target && target !== "_self") || button.matches('[aria-disabled="true"]') ||
      (button.type === "submit" && method !== "post")) return "manual";

  // A password manager may fill without Chrome exposing a native autofill flag.
  // In that case leave submission to the owner. Never inspect an input's contents.
  if (!email.matches(":autofill:valid") ||
      (expected === monkey && !anchor.matches(":autofill:valid"))) return "owner";
  if (expected === math && !email.required &&
      !(email.hasAttribute("placeholder") && !email.matches(":placeholder-shown"))) {
    return "owner";
  }
  if (submit !== true) return "ready";
  button.click();
  return "attempted";
}
