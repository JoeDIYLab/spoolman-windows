"""Start the Spoolman server on Windows.

The "Spoolman" Windows service (WinSW, see SpoolmanService.xml) runs this file with the
bundled Python. It reads the user's settings from %ProgramData%\\Spoolman\\spoolman.env,
points Spoolman at the Windows data folders and then starts the web server.
"""

import os
import sys
from pathlib import Path

INSTALL_DIR = Path(__file__).resolve().parent.parent
SERVER_DIR = INSTALL_DIR / "server"
PYTHON_DIR = INSTALL_DIR / "python"

# SPOOLMAN_WIN_DATA_ROOT is only meant for testing a build without touching ProgramData.
DATA_ROOT = Path(
    os.environ.get("SPOOLMAN_WIN_DATA_ROOT")
    or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Spoolman"
)
CONFIG_FILE = DATA_ROOT / "spoolman.env"
BAMBU_CONFIG_FILE = DATA_ROOT / "bambu-printers.ini"


def read_config(path: Path) -> dict[str, str]:
    """Read KEY=VALUE lines, ignoring blank lines and # comments."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def start_bambu_bridge(settings: dict[str, str], port: int) -> None:
    """Start the Bambu Lab bridge (bambu_bridge.py) if any printers are set up.

    It runs in the background of this process. A problem with it must never stop Spoolman.
    """
    try:
        # The embeddable Python doesn't add the script's folder to sys.path by itself.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import bambu_bridge

        bridge = bambu_bridge.start_in_background(
            config_file=BAMBU_CONFIG_FILE,
            spoolman_url=f"http://127.0.0.1:{port}",
            data_dir=Path(settings["SPOOLMAN_DIR_DATA"]),
            log_dir=Path(settings["SPOOLMAN_DIR_LOGS"]),
        )
        if bridge is not None:
            print(f"Bambu Lab bridge started for {len(bridge.printers)} printer(s)", flush=True)
    except Exception as exc:
        print(f"Bambu Lab bridge not started: {exc}", flush=True)


def main() -> None:
    settings = {
        "SPOOLMAN_HOST": "0.0.0.0",
        "SPOOLMAN_PORT": "7912",
        "SPOOLMAN_DB_TYPE": "sqlite",
        "SPOOLMAN_DIR_DATA": str(DATA_ROOT / "data"),
        "SPOOLMAN_DIR_BACKUPS": str(DATA_ROOT / "backups"),
        "SPOOLMAN_DIR_LOGS": str(DATA_ROOT / "logs"),
    }
    settings.update(read_config(CONFIG_FILE))

    for key in ("SPOOLMAN_DIR_DATA", "SPOOLMAN_DIR_BACKUPS", "SPOOLMAN_DIR_LOGS"):
        Path(settings[key]).mkdir(parents=True, exist_ok=True)

    # Spoolman reads its settings from environment variables, and its database
    # migration step runs "alembic" as a separate program, so both need to be
    # visible to child processes too.
    os.environ.update(settings)
    os.environ["PATH"] = os.pathsep.join(
        [str(PYTHON_DIR / "Scripts"), str(PYTHON_DIR), os.environ.get("PATH", "")]
    )

    # Spoolman finds its web client and migrations relative to the working directory.
    os.chdir(SERVER_DIR)
    if str(SERVER_DIR) not in sys.path:
        sys.path.insert(0, str(SERVER_DIR))

    try:
        port = int(settings["SPOOLMAN_PORT"])
    except ValueError:
        sys.exit(f"SPOOLMAN_PORT in {CONFIG_FILE} must be a number, got {settings['SPOOLMAN_PORT']!r}.")

    print(f"Starting Spoolman on {settings['SPOOLMAN_HOST']}:{port}", flush=True)
    print(f"Settings file: {CONFIG_FILE}", flush=True)
    start_bambu_bridge(settings, port)

    import uvicorn

    uvicorn.run("spoolman.main:app", host=settings["SPOOLMAN_HOST"], port=port)


if __name__ == "__main__":
    main()
