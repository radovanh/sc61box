"""Desktop loading of a machine-code .bin (the address is asked)"""

from helpers import make_app, settle

from sc61box import host
from sc61box.app import model_label


def test_load_bin_asks_address(tmp_path, monkeypatch):
    f = tmp_path / "code.bin"
    f.write_bytes(bytes([1, 2, 3, 4]))
    app = make_app()
    settle(app)
    base = app.m.model.prog_start
    monkeypatch.setattr(host, "ask_text", lambda *a: None)  # cancel
    app.open_file(str(f))
    assert app.bin_addr is None
    monkeypatch.setattr(host, "pick_file", lambda *a: str(f))
    monkeypatch.setattr(host, "ask_text", lambda *a: f"&H{base:04X}")
    app.load_dialog()
    assert bytes(app.m.mem[base : base + 4]) == bytes([1, 2, 3, 4])
    assert app.bin_addr == base


def test_chosen_folder_lists_bin(tmp_path, monkeypatch):
    f = tmp_path / "code.bin"
    f.write_bytes(bytes([1, 2, 3, 4]))
    app = make_app()
    settle(app)
    monkeypatch.setattr(host, "pick_folder", lambda *a: str(tmp_path))
    app.open_menu()
    app.menu_action("folder")
    assert [p.title for p in app.menu.items] == ["code.bin"]
    app.frame()
    base = app.m.model.prog_start
    monkeypatch.setattr(host, "ask_text", lambda *a: f"&{base:04X}")
    app.menu_action("load")
    assert bytes(app.m.mem[base : base + 4]) == bytes([1, 2, 3, 4])
    app.open_menu()
    app.menu_action("default")
    assert app.menu.chosen == ""


def test_model_menu_ram_card():
    app = make_app()
    labels = [i.label for i in app.popup_items("model")]
    assert [x for x in labels if x.startswith("PC-1350")] == [
        model_label("PC-1350", c) for c in (0, 8, 16)
    ]
    app.switch_model_to("1350", 16)
    assert (app.switch_model, app.switch_card, app.closing) == ("1350", 16, True)
