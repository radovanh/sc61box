# sc61box fork: what is different and how to build it

This is a fork of [woriguchi/sc61box](https://github.com/woriguchi/sc61box), an emulator of the
SHARP PC-1251, PC-1245, PC-1261 and PC-1350 pocket computers. It is based on version 0.7.15 and adds
a PC-1360 and several desktop features. For everything else, see the original
[README in English](README.en.md) or [in Japanese](README.md).

The changes are on the branch `local-model-menu`. The `main` branch is the original without changes.

## What the fork adds

These features are in the desktop program only, not in the browser version.

- **Model button.** The bottom bar has a button with the name of the current model. Choosing another
  model saves the RAM, closes the machine and opens the new one, without restarting the program.
- **PC-1350 RAM cards in the model menu.** Choose the PC-1350 without a card, or with an 8 KB or
  16 KB card. Each card size has its own saved RAM.
- **Load button.** Opens a file dialog for `.bas`, `.hex`, `.dmp`, `.bin`, `.wav` and `.rom` files.
  It is also under Programs → Load file….
- **Machine code from `.bin` files.** The emulator asks for the load address (`6030`, `&6030` and
  `&H6030` all work), writes the bytes to RAM and shows the `CALL` to type. Dropping a `.bin` on the
  window does the same.
- **Your own program folder.** "Open folder" in the program list chooses the folder whose programs
  are listed. The choice is remembered; "Default list" goes back.
- **PC-1360.** See below.
- **Windows exe.** The exe opens the model and RAM card used last time.

A `.bin` overwrites whatever is at its address. On a PC-1350 without a card, for example, &6030 is
the start of the BASIC program area.

## PC-1360

The PC-1360 runs BASIC, graphics, machine code, sound and cassette from the real ROM. The model menu
offers three RAM cards:

| Card | RAM | BASIC start (default address for a `.bin`) |
| --- | --- | --- |
| 8 KB | E000-FFFF | &E030 |
| 16 KB | C000-FFFF | &C030 |
| 32 KB | 8000-FFFF | &8030 |

**BASIC needs the ROM.** There is no ROM-less BASIC for this model: without the ROM only the
machine-code workbench opens. The ROM is two files:

| File | Contents | Size |
| --- | --- | --- |
| `cpu-1360.rom` | the CPU's internal ROM | 8192 bytes |
| `bas-1360.rom` | the BASIC ROM, all eight banks | 131072 bytes |

If your BASIC ROM is split into the banks `b0-1360.rom` to `b7-1360.rom`, join them in this order in
a Command Prompt:

```bat
copy /b b0-1360.rom+b1-1360.rom+b2-1360.rom+b3-1360.rom+b4-1360.rom+b5-1360.rom+b6-1360.rom+b7-1360.rom bas-1360.rom
```

On the first start the machine asks `RAM CARD S1 CLEAR O.K. ?`. Press Y.

Limits:

- No printer, serial port or second RAM card.
- Programs with machine code are listed for the PC-1360 only if they are in a folder named `pc1360`
  or contain the line `# model: 1360`.
- The picture is the PC-1350's with the name changed. Its KANA key switches to lowercase, because
  this ROM has no kana.

## ROM files

ROMs are not included, neither here nor in the exe. The other models run BASIC without one. The exe looks
for ROM files in `%USERPROFILE%\.sc61box\`; when running from source, the folder `rom\` works too.
You can also drop a ROM file on the window and restart. The file names for the other models are in
the [original README](README.en.md#using-the-rom).

## Running the Windows exe

Extract the whole zip and start `sc61box.exe`. Keep the folder `_internal` next to it: the exe does
not run without it. Python is not needed.

The exe takes the same options as the original, for example:

```bat
sc61box.exe --model 1360 --card 8
sc61box.exe --model 1350 --card 16
sc61box.exe --lang en
```

It has no console window, so `--help` and `--version` print nothing. If it closes at once, look at
the end of `%TEMP%\sc61box-gui.log`.

Saved RAM and settings are in `%USERPROFILE%\.sc61box\`.

## Running from source

With [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/):

```sh
git clone -b local-model-menu https://github.com/radovanh/sc61box.git
cd sc61box
uv run sc61box
```

## Building the Windows exe

You need git and Python 3.10 or newer (the release was built with Python 3.14, 64-bit). Python must
include tkinter, which the python.org installer adds by default. Run these commands in PowerShell.

1. Get the source:

   ```powershell
   git clone -b local-model-menu https://github.com/radovanh/sc61box.git
   cd sc61box
   ```

2. Create a virtual environment and install sc61box and PyInstaller in it:

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install . pyinstaller
   ```

3. Build:

   ```powershell
   .venv\Scripts\pyinstaller --noconfirm --windowed --name sc61box `
     --distpath dist --workpath build --specpath build `
     --icon "$PWD\sc61box\assets\icon.png" `
     --collect-all sc61box --collect-all pygame `
     --collect-data imageio_ffmpeg --collect-binaries imageio_ffmpeg `
     --copy-metadata sc61box --copy-metadata imageio-ffmpeg `
     --add-data "$PWD\programs;programs" `
     tools\launcher\sc61box_gui.py
   ```

The result is `dist\sc61box\sc61box.exe`. To move it, copy the whole folder `dist\sc61box`.

After changing the source, reinstall it before building again. Otherwise the exe contains the old
code:

```powershell
.venv\Scripts\python -m pip install --force-reinstall --no-deps .
```

Close the emulator before rebuilding, because a running exe locks its folder.

## Tests

```sh
uv run pytest -q tests
```

Tests that need a ROM are skipped when the ROM is missing. On Windows, six tests are known to fail
at this version. None of them is about the PC-1360; one, in `test_ui`, is caused by the model button.

## Rights

The code is under the MIT License ([LICENSE](LICENSE)), like the original by origuchi. SHARP is a
trademark of Sharp Corporation. This is an unofficial emulator and has no connection with Sharp
Corporation.
