"""Uygulama simgesini (1024x1024 PNG) yalnız stdlib ile üretir: koyu yuvarlak kare üzerinde birbirine bağlı
üç işçi düğümü (claude turuncu, codex yeşil, agy mavi). Kullanım: python3 ikon.py CIKTI.png
Sonra: cd masaustu && npx tauri icon ../araclar/app-icon.png"""
import math
import struct
import sys
import zlib

N = 1024
SS = 2  # kenar yumuşatma için alt örnekleme


def karis(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))


def kare_icinde(x, y, r=0.22 * N, pay=0.06 * N):
    """Yuvarlak kare (macOS simge ızgarasına yakın kenar boşluğu)."""
    x0, x1 = pay, N - pay
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, x0 + r), x1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r and x0 <= x <= x1 and x0 <= y <= x1


DUGUMLER = [((0.50, 0.30), (0.85, 0.47, 0.34)),   # claude
            ((0.29, 0.67), (0.20, 0.78, 0.55)),   # codex
            ((0.71, 0.67), (0.30, 0.55, 0.98))]   # agy
R_DUGUM = 0.105 * N
CIZGI = 0.028 * N


def seg_uzaklik(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def renk(x, y):
    if not kare_icinde(x, y):
        return (0, 0, 0, 0)
    t = y / N
    zemin = karis((0.13, 0.14, 0.22), (0.06, 0.07, 0.11), t)
    noktalar = [(px * N, py * N, c) for (px, py), c in DUGUMLER]
    for i in range(3):
        ax, ay, ca = noktalar[i]
        bx, by, cb = noktalar[(i + 1) % 3]
        if seg_uzaklik(x, y, ax, ay, bx, by) <= CIZGI / 2:
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            zemin = karis(karis(ca, cb, t), zemin, 0.45)
    for px, py, c in noktalar:
        d = math.hypot(x - px, y - py)
        if d <= R_DUGUM:
            ic = d <= R_DUGUM * 0.42
            zemin = (0.97, 0.97, 1.0) if ic else c
        elif d <= R_DUGUM * 1.25:
            zemin = karis(zemin, c, 0.18 * (1 - (d - R_DUGUM) / (R_DUGUM * 0.25)))
    return (*zemin, 1.0)


def png(yol):
    satirlar = bytearray()
    for y in range(N):
        satirlar.append(0)
        for x in range(N):
            top = [0.0, 0.0, 0.0, 0.0]
            for sy in range(SS):
                for sx in range(SS):
                    r, g, b, a = renk(x + (sx + 0.5) / SS, y + (sy + 0.5) / SS)
                    top[0] += r * a
                    top[1] += g * a
                    top[2] += b * a
                    top[3] += a
            a = top[3] / (SS * SS)
            if a:
                satirlar += bytes(int(round(min(1, top[i] / top[3]) * 255)) for i in range(3))
            else:
                satirlar += b"\0\0\0"
            satirlar.append(int(round(a * 255)))

    def parca(tur, veri):
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)

    with open(yol, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 6, 0, 0, 0))
                + parca(b"IDAT", zlib.compress(bytes(satirlar), 9)) + parca(b"IEND", b""))


if __name__ == "__main__":
    png(sys.argv[1] if len(sys.argv) > 1 else "app-icon.png")
