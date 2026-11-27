"""Laptop diagnostics for the dashboard: battery (Windows power API) and graphics card (nvidia-smi).
Nothing here touches the network."""
import ctypes
import subprocess


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def battery():
    """{'percent': 0-100 or None, 'charging': bool}, or None off Windows."""
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return None
    s = _PowerStatus()
    if not windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None
    return {"percent": None if s.BatteryLifePercent == 255 else s.BatteryLifePercent,  # 255 = unknown
            "charging": s.ACLineStatus == 1}


def gpu():
    """{'used_mib', 'total_mib', 'temp_c'} for the NVIDIA card, or None if it can't be read."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,temperature.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
        used, total, temp = (int(x) for x in out.stdout.splitlines()[0].split(","))
        return {"used_mib": used, "total_mib": total, "temp_c": temp}
    except Exception:
        return None
