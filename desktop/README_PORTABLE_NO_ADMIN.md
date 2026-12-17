# Golden Mind AI — Windows Portable (No Installer)

## Intended use
This is a user-mode portable application for Windows 10/11 x64. It does not install a Windows service, write to HKLM, add a scheduled task, change firewall rules, or request administrator elevation. The executable uses the normal as-invoker execution level.

## Start
1. Download the ZIP from the project's GitHub Actions artifact.
2. In File Explorer choose **Extract All**. Do not run the EXE from inside the ZIP preview.
3. Extract the complete `GoldenMindAI` folder into a location where your Windows account can write, such as your own Downloads or Desktop folder. Avoid Program Files or managed company folders if you lack write permission.
4. Run `GoldenMindAI.exe`.
5. On first start, the launcher creates a local `.env` file and opens it in Notepad. Set a unique admin password (at least 12 characters) and a random JWT secret (at least 32 bytes). Save it, then press START again.
6. Press **START**. When the launcher reports ONLINE, press **TERMINALNI OCHISH**.

## Data and network
- Application data is stored under the extracted folder's `data` directory.
- The API listens only on `127.0.0.1:8765`; it is not exposed to the office network.
- Closing the launcher stops its child server.
- The launcher checks that its folder and data folder are writable before starting.
- Keep PAPER mode. Trading worker and LIVE flags are forcibly disabled in this desktop build.

## Windows security warning
The executable is currently unsigned. SmartScreen may show an "unrecognized app" warning. This is not proof of malware, nor proof that the file is safe. Verify the ZIP SHA-256 against the value published with the matching GitHub Actions artifact. Do not disable Defender, bypass SmartScreen, use compatibility hacks, or circumvent company application-control policy. If company policy blocks it, ask IT to review the source, hash, and build workflow or provide an approved code-signing and allowlisting process.

## Important limitations
- "No administrator required" means the app itself does not request elevation. It cannot override AppLocker, WDAC, SmartScreen policy, antivirus, or other organization controls.
- This is a portable folder, not a signed installer.
- A physical Windows PC smoke test is still required before production use.
- The app stops when the PC shuts down or the launcher closes.
