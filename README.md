# ChirpDeck

ChirpDeck is a local radio programming app for Windows and Ubuntu. It edits channel memories, checks them against the radio, and reads or writes the radio through the programming cable plugged into that computer. The browser UI stays on `127.0.0.1`.

When [CHIRP](https://chirp.danplanet.com/) is installed in the same Python environment, ChirpDeck uses CHIRP's drivers for serial clone, `.img` files, and radio limits. Without it, an offline engine still edits lineups for the Baofeng K6, Baofeng UV-5R, and Quansheng UV-K5 and saves backups without writing the radio. The header badge shows **Live CHIRP driver engine** or **Offline / demo engine**.

## Features

- **Live CHIRP driver engine** for serial clone, radio images, and the driver's bands, modes, slot bounds, name length, and power levels. Baofeng K6 on CHIRP `next` is the radio this was shaped around. Other CHIRP radios appear once that package imports.
- **Find Frequencies** for a city, ZIP, or coordinates, with service filters and an **On radio** badge when a result is already in the lineup.
- **Live download and upload progress**, including a connecting state, a 0–100% bar as the radio reports each block, and elapsed time.
- **Backup-backed Pocket Channel Cheat Sheet** drawn from the newest radio download or upload, with a printable page and a standalone HTML download.
- **Test cable** diagnostics for Windows `COMx` and Linux `/dev/ttyUSB*` / `/dev/ttyACM*` ports, CH340, FTDI, Prolific, and CP210x adapters, the Linux `dialout` group, and the Baofeng plug checklist.
- **Auto COM-port detection** that prefers a recognized programming cable on launch and from the Auto-detect button.
- **Windows installer** (`ChirpDeck-Setup.exe`) that bundles Python, the UI, and CHIRP `next` drivers, plus **Windows and Ubuntu** launchers that create a virtualenv, build the UI, and open the app. A second Windows launch opens the copy that is already running.
- **In-app updates.** The top bar says whether you're up to date. When a newer ChirpDeck is ready, **Update now** installs it and keeps your saved channels.

Also included: in-place channel editing, travel profiles, plain-English radio settings, a guided tutorial, RX-only locks for weather and airband, duplicate cleanup, CHIRP CSV import and export, and **Preview upload** before a write.

## Ubuntu

Python 3.10+ is required. Node.js is required the first time, to build the browser UI.

```bash
sudo apt install git python3 python3-venv python3-pip nodejs npm
# After you plug in the cable, so ChirpDeck can open it:
sudo usermod -aG dialout "$USER"
# Log out and back in so the new group applies.

git clone https://github.com/GateShark/ChirpDeck.git
cd ChirpDeck
./start-ubuntu.sh
```

The script creates `.venv`, installs the Python dependencies, builds `frontend/dist` if it is missing, and opens `http://127.0.0.1:8765/`. It also creates or updates `~/Desktop/ChirpDeck.desktop` with ChirpDeck's teal radio-wave icon.

If Git or Node were unpacked into `~/.local/opt/chirpdeck-tools` instead of installed for the whole computer, `./start-ubuntu.sh` finds them there. The desktop shortcut can open ChirpDeck without an extra wrapper. Node is picked up from a versioned folder such as `node-v22*/bin`, and Git from `usr/bin` (with `usr/lib/git-core` on Ubuntu and Debian, or `libexec/git-core`). Set `CHIRPDECK_TOOLS` if that folder lives somewhere else.

Ubuntu's CHIRP package often lives in the system Python and is invisible inside a normal virtualenv. If that system Python can import `chirp` (a copy under your home directory does not count), `./start-ubuntu.sh` creates the virtualenv with `--system-site-packages`.

If CHIRP is unpacked in your home directory instead of installed system-wide, set `CHIRPDECK_CHIRP_PATH` to the directory that contains the `chirp` package. A `.deb` extracted with `dpkg-deb -x` into `~/.local/opt/chirp` looks like this:

```bash
export CHIRPDECK_CHIRP_PATH="$HOME/.local/opt/chirp/usr/lib/python3/dist-packages"
./start-ubuntu.sh
```

When that variable is unset and system Python cannot `import chirp`, `./start-ubuntu.sh` checks `~/.local/opt/chirp/usr/lib/python3/dist-packages` and `~/.local/lib/python*/site-packages` and uses the first directory that contains `chirp`.

To point at a CHIRP source tree instead:

```bash
export CHIRPDECK_CHIRP_PATH="$HOME/chirp"
./start-ubuntu.sh
```

`CHIRP_PATH` is accepted as well. The path must contain a `chirp` package directory (`chirp/drivers`, `chirp/directory.py`).

## Windows

### Windows Installer (Recommended)

Download **ChirpDeck-Setup.exe** from the [latest GitHub Release](https://github.com/GateShark/ChirpDeck/releases/latest) and run it. The installer is a single file. It includes Python, the ChirpDeck backend, the built browser UI, and CHIRP `next` drivers, so you do not need to install Python, Node.js, or Git.

Setup installs per user under `%LOCALAPPDATA%\Programs\ChirpDeck` and does not need administrator rights. Saved channels, backups, and settings go in `%LOCALAPPDATA%\ChirpDeck\data`, so upgrading or reinstalling leaves them alone. Desktop and Start Menu shortcuts use ChirpDeck's teal radio-wave icon. Launching ChirpDeck opens `http://127.0.0.1:8765/` and reuses a copy that is already running.

The installer is unsigned. If Windows SmartScreen says Windows protected your PC, choose **More info**, then **Run anyway**.

If Device Manager shows an unknown USB serial device after you plug in the programming cable, install the CH340 driver. Setup can open the driver download page; it does not install a driver unless you ask.

### From a git clone

Install Python 3.10+ from [python.org](https://www.python.org/downloads/) and check **Add python.exe to PATH**. Install Node.js for the first UI build. Install the CH340 driver if Device Manager shows an unknown USB serial device.

```bat
git clone https://github.com/GateShark/ChirpDeck.git
cd ChirpDeck
start-windows.bat
```

PowerShell:

```powershell
cd ChirpDeck
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1
```

Both scripts create `.venv`, install dependencies, build the UI the first time, and open `http://127.0.0.1:8765/`. They also create or update `%USERPROFILE%\Desktop\ChirpDeck.lnk` with ChirpDeck's icon (`assets\chirpdeck.ico`).

If portable Git or Node live in `%USERPROFILE%\.local\opt\chirpdeck-tools`, the Windows launchers add them to PATH when they are not already installed. The desktop shortcut points straight at `start-windows.bat`, so no separate wrapper is required. Set `CHIRPDECK_TOOLS` to use a different folder.

If CHIRP is installed for that same Python (`py -3 -c "import chirp"` succeeds), the virtualenv is created with `--system-site-packages`. A source checkout works the same way as on Ubuntu:

```bat
set CHIRPDECK_CHIRP_PATH=C:\chirp
start-windows.bat
```

The cable shows up as `COM3`, `COM4`, and so on. ChirpDeck selects a CH340, FTDI, Prolific, or CP210x programming cable when one is plugged in. You can still type any port.

## Desktop shortcut

Shortcuts use ChirpDeck's teal radio-wave icon from `frontend/public/favicon.svg` (the browser icon too). `assets/chirpdeck.ico` holds Windows sizes 16, 32, 48, 64, 128, and 256. `assets/chirpdeck.png` is the 256×256 PNG. The launchers refresh the shortcut each time they run. To install only the shortcut:

```bat
install-shortcut-windows.bat
```

```bash
./install-shortcut-ubuntu.sh
```

The Windows shortcut points at `start-windows.bat` and sets the icon to `assets\chirpdeck.ico`. The Ubuntu shortcut is `~/Desktop/ChirpDeck.desktop`. The script marks that file executable and, when `gio` is available, trusts it with `gio set metadata::trusted true`. Its icon is `frontend/public/favicon.svg`, or `assets/chirpdeck.png` if that SVG is missing.

## Updates

Open ChirpDeck and look at the top bar. A green **You're up to date (v0.10.1)** means this copy matches the public version. **Update available** means a newer ChirpDeck is ready. Click that label to see what's new, then press **Update now**.

The update keeps your saved channels and backups in `data/`. It also saves a spare copy under `update-backups/` before downloading. ChirpDeck then restarts itself. If you edited ChirpDeck's own program files, the button explains why it will not overwrite them. **Check again** looks immediately instead of waiting.

A `git clone` copy can install the update with **Update now**. A Windows installer copy checks GitHub Releases instead. When a newer version is ready, ChirpDeck offers **Download ChirpDeck Setup** so you can run the latest `ChirpDeck-Setup.exe`. Your saved channels stay in the data folder either way. A folder that was copied without git and without the installer cannot update itself from the button.

## Using ChirpDeck

1. Download from the radio first. ChirpDeck saves a timestamped backup and shows live progress while the clone runs.
2. Edit the lineup. Rows are checked against the radio's bands, name length, and modes. NOAA Weather and airband are stored receive-only.
3. Find Frequencies and add stations. A green **On radio** badge marks a frequency already programmed.
4. Open **Preview upload** to see added, removed, and changed channels. Confirm writes the radio only when the live CHIRP driver is loaded, after a pre-upload backup.
5. Open the cheat sheet for a pocket card of the latest radio backup.
6. Use Test cable if the port does not open. On Ubuntu, a missing `dialout` membership is reported in plain language.

Travel profiles such as San Antonio Home and Niceville Travel can be saved, loaded, or merged. `examples/san-antonio-k6.csv` is a starter lineup in CHIRP's CSV format.

Snapshots live in `data/backups/` inside the checkout, or under `CHIRPDECK_DATA`. A folder chosen in the Backups panel is remembered and used for later snapshots. That data stays on this computer and is not part of the git history.

## Tests

```bash
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r backend/requirements-dev.txt
pytest

cd frontend
npm install
npm run build
```

`npm run build` runs `tsc --noEmit` and then Vite.

For UI work while the API is already running:

```bash
# terminal 1
python -m uvicorn chirpdeck.main:app --app-dir backend --host 127.0.0.1 --port 8765 --reload
# terminal 2
cd frontend && npm run dev
```

Vite serves `http://127.0.0.1:5173/` and proxies `/api` to port 8765.

## Environment

| Variable | Purpose |
| --- | --- |
| `CHIRPDECK_PORT` | Listen port. Default `8765`. |
| `CHIRPDECK_TOOLS` | Folder of portable Git, Node, and Python. Default `~/.local/opt/chirpdeck-tools` (Ubuntu) or `%USERPROFILE%\.local\opt\chirpdeck-tools` (Windows). |
| `CHIRPDECK_LAUNCHER` | Start script to run again after an in-app update. The launchers set this. |
| `CHIRPDECK_CHIRP_PATH` or `CHIRP_PATH` | Directory that contains the `chirp` package. |
| `CHIRPDECK_DATA` | Where sessions, backups, and the RepeaterBook cache are stored. The Windows installer sets this to `%LOCALAPPDATA%\ChirpDeck\data`. |
| `CHIRPDECK_PACKAGED` | Set by the Windows installer launcher so updates check GitHub Releases instead of git. |
| `REPEATERBOOK_API_KEY` or `CHIRPDECK_REPEATERBOOK_KEY` | Optional RepeaterBook token. |
| `CHIRPDECK_DISABLE_CHIRP` | Force the offline engine even if CHIRP imports. |
| `CHIRPDECK_DISABLE_NETWORK` | Skip RepeaterBook and geocoding. Built-in tables still load. |

## Credits

- **Gate** ([@GateSharks](https://x.com/GateSharks))
- **Grok Bot**
- **[CHIRP](https://chirp.danplanet.com/)**, the radio driver engine ChirpDeck uses for live clone, images, and radio features

## License

ChirpDeck is released under the MIT License. See `LICENSE`.

CHIRP is a separate project. When you install it for live radio access, its own license applies to that package.
