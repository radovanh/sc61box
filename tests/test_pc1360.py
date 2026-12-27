"""PC-1360 (fork addition, see sc61box/pc1360.py). Needs rom/cpu-1360.rom and rom/bas-1360.rom"""

import pygame
import pytest
from helpers import finish, make_app, settle
from helpers import typ as _typ

from sc61box import basictext, display, keytype, machine, pc1360_basic, programs, tape
from sc61box.autotype import Typer
from sc61box.lcdtext import lcd_text
from sc61box.machine import CLOCK, KEYS_1350, find_rom, new_machine
from sc61box.pc1360 import KEYS_1360, PC1360


def _have_rom() -> bool:
    try:
        return bool(find_rom("cpu-1360.rom") and find_rom("bas-1360.rom"))
    except machine.RomNotFound:
        return False


needs_rom = pytest.mark.skipif(not _have_rom(), reason="no PC-1360 ROM (rom/cpu-1360.rom)")


def lines(m):
    return [s.rstrip().rstrip("_") for s in lcd_text(m).split("\n")]


def boot(card=0):
    """A new machine asks whether to clear the RAM card; answer Y"""
    m = new_machine("1360", card)
    m.run(CLOCK * 2)
    t = Typer(m)
    t.add_keys([["Y"]])
    finish(m, t)
    m.run(CLOCK)
    return m, t


def typ(m, t, text, wait=0.5, mode=None):
    _typ(m, t, text, wait, mode)
    return lines(m)


def stored(m):
    a, end = m.program_start(), m._word(0xFFD9)
    return bytes(m.mem[a + 1 : end])


@needs_rom
def test_boot_asks_then_shows_run_mode():
    m = new_machine("1360")
    assert isinstance(m, PC1360)
    m.run(CLOCK * 2)
    assert lines(m)[:2] == [' MEM$ = "C"', " RAM CARD S1 CLEAR O.K. ?"]
    m, t = boot()
    assert lines(m) == [" RUN MODE", " >", "", ""]
    assert m.symbols() == {"RUN"}
    assert "31134." in "".join(typ(m, t, "MEM\n"))


@needs_rom
def test_every_key_types_its_character():
    m, t = boot()
    plain = "QWERTYUIOPASDFGHJKL=ZXC"
    assert " " + plain in typ(m, t, plain)
    m, t = boot()
    plain = "VBNM0123456789()/*-+.,;"
    assert " " + plain in typ(m, t, plain)
    m, t = boot()
    typ(m, t, '10 A$="!#$%&?π√@<>¥^ab:"\n', mode="PRO")
    assert basictext.program_text(m.mem, start=m.program_start()) == '10 A$="!#$%&?π√@<>¥^ab:"\n'


SOURCE = """10 WAIT 0:CLS
20 FOR I=1 TO 3 STEP 2
30 PRINT "print to 10";I;SIN I
40 NEXT I
50 IF A=1 THEN 200
60 IF A$="GOTO 10" THEN PRINT A:GOTO 10
70 ON A GOTO 10,20, 30:GOSUB 200
80 RESTORE 100:READ B,C$
90 GOTO A
100 DATA 1,PRINT,"A B",-5
110 REM  A PRINT "x" GOTO 10
120 LINE (0,0)-(149,31),X,B:PSET (1,2):CIRCLE (10,10),5
130 POKE &E000,1,2:CALL &E000:X=PEEK 10
140 B$=LEFT$ (A$,2)+MID$ (B$,1,1)+CHR$ 65+INKEY$
150 DIM Z(10,2):Z(1,2)=√4+π*2^3
160 INPUT "N?";N:RANDOM:X=RND 5
170 IF A<>2 AND B>=3 OR C<=4 LET D=5
180 RUN 10
190 LPRINT USING "###.##";A
200 GCURSOR (3,4):GPRINT "1F2E":RETURN
"""


@needs_rom
def test_tokens_are_those_of_the_rom():
    """Text put into RAM directly is byte for byte what the ROM stores for the typed text"""
    m, t = boot()
    t.add_mode("PRO")
    t.add_program(SOURCE)
    finish(m, t)
    m.run(CLOCK)
    typed = keytype.typed_text(SOURCE, "1360")
    data = basictext.encode_program(typed, m.mem)
    assert data is not None
    got = pc1360_basic.program_lines(m.mem, m.program_start())
    mem = bytearray(m.mem)
    mem[0x8031 : 0x8031 + len(data)] = data
    mem[0x8031 + len(data)] = 0xFF
    assert got == pc1360_basic.program_lines(mem, 0x8030)
    assert stored(m) == data
    # and the listing encodes to the same program again
    assert basictext.encode_program(basictext.program_text(m.mem, start=0x8030), m.mem) == data


