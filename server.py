import base64, hashlib, io, ipaddress, json, os, re, secrets, socket, subprocess, sys, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import psutil

PORT = 8765
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.environ.get("APPDATA", HERE), "PanelPC")  # config, PIN e historial
os.makedirs(DATA_DIR, exist_ok=True)
TS_NET = ipaddress.ip_network("100.64.0.0/10")  # direcciones de Tailscale
CFG_PATH = os.path.join(DATA_DIR, "config.json")
CACHE_PATH = os.path.join(DATA_DIR, "apps_cache.json")
IS_WIN = os.name == "nt"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ---------------- Configuracion y PIN ----------------
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def default_lang():
    """Idioma de Windows si esta entre los disponibles; si no, ingles."""
    try:
        import ctypes
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x0A: "es", 0x09: "en", 0x0C: "fr", 0x07: "de", 0x16: "pt", 0x10: "it",
                0x04: "zh", 0x11: "ja", 0x19: "ru", 0x12: "ko"}.get(lid, "en")
    except Exception:
        return "en"

cfg = load_json(CFG_PATH, {})
cfg.setdefault("favorites", [])
cfg.setdefault("allow_lan", False)
cfg.setdefault("lang", default_lang())
if not cfg.get("pin"):
    cfg["pin"] = f"{secrets.randbelow(10**6):06d}"

def save_cfg():
    with open(CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

save_cfg()
fails = {}  # ip -> (fallos, instante del ultimo)

def check_pin(ip, pin):
    now = time.time()
    count, last = fails.get(ip, (0, 0))
    if count >= 5 and now - last < 60:
        return "locked"
    if count >= 5:
        count = 0
    if pin and secrets.compare_digest(pin.encode(), str(cfg["pin"]).encode()):
        fails.pop(ip, None)
        return "ok"
    if pin:
        fails[ip] = (count + 1, now)
    return "bad"

# ---------------- Recursos del PC ----------------
stats = {"muted": None, "cpu": 0, "ram": 0, "ram_used": 0, "ram_total": 0, "gpu": 0, "tmp": 0, "procs": [], "disks": [], "net": None}
tracked = {}

def gpu_info():
    """Uso y temperatura de la GPU (solo NVIDIA, via nvidia-smi)."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"], text=True, timeout=3, creationflags=NOWIN)
        g, t = out.strip().splitlines()[0].split(",")
        return float(g), float(t)
    except Exception:
        return 0, 0

VIRT = ("vethernet", "loopback", "tailscale", "wi-fi", "wifi", "wlan", "wireless", "bluetooth", "virtual",
        "vmware", "vbox", "hyper-v", "wsl", "docker", "isatap", "teredo", "pseudo", "tap-", "npcap")
_net_prev = {"t": 0, "c": {}}

def net_rates():
    """Velocidad actual de subida y bajada de la(s) conexion(es) por cable."""
    try:
        now = time.time()
        st, cnt = psutil.net_if_stats(), psutil.net_io_counters(pernic=True)
        names = [n for n, x in st.items()
                 if x.isup and n in cnt and "*" not in n and not any(v in n.lower() for v in VIRT)]
        dt, down, up = now - _net_prev["t"], 0.0, 0.0
        for n in names:
            p = _net_prev["c"].get(n)
            if p and dt > 0:
                down += max(0, (cnt[n].bytes_recv - p[0]) / dt)
                up += max(0, (cnt[n].bytes_sent - p[1]) / dt)
        _net_prev["t"] = now
        _net_prev["c"] = {n: (c.bytes_recv, c.bytes_sent) for n, c in cnt.items()}
        if not names:
            return None
        return {"name": names[0], "speed": max(st[n].speed for n in names), "down": int(down), "up": int(up)}
    except Exception:
        return None

EXT_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
Get-Disk | Where-Object { $_.BusType -eq 'USB' } | Get-Partition | Where-Object { $_.DriveLetter } | ForEach-Object { [string]$_.DriveLetter }
"""

def disk_loop():
    ext, last = set(), 0
    while True:
        try:
            if IS_WIN and time.time() - last > 120:
                last = time.time()
                try:
                    enc = base64.b64encode(EXT_PS.encode("utf-16-le")).decode()
                    raw = subprocess.run(
                        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                        capture_output=True, timeout=30, creationflags=NOWIN).stdout.decode("utf-8", "replace")
                    ext = {x.strip().upper() for x in raw.split() if len(x.strip()) == 1}
                except Exception:
                    pass
            res = []
            for p in psutil.disk_partitions(all=False):
                opts = p.opts or ""
                if "cdrom" in opts or not p.fstype:
                    continue
                try:
                    u = psutil.disk_usage(p.mountpoint)
                except OSError:
                    continue
                kind = ("network" if "remote" in opts else
                        "external" if (p.mountpoint[:1].upper() in ext or "removable" in opts) else "internal")
                res.append({"name": p.mountpoint.rstrip("\\") or p.mountpoint, "pct": round(u.percent),
                            "used": round(u.used / 1024**3, 1), "total": round(u.total / 1024**3, 1), "kind": kind})
            res.sort(key=lambda d: ({"internal": 0, "external": 1, "network": 2}[d["kind"]], d["name"]))
            stats["disks"] = res
        except Exception:
            pass
        time.sleep(5)

_mute_iface = None

def get_mute():
    """True/False si se puede leer el estado de silencio (necesita pycaw); None si no."""
    global _mute_iface
    if not IS_WIN:
        return None
    try:
        if _mute_iface is None:
            from pycaw.pycaw import AudioUtilities
            dev = AudioUtilities.GetSpeakers()
            try:
                _mute_iface = dev.EndpointVolume
            except AttributeError:
                from ctypes import cast, POINTER
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import IAudioEndpointVolume
                _mute_iface = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None),
                                   POINTER(IAudioEndpointVolume))
        return bool(_mute_iface.GetMute())
    except Exception:
        _mute_iface = None
        return None

