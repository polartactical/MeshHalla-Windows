"""Single-owner ctypes facade over the Android companion protocol engine."""
import ctypes as C
import json
import os
from pathlib import Path
import sys


def library_path():
    override = os.environ.get("MESHHALLA_CORE")
    if override:
        return Path(override)
    root = Path(__file__).resolve().parent.parent
    name = "meshhalla_core.dll" if sys.platform == "win32" else "libmeshhalla_core.so"
    candidates = [
        root / name, root / "build" / "Release" / name, root / "build" / name,
        Path(getattr(sys, "_MEIPASS", root)) / name,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Protocol DLL not found. Run setup-windows.bat or build CMake first.")


class Core:
    def __init__(self, salt):
        self.lib = C.CDLL(str(library_path()))
        ptr = C.c_void_p
        data = C.POINTER(C.c_uint8)
        for name, result, args in [
            ("create", ptr, [C.c_char_p]), ("destroy", None, [ptr]),
            ("connect", C.c_int, [ptr, C.c_char_p]), ("disconnect", C.c_int, [ptr]),
            ("frame", C.c_int, [ptr, data, C.c_size_t]),
            ("tick", C.c_int, [ptr]), ("poll", C.c_int, [ptr, data, C.c_size_t]),
            ("snapshot", C.c_char_p, [ptr]), ("open_dm", C.c_int, [ptr, C.c_char_p]),
            ("send", C.c_int, [ptr, C.c_char_p, C.c_char_p, C.c_char_p]),
            ("advert", C.c_int, [ptr, C.c_int]), ("mark_read", C.c_int, [ptr, C.c_char_p]),
        ]:
            fn = getattr(self.lib, "mh_" + name)
            fn.restype = result
            fn.argtypes = args
        self.handle = self.lib.mh_create(salt.encode("ascii"))
        if not self.handle:
            raise RuntimeError("Cannot allocate companion core")

    def _call(self, name, *args):
        if not self.handle:
            raise RuntimeError("Core already closed")
        value = getattr(self.lib, "mh_" + name)(self.handle, *args)
        if value is None or (isinstance(value, int) and value < 0):
            raise RuntimeError("Native protocol error: " + name)
        return value

    def connect(self, name):
        self._call("connect", name.encode("utf-8"))

    def disconnect(self):
        self._call("disconnect")

    def frame(self, frame):
        if not 0 < len(frame) <= 4096:
            raise ValueError("Unexpected BLE notification length")
        buf = (C.c_uint8 * len(frame)).from_buffer_copy(frame)
        self._call("frame", buf, len(frame))

    def tick(self):
        self._call("tick")

    def poll(self):
        buf = (C.c_uint8 * 4096)()
        size = self._call("poll", buf, len(buf))
        return bytes(buf[:size]) if size else None

    def snapshot(self):
        def clean(value):
            # Radio labels/messages can contain malformed UTF-8 or surrogate
            # code points. Keep them displayable without letting Tk/SQLite fail.
            if isinstance(value,str):return value.encode("utf-8","replace").decode("utf-8")
            if isinstance(value,list):return [clean(v) for v in value]
            if isinstance(value,dict):return {k:clean(v) for k,v in value.items()}
            return value
        return clean(json.loads(self._call("snapshot")))

    def open_dm(self, key):
        return bool(self._call("open_dm", key.encode("ascii")))

    def send(self, conv, identity, text):
        raw = text.encode("utf-8")
        if not raw or len(raw) > 150 or b"\0" in raw or not text.strip():
            return False
        return bool(self._call("send", conv.encode(), identity.encode(), raw))

    def advert(self, flood):
        return bool(self._call("advert", int(flood)))

    def mark_read(self, conv):
        self._call("mark_read", conv.encode())

    def close(self):
        if self.handle:
            self.lib.mh_destroy(self.handle)
            self.handle = None
