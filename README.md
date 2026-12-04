# Screenify

Minimal Android screen mirroring for Arch Linux using ADB and scrcpy.

Screenify discovers Android devices through ADB and manages native scrcpy windows for mirroring and remote control. The video surface is scrcpy's own window, not an embedded player; this keeps the integration simple and reliable.

## Features

- Device discovery over USB and Wi-Fi ADB, refreshed every 2.5 seconds.
- Connected, unauthorized, offline, and unknown state reporting.
- Device model, manufacturer, serial, and connection type from ADB.
- One-click **Mirror Screen** action per connected device.
- Independent sessions for multiple devices, with explicit `--serial DEVICE_SERIAL`.
- Start, stop, restart, and failure/retry handling.
- Native scrcpy mouse, keyboard, scroll, Back/Home, and drag-and-drop support.
- Mirroring presets: Balanced, Performance, Quality.
- Display/audio settings filtered by the installed scrcpy version.
- Process cleanup limited to Screenify's own scrcpy instances.

## Requirements

- Arch Linux (X11; works with XFCE/Openbox and standard Qt)
- Python 3.10+
- PySide6
- System `adb` and `scrcpy`

Install the system tools:

```bash
sudo pacman -S android-tools scrcpy
```

Screenify locates both executables on `PATH`; it does not bundle them.

## Installation

From a source checkout:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

For development:

```bash
python -m pip install -e ".[dev]"
```

## Usage

After installation:

```bash
screenify
```

Or from the source directory:

```bash
python main.py
```

Connect your phone over USB, enable USB debugging, and approve the authorization prompt. Devices appear automatically. Click **Mirror Screen** on a connected device to open its native scrcpy window.

For Wi-Fi devices already connected through ADB, Screenify uses the exact serial reported by ADB, for example `192.168.1.20:5555`. It does not scan the network, pair devices, or guess a port; the phone must be connected through ADB first.

### Wi-Fi ADB setup

**Android 11+ (Wireless debugging):**

1. Enable **Developer options → Wireless debugging**.
2. Tap **Pair device with pairing code** and note the IP, pairing port, and code.
3. On the host, replace the example IP and ports with the values shown on the phone:
   ```bash
   adb pair 192.168.0.157:PAIRING_PORT
   adb connect 192.168.0.157:DEBUG_PORT
   ```
4. Confirm the device is listed:
   ```bash
   adb devices -l
   ```

**Older Android (Android 10 and earlier, including Android 9):**

1. Connect USB and authorize the phone.
2. Find the phone's Wi-Fi IP:
   ```bash
   adb shell ip -f inet addr show wlan0
   ```
   Or use **Settings → About phone → Status → IP address**.
3. While USB is still connected, switch ADB to TCP mode:
   ```bash
   adb tcpip 5555
   ```
4. Unplug USB, then connect over Wi-Fi using the IP from step 2:
   ```bash
   adb connect 192.168.0.157:5555
   adb devices -l
   ```

Keep the phone and PC on the same Wi-Fi network. After a phone reboot, TCP mode usually resets; reconnect USB and repeat steps 3–4. If port `5555` is unavailable, use another port such as `5556` for both commands.

Once `adb devices -l` lists the phone, Screenify picks it up on the next refresh. The serial may be `IP:PORT` or an mDNS name such as `adb-..._adb-tls-connect._tcp.`.

## Mirroring lifecycle

```text
IDLE → STARTING → RUNNING → STOPPING → IDLE
              ↘ FAILED → Retry → STARTING
```

- **STARTING**: scrcpy was launched and is checked briefly to confirm it stays alive.
- **RUNNING**: the process is alive. Screenify does not claim the window is mapped or usable because scrcpy has no reliable CLI readiness signal.
- **FAILED**: early exit or launch error; use **Retry**.
- **Stop**: terminates only this device's scrcpy session.
- **Restart**: stops and starts only the selected session.

A device that disconnects or becomes unauthorized has its session stopped automatically. There is no restart loop.

## Remote control

Input is handled by scrcpy's native window:

- Left click: tap
- Scroll wheel: scroll
- Right click: Back
- Middle click: Home
- Keyboard: typing and shortcuts
- Drag and drop: supported file transfer
- `Alt+F`: fullscreen (version dependent)

Clipboard and audio forwarding depend on the scrcpy version, Android version, and device support. See `scrcpy --help` for version-specific shortcuts.

## Mirroring settings

Open **Mirroring settings** in the footer:

- Presets: Balanced (1080p/60), Performance (720p/30), Quality (native/60, higher bitrate).
- Maximum resolution, FPS limit, video bitrate.
- Window title; the ADB serial is appended to keep windows distinguishable.
- Fullscreen, stay awake, turn off the physical display.
- Audio enable/disable and source where supported.

Unsupported options are disabled in the dialog and omitted from the scrcpy command. Values are preferences, not guarantees.

## Android USB debugging

1. Open **Settings → About phone** and tap **Build number** seven times.
2. Open **System → Developer options** and enable **USB debugging**.
3. Connect the phone over USB and unlock it.
4. Accept the **Allow USB debugging?** prompt.

Connection type is inferred from ADB's transport identifier: a plain serial means USB, `host:port` means ADB over TCP/IP, `adb-..._adb-tls-connect._tcp.` means Android wireless debugging, and `emulator-N` means an emulator.

## Tests

```bash
python -m compileall main.py screenify ui
python -m pytest -v
```

Tests use mocked ADB/scrcpy processes; no physical phone is required.

## Troubleshooting

- **ADB not found:** `sudo pacman -S android-tools`.
- **scrcpy not installed:** `sudo pacman -S scrcpy`.
- **Unauthorized device:** unlock the phone and approve the USB debugging prompt.
- **Mirroring stops immediately:** check terminal logs for scrcpy's exit code and stderr summary.
- **No audio:** confirm scrcpy, Android, and the device support audio forwarding.
- **Qt platform errors:** ensure `DISPLAY` is set and the Qt xcb plugin is installed.

## Project status

Implemented: ADB discovery, device states/metadata, automatic refresh, minimal Qt GUI, scrcpy option detection, per-device sessions, start/stop/restart/retry, disconnect handling, presets/settings, and process cleanup.

Not implemented: embedded video, wireless pairing UI, screen recording, custom clipboard/file-transfer UI, multi-session video layout.

Automated tests cover parsing, ADB execution, session management, settings generation, and cleanup. Real-device USB/Wi-Fi mirroring and audio forwarding depend on your hardware and installed scrcpy version.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Released under the MIT License. See [LICENSE](LICENSE).
