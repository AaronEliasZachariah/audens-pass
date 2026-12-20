"""Data boundary shared by the two readers and both sides of IPC."""

from html.parser import HTMLParser
import re

CODES = frozenset(
    """locked idle approval_required denied granted revoked expired policy_denied
ready blocked site_expired unverified busy unavailable owner_signin_required invalid signed_in reused""".split()
)
OPERATIONS = frozenset(("status", "request", "signin", "read", "release", "reject"))
Result = tuple[str, int, int, int] | str


def valid_counts(state, build, passed, total):
    return (
        state in ("ready", "blocked")
        and all(type(i) is int for i in (build, passed, total))
        and 1 <= build <= 999999
        and 0 <= passed <= total <= 9999
        and total > 0
        and (state != "ready" or passed == total)
    )


def safe_reply(data):
    """Reconstruct the exact public result. Never forward unknown fields."""
    if type(data) is dict:
        code = data.get("code")
        if type(code) is str and code in CODES:
            if code not in ("ready", "blocked") and len(data) == 1:
                return {"code": code}
            counts = [data.get(k) for k in ("build", "passed", "total")]
            if len(data) == 4 and valid_counts(code, *counts):
                return dict(
                    code=code, build=counts[0], passed=counts[1], total=counts[2]
                )
    return {"code": "unverified"}


class _Marker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.markers = []
        self.unsafe = False

    def handle_starttag(self, tag, attrs):
        if tag in ("iframe", "frame", "object", "embed", "base", "script", "template"):
            self.unsafe = True
        if tag == "meta" and "http-equiv" in dict(attrs):
            self.unsafe = True
        if ("id", "release") in attrs:
            if len(dict(attrs)) != len(attrs):
                self.unsafe = True
            self.markers.append(dict(attrs))


def parse_release(html: str) -> Result:
    if not isinstance(html, str) or len(html) > 65536:
        return "unverified"
    parser = _Marker()
    try:
        parser.feed(html)
        parser.close()
        if parser.unsafe or len(parser.markers) != 1:
            return "unverified"
        fields = parser.markers[0]
        if any(
            fields.get(k) != v
            for k, v in {
                "data-account": "qa-reader",
                "data-tenant": "lab",
                "data-environment": "sandbox",
            }.items()
        ):
            return "unverified"
        state = fields["data-state"]
        values = [fields["data-" + k] for k in ("build", "passed", "total")]
        if any(not re.fullmatch(r"0|[1-9][0-9]{0,5}", v) for v in values):
            return "unverified"
        numbers = [int(v) for v in values]
        if valid_counts(state, *numbers):
            return state, *numbers
    except (ValueError, TypeError, KeyError, AssertionError):
        pass
    return "unverified"
