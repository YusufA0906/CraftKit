# CraftKit setup

Run these from the CraftKit folder. Build first: the shortcut points at the .exe unless you pass `--source`.

## Build the .exe

```
pip install pyinstaller
python tools/build_exe.py
```

This makes `dist/CraftKit/CraftKit.exe`, which runs without Python.

- Built in place, the .exe keeps using this folder's settings, servers and Java runtimes, so rebuilding never
  touches them.
- Copied somewhere else, the `dist/CraftKit` folder is self-contained and keeps its data beside `CraftKit.exe`.

## Shortcut

A Desktop shortcut to `dist/CraftKit/CraftKit.exe`:

```
python tools/shortcuts.py
```

Re-run it after moving the folder.

| Command | What it does |
|---|---|
| `python tools/shortcuts.py` | create or update the shortcut, pointing at the .exe (stops if it isn't built yet) |
| `python tools/shortcuts.py --source` | point it at `CraftKit.pyw` (run with `pythonw`) instead |
| `python tools/shortcuts.py --remove` | delete it |
