"""Dependency-free ISO-18004 Byte-mode QR code SVG generator for LAN pairing."""
from __future__ import annotations

from typing import List, Tuple

# GF(256) exp/log tables with primitive polynomial 0x11d
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]

# Version table (v1..v14 EC-L): (version, size, total_codewords, ec_per_block, g1_blocks, g1_data, g2_blocks, g2_data, align_coords)
_VERSIONS: List[Tuple[int, int, int, int, int, int, int, int, Tuple[int, ...]]] = [
    (1, 21, 26, 7, 1, 19, 0, 0, ()),
    (2, 25, 44, 10, 1, 34, 0, 0, (6, 18)),
    (3, 29, 70, 15, 1, 55, 0, 0, (6, 22)),
    (4, 33, 100, 20, 1, 80, 0, 0, (6, 26)),
    (5, 37, 134, 26, 1, 108, 0, 0, (6, 30)),
    (6, 41, 172, 18, 2, 68, 0, 0, (6, 34)),
    (7, 45, 196, 20, 2, 78, 0, 0, (6, 22, 38)),
    (8, 49, 242, 24, 2, 97, 0, 0, (6, 24, 42)),
    (9, 53, 292, 30, 2, 116, 0, 0, (6, 26, 46)),
    (10, 57, 346, 18, 2, 68, 2, 69, (6, 28, 50)),
    (11, 61, 404, 20, 4, 81, 0, 0, (6, 30, 54)),
    (12, 65, 466, 24, 2, 92, 2, 93, (6, 32, 58)),
    (13, 69, 532, 26, 4, 107, 0, 0, (6, 34, 62)),
    (14, 73, 581, 30, 3, 115, 1, 116, (6, 26, 46, 66)),
]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_gen_poly(degree: int) -> List[int]:
    g = [1]
    for i in range(degree):
        ng = [0] * (len(g) + 1)
        f = _GF_EXP[i]
        for j, coeff in enumerate(g):
            ng[j] ^= coeff
            ng[j + 1] ^= _gf_mul(coeff, f)
        g = ng
    return g


def _rs_encode(data: List[int], ec_len: int) -> List[int]:
    gen = _rs_gen_poly(ec_len)
    res = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _bch_format(data5: int) -> int:
    d = data5 << 10
    g = 0x537
    while d.bit_length() >= 11:
        d ^= g << (d.bit_length() - 11)
    return ((data5 << 10) | d) ^ 0x5412


def _bch_version(ver: int) -> int:
    d = ver << 12
    g = 0x1F25
    while d.bit_length() >= 13:
        d ^= g << (d.bit_length() - 13)
    return (ver << 12) | d


