"""Windows-only local pipe. Restrict the DACL to the owner and reject remote clients."""

import threading
import time

import pywintypes
import win32api
import win32file
import win32pipe
import win32security

# Constants from winbase.h, including those absent from some pywin32 builds.
_LOCAL_ONLY = 0x08
_FIRST_INSTANCE = 0x00080000
_IDENTIFICATION_ONLY = 0x00110000


def _acl():
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), 8)
    sid = win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    acl = win32security.ACL()
    acl.AddAccessAllowedAce(win32security.ACL_REVISION, 0x001F01FF, sid)
    attrs = pywintypes.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR.SetSecurityDescriptorDacl(True, acl, False)
    return attrs


def _receive(handle, n, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        _, available, _ = win32pipe.PeekNamedPipe(handle, 0)
        if available:
            if available > n:
                raise ValueError
            payload = win32file.ReadFile(handle, available)[1]
            if payload.endswith(b"\n") and payload.count(b"\n") == 1:
                return payload[:-1]
            raise ValueError
        time.sleep(0.01)
    raise TimeoutError


def exchange_pipe(path, message):
    win32pipe.WaitNamedPipe(path, 1500)
    handle = win32file.CreateFile(
        path, 0xC0000000, 0, None, 3, _IDENTIFICATION_ONLY, None
    )
    try:
        win32file.WriteFile(handle, message)
        return _receive(handle, 256, 30)
    finally:
        handle.Close()


class PipePool:
    def __init__(self, path):
        self.handles = []
        for i in range(4):
            self.handles.append(
                win32pipe.CreateNamedPipe(
                    path,
                    win32pipe.PIPE_ACCESS_DUPLEX | (0 if i else _FIRST_INSTANCE),
                    win32pipe.PIPE_TYPE_MESSAGE
                    | win32pipe.PIPE_READMODE_MESSAGE
                    | win32pipe.PIPE_NOWAIT
                    | _LOCAL_ONLY,
                    4,
                    512,
                    512,
                    1500,
                    _acl(),
                )
            )

    def serve(self, stop, dispatch):
        workers = [
            threading.Thread(target=self._loop, args=(h, stop, dispatch))
            for h in self.handles
        ]
        for t in workers:
            t.start()
        for t in workers:
            t.join()

    def _loop(self, h, stop, dispatch):
        try:
            while not stop.wait(0.02):
                try:
                    if win32pipe.ConnectNamedPipe(h, None) != 535:
                        continue
                except pywintypes.error as exc:
                    if exc.winerror == 536:  # listening
                        continue
                    if exc.winerror != 535:  # already connected
                        try:
                            win32pipe.DisconnectNamedPipe(h)
                        except pywintypes.error:
                            pass
                        continue
                try:
                    reply = dispatch(_receive(h, 17, 1))
                    win32file.WriteFile(h, reply)
                    # Allow the client to drain its reply, without an unbounded flush.
                    end = time.monotonic() + 1
                    while time.monotonic() < end and not stop.wait(0.01):
                        win32pipe.PeekNamedPipe(h, 0)
                except (pywintypes.error, ValueError, TimeoutError):
                    pass
                finally:
                    try:
                        win32pipe.DisconnectNamedPipe(h)
                    except pywintypes.error:
                        pass
        finally:
            h.Close()
