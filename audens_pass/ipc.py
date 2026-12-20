"""Owner-local transport. One short fixed command per connection. No remote RPC."""

import json
import os
from pathlib import Path
import re
import socket
import stat
import threading

from .contract import OPERATIONS, safe_reply


def address(channel):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", channel):
        raise ValueError("Use a short lower-case channel name")
    if os.name == "nt":
        return r"\\.\pipe\AudensAgentSignin-" + channel
    root = Path("/tmp") / f"audens-signin-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise PermissionError("Channel directory is not private")
    return str(root / (channel + ".sock"))


def receive(reader, limit):
    data = bytearray()
    while len(data) <= limit:
        chunk = reader(limit + 1 - len(data))
        if not chunk:
            break
        data.extend(chunk)
        if b"\n" in data:
            if data[-1:] != b"\n" or data.count(b"\n") != 1:
                break
            return bytes(data[:-1])
    raise ValueError("Invalid framing")


def exchange(channel, op):
    try:
        if op not in OPERATIONS:
            return {"code": "invalid"}
        path = address(channel)
        message = op.encode("ascii") + b"\n"
        if os.name == "nt":
            from .winpipe import exchange_pipe

            result = exchange_pipe(path, message)
        else:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
                conn.settimeout(30)
                conn.connect(path)
                conn.sendall(message)
                result = receive(conn.recv, 256)
        return safe_reply(json.loads(result))
    except Exception:
        return {"code": "unavailable"}


class Listener:
    def __init__(self, channel, broker):
        self.path = address(channel)
        self.broker = broker
        self.end = threading.Event()
        self.workers = []
        self.listen = None
        if os.name == "nt":
            from .winpipe import PipePool

            self.pipes = PipePool(self.path)
            target = self.pipes.serve
            self.main = threading.Thread(target=target, args=(self.end, self.dispatch))
        else:
            self.listen = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.listen.bind(self.path)
            self.listen.listen(8)
            self.listen.settimeout(0.1)
            self.main = threading.Thread(target=self._serve)
        self.main.start()

    def dispatch(self, command):
        op = command.decode("ascii")
        data = self.broker.call(op if op in OPERATIONS else "reject")
        return json.dumps(safe_reply(data)).encode("ascii") + b"\n"

    def _handle(self, conn):
        with conn:
            try:
                conn.settimeout(1)
                raw = receive(conn.recv, 16)
                conn.sendall(self.dispatch(raw))
            except (OSError, ValueError):
                pass

    def _serve(self):
        while not self.end.is_set():
            try:
                conn, _ = self.listen.accept()
            except TimeoutError:
                continue
            self.workers = [t for t in self.workers if t.is_alive()]
            if len(self.workers) >= 8:
                conn.close()
                continue
            thread = threading.Thread(target=self._handle, args=(conn,))
            self.workers.append(thread)
            thread.start()

    def close(self):
        self.end.set()
        self.main.join()
        for t in self.workers:
            t.join()
        if self.listen:
            self.listen.close()
            Path(self.path).unlink(missing_ok=True)