def updater():
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:
        pass
    cores = psutil.cpu_count() or 1
    while True:
        by_name, alive = {}, set()
        for p in psutil.process_iter(["pid", "name"]):
            pid = p.info["pid"]
            alive.add(pid)
            if pid not in tracked:
                tracked[pid] = p
                p.cpu_percent(None)
                continue
            try:
                c = tracked[pid].cpu_percent(None)
            except psutil.Error:
                continue
            name = (p.info["name"] or "").replace(".exe", "")
            if name.lower() in ("", "system idle process"):
                continue
            by_name[name] = by_name.get(name, 0) + c / cores
        for pid in list(tracked):
            if pid not in alive:
                del tracked[pid]
        top = sorted(by_name.items(), key=lambda x: -x[1])[:4]
        g, t = gpu_info()
        vm = psutil.virtual_memory()
        stats.update(
            net=net_rates(),
            cpu=psutil.cpu_percent(), ram=vm.percent,
            ram_used=round(vm.used / 1024**3, 1), ram_total=round(vm.total / 1024**3, 1),
            muted=get_mute(), gpu=g, tmp=t, procs=[{"n": a, "c": round(b, 1)} for a, b in top])
        time.sleep(2)

# ---------------- Aplicaciones instaladas (con iconos) ----------------
PS_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
$dirs = @("$env:ProgramData\Microsoft\Windows\Start Menu\Programs", "$env:APPDATA\Microsoft\Windows\Start Menu\Programs")
$sh = New-Object -ComObject WScript.Shell
$out = New-Object System.Collections.ArrayList
foreach ($d in $dirs) {
  Get-ChildItem -Path $d -Filter *.lnk -Recurse | ForEach-Object {
    $lnk = $_.FullName
    $name = $_.BaseName
    $t = $sh.CreateShortcut($lnk).TargetPath
    if ($t -and $t.ToLower().EndsWith('.exe') -and (Test-Path $t)) { $src = $t } else { $src = $lnk }
    $b64 = ''
    try {
      $ico = [System.Drawing.Icon]::ExtractAssociatedIcon($src)
      $ms = New-Object System.IO.MemoryStream
      $ico.ToBitmap().Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
      $b64 = [Convert]::ToBase64String($ms.ToArray())
    } catch {}
    [void]$out.Add([pscustomobject]@{ name = $name; lnk = $lnk; target = $t; icon = $b64 })
  }
}
ConvertTo-Json -InputObject @($out) -Compress
'''
apps = load_json(CACHE_PATH, [])
scanning = False

def scan_apps():
    global apps, scanning
    if not IS_WIN:
        return
    scanning = True
    try:
        enc = base64.b64encode(PS_SCRIPT.encode("utf-16-le")).decode()
        raw = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
            capture_output=True, timeout=180, creationflags=NOWIN).stdout.decode("utf-8-sig", "replace")
        data = json.loads(raw) if raw.strip() else []
        if isinstance(data, dict):
            data = [data]
        seen, res = set(), []
        for d in data:
            name = d.get("name") or ""
            low = name.lower()
            if not name or "uninstall" in low or "desinstal" in low or low in seen:
                continue
            seen.add(low)
            res.append({"id": hashlib.sha1(d["lnk"].lower().encode()).hexdigest()[:10],
                        "name": name, "lnk": d["lnk"],
                        "target": d.get("target") or "", "icon": d.get("icon") or ""})
        res.sort(key=lambda a: a["name"].lower())
        apps = res
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(res, f)
    except Exception as e:
        print("No se pudieron escanear las aplicaciones:", e)
    scanning = False

# ---------------- Aplicaciones abiertas ----------------
IGNORE = {"explorer.exe", "applicationframehost.exe", "textinputhost.exe", "shellexperiencehost.exe",
          "searchhost.exe", "startmenuexperiencehost.exe", "lockapp.exe", "systemsettings.exe",
          "widgets.exe", "python.exe", "pythonw.exe", "py.exe", "powershell.exe", "pwsh.exe",
          "cmd.exe", "windowsterminal.exe", "conhost.exe"}

if IS_WIN:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    dwmapi = ctypes.WinDLL("dwmapi")
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.EnumWindows.argtypes = [EnumProc, wintypes.LPARAM]
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

def window_list():
    """[(hwnd, pid)] de las ventanas visibles normales."""
    out = []
    if not IS_WIN:
        return out
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:  # ventana auxiliar
            return True
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:  # ventana oculta de apps suspendidas
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append((hwnd, pid.value))
        return True
    user32.EnumWindows(EnumProc(cb), 0)
    return out

def rss(p):
    try:
        return p.memory_info().rss
    except psutil.Error:
        return 0

def fmt_mem(b):
    if b >= 1024**3:
        return f"{b / 1024**3:.1f} GB".replace(".", ",")
    return f"{b / 1024**2:.0f} MB"

def own_pids():
    s = {os.getpid()}
    try:
        s.update(p.pid for p in psutil.Process().parents())
    except psutil.Error:
        pass
    return s

def collect_running():
    skip = own_pids()
    by_pid = {}
    for hwnd, pid in window_list():
        by_pid.setdefault(pid, []).append(hwnd)
    by_target = {a["target"].lower(): a for a in apps if a["target"]}
    groups = {}
    for pid, hwnds in by_pid.items():
        if pid in skip:
            continue
        try:
            p = psutil.Process(pid)
            pname, exe = p.name(), p.exe()
        except psutil.Error:
            continue
        if pname.lower() in IGNORE:
            continue
        app = by_target.get(exe.lower())
        name = app["name"] if app else (pname[:-4] if pname.lower().endswith(".exe") else pname)
        g = groups.setdefault(name, {"name": name, "icon": app["icon"] if app else "",
                                     "pids": [], "hwnds": [], "mem": 0})
        g["pids"].append(pid)
        g["hwnds"] += hwnds
        try:
            g["mem"] += sum(rss(x) for x in [p] + p.children(recursive=True))
        except psutil.Error:
            pass
    return sorted(groups.values(), key=lambda g: -g["mem"])

def close_app(name, force):
    g = next((x for x in collect_running() if x["name"] == name), None)
    if not g:
        return False
    if force:
        for pid in g["pids"]:
            try:
                p = psutil.Process(pid)
                for c in p.children(recursive=True) + [p]:
                    try:
                        c.kill()
                    except psutil.Error:
                        pass
            except psutil.Error:
                pass
    else:
        for h in g["hwnds"]:
            user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE: cierre normal, como la X
    return True

# ---------------- Acciones rapidas ----------------
def key(vk, times=1):
    for _ in range(times):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)

def screenshot():  # Win + ImprPant: guarda en Imagenes\Capturas de pantalla
    user32.keybd_event(0x5B, 0, 0, 0)
    user32.keybd_event(0x2C, 0, 0, 0)
    user32.keybd_event(0x2C, 0, 2, 0)
    user32.keybd_event(0x5B, 0, 2, 0)

def run(*cmd):
    subprocess.Popen(list(cmd), creationflags=NOWIN)

ACTIONS = {
    "mute": lambda: key(0xAD),
    "vol_up": lambda: key(0xAF, 5),
    "vol_down": lambda: key(0xAE, 5),
    "playpause": lambda: key(0xB3),
    "lock": lambda: user32.LockWorkStation(),
    "screenshot": screenshot,
    "sleep": lambda: run("rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"),
    "restart": lambda: run("shutdown", "/r", "/t", "5"),
    "shutdown": lambda: run("shutdown", "/s", "/t", "5"),
}
NEEDS_CONFIRM = {"sleep", "restart", "shutdown"}

# ---------------- Descargas y actualizaciones ----------------
def iv(kv, key_):
    try:
        return int(kv.get(key_) or 0)
    except ValueError:
        return 0

def steam_root():
    if not IS_WIN:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return os.path.normpath(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return None

def steam_libraries():
    root = steam_root()
    if not root:
        return []
    libs = [os.path.join(root, "steamapps")]
    try:
        with open(os.path.join(root, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="ignore") as f:
            for m in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                libs.append(os.path.join(m.replace("\\\\", "\\"), "steamapps"))
    except OSError:
        pass
    seen, out = set(), []
    for p in libs:  # sin repetir la misma biblioteca escrita de dos formas
        n = os.path.normcase(os.path.normpath(p))
        if n not in seen:
            seen.add(n)
            out.append(os.path.normpath(p))
    return out

def steam_manifests():
    """{appid: datos} de todos los juegos de Steam (un solo registro por appid)."""
    out = {}
    for lib in steam_libraries():
        try:
            files = os.listdir(lib)
        except OSError:
            continue
        for fn in files:
            m = re.fullmatch(r"appmanifest_(\d+)\.acf", fn)
            if not m:
                continue
            try:
                with open(os.path.join(lib, fn), encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
            except OSError:
                continue
            kv = {}
            for k, v in re.findall(r'"([^"]+)"\s+"([^"]*)"', txt):
                kv.setdefault(k, v)
            kv["_lib"], kv["_appid"] = lib, m.group(1)
            out[m.group(1)] = kv
    return out

def folder_size(path):
    total = 0
    try:
        for e in os.scandir(path):
            if e.is_dir(follow_symlinks=False):
                total += folder_size(e.path)
            else:
                try:
                    total += e.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total

def steam_progress(kv):
    """Progreso estimado con varias pistas: Steam no actualiza siempre el .acf mientras descarga."""
    lib = kv["_lib"]
    total, done = iv(kv, "BytesToDownload"), iv(kv, "BytesDownloaded")
    st_total, staged = iv(kv, "BytesToStage"), iv(kv, "BytesStaged")
    ps = []
    if total:
        ps.append(done / total)
    if st_total:
        ps.append(staged / st_total)
        disk = folder_size(os.path.join(lib, "downloading", kv["_appid"]))
        if iv(kv, "SizeOnDisk") == 0 and kv.get("installdir"):
            disk += folder_size(os.path.join(lib, "common", kv["installdir"]))
        ps.append(disk / st_total)
    return max(0, min(99, int(max(ps) * 100))) if ps else 0

def steam_active():
    res = []
    for appid, kv in steam_manifests().items():
        flags = iv(kv, "StateFlags")
        if flags == 4:
            continue
        if flags & (256 | 1024 | 1048576 | 2097152 | 4194304 | 262144 | 524288):
            state = "descargando"
        elif flags & 512:
            state = "pausada"
        elif flags & 2:
            state = "pendiente"
        else:
            continue
        res.append({"appid": appid, "name": kv.get("name") or appid, "state": state,
                    "pct": 0 if state == "pendiente" else steam_progress(kv),
                    "new": iv(kv, "SizeOnDisk") == 0})
    return res

def steam_icon(appid):
    """Icono pequeno del juego desde la cache local de Steam (data URL) o vacio."""
    root = steam_root()
    if not root:
        return ""
    base = os.path.join(root, "appcache", "librarycache")
    cands = [os.path.join(base, f"{appid}_icon.jpg")]
    try:
        d = os.path.join(base, appid)
        cands += [os.path.join(d, f) for f in os.listdir(d) if re.fullmatch(r"[0-9a-f]{40}\.jpg", f)]
    except OSError:
        pass
    for c in cands:
        try:
            with open(c, "rb") as f:
                return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
        except OSError:
            pass
    return ""

def epic_items():
    out = []
    base = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                        "Epic", "EpicGamesLauncher", "Data", "Manifests")
    try:
        files = [f for f in os.listdir(base) if f.endswith(".item")]
    except OSError:
        return out
    for fn in files:
        try:
            with open(os.path.join(base, fn), encoding="utf-8-sig") as f:
                out.append(json.load(f))
        except (OSError, ValueError):
            pass
    return out

def epic_downloads():
    res = []
    for d in epic_items():
        if not d.get("bIsIncompleteInstall"):
            continue
        total = d.get("InstallSize") or 0
        size = folder_size(d.get("InstallLocation") or "")
        res.append({"name": d.get("DisplayName") or d.get("AppName") or "Epic Games",
                    "pct": min(99, int(size * 100 / total)) if total else 0})
    return res

def epic_complete_names():
    return {d.get("DisplayName") or d.get("AppName") for d in epic_items() if not d.get("bIsIncompleteInstall")}

# --- seguimiento: avisa cuando algo termina de instalarse o actualizarse ---
HIST_PATH = os.path.join(DATA_DIR, "history.json")
done_list = load_json(HIST_PATH, [])
snapshot = {"steam": [], "epic": []}
tracking = {}
wu_state = {"prev": set(), "last": None}

def add_done(name, kind, source, appid="", icon=""):
    done_list.insert(0, {"name": name, "kind": kind, "source": source, "appid": appid,
                         "icon": icon, "ts": time.time()})
    cutoff = time.time() - 7 * 86400
    done_list[:] = [d for d in done_list if d["ts"] > cutoff][:15]
    save_history()

def save_history():
    try:
        with open(HIST_PATH, "w", encoding="utf-8") as f:
            json.dump(done_list, f)
    except OSError:
        pass

def watch_step():
    steam, epic = steam_active(), epic_downloads()
    snapshot["steam"], snapshot["epic"] = steam, epic
    cur = {("steam", g["appid"]): g for g in steam}
    cur.update({("epic", g["name"]): g for g in epic})
    for k, g in cur.items():
        if k not in tracking:
            tracking[k] = {"name": g["name"], "appid": g.get("appid", ""), "new": g.get("new", True),
                           "icon": steam_icon(g["appid"]) if k[0] == "steam" else "", "miss": 0}
        tracking[k]["miss"] = 0
    finished = []
    for k, t in tracking.items():
        if k not in cur:
            t["miss"] += 1
            if t["miss"] >= 2:  # dos lecturas seguidas sin actividad
                finished.append(k)
    if finished:
        mans, epic_ok = steam_manifests(), epic_complete_names()
        for k in finished:
            t = tracking.pop(k)
            if k[0] == "steam":
                kv = mans.get(k[1])
                if kv and iv(kv, "StateFlags") & 4:
                    add_done(t["name"], "instalado" if t["new"] else "actualizado", "steam", t["appid"], t["icon"])
            elif t["name"] in epic_ok:
                add_done(t["name"], "instalado", "epic")
    if winupd["checked"] is not None and winupd["checked"] != wu_state["last"]:
        titles = {u["title"] for u in winupd["updates"]}
        if wu_state["last"] is not None:
            for t in wu_state["prev"] - titles:
                add_done(t, "instalado", "windows")
        wu_state["prev"], wu_state["last"] = titles, winupd["checked"]

def watcher():
    while True:
        try:
            watch_step()
        except Exception as e:
            print("Error en el seguimiento de descargas:", e)
        time.sleep(3)

WU_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$s = New-Object -ComObject Microsoft.Update.Session
$r = $s.CreateUpdateSearcher().Search("IsInstalled=0 and IsHidden=0")
$o = @()
foreach ($u in $r.Updates) { $o += [pscustomobject]@{ title = $u.Title; downloaded = [bool]$u.IsDownloaded } }
ConvertTo-Json -InputObject @($o) -Compress
"""
winupd = {"updates": [], "checked": None}

def windows_update_loop():
    if not IS_WIN:
        return
    while True:
        try:
            enc = base64.b64encode(WU_SCRIPT.encode("utf-16-le")).decode()
            raw = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                capture_output=True, timeout=180, creationflags=NOWIN).stdout.decode("utf-8-sig", "replace")
            data = json.loads(raw) if raw.strip() else []
            if isinstance(data, dict):
                data = [data]
            winupd.update(updates=data, checked=time.time())
        except Exception as e:
            print("No se pudo consultar Windows Update:", e)
        time.sleep(600)

def reboot_pending():
    if not IS_WIN:
        return False
    import winreg
    for path in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending"):
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path))
            return True
        except OSError:
            pass
    return False

# ---------------- Ver ventanas y pantallas del PC en el panel ----------------
if IS_WIN:
    try:
        ctypes.windll.user32.SetProcessDPIAware()  # coordenadas reales en pantallas con escala
    except Exception:
        pass
    gdi32 = ctypes.WinDLL("gdi32")
    VP = ctypes.c_void_p

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowPos.argtypes = [wintypes.HWND, VP, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.GetWindowDC.argtypes = [wintypes.HWND]
    user32.GetWindowDC.restype = VP
    user32.ReleaseDC.argtypes = [wintypes.HWND, VP]
    user32.PrintWindow.argtypes = [wintypes.HWND, VP, wintypes.UINT]
    gdi32.CreateCompatibleDC.argtypes = [VP]
    gdi32.CreateCompatibleDC.restype = VP
    gdi32.CreateCompatibleBitmap.argtypes = [VP, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = VP
    gdi32.SelectObject.argtypes = [VP, VP]
    gdi32.SelectObject.restype = VP
    gdi32.GetDIBits.argtypes = [VP, VP, wintypes.UINT, wintypes.UINT, VP, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT]
    gdi32.DeleteObject.argtypes = [VP]
    gdi32.DeleteDC.argtypes = [VP]

def monitors():
    """[(izq, arriba, der, abajo)] de cada pantalla."""
    res = []
    if not IS_WIN:
        return res
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, VP, VP, ctypes.POINTER(wintypes.RECT), VP)
    def cb(hm, hdc, rect, lp):
        r = rect.contents
        res.append((r.left, r.top, r.right, r.bottom))
        return 1
    user32.EnumDisplayMonitors(None, None, proc(cb), None)
    return res

def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value

def grab_window(hwnd):
    """Captura una ventana aunque otra la tape (PrintWindow). None si esta minimizada."""
    from PIL import Image
    if user32.IsIconic(hwnd):
        # minimizada: se restaura sin activarla y se manda al fondo, para que no moleste en tu pantalla
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0013)  # HWND_BOTTOM, sin mover, sin redimensionar, sin activar
        restored.add(hwnd)
        time.sleep(0.4)
        if user32.IsIconic(hwnd):
            return None
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(hwnd, mdc, 2)  # 2 = PW_RENDERFULLCONTENT
    bi = BITMAPINFOHEADER(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)

def capture_sources():
    out = []
    if not IS_WIN:
        return out
    mons = monitors()
    out.append({"id": "s:0", "type": "all"})
    for i, m in enumerate(mons, 1):
        out.append({"id": f"s:{i}", "type": "screen", "n": i, "w": m[2] - m[0], "h": m[3] - m[1]})
    skip, seen = own_pids(), set()
    for hwnd, pid in window_list():
        if pid in skip or hwnd in seen:
            continue
        seen.add(hwnd)
        try:
            app = psutil.Process(pid).name()
        except psutil.Error:
            continue
        if app.lower() in IGNORE:
            continue
        out.append({"id": f"w:{int(hwnd)}", "type": "window", "title": window_title(hwnd)[:60], "app": app})
    return out

def grab(src):
    from PIL import Image, ImageDraw, ImageGrab
    kind, _, val = src.partition(":")
    try:
        n = int(val)
    except ValueError:
        n = 0
    if kind == "s":
        if n == 0:
            return ImageGrab.grab(all_screens=True)
        mons = monitors()
        if 1 <= n <= len(mons):
            return ImageGrab.grab(bbox=mons[n - 1], all_screens=True)
    elif kind == "w":
        img = grab_window(n)
        if img is not None:
            return img
    img = Image.new("RGB", (640, 360), (30, 40, 44))
    ImageDraw.Draw(img).text((20, 170), "No image: window minimized or closed", fill=(230, 240, 238))
    return img

tokens, streams, restored = {}, {"n": 0}, set()

def new_token():
    now = time.time()
    for k in [k for k, v in tokens.items() if v < now]:
        del tokens[k]
    t = secrets.token_urlsafe(16)
    tokens[t] = now + 3600
    return t

def token_ok(t):
    return tokens.get(t, 0) > time.time()

_sd = {"t": 0, "installed": False}

def _spacedesk_installed():
    if not IS_WIN:
        return False
    import winreg
    base = r"SOFTWARE\%sMicrosoft\Windows\CurrentVersion\Uninstall"
    for path in (base % "", base % "WOW6432Node\\"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            if "spacedesk" in str(winreg.QueryValueEx(sub, "DisplayName")[0]).lower():
                                return True
                    except OSError:
                        continue
        except OSError:
            continue
    return False

def spacedesk_status():
    running = any("spacedesk" in (p.info["name"] or "").lower() for p in psutil.process_iter(["name"]))
    if time.time() - _sd["t"] > 60:
        _sd["t"], _sd["installed"] = time.time(), _spacedesk_installed()
    return {"installed": running or _sd["installed"], "running": running,
            "port": int(cfg.get("spacedesk_port") or 28252), "lan_ip": lan_ip()}

def resource_path(name):
    """Un archivo en la carpeta de datos tiene prioridad (para cambiar diseno o idiomas sin recompilar)."""
    for base in (DATA_DIR, getattr(sys, "_MEIPASS", HERE)):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    return os.path.join(HERE, name)

def panel_file():
    return resource_path("panel.html")

_lang_cache = {}

def load_lang():
    if not _lang_cache:
        try:
            with open(resource_path("lang.json"), encoding="utf-8") as f:
                _lang_cache.update(json.load(f))
        except Exception:
            _lang_cache["en"] = {}
    return _lang_cache

def tr(key, **kw):
    """Texto traducido al idioma elegido en la ventana del PC."""
    L = load_lang()
    text = L.get(cfg.get("lang", "en"), {}).get(key) or L.get("en", {}).get(key) or key
    for k, v in kw.items():
        text = text.replace("{" + k + "}", str(v))
    return text

# ---------------- Servidor web ----------------
class Handler(BaseHTTPRequestHandler):
    def send(self, code, payload, ctype="application/json"):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        """Solo Tailscale y este propio PC. La red local queda fuera salvo que lo actives."""
        try:
            ip = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        if ip.is_loopback or ip in TS_NET:
            return True
        return bool(cfg.get("allow_lan")) and ip.is_private

    def stream(self):
        from urllib.parse import urlparse, parse_qs
        q = parse_qs(urlparse(self.path).query)
        if not token_ok(q.get("t", [""])[0]):
            return self.send(401, {"error": "token"})
        if streams["n"] >= 2:
            return self.send(429, {"error": "demasiadas transmisiones"})
        src = q.get("src", ["s:0"])[0]
        try:
            fps = max(1, min(15, int(q.get("fps", ["8"])[0])))
            width = max(320, min(1920, int(q.get("w", ["1280"])[0])))
        except ValueError:
            fps, width = 8, 1280
        streams["n"] += 1
        try:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                t0 = time.time()
                img = grab(src)
                if img.width > width:
                    img = img.resize((width, int(img.height * width / img.width)))
                buf = io.BytesIO()
                img.convert("RGB").save(buf, "JPEG", quality=65)
                data = buf.getvalue()
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
                self.wfile.flush()
                time.sleep(max(0, 1 / fps - (time.time() - t0)))
        except Exception:
            pass
        finally:
            streams["n"] -= 1
            if src.startswith("w:"):  # si la habiamos restaurado, la volvemos a minimizar
                try:
                    h = int(src[2:])
                    if h in restored:
                        user32.ShowWindow(h, 7)  # SW_SHOWMINNOACTIVE
                        restored.discard(h)
                except Exception:
                    pass

    def auth(self):
        r = check_pin(self.client_address[0], self.headers.get("X-Pin", ""))
        if r == "ok":
            return True
        self.send(429 if r == "locked" else 401, {"error": r})
        return False

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {"error": "acceso no permitido"})
        if self.path == "/lang.json":
            with open(resource_path("lang.json"), "rb") as f:
                return self.send(200, f.read(), "application/json; charset=utf-8")
        if self.path.startswith("/stream"):
            return self.stream()
        if self.path in ("/", "/index.html"):
            with open(panel_file(), "rb") as f:
                return self.send(200, f.read(), "text/html; charset=utf-8")
        if not self.path.startswith("/api/"):
            return self.send(404, {"error": "no encontrado"})
        if not self.auth():
            return
        if self.path == "/api/stats":
            return self.send(200, stats)
        if self.path == "/api/apps":
            return self.send(200, {
                "apps": [{"id": a["id"], "name": a["name"], "icon": a["icon"]} for a in apps],
                "fav": cfg["favorites"], "scanning": scanning})
        if self.path == "/api/downloads":
            now = time.time()
            return self.send(200, {
                "steam": snapshot["steam"], "epic": snapshot["epic"],
                "windows": {"updates": winupd["updates"], "checked": winupd["checked"],
                            "reboot": reboot_pending()},
                "done": [dict(d, ago=int(now - d["ts"])) for d in done_list]})
        if self.path == "/api/sources":
            return self.send(200, capture_sources())
        if self.path == "/api/stream_token":
            return self.send(200, {"t": new_token()})
        if self.path == "/api/spacedesk":
            return self.send(200, spacedesk_status())
        if self.path == "/api/running":
            return self.send(200, [{"name": g["name"], "icon": g["icon"], "ram": fmt_mem(g["mem"])}
                                   for g in collect_running()])
        self.send(404, {"error": "no encontrado"})

    def do_POST(self):
        if not self.allowed():
            return self.send(403, {"error": "acceso no permitido"})
        if not self.auth():
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self.send(400, {"error": "json"})
        if self.path == "/api/launch":
            a = next((x for x in apps if x["id"] == data.get("id")), None)
            if not a or not IS_WIN:
                return self.send(404, {"error": "aplicacion no encontrada"})
            os.startfile(a["lnk"])
            return self.send(200, {"ok": True})
        if self.path == "/api/favorites":
            cfg["favorites"] = [i for i in data.get("ids", []) if isinstance(i, str)][:60]
            save_cfg()
            return self.send(200, {"ok": True})
        if self.path == "/api/clear_done":
            done_list.clear()
            save_history()
            return self.send(200, {"ok": True})
        if self.path == "/api/action":
            name = data.get("name")
            if name not in ACTIONS or not IS_WIN:
                return self.send(404, {"error": "accion no disponible"})
            if name in NEEDS_CONFIRM and not data.get("confirm"):
                return self.send(400, {"error": "falta confirmacion"})
            try:
                ACTIONS[name]()
                return self.send(200, {"ok": True})
            except Exception as e:
                return self.send(500, {"ok": False, "error": str(e)})
        if self.path == "/api/close":
            return self.send(200, {"ok": close_app(str(data.get("name", "")), bool(data.get("force")))})
        self.send(404, {"error": "no encontrado"})

    def log_message(self, *args):
        pass

def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no envia nada, solo averigua tu IP local
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()

def tailscale_ip():
    try:
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and ipaddress.ip_address(a.address) in TS_NET:
                    return a.address
    except Exception:
        pass
    return None

def start_background(port=PORT):
    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    for fn in (updater, scan_apps, windows_update_loop, watcher, disk_loop):
        threading.Thread(target=fn, daemon=True).start()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd

if __name__ == "__main__":
    start_background()
    ip = tailscale_ip()
    print(f"Panel listo. Direccion: http://{ip or '127.0.0.1'}:{PORT}" + ("" if ip else "  (Tailscale no detectado)"))
    print(f"PIN de acceso: {cfg['pin']}")
    threading.Event().wait()
