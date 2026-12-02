# Building the installer (for developers)

This page is for people who want to build the installer themselves or publish new releases.
You don't need any of this to *use* Spoolman.

## How it fits together

```
build/build.ps1                downloads and assembles everything into out/stage, then runs Inno Setup
installer/Spoolman.iss         the Inno Setup installer script (wizard, shortcuts, uninstaller)
installer/service/
  launcher.py                  starts Spoolman with the Windows folders and settings
  bambu_bridge.py              Bambu Lab bridge (MQTT + FTPS, stdlib only); launcher.py starts it
                               in the background when bambu-printers.ini lists printers
  SpoolmanService.xml          WinSW service definition (auto start, restart on crash, log files)
installer/tools/
  Configure.ps1                runs at install time: packages, service, firewall, first start
  Unconfigure.ps1              runs at uninstall: removes service and firewall rule
  SpoolmanManager.ps1          the Start-menu "Spoolman Manager"
simulator/
  printer_simulator.py         simulated printers + end-to-end checks (stdlib only; also shipped in tools\)
  Test-Spoolman.bat            double-click launcher for it
  bambu_simulator.py           simulated Bambu Lab printers (MQTT + FTP) + checks of the Bambu bridge
  Test-Bambu.bat               double-click launcher for it
.github/workflows/build.yml    builds on every push, smoke-tests with the simulator, publishes releases for tags
```

What ends up in `C:\Program Files\Spoolman`:

| Folder | Contents | Source |
|---|---|---|
| `python\` | Python embeddable package (includes SQLite) + pip | python.org |
| `server\` | Official `spoolman.zip` release, tests removed | github.com/Donkie/Spoolman |
| `wheels\` | All Python dependencies as wheels | PyPI, via `pip download` |
| `service\` | WinSW (`SpoolmanService.exe`), its XML, `launcher.py` | github.com/winsw/winsw |
| `tools\` | PowerShell scripts | this repository |

Design notes:

- **Packages are installed on the user's PC, not at build time.** Spoolman runs its database
  migrations by calling the `alembic` command, and pip bakes the absolute install path into such
  `.exe` helpers. Installing from the bundled `wheels` folder (offline) at install time keeps them
  correct wherever the user installs.
- **The embeddable Python ignores `PYTHONPATH`.** The build edits its `python3xx._pth` file to enable
  `site-packages` and add `..\server`, so both the server and the `alembic` subprocess can import
  `spoolman`.
- **Spoolman uses relative paths** for its web client and migrations, so `launcher.py` changes to
  the `server` folder before starting uvicorn.
- **User data lives in `C:\ProgramData\Spoolman`**, set through `SPOOLMAN_DIR_*` variables, so that
  program files can be replaced wholesale on upgrade.

## Building locally

Requirements: Windows 10/11, Windows PowerShell 5.1 (built in), internet access, and
[Inno Setup](https://jrsoftware.org/isdl.php) 6 or 7 (`winget install JRSoftware.InnoSetup`).

```powershell
# Latest Spoolman release
powershell -ExecutionPolicy Bypass -File .\build\build.ps1

# A specific version, second installer revision
powershell -ExecutionPolicy Bypass -File .\build\build.ps1 -SpoolmanVersion 0.27.1 -InstallerRevision 2

# Only assemble out\stage (no Inno Setup needed)
powershell -ExecutionPolicy Bypass -File .\build\build.ps1 -SkipInstaller
```

The installer is written to `out\SpoolmanSetup-<version>.exe`. Downloads are cached in
`out\downloads`; delete that folder to force fresh downloads.

### Testing a build without installing

You can run the staged build directly, using a throwaway data folder:

```powershell
$stage = "$PWD\out\stage"
& "$stage\python\python.exe" -m pip install --no-index --find-links "$stage\wheels" -r "$stage\server\requirements.txt"
$env:SPOOLMAN_WIN_DATA_ROOT = "$env:TEMP\spoolman-test"
& "$stage\python\python.exe" "$stage\service\launcher.py"
# then open http://localhost:7912
```

## Publishing a release

Releases are built by GitHub Actions (`.github/workflows/build.yml`). Every push builds the
installer, installs it silently on a fresh Windows runner, checks that Spoolman answers, and
uninstalls it again.

To publish, push a tag named after the Spoolman version:

```powershell
git tag v0.27.1
git push origin v0.27.1
```

That creates a GitHub release with `SpoolmanSetup-0.27.1.exe` and `SHA256SUMS.txt` attached.

To re-release the **same** Spoolman version with installer fixes, add a revision number:
`v0.27.1-2`.

You can also run the workflow by hand (**Actions → Build installer → Run workflow**) to build any
Spoolman version; the installer is then available as a workflow artifact.

### When Spoolman releases a new version

1. Check the [Spoolman release notes](https://github.com/Donkie/Spoolman/releases) for changes to
   how it's started or packaged.
2. Run the workflow manually with the new version (or build locally) and try the installer,
   including an upgrade over the previous version.
3. Tag and push.

### Updating Python or WinSW

Change the `-PythonVersion` / `-WinSWVersion` defaults in `build\build.ps1`. Python must be a version
that python.org publishes an **embeddable package** for (`python-X.Y.Z-embed-amd64.zip`) and that
Spoolman's `pyproject.toml` allows (`requires-python`).

## Setting up the GitHub repository

1. Create a new repository on GitHub (e.g. `spoolman-windows`) and push this folder to it.
2. In `installer/Spoolman.iss`, change `ProjectUrl` to your repository's URL. (The documentation
   uses relative links, so it doesn't need changing.)
3. Under **Settings → Actions → General → Workflow permissions**, make sure
   **Read and write permissions** is selected so the workflow can create releases.
4. Push a tag to create the first release.

### Code signing (optional)

Unsigned installers trigger a SmartScreen warning. To avoid it, sign `SpoolmanSetup-*.exe` with a
code-signing certificate (for example through [SignPath Foundation](https://signpath.org/), which is
free for open-source projects) after the build step.