@needs_rom
def test_keywords_are_those_of_the_rom():
    bank0 = new_machine("1360").banks[:0x4000]
    a, found = 0x18E9, {}
    while a < 0x1D31:
        n = bank0[a] & 0x0F
        found[bank0[a + 1]] = bank0[a + 4 : a + 4 + n].decode("ascii")
        a += 4 + n
    assert found == pc1360_basic.KEYWORDS


@needs_rom
def test_stored_program_runs():
    m, t = boot()
    typ(m, t, "", mode="PRO")
    data = basictext.encode_program("10 A=0\n20 A=A+1:IF A<5 THEN 20\n30 PRINT A\n", m.mem)
    assert m.store_program(data)
    assert "5." in "".join(typ(m, t, "RUN\n", mode="RUN"))
    assert m.program_room() > 31000


@needs_rom
def test_power_switch_and_saved_ram_keep_the_program(tmp_path):
    m, t = boot()
    typ(m, t, "10 PRINT 1\n", mode="PRO")
    m.power_off()
    m.run(CLOCK)
    assert not m.power
    path = str(tmp_path / "ram.bin")
    m.save_ram(path)
    m.power_on()
    m2 = new_machine("1360")
    assert m2.load_ram(path)
    for x in (m, m2):  # neither asks to clear the RAM card
        x.run(CLOCK * 2)
        assert lines(x)[0] in (" PROGRAM MODE", " RUN MODE")
        assert basictext.program_text(x.mem, start=0x8030) == "10 PRINT 1\n"


@needs_rom
def test_closing_at_the_first_question_asks_again(tmp_path):
    m = new_machine("1360")
    m.run(CLOCK * 2)
    m.power_off()
    m.save_ram(str(tmp_path / "ram.bin"))
    m2 = new_machine("1360")
    assert m2.load_ram(str(tmp_path / "ram.bin"))
    m2.run(CLOCK * 2)
    assert "CLEAR O.K. ?" in lcd_text(m2)


