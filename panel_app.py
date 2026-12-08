import base64, os, subprocess, sys, threading, webbrowser
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import server

tr = server.tr
FROZEN = getattr(sys, "frozen", False)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ORDER = ["en", "es", "fr", "de", "pt", "it", "zh", "ja", "ru", "ko"]

DISCORD_PS = r"""
$d = [Environment]::GetFolderPath('Desktop')
$t = Join-Path $env:LOCALAPPDATA 'Discord\Update.exe'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Discord (panel).lnk'))
$s.TargetPath = $t
$s.Arguments = '--processStart Discord.exe --process-start-args "--disable-features=CalculateNativeWinOcclusion --disable-renderer-backgrounding --disable-backgrounding-occluded-windows"'
$s.IconLocation = "$t,0"
$s.Save()
"""


def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "PanelPC")
            return True
    except Exception:
        return False


def set_autostart(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "PanelPC", 0, winreg.REG_SZ, f'"{sys.executable}" --minimized')
        else:
            try:
                winreg.DeleteValue(k, "PanelPC")
            except OSError:
                pass


def make_discord_shortcut():
    exe = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Discord", "Update.exe")
    if not os.path.exists(exe):
        messagebox.showwarning("Panel PC", tr("pc_no_discord"))
        return
    try:
        enc = base64.b64encode(DISCORD_PS.encode("utf-16-le")).decode()
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                       check=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        messagebox.showerror("Panel PC", tr("pc_dsc_err", e=e))
        return
    messagebox.showinfo("Panel PC", tr("pc_dsc_ok"))


def main():
    root = tk.Tk()
    root.title("Panel PC")
    root.geometry("470x540")
    root.resizable(False, False)
    try:
        httpd = server.start_background()
    except OSError:
        messagebox.showerror("Panel PC", tr("pc_already"))
        return

    langs = server.load_lang()
    codes = [c for c in ORDER if c in langs] + sorted(c for c in langs if c not in ORDER)
    names = {c: langs[c].get("_name", c) for c in codes}
    pad = {"padx": 18, "anchor": "w"}
    texts = []  # (widget, clave) para volver a traducir al cambiar de idioma

    def reg(widget, key):
        texts.append((widget, key))
        return widget

    status, addr, sd = tk.StringVar(), tk.StringVar(), tk.StringVar()
    pin = tk.StringVar(value=str(server.cfg["pin"]))

    top = tk.Frame(root)
    top.pack(fill="x", padx=18, pady=(14, 0))
    tk.Label(top, text="Panel PC", font=("Segoe UI", 18, "bold")).pack(side="left")
    box = ttk.Combobox(top, state="readonly", width=14, values=[names[c] for c in codes])
    box.set(names.get(server.cfg.get("lang", "en"), "English"))
    box.pack(side="right")
    reg(tk.Label(top, font=("Segoe UI", 9)), "pc_lang").pack(side="right", padx=(0, 6))

    tk.Label(root, textvariable=status, font=("Segoe UI", 10), justify="left", wraplength=430).pack(pady=(6, 10), **pad)
    reg(tk.Label(root, font=("Segoe UI", 9)), "pc_addr").pack(**pad)
    tk.Label(root, textvariable=addr, font=("Consolas", 13, "bold")).pack(**pad)
    tk.Label(root, textvariable=sd, font=("Segoe UI", 9)).pack(pady=(8, 0), **pad)
    reg(tk.Label(root, font=("Segoe UI", 9)), "pc_pin").pack(pady=(10, 0), **pad)
    tk.Label(root, textvariable=pin, font=("Consolas", 16, "bold")).pack(**pad)

    def copy_addr():
        root.clipboard_clear()
        root.clipboard_append(addr.get().split("  ")[0])

    def change_pin():
        v = simpledialog.askstring(tr("pc_pin_title"), tr("pc_pin_ask"), parent=root)
        if v is None:
            return
        v = v.strip()
        if not (v.isdigit() and 4 <= len(v) <= 8):
            messagebox.showwarning("Panel PC", tr("pc_pin_bad"))
            return
        server.cfg["pin"] = v
        server.save_cfg()
        pin.set(v)

    row = tk.Frame(root)
    row.pack(pady=8, **pad)
    reg(tk.Button(row, command=copy_addr), "pc_copy").pack(side="left", padx=(0, 8))
    reg(tk.Button(row, command=change_pin), "pc_chpin").pack(side="left", padx=(0, 8))
    reg(tk.Button(row, command=lambda: threading.Thread(target=server.scan_apps, daemon=True).start()),
        "pc_rescan").pack(side="left")

    auto = tk.BooleanVar(value=autostart_enabled())
    lan = tk.BooleanVar(value=bool(server.cfg.get("allow_lan")))

    def on_auto():
        if not FROZEN:
            messagebox.showinfo("Panel PC", tr("pc_auto_exe"))
            auto.set(False)
            return
        set_autostart(auto.get())

    def on_lan():
        server.cfg["allow_lan"] = lan.get()
        server.save_cfg()

    reg(tk.Checkbutton(root, variable=auto, command=on_auto), "pc_auto").pack(**pad)
    reg(tk.Checkbutton(root, variable=lan, command=on_lan, wraplength=430, justify="left"), "pc_lan").pack(**pad)
    reg(tk.Button(root, command=make_discord_shortcut), "pc_discord").pack(pady=(10, 6), **pad)

    row2 = tk.Frame(root)
    row2.pack(pady=8, **pad)
    reg(tk.Button(row2, command=lambda: webbrowser.open(f"http://127.0.0.1:{server.PORT}")),
        "pc_open").pack(side="left", padx=(0, 8))

    def quit_app():
        httpd.shutdown()
        root.destroy()
        os._exit(0)

    reg(tk.Button(row2, command=quit_app), "pc_quit").pack(side="left")
    reg(tk.Label(root, font=("Segoe UI", 8), fg="#666", wraplength=430, justify="left"), "pc_hint").pack(**pad)

    job = {"id": None}

    def refresh():
        ip = server.tailscale_ip()
        if ip:
            status.set(tr("pc_ts_on"))
            addr.set(f"http://{ip}:{server.PORT}")
        else:
            status.set(tr("pc_ts_off"))
            addr.set(f"http://127.0.0.1:{server.PORT}  {tr('pc_only_pc')}")
        try:
            st = server.spacedesk_status()
            sd.set(tr("pc_sd_on") if st["running"] else tr("pc_sd_stopped") if st["installed"] else tr("pc_sd_missing"))
        except Exception:
            sd.set(tr("pc_sd_none"))
        job["id"] = root.after(3000, refresh)

    def apply_lang(event=None):
        if event is not None:
            server.cfg["lang"] = codes[box.current()]
            server.save_cfg()
        for widget, key in texts:
            widget.config(text=tr(key))
        if job["id"]:
            root.after_cancel(job["id"])
        refresh()

    box.bind("<<ComboboxSelected>>", apply_lang)
    apply_lang()
    root.protocol("WM_DELETE_WINDOW", root.iconify)
    if "--minimized" in sys.argv:
        root.iconify()
    root.mainloop()


if __name__ == "__main__":
    main()
