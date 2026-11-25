# Contributing to Screenify

Thanks for helping improve Screenify.

## Development setup

```bash
git clone <repository-url>
cd Screenify
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

System tools are required for real-device use:

```bash
sudo pacman -S android-tools scrcpy
```

## Running and testing

```bash
python main.py
# or, after editable install:
screenify
```

```bash
python -m compileall main.py screenify ui
python -m pytest -v
```

Automated tests mock ADB and scrcpy; no phone is required.

## Guidelines

- Keep the application minimal: avoid unnecessary abstractions and dependencies.
- Use argument lists for subprocesses; never use `shell=True`.
- Keep GUI updates on the Qt main thread; use signals from background work.
- Never report device state or mirroring success that ADB/scrcpy did not confirm.
- Add tests for behavior changes and update the README when user-facing behavior changes.
- Do not add mirroring internals, embedded video, pairing UI, recording, or audio pipelines unless explicitly in scope.

Open an issue before large changes so the design can be discussed.