@needs_rom
def test_reset_button_keeps_the_program():
    m, t = boot()
    typ(m, t, "10 PRINT 1\n", mode="PRO")
    m.press_reset()
    m.run(CLOCK // 10)
    m.reset_key = False
    m.run(CLOCK * 2)
    assert "CLEAR" not in lcd_text(m)
    assert basictext.program_text(m.mem, start=0x8030) == "10 PRINT 1\n"


@needs_rom
def test_state_in_any_bank():
    """The state can be saved whatever ROM bank is selected, and brings the bank back"""
    m, t = boot()
    data = basictext.encode_program("10 WAIT 0:A=SIN 30+LN 2:LINE (0,0)-(9,9):GOTO 10\n", m.mem)
    m.store_program(data)
    typ(m, t, "RUN\n", mode="RUN")
    seen = {}
    for _ in range(4000):
        m.run(50)
        seen.setdefault(m.bank, m.snapshot())
        if len(seen) > 1:
            break
    assert len(seen) > 1, lcd_text(m)
    for bank, state in seen.items():
        m2 = new_machine("1360")
        m2.restore(state)
        assert m2.bank == bank
        assert m2.mem == new_state_mem(m2, state)
        m2.run(CLOCK // 10)


def new_state_mem(m, state):
    import base64

    return bytearray(base64.b64decode(state["mem"]))


@needs_rom
def test_tape_round_trip(tmp_path):
    m, t = boot()
    typ(m, t, '10 PRINT "ABC";123\n', mode="PRO")
    path = str(tmp_path / "t.wav")
    tape.write_wav(path, tape.record(m, 'CSAVE "TEST"'))
    m2, _t = boot()
    m2.tape = tape.TapeIn(path)
    tape._type(m2, 'CLOAD "TEST"\n', "RUN")
    while not m2.tape.done(m2.cpu.cycles):
        m2.run(CLOCK)
    m2.run(CLOCK)
    assert basictext.program_text(m2.mem, start=0x8030) == '10 PRINT "ABC";123\n'


@needs_rom
def test_machine_code_and_beep():
    m, t = boot()
    typ(m, t, "POKE &E000,2,85,16,144,0,82,55\n")
    typ(m, t, "CALL &E000\n")
    assert m.mem[0x9000] == 0x55
    m.sound_events.clear()
    typ(m, t, "BEEP 1\n")
    assert {v & 3 for _, v in m.sound_events} == {0, 3}  # the 4 kHz tone on and off


@needs_rom
def test_app(tmp_path):
    pygame.init()
    app = make_app("1360")
    assert app.is1350 and not app.norom and app.m.card == 0
    assert "PC-1360" in pygame.display.get_caption()[0]
    for _ in range(60):
        app.frame()
    app.typer.add_keys([["Y"]])
    settle(app)
    for _ in range(60):
        app.frame()
    path = tmp_path / "p.bas"
    path.write_text('10 PRINT "HI";2+3\n', encoding="utf-8")
    app.open_program(programs.load_program(str(path)), run=True)
    settle(app)
    assert "HI5." in lcd_text(app.m).replace(" ", "")
    app.set_mode("OFF")
    assert not app.m.power
    app.set_mode("ON")
    for _ in range(40):
        app.frame()
    assert app.m.power and "RUN MODE" in lcd_text(app.m)


def test_keys_and_picture():
    assert set(KEYS_1360) == set(KEYS_1350)
    pygame.init()
    pygame.display.set_mode(display.out_size("1360"))
    assert set(display.Panel("1360").key_rects) <= set(KEYS_1360) | {"BRK"}


def test_without_rom_only_the_workbench():
    m = new_machine("1360", rom=False)
    m.write(0x9000, 1)
    assert m.norom and m.read(0x9000) == 1
    app = make_app("1360", norom=True)
    assert app.bench_only


def test_addresses_alone_do_not_mean_pc1360():
    prog = programs.Program(name="x", title="x", paths=[], blocks=[(0xC000, b"\0" * 16)])
    assert "1360" not in (prog.inferred or [])


def test_single_bank_is_not_taken_for_a_basic_rom(tmp_path):
    path = tmp_path / "b0-1360.rom"
    path.write_bytes(bytes(0x4000))
    app = make_app("1251", norom=True)
    app.put_rom(str(path))
    from sc61box import paths

    assert not (tmp_path / "bas-1251.rom").exists()
    with pytest.raises(OSError):
        open(paths.data_dir() + "/bas-1251.rom", "rb")


CARDS = [(0, 0x8030, "31134."), (16, 0xC030, "14750."), (8, 0xE030, "6558.")]


@needs_rom
@pytest.mark.parametrize("card, start, free", CARDS)
def test_ram_cards(card, start, free, tmp_path):
    m, t = boot(card)
    assert m.card == card and m.model.prog_start == start == m._word(0xFFD7)
    assert free in "".join(typ(m, t, "MEM\n"))
    data = basictext.encode_program("10 A=0\n20 A=A+1:IF A<5 THEN 20\n30 PRINT A*7\n", m.mem)
    typ(m, t, "", mode="PRO")
    assert m.store_program(data)
    assert "35." in "".join(typ(m, t, "RUN\n", mode="RUN"))
    m.power_off()
    path = str(tmp_path / "ram.bin")
    m.save_ram(path)
    m2 = new_machine("1360", card)
    assert m2.load_ram(path)
    m2.run(CLOCK * 2)
    assert "CLEAR" not in lcd_text(m2)
    assert basictext.program_text(m2.mem, start=start).endswith("30 PRINT A*7\n")
    other = new_machine("1360", 8 if card != 8 else 16)
    assert not other.load_ram(path)
    with pytest.raises(ValueError):
        other.restore(m.snapshot())


def test_small_card_repeats():
    m = new_machine("1360", 8, rom=False)
    m.write(0x8123, 0x55)
    assert [m.read(a) for a in (0x8123, 0xA123, 0xC123, 0xE123)] == [0x55] * 4
    assert m.writable(0xE123) and not m.writable(0x8123)


def test_menu_shows_the_card():
    app = make_app("1360", norom=True)
    labels = [i.label for i in app.popup_items("model")]
    assert [x for x in labels if "1360" in x] == [
        "PC-1360 8KBカード", "PC-1360 16KBカード", "PC-1360 32KBカード"
    ]  # fmt: skip
    assert {"PC-1350", "PC-1350 8KBカード", "PC-1350 16KBカード"} <= set(labels)
    app.open_bar_popup("model")
    assert app.popup_mark() == "PC-1360 32KBカード"
    app.switch_model_to("1360", 8)
    assert app.closing and app.switch_card == 8
    app = make_app("1360", norom=True, card=8)
    assert app.bar_info().startswith("PC-1360 8KBカード")
    assert app.ram_file.endswith("ram-1360-8k-norom.bin")


@pytest.mark.parametrize("card, start, _free", CARDS)
def test_default_address_for_bin_files(card, start, _free, tmp_path, monkeypatch):
    from sc61box import host

    asked = []
    monkeypatch.setattr(host, "ask_text", lambda title, text, default: asked.append(default))
    path = tmp_path / "x.bin"
    path.write_bytes(b"\x37")
    make_app("1360", norom=True, card=card).open_bin(str(path))
    assert asked == [f"&{start:04X}"]
