# -*- coding: utf-8 -*-
"""Minimal, dependency-free QR Code generator (byte mode, EC level M, versions 1-10).

Produces the module matrix and an SVG string. Used solely to render the LAN pairing
URL on the desktop settings page so a phone can scan it to pair with KLEE.
Algorithm follows the QR Code ISO/IEC 18004 spec (Reed-Solomon over GF(256),
8 mask patterns with penalty scoring, format/version info).
"""
import math

# EC level M, byte mode: (data_codewords, ec_codewords_per_block, num_blocks) per version
# Verified against ISO/IEC 18004 Table 9 & qrcode reference.
_EC_M = {
    1: (16, 10, 1), 2: (28, 16, 1), 3: (44, 26, 1), 4: (64, 18, 2),
    5: (86, 24, 2), 6: (108, 16, 4), 7: (124, 18, 4), 8: (154, 22, 4),
    9: (182, 22, 5), 10: (216, 26, 5),
}
_ALIGN = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30],
    6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}
_FORMAT_M = [
    0x5412, 0x5125, 0x5E7C, 0x5B4B, 0x45F9, 0x40CE, 0x4F97, 0x4AA0,
    0x77C4, 0x72F3, 0x7DAA, 0x789D, 0x662F, 0x6318, 0x6C41, 0x6976,
]
_VER_INFO = {
    7: 0x07C94, 8: 0x085BC, 9: 0x09A99, 10: 0x0A4D3,
}


def _gf_mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1D
        b >>= 1
    return r


_EXP = [1] * 512
for _i in range(1, 512):
    _v = _EXP[_i - 1] << 1
    if _v & 0x100:
        _v ^= 0x11D
    _EXP[_i] = _v


def _gexp(n):
    return _EXP[n % 255]


def _rs_genpoly(deg):
    """Generator polynomial prod(x + alpha^i), i=0..deg-1, descending coefficients."""
    g = [1]
    for i in range(deg):
        ng = [0] * (len(g) + 1)
        root = _gexp(i)
        for j, c in enumerate(g):
            ng[j] ^= c
            ng[j + 1] ^= _gf_mul(c, root)
        g = ng
    return g


def _rs_encode(data, ec_len):
    g = _rs_genpoly(ec_len)
    res = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = res[i]
        if coef:
            for j, gc in enumerate(g):
                res[i + j] ^= _gf_mul(gc, coef)
    return res[len(data):]


def _bits_for_version(ver):
    """Number of data bits that fit in the byte-mode data area for this version."""
    dc, _, _ = _EC_M[ver]
    return dc * 8


def _make_data(text, ver):
    data = text.encode("utf-8")
    bits = []
    def put(val, n):
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)
    put(0b0100, 4)                       # byte mode
    put(len(data), 8 if ver < 10 else 16)  # char count
    for b in data:
        put(b, 8)
    cap = _bits_for_version(ver)
    put(0, min(4, cap - len(bits)))       # terminator
    while len(bits) % 8:
        bits.append(0)
    dc = _EC_M[ver][0]
    pad = [0xEC, 0x11]
    i = 0
    while len(bits) < dc * 8:
        put(pad[i % 2], 8)
        i += 1
    return [int("".join(str(b) for b in bits[k:k + 8]), 2) for k in range(0, dc * 8, 8)]


def _interleave(data, ver):
    dc, ec_len, nb = _EC_M[ver]
    # Split data into nb blocks (short blocks get floor(dc/nb) bytes)
    short = dc // nb
    nlong = dc % nb
    dblocks, eblocks = [], []
    p = 0
    for i in range(nb):
        ln = short + (1 if i >= nb - nlong else 0)
        blk = data[p:p + ln]
        p += ln
        dblocks.append(blk)
        eblocks.append(_rs_encode(blk, ec_len))
    out = []
    for i in range(max(len(b) for b in dblocks)):
        for b in dblocks:
            if i < len(b):
                out.append(b[i])
    for i in range(ec_len):
        for b in eblocks:
            out.append(b[i])
    return out


def _size(ver):
    return ver * 4 + 17


