"""One-time setup: draws N's icon (N.ico) and adds "N" shortcuts to the Desktop and the Start menu.

Run:  python make_shortcuts.py
The shortcuts start N.pyw with pythonw, so the launcher opens without a console window.
"""
import math
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ICON = HERE / "N.ico"


def png(size, pixel):
    """Encode an RGBA image as PNG with only the standard library. pixel(x, y) -> (r, g, b, a)."""
    raw = b"".join(b"\0" + b"".join(bytes(pixel(x, y)) for x in range(size)) for y in range(size))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def reactor(x, y, size=256):
    """The HUD's reactor: dark disc, red and amber rings, bright core."""
    c = size / 2
    d = math.hypot(x + .5 - c, y + .5 - c) / c  # 0 at centre, 1 at the edge
    angle = math.atan2(y - c, x - c)

    def ring(r, w):  # soft-edged ring strength 0..1
        return max(0.0, 1 - abs(d - r) / w)

    if d > 1:
        return (0, 0, 0, 0)
    edge = min(1.0, (1 - d) * 40)  # smooth outer edge
    r, g, b = 11, 6, 5  # background disc
    glow = max(0.0, 1 - d / 0.45) ** 2  # core glow
    r, g, b = r + 240 * glow, g + 80 * glow, b + 50 * glow
    dashes = 1.0 if math.sin(angle * 12) > -0.3 else 0.0  # segmented amber ring
    for strength, col in ((ring(0.88, 0.05), (255, 90, 67)), (ring(0.70, 0.07) * dashes, (255, 173, 92)),
                          (ring(0.52, 0.03), (255, 90, 67)), (ring(0.16, 0.10), (255, 242, 224))):
        r, g, b = (r * (1 - strength) + col[0] * strength, g * (1 - strength) + col[1] * strength,
                   b * (1 - strength) + col[2] * strength)
    return (min(255, int(r)), min(255, int(g)), min(255, int(b)), int(255 * edge))


def make_icon():
    data = png(256, reactor)
    # an .ico holding one 256x256 PNG image (supported since Windows Vista)
    ICON.write_bytes(struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(data), 22) + data)


def make_shortcut(folder):
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    link = Path(folder) / "N.lnk"
    ps = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{link}'); "
          f"$s.TargetPath = '{pythonw}'; $s.Arguments = '\"{HERE / 'N.pyw'}\"'; "
          f"$s.WorkingDirectory = '{HERE}'; $s.IconLocation = '{ICON},0'; "
          f"$s.Description = 'N, your personal assistant'; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return link


if __name__ == "__main__":
    make_icon()
    desktop = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                             capture_output=True, text=True).stdout.strip()  # may be inside OneDrive
    start_menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
    for folder in (desktop, start_menu):
        print("Shortcut:", make_shortcut(folder))
    print("Done. Open N from the Desktop or the Start menu.")
