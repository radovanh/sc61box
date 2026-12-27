"""PC-1360 (fork addition, not part of the original sc61box)

Everything the PC-1360 needs lives in this file, pc1360_basic.py (BASIC text <-> tokens),
assets/pc1360/ and tests/test_pc1360.py. The few lines in other files that lead here are marked
"PC-1360 (fork)". If the original sc61box brings its own PC-1360, delete these files and the
marked lines; nothing else depends on them.

The machine needs the ROM: there is no ROM-less BASIC for it. Memory map (from the MAME driver
pc1360.cpp and the "SYSTEM 1360" handbook, checked by running the ROM):

    0000-1FFF  internal ROM (8 KB)
    2800-33FF  LCD RAM (five blocks of 0200h, laid out like the PC-1350's 7000-79FF), symbols at
               303C, rest used by the ROM as RAM
    3400       ROM bank (bits 0-2)
    3800, 3A00 11-pin and serial port latches
    3E00       keyboard strobe: a row NUMBER 1-7 (the PC-1350 has a bit mask there)
    4000-7FFF  BASIC ROM, one of 8 banks of 16 KB
    8000-FFFF  RAM card in slot 1: 32 KB from 8000, 16 KB from C000 or 8 KB from E000. A smaller
               card is repeated over the whole range; without that the ROM does not start

BASIC ROM file: bas-1360.rom, 128 KB, the banks b0-1360.rom ... b7-1360.rom joined in order.
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import replace

from . import machine, pc1360_basic
from .machine import LCD_BANDS_1350, MODELS, PC1251, PC1350, Model, read_rom
from .sc61860 import A, B, I

BANK_SIZE = 0x4000
BANKS = 8
# RAM card (KB) and where its RAM starts, in the order of the model menu. 0 is the 32 KB card: it is
# the default, and its files are named without a card (ram-1360.bin)
CARDS_1360 = {8: 0xE000, 16: 0xC000, 0: 0x8000}
DEFAULT_KB = 32
BAS_ROM_SIZE = BANK_SIZE * BANKS
# A single bank, as other emulators name them (16 KB, the size of the PC-1251's BASIC ROM)
BANK_FILE = re.compile(r"b[0-7]-1360\.rom", re.IGNORECASE)

MODEL = Model(
    name="1360",
    title="PC-1360",
    ram=(0x8000, 0x10000),
    mirror=None,
    lcd_mirrors=(),
    cells=24,
    modes=("ON", "OFF"),
    symbols={},
    prog_start=0x8030,
    prog_end_ptr=0xFFD9,
    prog_top=0,  # PC1360._program_top
    bas_addr=0x4000,
    bas_size=BANK_SIZE,
    lcd=((0x2800, 0x3400),),
    lines=4,
    ratio=(3, 4),  # 768 kHz, like the PC-1350
    family="1350",  # same keys, MODE key and power switch as the PC-1350
)
MODELS.setdefault("1360", MODEL)

# Keys: (row, bit). Rows 0-6 are strobes 1-7 at 3E00, rows 7-10 are bits 0-3 of port A.
# The names are those of the PC-1350, so the picture and the key tables can be shared.
_ROWS = (
    ") : ; , KANA DEF SHIFT",
    "( / * - Z A Q",
    "9 6 3 + X S W",
    "8 5 2 . C D E",
    "7 4 1 0 V F R",
    "_ _ DOWN UP B G T",
    "_ MODE RIGHT LEFT N H Y",
    "_ _ CLS DEL M J U",
    "_ _ INS _ SPC K I",
    "_ _ _ _ ENTER L O",
    "_ _ _ _ _ = P",
)
KEYS_1360 = {
    name: (row, 1 << bit)
    for row, names in enumerate(_ROWS)
    for bit, name in enumerate(names.split())
    if name != "_"
}
KEYS_1360["SHIFT2"] = KEYS_1360["SHIFT"]

LCD_BLOCKS = (0x2800, 0x2A00, 0x2C00, 0x2E00, 0x3000)
SYMBOLS_1360 = {name: (0x303C, bit) for name, (_, bit) in machine.SYMBOLS_1350.items()}

# Offset of the character shapes in bank 1: code c (20h-7Fh) is at GLYPHS + 5 * (c - 20h)
GLYPHS = BANK_SIZE + 0x0230 - 5 * (0x41 - 0x20)


class PC1360(PC1350):
    """The PC-1360 with one RAM card. Without ROM only the machine-code workbench works"""

    def __init__(
        self,
        cpu_rom: bytes | None = None,
        bas_rom: bytes | None = None,
        model: str = "1360",
        norom: bool = False,
        card: int = 0,
    ):
        # PC1350.__init__ would lay out the PC-1350's own RAM; only PC1251's part is wanted
        self._bank = 0
        self._rom_sha = ""
        self.banks = bytes(BAS_ROM_SIZE)
        if not norom:
            cpu_name, bas_name = MODELS[model].roms
            cpu_rom = (cpu_rom or read_rom(cpu_name))[:0x2000]
            self.banks = bytes((bas_rom or read_rom(bas_name))[:BAS_ROM_SIZE])
            pc1360_basic.register_rom(cpu_rom)
            self._rom_sha = hashlib.sha1(cpu_rom + self.banks).hexdigest()
        PC1251.__init__(self, cpu_rom, self.banks[:BANK_SIZE], model, norom)
        self.card = card
        lo = CARDS_1360[card]
        # BASIC starts 30h after the start of the RAM: E030, C030 or 8030
        self.model = replace(self.model, ram=(lo, 0x10000), prog_start=lo + 0x30)
        self.wmask[0x8000:lo] = bytes(lo - 0x8000)
        self._ram_lo, self._ram_mask = lo, 0xFFFF - lo
        self.overseas = False
        self.mode = "ON"
        self.ko = 0  # last strobe written to 3E00
        self.strobe = self.serial = 0  # 3800 and 3A00
        self.cpu._ops[0x35] = self._data
        if not norom:
            self._glyphs = _glyph_table(self.banks)

    def _data(self) -> int:
        """The DATA instruction. The shared CPU core reads the source address again from A and B
        after every byte; this ROM loads a pointer straight into A and B (P=2), which must not
        change the address halfway. Without this the start-up message is cut to "K. ?" """
        c = self.cpu
        ram, n = c.ram, c.ram[I]
        src = ram[A] | ram[B] << 8
        for i in range(n + 1):
            to = c.p
            ram[to] = self.read(src)
            c.p = (to + 1) & 0x7F
            if i != n:
                src = (src + 1) & 0xFFFF
                if to != A:
                    ram[A] = src & 0xFF
                if to != B:
                    ram[B] = src >> 8
        return 11 + 4 * n

    # ---- ROM banks ----
    @property
    def bank(self) -> int:
        return self._bank

    @bank.setter
    def bank(self, v: int) -> None:
        """Select a bank. It is copied into mem, so everything that reads mem sees it"""
        v &= BANKS - 1
        if v != self._bank:
            self._bank = v
            self.mem[0x4000:0x8000] = self.banks[v * BANK_SIZE : (v + 1) * BANK_SIZE]

    def _rom_digest(self) -> str:
        return self._rom_sha or super()._rom_digest()

    # ---- bus ----
    def read(self, a: int) -> int:
        if 0x3400 <= a < 0x4000:
            return self._read_port(a)
        if 0x8000 <= a < self._ram_lo:  # the card repeated
            a = self._ram_lo | (a & self._ram_mask)
        return self.mem[a]

    def _read_port(self, a: int) -> int:
        if a == 0x3400:
            return self._bank
        if a == 0x3800:
            return self.strobe
        if a == 0x3A00:
            return self.serial
        return self.ko if a == 0x3E00 else 0

    def writable(self, a: int) -> bool:
        """The repeats of the card do not count, so that a program for a bigger card is refused"""
        return 0 <= a < 0x10000 and bool(self.wmask[a])

    def write(self, a: int, v: int) -> None:
        if 0x8000 <= a < self._ram_lo:
            a = self._ram_lo | (a & self._ram_mask)
        if self.wmask[a]:
            if a < 0x3400:
                self._lcd_dirty = True
                if self.lcd_trace is not None and self.mem[a] != v:
                    self._trace_write(a, v)
            self.mem[a] = v
        elif a == 0x3E00:
            self.ko = v
        elif a == 0x3400:
            self.bank = v
        elif a == 0x3800:
            self.strobe = v
        elif a == 0x3A00:
            self.serial = v

    def in_a(self) -> int:
        v = pa = self.pa
        for k in self.held:
            key = KEYS_1360.get(k)
            if key is None:
                continue
            row, bit = key
            if self.ko == row + 1 if row < 7 else pa >> (row - 7) & 1:
                v |= bit
        return v

    # The printer protocol of the PC-1360 is not emulated: nothing answers on port B
    def in_b(self) -> int:
        return self.pb

    def out_f(self, v: int) -> None:
        self.pf = v

    # ---- LCD ----
    def columns(self, mem: Sequence[int] | None = None) -> list[int]:
        m = self.mem if mem is None else mem
        out: list[int] = []
        for band in LCD_BANDS_1350:
            for blk in LCD_BLOCKS:
                out += m[blk + band : blk + band + 30]
        return out

    def symbols(self) -> set[str]:
        m = self.mem
        return {name for name, (a, bit) in SYMBOLS_1360.items() if m[a] & bit}

    # ---- power ----
    # When the ROM switches itself off (after 11 minutes without a key) it leaves A5 in 20h-27h of
    # the internal RAM and 5A at FFF4 and in the copy of that block at the start of the card. With
    # both the next start keeps the program; otherwise it asks "RAM CARD S1 CLEAR O.K. ?".
    # The power switch itself is not wired to the ROM here, so power_off leaves the same marks.
    HEAD = bytes(range(0x20, 0x26))  # at FFD0 once the ROM has set up the RAM
    OFF_AT = 0xFFF4

    def off_mark(self) -> tuple[int, bytes]:
        return 0x20, b"\xa5" * 8

    def _mark_off(self) -> None:
        if self.mem[self.PROG_PTRS : self.PROG_PTRS + len(self.HEAD)] != self.HEAD:
            return  # still at the first question: nothing to keep
        a, mark = self.off_mark()
        self.cpu.ram[a : a + len(mark)] = mark
        self.mem[self.OFF_AT] = 0x5A
        self.mem[self.model.ram[0] + self.OFF_AT - self.PROG_PTRS] = 0x5A

    def press_reset(self) -> None:
        if not self.norom and self.power:
            self._mark_off()
        super().press_reset()

    def test_bits(self) -> int:
        # This ROM looks at the RESET line at the start and then asks to clear the RAM. The other
        # models keep the program on RESET (press_reset), so the line is hidden from it
        return super().test_bits() & ~0x40

    def power_off(self, limit: float = 1.0) -> bool:
        if self.power:
            self._mark_off()
        self.mode = "OFF"
        self.power = False
        return True

    # ---- saved state ----
    STATE_FIELDS: tuple[str, ...] = PC1350.STATE_FIELDS + ("bank", "strobe", "serial")

    # ---- BASIC program area ----
    # FFD0-FFFF: start (FFD7), end (FFD9), start of the last merged program (FFDB), start of the
    # variables (FFDD). The first 30h bytes of the card (8000-802F) hold a copy, from FFD0 on
    PROG_PTRS = 0xFFD0
    VARS_PTR = 0xFFDD

    def _program_end_ptrs(self) -> tuple[int, ...]:
        off = self.model.prog_end_ptr - self.PROG_PTRS
        return (self.model.prog_end_ptr, self.model.ram[0] + off)

    def _program_top(self) -> int:
        return self._word(self.VARS_PTR)


def _glyph_table(banks: bytes) -> dict[bytes, str]:
    """Character shapes for lcdtext.lcd_text (which takes them from machine._glyphs)"""
    out = {bytes(5): " "}
    for code in range(0x21, 0x7F):
        a = GLYPHS + 5 * (code - 0x20)
        out.setdefault(banks[a : a + 5], chr(code))
    return out
