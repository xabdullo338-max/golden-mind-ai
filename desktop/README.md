# Golden Mind AI — Windows Desktop

Windows 10/11 local PC runtime.

## Quick start

1. Install **Python 3.12 (64-bit)** and enable "Add Python to PATH".
2. Download/clone this repository to a local folder.
3. Run `desktop\\START_GOLDEN_MIND_AI.bat`.
4. On first run, the launcher creates `.env` from `desktop\\.env.windows.example` and opens it in Notepad.
5. Set a private admin username/password and a random JWT secret of at least 32 characters. For example, generate a secret in PowerShell with:
   `[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))`
6. Save `.env`, close Notepad, and run the BAT file again.
7. Press **START** in the desktop launcher, then **TERMINALNI OCHISH** to open the local Golden Mind AI dashboard at `/terminal`.

The first-run launcher creates a Python virtual environment and installs the pinned project requirements. It starts the existing FastAPI backend on `127.0.0.1:8765` only. Closing the launcher stops its child server process.

## Security and limitations

- Keep `.env` private; it is ignored by Git. Never paste secrets into issues or commit them.
- Keep `TRADING_MODE=PAPER`, `RUN_TRADING_WORKER=false`, and both LIVE authorization flags false.
- The Windows launcher forcibly sets PAPER mode, disables the trading worker, and disables both LIVE flags in its child process, regardless of conflicting parent-shell variables.
- Do not add withdrawal permission to exchange API keys. The desktop launcher does not need an API key for its PAPER-first startup.
- The launcher is a developer/early-access shell, not yet a signed Windows installer or polished trading dashboard.
- The first dashboard reads health, market price, strategy signal, risk snapshot and order history from authenticated backend endpoints. Detailed charts, strategy controls and journal screens are still planned.
- The backend health endpoint is local-only by default. Do not change the bind host to `0.0.0.0` or expose this port to the internet.

See [architecture](../docs/windows-desktop-architecture.md) for the target design and delivery phases.
