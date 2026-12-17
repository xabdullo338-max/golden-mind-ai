from __future__ import annotations

import os
import socket
import subprocess
import tempfile
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 8765
BASE_URL = f"http://{HOST}:{PORT}"


def load_local_env() -> dict[str, str]:
    """Read simple KEY=VALUE settings without logging or displaying secrets."""
    values: dict[str, str] = {}
    env_file = ROOT / ".env"
    if not env_file.exists():
        return values
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip(chr(34)).strip(chr(39))
    return values


def build_runtime_environment(
    parent_environment: dict[str, str],
    local_settings: dict[str, str],
) -> dict[str, str]:
    """Build a child environment while enforcing desktop-only safety defaults."""
    env = parent_environment.copy()
    env.update(local_settings)
    env["TRADING_MODE"] = "PAPER"
    env["APP_ENV"] = "desktop"
    env["RUN_TRADING_WORKER"] = "false"
    env["LIVE_TRADING_ENABLED"] = "false"
    env["LIVE_TRADING_AUTHORIZED"] = "false"
    return env


def is_local_port_available(host: str, port: int) -> bool:
    """Return false when another process already owns the local TCP port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.25)
        return probe.connect_ex((host, port)) != 0


class DesktopLauncher:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.process: subprocess.Popen | None = None
        self.root.title("Golden Mind AI — Windows Desktop")
        self.root.geometry("620x430")
        self.root.minsize(560, 380)
        self.root.configure(bg="#07111f")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#07111f")
        style.configure("TLabel", background="#07111f", foreground="#e8eef8")
        style.configure("Muted.TLabel", background="#07111f", foreground="#9baac0")
        style.configure("TButton", padding=9)

        outer = ttk.Frame(root, padding=24)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="GOLDEN MIND AI", font=("Segoe UI", 22, "bold"),
                  foreground="#f5c451").pack(anchor="w")
        ttk.Label(outer, text="Windows 10 / 11  •  Local PC Runtime",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 22))

        self.status = tk.StringVar(value="Holat: ishga tushmagan")
        ttk.Label(outer, textvariable=self.status, font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Savdo rejimi: PAPER (xavfsiz standart)",
                  foreground="#41d6a0").pack(anchor="w", pady=(8, 18))

        actions = ttk.Frame(outer)
        actions.pack(anchor="w", fill="x")
        ttk.Button(actions, text="START — Serverni ishga tushirish",
                   command=self.start).pack(fill="x", pady=4)
        ttk.Button(actions, text="TERMINALNI OCHISH",
                   command=self.open_terminal).pack(fill="x", pady=4)
        ttk.Button(actions, text="STOP — Serverni to‘xtatish",
                   command=self.stop).pack(fill="x", pady=4)

        ttk.Label(outer, text=f"Mahalliy manzil: {BASE_URL}/docs",
                  style="Muted.TLabel").pack(anchor="w", pady=(18, 4))
        ttk.Label(outer, text="Server faqat shu kompyuterda (127.0.0.1) tinglaydi. "
                  "Oynani yopish serverni ham to‘xtatadi.",
                  style="Muted.TLabel", wraplength=540).pack(anchor="w")

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(1000, self.refresh_status)

    def start(self) -> None:
        # Portable mode must run from a folder writable by the signed-in user.
        data_dir = ROOT / "data"
        try:
            ROOT.mkdir(parents=True, exist_ok=True)
            data_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix=".gmai-write-check-", dir=ROOT, delete=True):
                pass
            with tempfile.NamedTemporaryFile(prefix=".gmai-data-check-", dir=data_dir, delete=True):
                pass
        except OSError:
            messagebox.showerror(
                "Papka yozish uchun yopiq",
                "Golden Mind AI joylashgan papkaga yozish mumkin emas. ZIP faylni "
                "Downloads yoki Desktop kabi o'zingiz yozish huquqiga ega papkaga "
                "chiqaring. Administrator huquqi talab qilinmaydi."
            )
            return
        if self.process and self.process.poll() is None:
            self.status.set("Holat: server allaqachon ishlayapti")
            return
        if not is_local_port_available(HOST, PORT):
            self.status.set("Holat: 8765 port band")
            messagebox.showerror(
                "Port band",
                f"{HOST}:{PORT} manzilidan boshqa dastur foydalanmoqda. "
                "Golden Mind AI begona serverga ulanmaydi. Boshqa dasturni yoping va qayta urinib ko‘ring."
            )
            return
        env = build_runtime_environment(os.environ, load_local_env())
        env['GMAI_DATA_DIR'] = str(data_dir)
        if not (ROOT / '.env').exists():
            bundle_root = Path(getattr(sys, "_MEIPASS", ROOT))
            sample = bundle_root / "desktop" / ".env.windows.example"
            if not sample.is_file():
                sample = ROOT / "desktop" / ".env.windows.example"
            try:
                (ROOT / '.env').write_text(sample.read_text(encoding='utf-8'), encoding='utf-8')
                subprocess.Popen(['notepad.exe', str(ROOT / '.env')])
                messagebox.showinfo('Birinchi sozlash', '.env yaratildi va Notepad’da ochildi. Sozlamalarni saqlang, keyin START tugmasini yana bosing.')
            except OSError as exc:
                messagebox.showerror('Sozlama yaratilmadi', str(exc))
            return
        env.setdefault("GMAI_JWT_SECRET", "")
        if not env.get("GMAI_JWT_SECRET"):
            messagebox.showerror(
                "Sozlama kerak",
                "GMAI_JWT_SECRET sozlanmagan. .env faylga kamida 32 belgili "
                "maxfiy kalit kiriting, so‘ng qayta ishga tushiring."
            )
            return
        if (len(env["GMAI_JWT_SECRET"].encode("utf-8")) < 32
                or "replace-with" in env["GMAI_JWT_SECRET"].lower()):
            messagebox.showerror("Xavfsizlik", "GMAI_JWT_SECRET kamida 32 bayt bo‘lishi kerak.")
            return
        if env.get("TRADING_MODE", "PAPER").upper() != "PAPER":
            messagebox.showerror("Xavfsizlik", "Windows Desktop birinchi versiyasi faqat PAPER rejimida ishlaydi.")
            return
        if (not env.get("GMAI_ADMIN_USERNAME") or not env.get("GMAI_ADMIN_PASSWORD")
                or len(env.get("GMAI_ADMIN_PASSWORD", "")) < 12
                or "replace-with" in env.get("GMAI_ADMIN_PASSWORD", "").lower()):
            messagebox.showerror(
                "Admin sozlamasi kerak",
                "GMAI_ADMIN_USERNAME va GMAI_ADMIN_PASSWORD ni .env faylida sozlang."
            )
            return
        try:
            command = ([sys.executable, "--server"] if getattr(sys, "frozen", False)
                       else [sys.executable, "-m", "uvicorn", "app.main:app",
                             "--host", HOST, "--port", str(PORT)])
            self.process = subprocess.Popen(
                command, cwd=ROOT, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.status.set("Holat: server ishga tushmoqda…")
        except OSError as exc:
            messagebox.showerror("Ishga tushmadi", str(exc))

    def refresh_status(self) -> None:
        if self.process is None:
            self.status.set("Holat: ishga tushmagan")
        elif self.process.poll() is not None:
            self.status.set(f"Holat: server to‘xtadi (kod {self.process.returncode})")
        else:
            try:
                with urlopen(BASE_URL + "/health", timeout=1) as response:
                    self.status.set("Holat: ONLINE — mahalliy server ishlayapti"
                                    if response.status == 200 else "Holat: server javob berdi")
            except (URLError, TimeoutError, OSError):
                self.status.set("Holat: server javob bermayapti")
        self.root.after(2000, self.refresh_status)

    def open_terminal(self) -> None:
        if self.process is None or self.process.poll() is not None:
            messagebox.showinfo("Server ishlamayapti", "Avval START tugmasini bosing.")
            return
        try:
            with urlopen(BASE_URL + "/health", timeout=1):
                import webbrowser
                webbrowser.open(BASE_URL + "/terminal")
        except (URLError, TimeoutError, OSError):
            messagebox.showinfo("Server ishlamayapti", "Mahalliy server hali tayyor emas. Biroz kutib qayta urinib ko‘ring.")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        self.process = None
        self.status.set("Holat: to‘xtatilgan")

    def close(self) -> None:
        self.stop()
        self.root.destroy()


def main() -> None:
    if "--server" in sys.argv:
        import uvicorn
        uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="info")
        return
    root = tk.Tk()
    DesktopLauncher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
