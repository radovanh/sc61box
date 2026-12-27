"""PC-1360 BASIC: program text <-> the tokens in RAM (fork addition, see pc1360.py)

A line is: number (2 bytes, high first), length (body + 0D), body, 0D. In the body a command or
function is FE + code, and a line number after GOTO, GOSUB, THEN or RESTORE is 1F + 2 bytes (high
first), also in lists such as ON A GOTO 10,20. Everything else is text. basictext.py passes the
work on to this module when the memory is a PC-1360's (is_pc1360).
"""

import zlib

# Code (after FE) and spelling, as in the table of the BASIC ROM (bank 0, 58E9-5D30)
# fmt: off
KEYWORDS = {
    0x10: "RUN", 0x11: "NEW", 0x12: "CONT", 0x13: "PASS", 0x14: "LIST", 0x15: "LLIST",
    0x16: "CLOAD", 0x17: "MERGE", 0x18: "LOAD", 0x19: "RENUM", 0x1B: "DELETE", 0x1C: "FILES",
    0x1D: "INIT", 0x20: "CSAVE", 0x21: "OPEN", 0x22: "CLOSE", 0x23: "SAVE", 0x24: "CONSOLE",
    0x25: "RANDOM", 0x26: "DEGREE", 0x27: "RADIAN", 0x28: "GRAD", 0x29: "BEEP", 0x2A: "WAIT",
    0x2B: "GOTO", 0x2C: "TRON", 0x2D: "TROFF", 0x2E: "CLEAR", 0x2F: "USING", 0x30: "DIM",
    0x31: "CALL", 0x32: "POKE", 0x33: "GPRINT", 0x34: "PSET", 0x35: "PRESET", 0x36: "BASIC",
    0x37: "TEXT", 0x38: "WIDTH", 0x3A: "ERASE", 0x3B: "LFILES", 0x3C: "KILL", 0x3D: "COPY",
    0x3E: "NAME", 0x3F: "SET", 0x40: "LTEXT", 0x41: "GRAPH", 0x42: "LF", 0x43: "CSIZE",
    0x44: "COLOR", 0x50: "CLS", 0x51: "CURSOR", 0x52: "TO", 0x53: "STEP", 0x54: "THEN",
    0x55: "ON", 0x56: "IF", 0x57: "FOR", 0x58: "LET", 0x59: "REM", 0x5A: "END", 0x5B: "NEXT",
    0x5C: "STOP", 0x5D: "READ", 0x5E: "DATA", 0x5F: "PAUSE", 0x60: "PRINT", 0x61: "INPUT",
    0x62: "GOSUB", 0x63: "AREAD", 0x64: "LPRINT", 0x65: "RETURN", 0x66: "RESTORE", 0x67: "CHAIN",
    0x68: "GCURSOR", 0x69: "LINE", 0x6A: "LLINE", 0x6B: "RLINE", 0x6C: "GLCURSOR", 0x6D: "SORGN",
    0x6E: "CROTATE", 0x6F: "CIRCLE", 0x70: "PAINT", 0x71: "OUTPUT", 0x72: "APPEND", 0x73: "AS",
    0x74: "ARUN", 0x75: "AUTOGOTO", 0x80: "MDF", 0x91: "LN", 0x92: "LOG", 0x93: "EXP",
    0x94: "SQR", 0x95: "SIN", 0x96: "COS", 0x97: "TAN", 0x98: "INT", 0x99: "ABS", 0x9A: "SGN",
    0x9B: "DEG", 0x9C: "DMS", 0x9D: "ASN", 0x9E: "ACS", 0x9F: "ATN", 0xA0: "RND", 0xA1: "AND",
    0xA2: "OR", 0xA3: "NOT", 0xA4: "PEEK", 0xAD: "POINT", 0xAE: "PI", 0xAF: "MEM", 0xB0: "EOF",
    0xB1: "DSKF", 0xB2: "LOF", 0xB3: "LOC", 0xD0: "ASC", 0xD1: "VAL", 0xD2: "LEN", 0xD3: "KLEN",
    0xE0: "AKCNV$", 0xE1: "KACNV$", 0xE2: "JIS$", 0xE8: "OPEN$", 0xE9: "INKEY$", 0xEA: "MID$",
    0xEB: "LEFT$", 0xEC: "RIGHT$", 0xED: "KMID$", 0xEE: "KLEFT$", 0xEF: "KRIGHT$", 0xF0: "CHR$",
    0xF1: "STR$",
}
# fmt: on
GOTO, GOSUB, THEN, RESTORE, REM = 0x2B, 0x62, 0x54, 0x66, 0x59
_JUMPS = {GOTO, GOSUB, THEN, RESTORE}
_WORDS = sorted(((w, c) for c, w in KEYWORDS.items()), key=lambda x: -len(x[0]))
_CHARS = {c: chr(c) for c in range(0x20, 0x7F)} | {0x5C: "¥", 0xFB: "π", 0xFC: "√"}
_CODES = {ch: c for c, ch in _CHARS.items()}
# A command is followed by a space in the listing before these
_SPACE_BEFORE = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"&(-.√π')
BODY_MAX = 254  # the length byte also counts the 0D