def _build_matrix(ver, codewords):
    n = _size(ver)
    m = [[None] * n for _ in range(n)]
    fn = [[False] * n for _ in range(n)]

    def set_fn(r, c, val):
        if 0 <= r < n and 0 <= c < n:
            m[r][c] = val
            fn[r][c] = True

    # finder patterns + separators
    for (r0, c0) in ((0, 0), (0, n - 7), (n - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < n and 0 <= c < n:
                    d = max(abs(dr - 3), abs(dc - 3))
                    set_fn(r, c, 1 if (dr in range(7) and dc in range(7) and d != 2) else 0)
    # timing
    for i in range(8, n - 8):
        set_fn(6, i, i % 2 == 0)
        set_fn(i, 6, i % 2 == 0)
    # alignment
    for r0 in _ALIGN[ver]:
        for c0 in _ALIGN[ver]:
            if fn[r0][c0]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    d = max(abs(dr), abs(dc))
                    set_fn(r0 + dr, c0 + dc, 1 if d != 1 else 0)
    # dark module
    set_fn(n - 8, 8, 1)
    # reserve format info areas
    for i in range(9):
        if not fn[8][i]: set_fn(8, i, 0)
        if not fn[i][8]: set_fn(i, 8, 0)
    for i in range(8):
        if not fn[8][n - 1 - i]:
            set_fn(8, n - 1 - i, 0)
    for i in range(7):
        if not fn[n - 7 + i][8]:
            set_fn(n - 7 + i, 8, 0)
    # version info
    if ver >= 7:
        vi = _VER_INFO[ver]
        for i in range(18):
            bit = (vi >> i) & 1
            a = n - 11 + i % 3
            b = i // 3
            set_fn(b, a, bit)
            set_fn(a, b, bit)

    # place data bits in zigzag columns
    bits = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bits.append((cw >> i) & 1)
    k = 0
    right = n - 1
    up = True
    while right >= 1:
        if right == 6:
            right -= 1
        for step in range(n):
            r = (n - 1 - step) if up else step
            for c in (right, right - 1):
                if not fn[r][c]:
                    m[r][c] = bits[k] if k < len(bits) else 0
                    k += 1
        right -= 2
        up = not up
    return m, fn


def _mask_fn(mid, r, c):
    if mid == 0: return (r + c) % 2 == 0
    if mid == 1: return r % 2 == 0
    if mid == 2: return c % 3 == 0
    if mid == 3: return (r + c) % 3 == 0
    if mid == 4: return (r // 2 + c // 3) % 2 == 0
    if mid == 5: return (r * c) % 2 + (r * c) % 3 == 0
    if mid == 6: return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _penalty(m):
    """ISO/IEC 18004 mask penalty: N1 + N2 + N3 + N4."""
    n = len(m)
    score = 0
    # N1: runs of >=5 same-color modules in rows and columns -> 3 + (run - 5)
    for line in [m[r] for r in range(n)] + [[m[r][c] for r in range(n)] for c in range(n)]:
        run = 1
        for i in range(1, n):
            if line[i] == line[i - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    # N2: 2x2 blocks of identical color -> 3 each
    for r in range(n - 1):
        for c in range(n - 1):
            v = m[r][c]
            if v == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                score += 3
    # N3: 1:1:3:1:1 ratio pattern with 4 light modules on either side -> 40
    p1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    p2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for line in [m[r] for r in range(n)] + [[m[r][c] for r in range(n)] for c in range(n)]:
        for i in range(n - 10):
            seg = line[i:i + 11]
            if seg == p1 or seg == p2:
                score += 40
    # N4: deviation of dark ratio from 50% -> 10 per full 5%
    dark = sum(sum(row) for row in m)
    score += int(abs(dark * 100.0 / (n * n) - 50) / 5) * 10
    return score


def _write_format(m, mid):
    """Place the 15-bit format info (LSB-first) per ISO/IEC 18004.

    Mirrors qrcode.util.BCH_type_info + qrcode.main.QRCode.setup_type_info:
    copy 1 along column 8 (upper-left + lower-left), copy 2 along row 8
    (upper-right + upper-left). The dark module (n-8, 8) is set separately.
    """
    n = len(m)
    fmt = _FORMAT_M[mid]
    # vertical (column 8)
    for i in range(15):
        bit = (fmt >> i) & 1
        if i < 6:
            m[i][8] = bit
        elif i < 8:
            m[i + 1][8] = bit
        else:
            m[n - 15 + i][8] = bit
    # horizontal (row 8)
    for i in range(15):
        bit = (fmt >> i) & 1
        if i < 8:
            m[8][n - i - 1] = bit
        elif i < 9:
            m[8][7] = bit
        else:
            m[8][14 - i] = bit


def matrix(text, force_mask=None):
    """Return the QR module matrix (list of list of 0/1) for text."""
    for ver in range(1, 11):
        dc = _EC_M[ver][0]
        if len(text.encode("utf-8")) + 3 <= dc:
            break
    else:
        raise ValueError("QR payload too long for version 10")
    data = _make_data(text, ver)
    cw = _interleave(data, ver)
    base, fn = _build_matrix(ver, cw)
    best, best_score = None, 1 << 30
    for mid in range(8):
        m = [row[:] for row in base]
        for r in range(len(m)):
            for c in range(len(m)):
                if not fn[r][c] and _mask_fn(mid, r, c):
                    m[r][c] ^= 1
        _write_format(m, mid)
        if force_mask is not None:
            if mid == force_mask:
                return m
            continue
        s = _penalty(m)
        if s < best_score:
            best, best_score = m, s
    return best


def svg(text, scale=6, margin=4, fg="#2b2018", bg="none"):
    """Return an SVG string rendering the QR code for text."""
    m = matrix(text)
    n = len(m)
    size = (n + margin * 2) * scale
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" shape-rendering="crispEdges">' % (size, size, size, size)]
    if bg != "none":
        parts.append('<rect width="%d" height="%d" fill="%s"/>' % (size, size, bg))
    parts.append('<path fill="%s" d="' % fg)
    for r in range(n):
        run = 0
        for c in range(n + 1):
            if c < n and m[r][c]:
                run += 1
            else:
                if run:
                    x = (c - run + margin) * scale
                    y = (r + margin) * scale
                    parts.append('M%d %dh%dv%dH%dz' % (x, y, run * scale, scale, x))
                run = 0
    parts.append('"/>')
    # finder-style center badge is intentionally omitted so scanners stay 100% reliable
    parts.append('</svg>')
    return "".join(parts)
