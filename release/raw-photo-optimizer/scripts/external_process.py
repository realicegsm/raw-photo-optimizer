import os
import subprocess
import sys


def run_external(command, **kwargs):
    if not getattr(sys, "frozen", False):
        return subprocess.run(command, **kwargs)

    env = os.environ.copy()
    if sys.platform.startswith("linux"):
        original = env.get("LD_LIBRARY_PATH_ORIG")
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original

    if sys.platform != "win32":
        return subprocess.run(command, env=env, **kwargs)

    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.SetDllDirectoryW.argtypes = [ctypes.c_wchar_p]
    kernel32.SetDllDirectoryW.restype = ctypes.c_int
    if not kernel32.SetDllDirectoryW(None):
        raise ctypes.WinError()
    try:
        return subprocess.run(command, env=env, **kwargs)
    finally:
        if not kernel32.SetDllDirectoryW(getattr(sys, "_MEIPASS")):
            raise ctypes.WinError()