def encode_qr_matrix(text: str) -> List[List[bool]]:
    """Encode UTF-8 text into a boolean QR matrix (EC-L, Byte mode)."""
    payload = text.encode("utf-8")
    spec = None
    for row in _VERSIONS:
        ver, _, _, _, b1, d1, b2, d2, _ = row
        cap_bytes = b1 * d1 + b2 * d2
        cc_bits = 8 if ver < 10 else 16
        avail_bits = cap_bytes * 8 - 4 - cc_bits
        if len(payload) * 8 <= avail_bits:
            spec = row
            break
    if spec is None:
        raise ValueError("QR payload too long (>455 bytes)")

    ver, sz, _, ec_len, b1, d1, b2, d2, aligns = spec
    cap_bytes = b1 * d1 + b2 * d2
    cc_bits = 8 if ver < 10 else 16

    bits: List[int] = []

    def push(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push(0b0100, 4)  # Byte mode
    push(len(payload), cc_bits)
    for b in payload:
        push(b, 8)
    rem_bits = cap_bytes * 8 - len(bits)
    for _ in range(min(4, rem_bits)):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)
    codewords: List[int] = []
    for i in range(0, len(bits), 8):
        byte_v = 0
        for j in range(8):
            byte_v = (byte_v << 1) | bits[i + j]
        codewords.append(byte_v)
    pad_bytes = (0xEC, 0x11)
    pi = 0
    while len(codewords) < cap_bytes:
        codewords.append(pad_bytes[pi % 2])
        pi += 1

    blocks: List[List[int]] = []
    ecs: List[List[int]] = []
    pos = 0
    for count, dlen in ((b1, d1), (b2, d2)):
        for _ in range(count):
            blk = codewords[pos : pos + dlen]
            pos += dlen
            blocks.append(blk)
            ecs.append(_rs_encode(blk, ec_len))

    interleaved: List[int] = []
    max_d = max(len(b) for b in blocks)
    for idx in range(max_d):
        for blk in blocks:
            if idx < len(blk):
                interleaved.append(blk[idx])
    for idx in range(ec_len):
        for ec in ecs:
            interleaved.append(ec[idx])

    stream_bits: List[int] = []
    for cw in interleaved:
        for shift in range(7, -1, -1):
            stream_bits.append((cw >> shift) & 1)

    mat = [[False] * sz for _ in range(sz)]
    func = [[False] * sz for _ in range(sz)]

    def place_finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < sz and 0 <= c < sz:
                    func[r][c] = True
                    dark = (
                        0 <= dr <= 6
                        and 0 <= dc <= 6
                        and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                    )
                    mat[r][c] = dark

    place_finder(0, 0)
    place_finder(0, sz - 7)
    place_finder(sz - 7, 0)

    for r in aligns:
        for c in aligns:
            if func[r][c]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    func[r + dr][c + dc] = True
                    mat[r + dr][c + dc] = (
                        abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0)
                    )

    for i in range(8, sz - 8):
        func[6][i] = func[i][6] = True
        mat[6][i] = mat[i][6] = (i % 2 == 0)

    func[sz - 8][8] = True
    mat[sz - 8][8] = True

    # Reserve format info cells
    for i in range(9):
        if not func[8][i]:
            func[8][i] = True
        if not func[i][8]:
            func[i][8] = True
    for i in range(sz - 8, sz):
        func[8][i] = True
    for i in range(sz - 7, sz):
        func[i][8] = True

    # Version info for v >= 7
    if ver >= 7:
        vbits = _bch_version(ver)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            r = i // 3
            c = sz - 11 + (i % 3)
            func[r][c] = func[c][r] = True
            mat[r][c] = mat[c][r] = bit

    # Place data bits (mask 0 initially: (r + c) % 2 == 0)
    bidx = 0
    up = True
    c = sz - 1
    while c > 0:
        if c == 6:
            c -= 1
        rows = range(sz - 1, -1, -1) if up else range(sz)
        for r in rows:
            for dc in (0, -1):
                cc = c + dc
                if not func[r][cc]:
                    bit = bool(stream_bits[bidx]) if bidx < len(stream_bits) else False
                    bidx += 1
                    mat[r][cc] = bit
        up = not up
        c -= 2

    def apply_mask_copy(mask_id: int) -> List[List[bool]]:
        out = [row[:] for row in mat]
        for r in range(sz):
            for col in range(sz):
                if func[r][col]:
                    continue
                if mask_id == 0:
                    inv = (r + col) % 2 == 0
                elif mask_id == 1:
                    inv = r % 2 == 0
                elif mask_id == 2:
                    inv = col % 3 == 0
                elif mask_id == 3:
                    inv = (r + col) % 3 == 0
                elif mask_id == 4:
                    inv = ((r // 2) + (col // 3)) % 2 == 0
                elif mask_id == 5:
                    inv = ((r * col) % 2 + (r * col) % 3) == 0
                elif mask_id == 6:
                    inv = (((r * col) % 2 + (r * col) % 3) % 2) == 0
                else:
                    inv = (((r + col) % 2 + (r * col) % 3) % 2) == 0
                if inv:
                    out[r][col] = not out[r][col]
        fmt = _bch_format((0b01 << 3) | mask_id)  # EC-L = 01
        for i in range(6):
            out[8][i] = bool((fmt >> (14 - i)) & 1)
        out[8][7] = bool((fmt >> 8) & 1)
        out[8][8] = bool((fmt >> 7) & 1)
        out[7][8] = bool((fmt >> 6) & 1)
        for i in range(6):
            out[5 - i][8] = bool((fmt >> (5 - i)) & 1)
        for i in range(7):
            out[sz - 1 - i][8] = bool((fmt >> (14 - i)) & 1)
        for i in range(8):
            out[8][sz - 8 + i] = bool((fmt >> (7 - i)) & 1)
        return out

    def penalty(grid: List[List[bool]]) -> int:
        p = 0
        for r in range(sz):
            run_c = 1
            for col in range(1, sz):
                if grid[r][col] == grid[r][col - 1]:
                    run_c += 1
                    if run_c == 5:
                        p += 3
                    elif run_c > 5:
                        p += 1
                else:
                    run_c = 1
        for col in range(sz):
            run_r = 1
            for r in range(1, sz):
                if grid[r][col] == grid[r - 1][col]:
                    run_r += 1
                    if run_r == 5:
                        p += 3
                    elif run_r > 5:
                        p += 1
                else:
                    run_r = 1
        for r in range(sz - 1):
            row_r, row_n = grid[r], grid[r + 1]
            for col in range(sz - 1):
                c0 = row_r[col]
                if c0 == row_r[col + 1] == row_n[col] == row_n[col + 1]:
                    p += 3
        pat1 = (True, False, True, True, True, False, True, False, False, False, False)
        pat2 = (False, False, False, False, True, False, True, True, True, False, True)
        for r in range(sz):
            line = tuple(grid[r])
            for col in range(sz - 10):
                seg = line[col : col + 11]
                if seg == pat1 or seg == pat2:
                    p += 40
        for col in range(sz):
            line = tuple(grid[r][col] for r in range(sz))
            for r in range(sz - 10):
                seg = line[r : r + 11]
                if seg == pat1 or seg == pat2:
                    p += 40
        dark_cnt = sum(1 for row in grid for v in row if v)
        pct = (dark_cnt * 100) // (sz * sz)
        p += min(abs(pct - 50) // 5, abs(pct - 45) // 5) * 10
        return p

    best = apply_mask_copy(0)
    best_p = penalty(best)
    for m in range(1, 8):
        cand = apply_mask_copy(m)
        cp = penalty(cand)
        if cp < best_p:
            best_p = cp
            best = cand
    return best


def qr_svg_from_text(text: str, quiet_zone: int = 4) -> str:
    """Render an ISO-18004 QR code as a crisp single-path monochrome SVG string."""
    mat = encode_qr_matrix(text)
    sz = len(mat)
    vb = sz + 2 * quiet_zone
    cmds = []
    for r, row in enumerate(mat):
        y = r + quiet_zone
        for c, dark in enumerate(row):
            if dark:
                cmds.append(f"M{c + quiet_zone},{y}h1v1h-1z")
    d = "".join(cmds)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb} {vb}" shape-rendering="crispEdges">'
        f'<rect width="{vb}" height="{vb}" fill="#FFFFFF"/>'
        f'<path d="{d}" fill="#0F172A"/>'
        f"</svg>"
    )
