"""Only the owner loop can authorize. One worker owns every browser object."""

from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError
import threading
import time

from .contract import safe_reply


class Broker:
    def __init__(self, reader, lifetime=300, clock=time.monotonic, wall=time.time):
        if not 1 <= lifetime <= 900:
            raise ValueError("Grant must last 1–900 seconds")
        self.reader = reader
        self.lifetime = lifetime
        self.clock, self.wall = clock, wall
        self.mu = threading.RLock()
        self.state = "locked"
        self.epoch = 0
        self.inflight = False
        self.verified = False
        self.closed = False
        self.quarantined = False
        self.pumping = False
        self.stats = Counter()
        self.audit = deque(maxlen=64)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reader")

    def _record(self, code):
        self.stats[code] += 1
        self.audit.append(code)

    def _drop(self, new):
        self.epoch += 1
        if self.state == "granted":
            self.pool.submit(self._cleanup)
        self.verified = False
        self.state = new
        self._record(new)

    def _cleanup(self):
        try:
            self.reader.close()
        except Exception:
            with self.mu:
                self.quarantined = True
                self.state = "locked"
                self.epoch += 1
                self._record("unavailable")

    def pump(self):
        with self.mu:
            self._tick()
            if (
                self.state == "granted"
                and not self.pumping
                and not self.inflight
                and hasattr(self.reader, "pump")
            ):
                self.pumping = True
                self.pool.submit(self._pump, self.epoch)

    def _pump(self, epoch):
        try:
            with self.mu:
                if epoch != self.epoch:
                    return
            self.reader.pump()
        except Exception:
            with self.mu:
                if self.epoch == epoch:
                    self._drop("revoked")
        finally:
            with self.mu:
                self.pumping = False

    def _tick(self):
        if self.state in ("granted", "approval_required"):
            elapsed = (self.clock() - self.started, self.wall() - self.started_wall)
            limit = self.lifetime if self.state == "granted" else 90
            if min(elapsed) < 0 or max(elapsed) >= limit:
                self._drop("expired")

    def owner(self, operation):
        with self.mu:
            self._tick()
            if self.closed or self.quarantined:
                return "locked"
            if operation in ("lock", "revoke"):
                self._drop("locked" if operation == "lock" else "revoked")
            elif operation == "unlock" and self.state not in (
                "granted",
                "approval_required",
            ):
                self._drop("idle")
            elif self.state == "approval_required":
                if operation == "deny":
                    self._drop("denied")
                elif operation == "approve":
                    self.started, self.started_wall = self.clock(), self.wall()
                    self._drop("granted")
            return self.state

    def call(self, op):
        with self.mu:
            self._tick()
            if self.closed or self.quarantined:
                return {"code": "unavailable"}
            if op == "status":
                return {"code": self.state}
            if op == "request":
                if self.state == "idle":
                    self.started, self.started_wall = self.clock(), self.wall()
                    self._drop("approval_required")
                return {"code": self.state}
            if op == "release":
                if self.state in ("granted", "approval_required"):
                    self._drop("revoked")
                return {"code": self.state}
            if op not in ("read", "signin"):
                self._record("policy_denied")
                return {"code": "policy_denied"}
            if self.state != "granted":
                return {"code": self.state}
            if self.inflight:
                return {"code": "busy"}
            epoch = self.epoch
            self.inflight = True
            task = self.pool.submit(self._read, epoch, op)
        try:
            reply = task.result(timeout=25)
            with self.mu:
                self._tick()
                if (
                    reply["code"] in ("signed_in", "reused", "ready", "blocked")
                    and self.epoch != epoch
                ):
                    return {"code": "expired" if self.state == "expired" else "revoked"}
                return reply
        except TimeoutError:
            with self.mu:
                if epoch == self.epoch:
                    self._drop("expired")
            return {"code": "unavailable"}

    def _current(self, epoch):
        with self.mu:
            self._tick()
            return self.state == "granted" and self.epoch == epoch

    def _read(self, epoch, op):
        try:
            with self.mu:
                self._tick()
                if self.epoch != epoch:
                    return {"code": "revoked"}
            try:
                if hasattr(self.reader, "permitted"):
                    self.reader.permitted = lambda: self._current(epoch)
                result = self.reader.read()
                if isinstance(result, tuple):
                    state, build, passed, total = result
                    reply = safe_reply(
                        dict(code=state, build=build, passed=passed, total=total)
                    )
                elif result in ("owner_signin_required", "site_expired", "unavailable"):
                    reply = {"code": result}
                else:
                    reply = {"code": "unverified"}
            except Exception:
                reply = {"code": "unverified"}
            with self.mu:
                self._tick()
                if self.epoch != epoch:
                    return {"code": "expired" if self.state == "expired" else "revoked"}
                code = reply["code"]
                if code in ("ready", "blocked"):
                    if op == "signin":
                        reply = {"code": "reused" if self.verified else "signed_in"}
                    self.verified = True
                elif code != "owner_signin_required":
                    self._drop("expired" if code == "site_expired" else "revoked")
                self._record(reply["code"])
                return reply
        finally:
            with self.mu:
                self.inflight = False

    def close(self):
        with self.mu:
            if self.closed:
                return
            self._drop("locked")
            self.closed = True
        self.pool.shutdown(wait=True)