_roms: set[int] = set()  # marks of the internal ROMs in use (also of other ROM versions)


def _mark(mem) -> int:
    return zlib.crc32(bytes(mem[:0x100]))


def register_rom(cpu_rom: bytes) -> None:
    """Called by pc1360.PC1360 with its internal ROM"""
    _roms.add(_mark(cpu_rom))


def is_pc1360(mem) -> bool:
    """Is this the memory (or a copy of it) of a PC-1360?"""
    return bool(_roms) and _mark(mem) in _roms


def program_lines(mem, start: int) -> list[tuple[int, bytes]]:
    """(line number, body without the 0D) of the program at start"""
    out = []
    a = start + 1 if mem[start] == 0xFF else start
    while a + 3 < len(mem) and mem[a] != 0xFF:
        n = mem[a + 2]
        if n == 0 or a + 2 + n >= len(mem) or mem[a + 2 + n] != 0x0D:
            break
        out.append((mem[a] << 8 | mem[a + 1], bytes(mem[a + 3 : a + 2 + n])))
        a += 3 + n
    return out


def line_text(body: bytes) -> str:
    """The body of a line as text"""
    out: list[str] = []
    quoted = raw = False
    i = 0

    def gap() -> None:
        if out and (out[-1][-1].isalnum() or out[-1][-1] in '")$'):
            out.append(" ")

    while i < len(body):
        c = body[i]
        nxt = body[i + 1] if i + 1 < len(body) else None
        if not (quoted or raw) and c == 0xFE and nxt is not None:
            gap()
            out.append(KEYWORDS.get(nxt, "?"))
            i += 2
            after = body[i] if i < len(body) else None
            if nxt == REM:
                raw = True
            if after in (0xFE, 0x1F) or (after is not None and _CHARS.get(after) in _SPACE_BEFORE):
                out.append(" ")
            continue
        if not (quoted or raw) and c == 0x1F and i + 2 < len(body):
            out.append(str(body[i + 1] << 8 | body[i + 2]))
            i += 3
            continue
        if c == 0x22 and not raw:
            quoted = not quoted
        out.append(_CHARS.get(c, "?"))
        i += 1
    return "".join(out).rstrip()


def program_text(mem, start: int) -> str:
    return "".join(f"{n} {line_text(body)}\n" for n, body in program_lines(mem, start))


def encode_line(line: str) -> tuple[int, bytes] | None:
    """One line of text as (number, bytes in RAM), as the ROM stores it when it is typed in.
    None if there is no line number or the line does not fit"""
    text = line.strip()
    k = len(text) - len(text.lstrip("0123456789"))
    if k == 0 or k > 5 or not 1 <= int(text[:k]) <= 0xFEFF:
        return None
    number, rest = int(text[:k]), text[k:]
    body = bytearray()
    quoted = raw = False
    jump = False  # the next number is a line number
    j = 0
    while j < len(rest):
        ch = rest[j]
        if not (raw or quoted):
            if ch == " ":
                j += 1
                continue
            hit = next(((w, c) for w, c in _WORDS if rest.startswith(w, j)), None)
            if hit:
                body += bytes([0xFE, hit[1]])
                j += len(hit[0])
                jump = hit[1] in _JUMPS
                if hit[1] == REM:
                    raw = True
                    while j < len(rest) and rest[j] == " ":
                        j += 1
                continue
            if jump and ch.isdigit():
                e = j
                while e < len(rest) and rest[e].isdigit():
                    e += 1
                to = int(rest[j:e])
                if to > 0xFFFF:
                    return None
                body += bytes([0x1F, to >> 8, to & 0xFF])
                j = e
                continue
            jump = jump and ch == ","
        if ch == '"' and not raw:
            quoted = not quoted
        if ch in _CODES:
            body.append(_CODES[ch])
        j += 1
    if len(body) > BODY_MAX:
        return None
    return number, bytes([number >> 8, number & 0xFF, len(body) + 1]) + bytes(body) + b"\r"


def encode_program(text: str) -> bytes | None:
    """Like basictext.encode_program"""
    lines: dict[int, bytes] = {}
    for line in text.split("\n"):
        if not line.strip():
            continue
        enc = encode_line(line)
        if enc is None:
            return None
        number, data = enc
        if len(data) == 4:  # only a number: deletes the line
            lines.pop(number, None)
        else:
            lines[number] = data
    return b"".join(lines[n] for n in sorted(lines))
