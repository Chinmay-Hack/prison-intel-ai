"""QR codes for joining links, made here so that no outside service ever sees a link.

Only what is needed: bytes, error correction level M, versions 1 to 6 (up to 106 characters).
Follows ISO/IEC 18004.
"""

# version: (codewords for repair per block, data codewords of each block, alignment centre)
_VERSIONS = {
    1: (10, (16,), None), 2: (16, (28,), 18), 3: (26, (44,), 22),
    4: (18, (32, 32), 26), 5: (24, (43, 43), 30), 6: (16, (27, 27, 27, 27), 34),
}
_LEVEL_M = 0b00

_EXP, _LOG = [0] * 512, [0] * 256
_value = 1
for _i in range(255):
    _EXP[_i] = _EXP[_i + 255] = _value
    _LOG[_value] = _i
    _value = (_value << 1) ^ (0x11D if _value & 0x80 else 0)

MASKS = (
    lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0, lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: r * c % 2 + r * c % 3 == 0, lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0,
)


def _repair(data: list[int], count: int) -> list[int]:
    """Reed-Solomon codewords over GF(256)."""
    factor = [1]
    for power in range(count):
        longer = factor + [0]
        for i, value in enumerate(factor):
            if value:
                longer[i + 1] ^= _EXP[_LOG[value] + power]
        factor = longer
    rest = list(data) + [0] * count
    for i in range(len(data)):
        if lead := rest[i]:
            for j, value in enumerate(factor):
                if value:
                    rest[i + j] ^= _EXP[_LOG[value] + _LOG[lead]]
    return rest[-count:]


def _codewords(text: bytes, version: int) -> list[int]:
    repair, blocks, _ = _VERSIONS[version]
    room = sum(blocks)
    bits = f"0100{len(text):08b}" + "".join(f"{byte:08b}" for byte in text)
    bits += "0" * min(4, room * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(room - len(data))]
    parts, at = [], 0
    for size in blocks:
        parts.append(data[at:at + size])
        at += size
    repairs = [_repair(part, repair) for part in parts]
    return [word for group in (parts, repairs) for words in zip(*group, strict=True) for word in words]


def matrix(text: str) -> list[list[bool]]:
    """True is a dark square. Without the light border a reader needs, which is 4 squares wide."""
    raw = text.encode()
    version = next((v for v, (_, blocks, _a) in _VERSIONS.items() if len(raw) + 2 <= sum(blocks)), None)
    if version is None:
        raise ValueError("Too long for a QR code")
    size = 17 + 4 * version
    dark = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(row: int, column: int, value: bool) -> None:
        if 0 <= row < size and 0 <= column < size:
            dark[row][column], fixed[row][column] = value, True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                ring = max(abs(r - 3), abs(c - 3))
                put(top + r, left + c, ring in (0, 1, 3))
    centre = _VERSIONS[version][2]
    if centre:
        for r in range(-2, 3):
            for c in range(-2, 3):
                put(centre + r, centre + c, max(abs(r), abs(c)) != 1)
    _write_format(put, size, 0)  # keeps its place free

    bits = "".join(f"{word:08b}" for word in _codewords(raw, version))
    at, upward = 0, True
    for right in range(size - 1, 0, -2):
        right -= right <= 6  # the column of the timing pattern is skipped
        for row in range(size - 1, -1, -1) if upward else range(size):
            for column in (right, right - 1):
                if not fixed[row][column]:
                    dark[row][column] = at < len(bits) and bits[at] == "1"
                    at += 1
        upward = not upward

    best = None
    for number, mask in enumerate(MASKS):
        shown = [[value ^ (not fixed[r][c] and mask(r, c)) for c, value in enumerate(line)]
                 for r, line in enumerate(dark)]

        def write(row, column, value, shown=shown):
            shown[row][column] = value

        _write_format(write, size, number)
        penalty = _penalty(shown)
        if best is None or penalty < best[0]:
            best = penalty, shown
    return best[1]


def _write_format(put, size: int, mask: int) -> None:
    data = _LEVEL_M << 3 | mask
    rest = data << 10
    for shift in range(4, -1, -1):
        if rest >> (shift + 10) & 1:
            rest ^= 0b10100110111 << shift
    word = (data << 10 | rest) ^ 0b101010000010010
    bit = [bool(word >> i & 1) for i in range(15)]
    for i in range(15):
        # Beside the top left corner, going down the column and then along the row.
        if i < 6:
            put(i, 8, bit[i])
        elif i < 8:
            put(i + 1, 8, bit[i])
        elif i == 8:
            put(8, 7, bit[i])
        else:
            put(8, 14 - i, bit[i])
        # And once more, split between the other two corners.
        if i < 8:
            put(8, size - 1 - i, bit[i])
        else:
            put(size - 15 + i, 8, bit[i])
    put(size - 8, 8, True)


def _penalty(dark: list[list[bool]]) -> int:
    size, total = len(dark), 0
    lines = ["".join("01"[value] for value in line) for line in dark]
    lines += ["".join("01"[line[c]] for line in dark) for c in range(size)]
    for line in lines:
        run = 1
        for i in range(1, size + 1):
            if i < size and line[i] == line[i - 1]:
                run += 1
            else:
                total += run - 2 if run >= 5 else 0
                run = 1
        for pattern in ("10111010000", "00001011101"):
            total += 40 * sum(line.startswith(pattern, i) for i in range(size - 10))
    total += 3 * sum(
        dark[r][c] == dark[r][c + 1] == dark[r + 1][c] == dark[r + 1][c + 1]
        for r in range(size - 1) for c in range(size - 1))
    share = 100 * sum(map(sum, dark)) / size ** 2
    return total + 10 * int(abs(share - 50) // 5)
