"""No-console launcher for sc61box (fork addition, not part of the original sc61box).

The PC is switched with the model button in the emulator's bottom bar.
Started without --model, this launcher opens the PC used last time; the
choice is kept in ~/.sc61box/launcher.json.

A windowed exe has no stdout/stderr, so they are redirected (errors: %TEMP%/sc61box-gui.log).
"""

import json
import os
import sys
import tempfile

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.path.join(tempfile.gettempdir(), "sc61box-gui.log"), "a", encoding="utf-8")

from sc61box import app as app_module  # noqa: E402
from sc61box import paths  # noqa: E402
from sc61box.cli import cli  # noqa: E402

PREFS = os.path.join(paths.data_dir(), "launcher.json")


def last_model() -> tuple[str | None, int]:
    """the model and RAM card (PC-1350) used last time"""
    try:
        with open(PREFS, encoding="utf-8") as f:
            prefs = json.load(f)
        return prefs.get("model"), int(prefs.get("card", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None, 0


def remember_models() -> None:
    """write the model of every machine that is opened (also after a switch in the bar)"""
    init = app_module.App.__init__

    def wrapped(self, *args, **kwargs):
        init(self, *args, **kwargs)
        try:
            os.makedirs(os.path.dirname(PREFS), exist_ok=True)
            with open(PREFS, "w", encoding="utf-8") as f:
                json.dump({"model": self.m.model.name, "card": self.m.card}, f)
        except OSError:
            pass

    app_module.App.__init__ = wrapped


if __name__ == "__main__":
    remember_models()
    if not any(a == "--model" or a.startswith("--model=") for a in sys.argv[1:]):
        model, card = last_model()
        if model:
            extra = ["--model", model]
            if card and not any(a == "--card" or a.startswith("--card=") for a in sys.argv[1:]):
                extra += ["--card", str(card)]
            sys.argv[1:1] = extra
    cli()
