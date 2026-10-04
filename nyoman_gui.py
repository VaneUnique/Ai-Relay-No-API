"""NYOMAN OS - windowed console, distro style."""
import datetime
import json
import math
import os
import random
import sys
import threading
import time
import tkinter as tk
try:
    import winsound as _ws
except Exception:
    _ws = None
import urllib.request
import urllib.parse
from tkinter import ttk

BG = "#040814"
PANEL = "#0a1528"
PANEL2 = "#10203a"
GREEN = "#2ea6ff"
CYAN = "#7dd3fc"
DIM = "#5a7aa0"
YELLOW = "#facc15"
RED = "#ff5555"
GRAY = "#8ea2bd"
OKGREEN = "#38bdf8"

BLUE_THEME = {
    "bg": "#040814", "panel": "#0a1528", "panel2": "#10203a",
    "accent": "#2ea6ff", "accent2": "#7dd3fc", "dim": "#5a7aa0",
    "text": "#dbeafe", "term_bg": "#020617", "warn": "#facc15",
    "danger": "#ff5555", "sidebar_active": "#1a2f52",
    "btn": "#12315e", "btn_active": "#1d4ed8",
}
RED_THEME = {
    "bg": "#160404", "panel": "#2a0a0a", "panel2": "#3d0f0f",
    "accent": "#ff4444", "accent2": "#fca5a5", "dim": "#a07171",
    "text": "#fee2e2", "term_bg": "#170505", "warn": "#fdba74",
    "danger": "#ff2222", "sidebar_active": "#52201a",
    "btn": "#5e1212", "btn_active": "#b91c1c",
}
FONT = ("Consolas", 10)
FONT_BIG = ("Consolas", 11, "bold")
FONT_SMALL = ("Consolas", 8)

NYOMAN_LOGO = [
    "NNNN           NN",
    "NN  NN         NN",
    "NN   NN        NN",
    "NN     NN      NN",
    "NN      NN     NN",
    "NN        NN   NN",
    "NN         NN  NN",
    "NN           NNNN",
]
NYOMAN_ART = [
    " _   ___   _____  __  __    _    _   _",
    "| \\ | \\ \\ / / _ \\|  \\/  |  / \\  | \\ | |",
    "|  \\| |\\ V / | | | |\\/| | / _ \\ |  \\| |",
    "| |\\  | | || |_| | |  | |/ ___ \\| |\\  |",
    "|_| \\_| |_| \\___/|_|  |_/_/   \\_\\_| \\_|",
]
NONI_ART = [
    " _   _  ___  _   _ ___",
    "| \\ | |/ _ \\| \\ | |_ _|",
    "|  \\| | | | |  \\| || |",
    "| |\\  | |_| | |\\  || |",
    "|_| \\_|\\___/|_| \\_|___|",
]
PROMPT = "admin@nyoman-os:~$"
PROMPT_NONI = "NONI> "

CITIES = [
    ("New York", 40.7, -74.0), ("London", 51.5, -0.1), ("Berlin", 52.5, 13.4),
    ("Tokyo", 35.7, 139.7), ("Sydney", -33.9, 151.2), ("Sao Paulo", -23.5, -46.6),
    ("Lagos", 6.5, 3.4), ("Mumbai", 19.1, 72.9), ("Singapore", 1.35, 103.8),
    ("Toronto", 43.7, -79.4), ("Moscow", 55.8, 37.6), ("Cairo", 30.0, 31.2),
]
HOSTNAMES = ["workstation", "srv-db", "srv-web", "laptop", "iot-cam",
             "nas-backup", "mail-relay", "vpn-gw", "dev-box", "printer",
             "srv-auth", "cloud-sync"]
OSES = ["NyomanOS 2.1", "Windows 10 22H2", "Windows Server 2019",
        "Ubuntu 22.04", "Debian 12", "RouterOS 7"]
HARVEST_FILES = ["creds.txt", "vault.key", "mailbox.db", "id_rsa",
                 "passwords.csv", "backup.zip", "tokens.json",
                 "finance.xlsx", "shadow.bak", "cookies.sqlite", "hashes.txt",
                 "keystrokes.log", "stealer.zip", "sniff.pcap", "cracked.txt"]

ALL_COMMANDS = ["help", "info", "banner", "hack", "restore", "scan",
                "exploit", "payload", "brute", "sniff", "inject", "phish",
                "backdoor", "dump", "decrypt", "escalate", "ddos", "clean",
                "reveal", "vault", "map", "whoami", "ver", "date", "ip",
                "neofetch", "sysinfo", "harvest", "clear", "exit",
                "geo", "rep", "reputation", "shodan", "host", "ai", "ask",
                "apikey", "matrix", "timebomb", "blackout", "meltdown", "fireworks",
                "eas", "fakevirus", "force opensecret", "force openoni",
                "apiurl", "aimodel", "op", "key", "hint", "peek", "sound"]
SECRET_COMMANDS = ["matrix", "timebomb", "blackout", "meltdown",
                   "fireworks", "eas", "fakevirus", "vault"]
NONI_COMMANDS = {"hack", "exploit", "payload", "brute", "inject", "phish",
                 "backdoor", "dump", "escalate", "ddos"}
HEAT = {"scan": 6, "sniff": 6, "decrypt": 4, "geo": 2, "rep": 2,
        "reputation": 2, "shodan": 2, "host": 2, "exploit": 18, "hack": 20,
        "payload": 15, "brute": 12, "inject": 14, "phish": 12,
        "backdoor": 15, "dump": 12, "escalate": 14, "ddos": 16, "clean": -45}
TRACE_AT = 70
TRACE_SECS = 60
TRACE_COOLDOWN = 45
MALWARE_NAMES = ["CRYPTWORM", "BLACKLOTUS", "VOIDMANTIS", "IRONJAW",
                 "NULLVIPER", "ASHFANG", "GRIMSECTOR", "PALEHORSE"]

LOG_TEMPLATES = [
    "auth: accepted key from {ip} port {port}",
    "kernel: [UFW ALLOW] SRC={ip} DST=10.0.0.1",
    "nyoman-daemon: tunnel established ({ip})",
    "net: packet {n} routed via {ip}:{port}",
    "ids: signature scan clean - {ip}",
    "crypto: rotating session keys... ok",
    "proxy: hopping node -> {ip}",
]

SCAN_TABLE = [(21, "ftp", "closed"), (22, "ssh", "open"), (53, "dns", "open"),
              (80, "http", "open"), (135, "msrpc", "open"), (139, "netbios", "filtered"),
              (443, "https", "open"), (445, "smb", "open"), (1433, "mssql", "open"),
              (3389, "rdp", "open"), (5900, "vnc", "closed"), (8080, "http-proxy", "closed")]


def rand_ip():
    return "192.168." + str(random.randint(1, 254)) + "." + str(random.randint(2, 254))


def rand_mac():
    parts = []
    for _ in range(6):
        parts.append("%02x" % random.randint(0, 255))
    return ":".join(parts)


class NyomanApp:
    def __init__(self, root):
        self.root = root
        root.title("NYOMAN // SYSTEM ONLINE")
        root.geometry("1080x700")
        root.minsize(920, 600)
        root.configure(bg=BG)
        try:
            root.iconbitmap(default="")
        except Exception:
            pass

        self.history = []
        self.hist_idx = 0
        self.recent_ips = ["192.168.1.1"]
        self.log_streaming = False
        self.logged_in = False
        self.hacked = False
        self.secret_unlocked = False
        self.sessions = []
        self.payloads = []
        self.creds = []
        self.escalated = False
        self.backdoor = False
        self.cleaned = False
        self.target = None
        self.scanned = []
        self._mini_angle = 0.0
        self._pan_lon = 0.0
        self._pan_lat = 0.0
        self._drag = None
        self._suggest_idx = 0
        self._suggest_items = []
        self._awaiting_noni_pw = False
        self._glitching = False
        self.theme_name = "blue"
        self.T = dict(BLUE_THEME)
        self.api_keys = {"abuseipdb": "", "shodan": "", "openai": ""}
        self.api_url = "https://api.openai.com/v1"
        self.api_model = "gpt-4o-mini"
        self.ai_history = []
        self._pending_op = None
        self.heat = 0
        self.muted = False
        self.malware = None
        self.trace_deadline = 0.0
        self.trace_cooldown_until = 0.0
        self._last_heat_action = 0.0
        self.api_cache = {}
        self._init_nodes()
        self._load_api_state()

        self._build_style()
        self._build_header()
        self._build_body()
        self._build_statusbar()
        self.show_page("terminal")
        self._tick_clock()
        self._build_login()

    # ---------- network model ----------
    def _init_nodes(self):
        self.nodes = []
        used = set()
        for i in range(12):
            ip = rand_ip()
            while ip in used:
                ip = rand_ip()
            used.add(ip)
            city, lat, lon = CITIES[i % len(CITIES)]
            self.nodes.append({
                "ip": ip, "city": city, "lat": lat, "lon": lon,
                "host": HOSTNAMES[i % len(HOSTNAMES)] + "-%02d" % (i + 1),
                "os": random.choice(OSES),
                "scanned": False, "compromised": False,
                "root": False, "data": [],
            })
            if ip not in self.recent_ips:
                self.recent_ips.append(ip)

    def _find_node(self, ip):
        for n in self.nodes:
            if n["ip"] == ip:
                return n
        return None

    def _ensure_node(self, ip):
        n = self._find_node(ip)
        if n is None:
            city, lat, lon = random.choice(CITIES)
            n = {"ip": ip, "city": city,
                 "lat": lat + random.uniform(-4, 4),
                 "lon": lon + random.uniform(-4, 4),
                 "host": "unknown-%02d" % random.randint(10, 99),
                 "os": random.choice(OSES), "scanned": False,
                 "compromised": False, "root": False, "data": []}
            self.nodes.append(n)
        if ip not in self.recent_ips:
            self.recent_ips.append(ip)
            self.recent_ips = self.recent_ips[-20:]
        return n

    def _harvest(self, node, count=2):
        got = []
        for _ in range(count):
            f = random.choice(HARVEST_FILES)
            size = "%.1fKB" % (random.randint(1, 9000) / 10.0)
            entry = f + " (" + size + ")"
            node["data"].append(entry)
            got.append(entry)
        return got

    def _remember(self, cmd):
        self.history.append(cmd)
        self.hist_idx = len(self.history)
        for tok in cmd.split():
            if tok and tok[0].isdigit() and "." in tok:
                if tok not in self.recent_ips:
                    self.recent_ips.append(tok)
                    self.recent_ips = self.recent_ips[-20:]

    def _fail_roll(self, chance=0.18):
        return random.random() < chance

    # ---------- layout ----------
    def _build_style(self):
        self._style = ttk.Style()
        try:
            self._style.theme_use("clam")
        except Exception:
            pass
        self._apply_style_theme()

    def _apply_style_theme(self):
        s = self._style
        T = self.T
        s.configure("Sidebar.TButton", background=T["panel2"], foreground=T["accent"],
                    font=("Consolas", 10, "bold"), borderwidth=0, padding=10)
        s.map("Sidebar.TButton", background=[("active", T["sidebar_active"])],
              foreground=[("active", T["accent2"])])
        s.configure("Accent.TButton", background=T["btn"], foreground=T["text"],
                    font=("Consolas", 10, "bold"), padding=6)
        s.map("Accent.TButton", background=[("active", T["btn_active"])])
        s.configure("Login.TButton", background=T["btn_active"], foreground="white",
                    font=("Consolas", 11, "bold"), padding=8)
        s.map("Login.TButton", background=[("active", T["btn"])])
        s.configure("Green.Horizontal.TProgressbar", background=T["accent"],
                    troughcolor=T["panel2"], borderwidth=0)

    def _build_header(self):
        h = tk.Frame(self.root, bg=PANEL, height=56)
        h.pack(fill="x")
        h.pack_propagate(False)
        self.hdr = h
        self.mini_canvas = tk.Canvas(h, width=44, height=44, bg=PANEL, highlightthickness=0)
        self.mini_canvas.pack(side="left", padx=(10, 2), pady=6)
        self._spin_mini()
        self.hdr_title = tk.Label(h, text="NYOMAN", fg=GREEN, bg=PANEL, font=("Consolas", 14, "bold"))
        self.hdr_title.pack(side="left", padx=4)
        self.hdr_sub = tk.Label(h, text="// SYSTEM ONLINE", fg=CYAN, bg=PANEL, font=("Consolas", 10))
        self.hdr_sub.pack(side="left")
        self.clock = tk.Label(h, text="--:--:--", fg=GRAY, bg=PANEL, font=FONT)
        self.clock.pack(side="right", padx=12)
        self.net_led = tk.Label(h, text="● NET", fg=GREEN, bg=PANEL, font=FONT_BIG)
        self.net_led.pack(side="right", padx=6)
        self.heat_label = tk.Label(h, text="HEAT 0", fg=DIM, bg=PANEL, font=FONT_BIG)
        self.heat_label.pack(side="right", padx=6)

    def _spin_mini(self):
        try:
            c = self.mini_canvas
            c.delete("all")
            cx, cy, w, hgt = 22, 22, 12, 15
            scale = math.cos(self._mini_angle)
            left, right = cx - w * scale, cx + w * scale
            if left > right:
                left, right = right, left
            lw = max(1, int(3 * abs(scale) + 1))
            col = "#93c5fd" if abs(scale) > 0.35 else "#1d4ed8"
            ring = "#7f1d1d" if self.hacked else "#1e3a8a"
            c.create_oval(2, 2, 42, 42, outline=ring, width=1)
            c.create_line(left, cy - hgt, left, cy + hgt, fill=col, width=lw)
            c.create_line(right, cy - hgt, right, cy + hgt, fill=col, width=lw)
            c.create_line(left, cy - hgt, right, cy + hgt, fill=GREEN, width=lw)
            self._mini_angle += 0.15
            c.after(60, self._spin_mini)
        except Exception:
            return

    def _build_body(self):
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)
        self.body = body
        side = tk.Frame(body, bg=PANEL, width=160)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.side = side
        for key, label in [("terminal", "▸ TERMINAL"), ("map", "▸ MAP"),
                           ("scanner", "▸ SCANNER"), ("attack", "▸ ATTACK"),
                           ("logs", "▸ LOGS"), ("intel", "▸ INTEL")]:
            b = ttk.Button(side, text=label, style="Sidebar.TButton",
                           command=lambda k=key: self.show_page(k))
            b.pack(fill="x", padx=6, pady=4)
        self.side_footer = tk.Label(side, text="\nNYOMAN NET\n12 NODES ONLINE\nNmap 7.94 ready",
                 fg=DIM, bg=PANEL, font=("Consolas", 8), justify="left")
        self.side_footer.pack(side="bottom", padx=8, pady=12)
        self.pages = {}
        container = tk.Frame(body, bg=BG)
        container.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self.container = container
        for key in ("terminal", "map", "scanner", "attack", "logs", "intel"):
            f = tk.Frame(container, bg=BG)
            f.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.pages[key] = f
        self._build_terminal(self.pages["terminal"])
        self._build_map(self.pages["map"])
        self._build_scanner(self.pages["scanner"])
        self._build_attack(self.pages["attack"])
        self._build_logs(self.pages["logs"])
        self._build_intel(self.pages["intel"])

    def show_page(self, key):
        self.pages[key].tkraise()
        if key == "map":
            self._draw_globe()
            self._refresh_map()
        self.status("Module: " + key.upper() + " // ready")

    def _build_statusbar(self):
        self.status_var = tk.StringVar(value="Initializing...")
        bar = tk.Label(self.root, textvariable=self.status_var, anchor="w",
                       fg=DIM, bg=PANEL, font=("Consolas", 9), padx=10, pady=4)
        bar.pack(fill="x", side="bottom")
        self.status_bar = bar

    def status(self, msg):
        self.status_var.set(msg)

    # ---------- terminal + autocomplete (Roblox-style, above input) ----------
    def _build_terminal(self, parent):
        self.term_out = tk.Text(parent, bg="#020617", fg=GREEN, font=FONT,
                                insertbackground=GREEN, wrap="word",
                                state="disabled", relief="flat", padx=10, pady=10)
        self.term_out.pack(fill="both", expand=True)
        for tag, color in [("cyan", CYAN), ("dim", DIM), ("yellow", YELLOW),
                           ("red", RED), ("gray", GRAY), ("green", GREEN)]:
            self.term_out.tag_config(tag, foreground=color)
        # suggestion popup sits ABOVE the input box, like Roblox Studio
        self.suggest_frame = tk.Frame(parent, bg=BG)
        self.suggest_label = tk.Label(self.suggest_frame, text="", fg=DIM, bg=BG,
                                      font=FONT_SMALL, anchor="w")
        self.suggest_label.pack(fill="x")
        self.suggest = tk.Listbox(self.suggest_frame, bg="#0b1e3a", fg="#dbeafe",
                                  font=FONT, relief="flat", height=7,
                                  highlightthickness=1, highlightbackground="#1d4ed8",
                                  selectbackground="#1d4ed8", selectforeground="white",
                                  activestyle="none")
        self.suggest.pack(fill="x")
        self.suggest.bind("<ButtonRelease-1>", self._on_suggest_click)
        self.suggest.bind("<Motion>", self._on_suggest_hover)
        self.suggest_visible = False
        inp = tk.Frame(parent, bg=BG)
        inp.pack(fill="x", pady=(6, 0))
        self.inp_frame = inp
        self.prompt_label = tk.Label(inp, text=PROMPT, fg=OKGREEN, bg=BG, font=FONT_BIG)
        self.prompt_label.pack(side="left")
        self.term_in = tk.Entry(inp, bg="#020617", fg="#dbeafe", font=FONT_BIG,
                                insertbackground=GREEN, relief="flat")
        self.term_in.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=6)
        self.term_in.bind("<Return>", self._on_enter)
        self.term_in.bind("<Tab>", self._on_tab)
        self.term_in.bind("<KeyRelease>", self._on_keyrelease)
        self.term_in.bind("<Up>", self._suggest_or_hist_prev)
        self.term_in.bind("<Down>", self._suggest_or_hist_next)
        self.term_in.bind("<Escape>", lambda e: self._hide_suggest())
        self.term_in.focus_set()

    def _prompt(self):
        return PROMPT_NONI if self.hacked else PROMPT

    def term_print(self, text="", tag="green"):
        def _do():
            try:
                self.term_out.configure(state="normal")
                self.term_out.insert("end", text + "\n", tag)
                self.term_out.see("end")
                self.term_out.configure(state="disabled")
            except Exception:
                pass
        self.term_out.after(0, _do)

    def _boot_sequence(self):
        def _boot():
            time.sleep(0.2)
            for line in NYOMAN_LOGO:
                self.term_print(line, "cyan")
                time.sleep(0.03)
            for line in NYOMAN_ART:
                self.term_print(line, "cyan")
                time.sleep(0.03)
            self.term_print("NYOMAN // SYSTEM ONLINE", "green")
            time.sleep(0.2)
            self.term_print("", "green")
            self.term_print("  OS: NyomanOS 2.1 LTS x86_64", "dim")
            self.term_print("  Kernel: 6.9.0-nyoman", "dim")
            self.term_print("  Shell: nyoman-sh 2.1", "dim")
            self.term_print("  Net: 12 nodes worldwide — open MAP to browse", "dim")
            self.term_print("", "green")
            self.term_print("  Type 'help' to list commands. Try: scan all, exploit 192.168.1.1", "yellow")
            self._draw_globe()
            self._refresh_map()
        threading.Thread(target=_boot, daemon=True).start()

    # ----- autocomplete: Roblox-Studio style, grouped, above input -----
    CAT_ICON = {"Command": "\u2328", "NONI": "\u26a0", "IP": "\U0001f310",
                "Node": "\U0001f5a5", "History": "\U0001f558", "Secret": "\U0001f511"}

    def _candidates(self):
        cmds = list(ALL_COMMANDS)
        if not self.secret_unlocked:
            cmds = [c for c in cmds if c not in SECRET_COMMANDS]
        items = []  # (display, value, category)
        for c in cmds:
            cat = "Secret" if c in SECRET_COMMANDS else ("NONI" if c in NONI_COMMANDS else "Command")
            items.append((c, c, cat))
            items.append(("/" + c, c, cat))
        for ip in self.recent_ips[-12:]:
            items.append((ip, ip, "IP"))
        for n in self.nodes:
            items.append((n["ip"] + "  " + n["city"], n["ip"], "Node"))
            items.append(("scan " + n["ip"], "scan " + n["ip"], "Node"))
            items.append(("exploit " + n["ip"], "exploit " + n["ip"], "NONI"))
        for hcmd in self.history[-12:]:
            items.append((hcmd, hcmd, "History"))
        seen = set()
        out = []
        for disp, val, cat in items:
            if val not in seen:
                seen.add(val)
                out.append((disp, val, cat))
        return out

    def _on_keyrelease(self, event):
        if event.keysym in ("Up", "Down", "Return", "Tab", "Escape",
                            "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return
        self._update_suggest()

    def _update_suggest(self):
        try:
            txt = self.term_in.get()
        except Exception:
            return
        if not txt.strip():
            self._hide_suggest()
            return
        parts = txt.split()
        if len(parts) <= 1 and not txt.endswith(" "):
            first = parts[0] if parts else ""
            low = first.lower().lstrip("/")
            pool = [(d, v, c) for d, v, c in self._candidates()
                    if v.lower().lstrip("/").startswith(low) or (low and low in v.lower())]
            pool.sort(key=lambda x: (0 if x[1].lower().lstrip("/").startswith(low) else 1, x[0]))
        else:
            last = parts[-1] if parts and not txt.endswith(" ") else ""
            low = last.lower()
            pool = [(d, v, c) for d, v, c in self._candidates()
                    if ("ip" in c.lower() or "node" in c.lower() or c in ("IP", "Node", "History"))
                    and (not low or low in v.lower() or low in d.lower())]
            pool.sort(key=lambda x: (x[2], x[0]))
        self._suggest_items = pool[:8]
        if not self._suggest_items:
            self._hide_suggest()
            return
        self.suggest.delete(0, "end")
        for disp, val, cat in self._suggest_items:
            icon = self.CAT_ICON.get(cat, "\u2022")
            label = icon + "  " + disp + "   [" + cat + "]"
            if cat == "NONI" and not self.hacked:
                label += "  \U0001f512"
            self.suggest.insert("end", label)
        self.suggest.selection_clear(0, "end")
        self.suggest.selection_set(0)
        self._suggest_idx = 0
        cats = sorted(set(c for _, _, c in self._suggest_items))
        try:
            self.suggest_label.configure(
                text="autocomplete  |  " + "  ".join(cats) + "   —  Tab/Enter: complete  Click: insert  Esc: close")
        except Exception:
            pass
        if not self.suggest_visible:
            try:
                self.suggest_frame.pack(fill="x", pady=(6, 0), before=self.inp_frame)
            except Exception:
                self.suggest_frame.pack(fill="x", pady=(6, 0))
            self.suggest_visible = True

    def _hide_suggest(self):
        if self.suggest_visible:
            try:
                self.suggest_frame.pack_forget()
            except Exception:
                pass
            self.suggest_visible = False
        return "break"

    def _current_pick(self):
        if not self.suggest_visible or not self._suggest_items:
            return None
        try:
            sel = self.suggest.curselection()
            idx = sel[0] if sel else 0
            return self._suggest_items[idx][1]
        except Exception:
            return self._suggest_items[0][1] if self._suggest_items else None

    def _apply_suggest(self):
        pick = self._current_pick()
        if pick is None:
            return False
        try:
            txt = self.term_in.get()
        except Exception:
            return False
        parts = txt.split()
        if len(parts) <= 1 and not txt.endswith(" "):
            self.term_in.delete(0, "end")
            self.term_in.insert(0, pick + (" " if " " not in pick else ""))
        else:
            if txt.endswith(" "):
                self.term_in.insert("end", pick)
            else:
                base = txt.rsplit(" ", 1)[0]
                self.term_in.delete(0, "end")
                self.term_in.insert(0, base + " " + pick)
        self._hide_suggest()
        try:
            self.term_in.focus_set()
        except Exception:
            pass
        return True

    def _on_suggest_click(self, _e=None):
        self._apply_suggest()
        return "break"

    def _on_suggest_hover(self, e=None):
        try:
            idx = self.suggest.nearest(e.y)
            self.suggest.selection_clear(0, "end")
            self.suggest.selection_set(idx)
            self._suggest_idx = idx
        except Exception:
            pass

    def _suggest_move(self, delta):
        if not self.suggest_visible or not self._suggest_items:
            return False
        n = len(self._suggest_items)
        self._suggest_idx = (self._suggest_idx + delta) % n
        self.suggest.selection_clear(0, "end")
        self.suggest.selection_set(self._suggest_idx)
        self.suggest.see(self._suggest_idx)
        return True

    def _on_tab(self, _e=None):
        if self.suggest_visible:
            self._apply_suggest()
            return "break"
        txt = self.term_in.get().strip()
        if txt and " " not in txt:
            for c in ALL_COMMANDS:
                if c.startswith(txt.lstrip("/").lower()):
                    self.term_in.delete(0, "end")
                    self.term_in.insert(0, c + " ")
                    break
            return "break"
        return None

    def _on_enter(self, _e=None):
        if self.suggest_visible:
            try:
                cur = self.term_in.get()
            except Exception:
                cur = ""
            pick = self._current_pick()
            if pick:
                parts = cur.split()
                if len(parts) <= 1 and not cur.endswith(" "):
                    if cur.strip().lower().lstrip("/") != pick.lower().lstrip("/"):
                        self._apply_suggest()
                        return "break"
                else:
                    last = parts[-1] if parts and not cur.endswith(" ") else ""
                    if last and last.lower() != pick.split()[-1].lower():
                        self._apply_suggest()
                        return "break"
        self._hide_suggest()
        try:
            cmd = self.term_in.get().strip()
            self.term_in.delete(0, "end")
        except Exception:
            return "break"
        if not cmd:
            return "break"
        self._sfx("type")
        if getattr(self, "_awaiting_noni_pw", False):
            self.term_print(self._prompt() + " " + "*" * len(cmd), "gray")
            threading.Thread(target=self._check_noni_pw, args=(cmd,), daemon=True).start()
            return "break"
        self._remember(cmd)
        self.term_print(self._prompt() + " " + cmd, "gray")
        threading.Thread(target=self._run_command, args=(cmd,), daemon=True).start()
        return "break"

    def _suggest_or_hist_prev(self, event):
        if self.suggest_visible and self._suggest_move(-1):
            return "break"
        return self._hist_prev(event)

    def _suggest_or_hist_next(self, event):
        if self.suggest_visible and self._suggest_move(1):
            return "break"
        return self._hist_next(event)

    def _hist_prev(self, event):
        self._hide_suggest()
        if self.history and self.hist_idx > 0:
            self.hist_idx -= 1
            event.widget.delete(0, "end")
            event.widget.insert(0, self.history[self.hist_idx])
        return "break"

    def _hist_next(self, event):
        self._hide_suggest()
        if self.history:
            self.hist_idx = min(self.hist_idx + 1, len(self.history))
            event.widget.delete(0, "end")
            if self.hist_idx < len(self.history):
                event.widget.insert(0, self.history[self.hist_idx])
        return "break"

    # ---------- command dispatch ----------
    def _run_command(self, raw):
        low = raw.strip().lower()
        if low.startswith("/"):
            low = low[1:].strip()
            raw_stripped = raw.strip()
            raw = raw_stripped[1:] if raw_stripped.startswith("/") else raw_stripped
        if low == "force opensecret":
            if not self.secret_unlocked:
                self.secret_unlocked = True
                self.term_print("[+] Secret unlocked: matrix timebomb blackout meltdown fireworks eas fakevirus vault", "yellow")
            else:
                self.term_print("[!] Secret already unlocked.", "yellow")
            return
        if low == "force openoni":
            self._request_noni_gate()
            return
        parts = raw.split()
        if not parts:
            return
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in SECRET_COMMANDS and not self.secret_unlocked:
            self.term_print("Unknown command: " + parts[0] + ". Type help.", "red")
            return
        if self._sealed() and cmd not in ("key", "hint", "peek", "help", "h", "?",
                                          "sound", "clear", "cls", "exit", "quit",
                                          "logout", "banner", "map"):
            self.term_print("[SEALED] Scrubbers offline. Solve it: key <answer> | hint | peek", "red")
            self._sfx("deny")
            return
        if cmd in NONI_COMMANDS and not self.hacked:
            self.term_print("[LOCKED] " + parts[0] + " requires NONI clearance.", "red")
            self.term_print("Type /force OpenNoni to enter the NONI gate.", "yellow")
            return
        handler = {
            "help": self._c_help, "h": self._c_help, "?": self._c_help,
            "info": self._c_info, "neofetch": self._c_info, "sysinfo": self._c_info,
            "banner": self._c_banner, "whoami": self._c_whoami,
            "ver": self._c_ver, "date": self._c_date, "ip": self._c_ip,
            "map": self._c_map, "scan": self._c_scan, "exploit": self._c_exploit,
            "hack": self._c_hack, "restore": self._c_restore,
            "payload": self._c_payload, "brute": self._c_brute,
            "sniff": self._c_sniff, "inject": self._c_inject, "phish": self._c_phish,
            "backdoor": self._c_backdoor, "dump": self._c_dump,
            "decrypt": self._c_decrypt, "escalate": self._c_escalate,
            "ddos": self._c_ddos, "clean": self._c_clean,
            "reveal": self._c_reveal, "vault": self._c_vault,
            "harvest": self._c_harvest, "matrix": self._c_matrix,
            "timebomb": self._c_timebomb, "blackout": self._c_blackout,
            "meltdown": self._c_meltdown, "fireworks": self._c_fireworks,
            "eas": self._c_eas, "fakevirus": self._c_fakevirus,
            "geo": self._c_geo, "rep": self._c_rep, "reputation": self._c_rep,
            "shodan": self._c_shodan, "host": self._c_shodan,
            "ai": self._c_ai, "ask": self._c_ai, "op": self._c_op,
            "key": self._c_key, "hint": self._c_hint, "peek": self._c_peek,
            "sound": self._c_sound,
            "apikey": self._c_apikey,
            "apiurl": self._c_apiurl, "aimodel": self._c_aimodel,
            "clear": self._c_clear, "cls": self._c_clear,
            "exit": self._c_exit, "quit": self._c_exit, "logout": self._c_exit,
        }.get(cmd)
        if handler:
            try:
                handler(args)
                self._add_heat(HEAT.get(cmd, 0))
            except Exception as ex:
                self.term_print("Error: " + str(ex), "red")
                self._add_heat(4)
        else:
            self.term_print("Unknown command: " + parts[0] + ". Type help.", "red")

    # ---------- soundboard ----------
    SFX = {"type": [(1200, 30)], "ok": [(660, 90), (880, 120)],
           "deny": [(220, 180), (160, 220)], "tick": [(990, 100)],
           "alarm": [(880, 150), (880, 150), (1100, 220)],
           "bust": [(600, 150), (450, 150), (300, 200), (200, 320)],
           "bad": [(300, 120), (240, 170)],
           "unlock": [(523, 100), (659, 100), (784, 100), (1047, 200)]}

    def _sfx(self, kind):
        if getattr(self, "muted", False) or _ws is None:
            return
        seq = self.SFX.get(kind, [])
        if kind == "glitch":
            import random as _r
            seq = [(_r.randint(200, 1200), 60) for _ in range(5)]
        def _play():
            try:
                for f, ms in seq:
                    _ws.Beep(f, ms)
                    time.sleep(0.03)
            except Exception:
                pass
        threading.Thread(target=_play, daemon=True).start()

    # ---------- heat / trace / counter-hack ----------
    def _tracing(self):
        return self.trace_deadline > time.time()

    def _add_heat(self, n):
        try:
            self.heat = max(0, min(100, self.heat + n))
            self._last_heat_action = time.time()
            if n < 0 and self._tracing() and self.heat < TRACE_AT - 15:
                self.trace_deadline = 0.0
                self.term_print("[+] Trail cold. Trace aborted.", "green")
                self.status("Trace aborted // trail cold")
            if self.heat >= TRACE_AT and not self._tracing() \
                    and time.time() >= self.trace_cooldown_until:
                self.trace_deadline = time.time() + TRACE_SECS
                self.term_print("==================================================", "red")
                self.term_print("[ALARM] TRACE DETECTED - they are hunting this session.", "red")
                self.term_print("You have " + str(TRACE_SECS) + "s. Run: clean", "yellow")
                self._sfx("alarm")
                self.term_print("==================================================", "red")
                self.status("TRACE ACTIVE // run clean")
        except Exception:
            pass

    def _trace_busted(self):
        try:
            self.trace_deadline = 0.0
            self.trace_cooldown_until = time.time() + TRACE_COOLDOWN
            self.term_print("==================================================", "red")
            self.term_print("[BUSTED] Counter-hack landed. Session burned.", "red")
            lost = []
            if self.sessions:
                lost.append(str(len(self.sessions)) + " session(s)")
                self.sessions = []
            if self.backdoor:
                lost.append("backdoor")
                self.backdoor = False
            burned = [n for n in self.nodes if n["compromised"]]
            if burned:
                import random as _r
                n = _r.choice(burned)
                n["compromised"] = False
                n["root"] = False
                n["data"] = n["data"][:len(n["data"]) // 2]
                lost.append(n["ip"] + " burned")
            if self.creds:
                drop = min(2, len(self.creds))
                self.creds = self.creds[:-drop]
                lost.append(str(drop) + " cred(s)")
            self.heat = 45
            self.term_print("Lost: " + (", ".join(lost) if lost else "nothing (lucky)"), "yellow")
            self.term_print("==================================================", "red")
            self.status("BUSTED // sealing system")
            self.root.after(0, self._draw_globe)
            self.root.after(0, self._refresh_map)
            self._sfx("bust")
            self.root.after(0, self._seal_malware)
        except Exception:
            pass

    # ---------- malware lockdown ----------
    def _sealed(self):
        return self.malware is not None

    def _make_malware_puzzle(self):
        import random as _r
        kind = _r.choice(["portsum", "caesar", "sequence"])
        if kind == "portsum":
            ports = _r.sample([21, 22, 53, 80, 135, 139, 443, 445, 1433, 3389, 5900, 8080], 3)
            ans = "%04d" % (sum(ports) % 10000)
            lines = ["VAULT SUM: add the breached ports, mod 10000.",
                     "PORTS: " + " + ".join(str(x) for x in ports),
                     "Example: key 0482"]
            hints = ["Add all three ports, then mod 10000.",
                     "Partial sum: " + str(sum(ports)),
                     "Answer starts with: " + ans[:2]]
            return {"kind": kind, "lines": lines, "answer": ans, "hints": hints}
        if kind == "caesar":
            word = _r.choice(["NONI", "NYOMAN", "PAYLOAD", "TUNNEL", "CIPHER", "KERNEL", "SOCKET", "VECTOR"])
            shift = _r.randint(2, 5)
            enc = "".join(chr((ord(c) - 65 + shift) % 26 + 65) for c in word)
            lines = ["CIPHER LOCK: Caesar shift +" + str(shift) + ". Decode:",
                     "  " + enc,
                     "Example: key NYOMAN"]
            hints = ["Shift each letter BACK by " + str(shift) + ".",
                     "First letter decodes to: " + word[0],
                     "Word length: " + str(len(word))]
            return {"kind": kind, "lines": lines, "answer": word, "hints": hints}
        cols = _r.sample(["RED", "GREEN", "BLUE", "CYAN", "YELLOW"], 4)
        ans = "".join(c[0] for c in cols)
        lines = ["CHROMA SEAL: repeat the first letters, no spaces.",
                 "ORDER: " + " > ".join(cols),
                 "Example: key RGCY"]
        hints = ["Take R from RED, G from GREEN, and so on.",
                 "Starts with: " + ans[:2],
                 "Length is 4 letters."]
        return {"kind": kind, "lines": lines, "answer": ans, "hints": hints}

    def _seal_malware(self):
        try:
            import random as _r
            if self._sealed():
                return
            name = _r.choice(MALWARE_NAMES) + "-" + str(_r.randint(100, 999))
            self.malware = {"name": name, "attempts": 0, "hints": 0,
                            "puzzle": self._make_malware_puzzle()}
            fr = tk.Frame(self.root, bg="#0d0202")
            fr.place(relx=0, rely=0, relwidth=1, relheight=0.62)
            self.lock_frame = fr
            tk.Label(fr, text="!! " + name + " !!", fg="#ff2222", bg="#0d0202",
                     font=("Consolas", 26, "bold")).pack(pady=(18, 2))
            tk.Label(fr, text="SYSTEM SEALED - all weapons offline", fg="#fca5a5",
                     bg="#0d0202", font=("Consolas", 12, "bold")).pack()
            tk.Label(fr, text="Scrubbers offline. Solve the seal in the terminal below.",
                     fg="#a07171", bg="#0d0202", font=FONT).pack(pady=(4, 10))
            for line in self.malware["puzzle"]["lines"]:
                tk.Label(fr, text=line, fg="#fee2e2", bg="#0d0202", font=FONT_BIG).pack()
            self.lock_status = tk.Label(fr, text="Attempts: 0   |   key <answer> | hint | peek",
                                        fg="#a07171", bg="#0d0202", font=FONT_SMALL)
            self.lock_status.pack(pady=10)
            self.term_print("[" + name + "] Pay with brains, not coins. Solve it.", "red")
            self._sfx("glitch")
            self.status("SEALED by " + name + " // solve: key <answer>")
        except Exception:
            pass

    def _unseal_malware(self):
        try:
            name = self.malware["name"]
            self.malware = None
            try:
                self.lock_frame.destroy()
            except Exception:
                pass
            self.heat = 30
            self.term_print("[" + name + "] Seal broken. Weapons back online.", "green")
            self.term_print("[+] Scrubbers restored. Heat at 30 - stay quiet.", "cyan")
            self.status("Unsealed // weapons online")
            self._sfx("unlock")
        except Exception:
            pass

    # ---------- NONI gate: password in terminal + glitch takeover ----------
    def _request_noni_gate(self):
        if self.hacked:
            self.term_print("[!] NONI core already online.", "yellow")
            return
        if getattr(self, "_glitching", False):
            self.term_print("[*] Takeover already running...", "yellow")
            return
        self._awaiting_noni_pw = True
        try:
            self.prompt_label.configure(text="NONI-GATE password: ", fg=RED)
        except Exception:
            pass
        self.term_print("==================================================", "red")
        self.term_print("NONI SECURE GATE // restricted core", "red")
        self.term_print("Super-weapons locked: hack exploit payload brute inject", "yellow")
        self.term_print("                    phish backdoor dump escalate ddos", "yellow")
        self.term_print("Enter NONI password in the input box + Enter.", "cyan")
        self.term_print("(Type Esc or 'cancel' to abort.)", "dim")
        self.status("NONI gate open // awaiting password")
        try:
            self.term_in.focus_set()
        except Exception:
            pass

    def _check_noni_pw(self, attempt):
        if attempt.strip().lower() == "cancel":
            self._awaiting_noni_pw = False
            try:
                self.root.after(0, lambda: self.prompt_label.configure(text=self._prompt(), fg=OKGREEN))
            except Exception:
                pass
            self.term_print("[*] Gate closed.", "dim")
            return
        if attempt == "Noni":
            self._awaiting_noni_pw = False
            self._start_noni_glitch()
        else:
            self.term_print("[DENIED] Wrong NONI password.", "red")
            self.term_print("Hint: it starts with N. Type 'cancel' to abort.", "dim")

    def _lerp(self, a, b, f):
        return tuple(int(x + (y - x) * f) for x, y in zip(a, b))

    def _hex(self, rgb):
        return "#%02x%02x%02x" % rgb

    def _start_noni_glitch(self):
        if getattr(self, "_glitching", False):
            return
        self._glitching = True
        try:
            self.prompt_label.configure(text="... ", fg=RED)
        except Exception:
            pass
        self.status("NONI takeover // do not interrupt")
        threading.Thread(target=self._noni_glitch_worker, daemon=True).start()

    def _noni_glitch_worker(self):
        import random as _r
        blue_bg = (4, 8, 20)
        red_bg = (28, 4, 10)
        blue_panel = (10, 21, 40)
        red_panel = (52, 8, 16)
        glyphs = "01$#@%&*+=/\\|<>XNONI"
        # phase 1: stutter + waterfall
        for i in range(26):
            line = "".join(_r.choice(glyphs) for _ in range(64))
            tag = "red" if i % 3 == 0 else ("yellow" if i % 3 == 1 else "cyan")
            self.term_print("0x%04X  " % _r.randint(0, 65535) + line, tag)
            if i in (0, 8, 16, 24):
                self._sfx("glitch")
            # stutter the window: jitter + flash
            try:
                f = (i + 1) / 26.0
                bg = self._hex(self._lerp(blue_bg, red_bg, f * 0.6))
                self.root.after(0, lambda b=bg: self._flash_to(b))
                if i % 4 == 0:
                    self.root.after(0, self._jitter_window)
            except Exception:
                pass
            time.sleep(0.09)
        # phase 2: pixel takeover blue -> red
        for step in range(12):
            f = (step + 1) / 12.0
            bg = self._hex(self._lerp(blue_bg, red_bg, f))
            pn = self._hex(self._lerp(blue_panel, red_panel, f))
            try:
                self.root.after(0, lambda b=bg, q=pn: self._theme_to(b, q))
            except Exception:
                pass
            self.term_print("pixel sector %02d/12 rewritten -> %s" % (step + 1, bg), "red" if step > 7 else "yellow")
            time.sleep(0.16)
        # phase 3: flip core
        self.hacked = True
        try:
            self.root.after(0, self._apply_noni_theme)
        except Exception:
            pass
        time.sleep(0.3)
        for line in NONI_ART:
            self.term_print(line, "red")
            time.sleep(0.05)
        self.term_print("NONI // CORE ONLINE", "red")
        self.term_print("All super-weapons unlocked. Type help.", "yellow")
        self._glitching = False
        try:
            self.root.after(0, lambda: self.prompt_label.configure(text=PROMPT_NONI, fg=RED))
            self.root.after(0, lambda: self.status("NONI core online"))
        except Exception:
            pass
        threading.Thread(target=self._noni_popup, daemon=True).start()

    def _flash_to(self, bg):
        try:
            self.root.configure(bg=bg)
        except Exception:
            pass

    def _jitter_window(self):
        try:
            g = self.root.geometry()
            # nudge by a few px then back
            x = _r = None
        except Exception:
            pass
        try:
            self.root.update_idletasks()
            w, h, xx, yy = None, None, None, None
            parts = self.root.geometry().replace("x", "+").split("+")
            w, h = int(parts[0]), int(parts[1])
            xx, yy = int(parts[2]), int(parts[3])
            dx, dy = random.randint(-8, 8), random.randint(-6, 6)
            self.root.geometry("%dx%d+%d+%d" % (w, h, xx + dx, yy + dy))
            self.root.after(60, lambda: self.root.geometry("%dx%d+%d+%d" % (w, h, xx, yy)))
        except Exception:
            pass

    def _theme_to(self, bg, panel):
        try:
            self.root.configure(bg=bg)
            if hasattr(self, "hdr"):
                self.hdr.configure(bg=panel)
        except Exception:
            pass

    def set_theme(self, name):
        self.theme_name = name
        self.T = dict(RED_THEME if name == "red" else BLUE_THEME)
        T = self.T
        try:
            self.root.configure(bg=T["bg"])
            self._apply_style_theme()
            if hasattr(self, "hdr"):
                self.hdr.configure(bg=T["panel"])
                self.mini_canvas.configure(bg=T["panel"])
                if self.hacked:
                    self.hdr_title.configure(text="NONI", fg=T["accent"], bg=T["panel"])
                    self.hdr_sub.configure(text="// CORE ONLINE", fg=T["accent2"], bg=T["panel"])
                    self.net_led.configure(text="● NONI", fg=T["accent"], bg=T["panel"])
                else:
                    self.hdr_title.configure(fg=T["accent"], bg=T["panel"])
                    self.hdr_sub.configure(fg=T["accent2"], bg=T["panel"])
                    self.net_led.configure(fg=T["accent"], bg=T["panel"])
                self.clock.configure(fg=GRAY, bg=T["panel"])
                try:
                    self.heat_label.configure(bg=T["panel"])
                except Exception:
                    pass
            if hasattr(self, "body"):
                self.body.configure(bg=T["bg"])
            if hasattr(self, "side"):
                self.side.configure(bg=T["panel"])
                self.side_footer.configure(fg=T["dim"], bg=T["panel"])
            if hasattr(self, "container"):
                self.container.configure(bg=T["bg"])
                for pg in self.pages.values():
                    try:
                        pg.configure(bg=T["bg"])
                    except Exception:
                        pass
            if hasattr(self, "status_bar"):
                self.status_bar.configure(fg=T["dim"], bg=T["panel"])
            # terminal
            if hasattr(self, "term_out"):
                self.term_out.configure(bg=T["term_bg"], fg=T["accent"],
                                        insertbackground=T["accent"])
                for tag, col in [("cyan", T["accent2"]), ("dim", T["dim"]),
                                 ("yellow", T["warn"]), ("red", T["danger"]),
                                 ("gray", GRAY), ("green", T["accent"])]:
                    try:
                        self.term_out.tag_config(tag, foreground=col)
                    except Exception:
                        pass
            if hasattr(self, "inp_frame"):
                self.inp_frame.configure(bg=T["bg"])
                self.prompt_label.configure(bg=T["bg"],
                                            fg=T["danger"] if self.hacked else OKGREEN)
                self.term_in.configure(bg=T["term_bg"], fg=T["text"],
                                       insertbackground=T["accent"])
            if hasattr(self, "suggest_frame"):
                self.suggest_frame.configure(bg=T["bg"])
                self.suggest_label.configure(fg=T["dim"], bg=T["bg"])
                self.suggest.configure(bg=T["panel2"], fg=T["text"],
                                       highlightbackground=T["btn_active"],
                                       selectbackground=T["btn_active"])
            for attr in ("scan_out", "attack_out", "logs_out", "intel_out"):
                if hasattr(self, attr):
                    try:
                        getattr(self, attr).configure(bg=T["term_bg"], fg=T["accent"],
                                                     insertbackground=T["accent"])
                    except Exception:
                        pass
            for canv in ("globe", "map_canvas"):
                if hasattr(self, canv):
                    try:
                        getattr(self, canv).configure(bg=T["term_bg"])
                    except Exception:
                        pass
            if hasattr(self, "map_inner"):
                try:
                    self.map_inner.configure(bg=T["term_bg"])
                except Exception:
                    pass
            self._recolor_tree(T)
        except Exception:
            pass
        try:
            self._draw_globe()
            self._refresh_map()
        except Exception:
            pass

    def _recolor_tree(self, T):
        # walk every widget: swap any leftover blue-theme hex to the new theme
        old = BLUE_THEME if self.theme_name == "red" else RED_THEME
        swap = {}
        for k in ("bg", "panel", "panel2", "accent", "accent2", "dim",
                  "text", "term_bg", "warn", "danger", "btn", "btn_active",
                  "sidebar_active"):
            a, b = old.get(k), T.get(k)
            if a and b and a.lower() != b.lower():
                swap[a.lower()] = b
        # hardcoded extras used at build time
        swap.update({"#020617": T["term_bg"], "#0b1e3a": T["panel2"],
                     "#040814": T["bg"], "#0a1528": T["panel"],
                     "#10203a": T["panel2"], "#2ea6ff": T["accent"],
                     "#7dd3fc": T["accent2"], "#12315e": T["btn"],
                     "#1d4ed8": T["btn_active"]})
        try:
            stack = [self.root]
            while stack:
                w = stack.pop()
                try:
                    for child in w.winfo_children():
                        stack.append(child)
                except Exception:
                    pass
                for opt in ("background", "bg", "foreground", "fg",
                            "selectbackground", "selectforeground",
                            "highlightbackground", "highlightcolor",
                            "insertbackground", "troughcolor", "activebackground"):
                    try:
                        v = w.cget(opt)
                    except Exception:
                        continue
                    if isinstance(v, str) and v.lower() in swap:
                        try:
                            w.configure(**{opt: swap[v.lower()]})
                        except Exception:
                            pass
        except Exception:
            pass

    def _apply_noni_theme(self):
        self.set_theme("red")
        try:
            self.root.title("NONI // CORE ONLINE")
        except Exception:
            pass

    def _apply_blue_theme(self):
        self.set_theme("blue")
        try:
            self.hdr_title.configure(text="NYOMAN")
            self.hdr_sub.configure(text="// SYSTEM ONLINE")
            self.net_led.configure(text="● NET")
            self.prompt_label.configure(text=PROMPT)
            self.root.title("NYOMAN // SYSTEM ONLINE")
        except Exception:
            pass

    def _noni_popup(self):
        time.sleep(0.6)
        try:
            import ctypes
            MB_OK = 0x0
            MB_ICONERROR = 0x10
            MB_SYSTEMMODAL = 0x1000
            MB_SETFOREGROUND = 0x10000
            MB_TOPMOST = 0x40000
            ctypes.windll.user32.MessageBoxW(
                0, "Core System files changed, proceed with caution -NoniOS",
                "Error", MB_OK | MB_ICONERROR | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST)
        except Exception:
            try:
                from tkinter import messagebox
                self.root.after(0, lambda: messagebox.showerror(
                    "Error", "Core System files changed, proceed with caution -NoniOS"))
            except Exception:
                self.term_print("[Error] Core System files changed, proceed with caution -NoniOS", "red")

    def _sleep(self, a=0.25, b=0.5):
        time.sleep(random.uniform(a, b))

    # ---------- help / info ----------
    def _c_help(self, _args=None):
        if self.hacked:
            lines = ["NONI EXPLOIT CONSOLE - commands:",
                     "  exploit [ip]      EternalBlue SMB, open session",
                     "  payload <name>    reverse_shell|keylogger|ransomware|miner|stealer|rootkit",
                     "  scan [ip]         Nmap scan + vuln scripts",
                     "  brute [ip]        Hydra RDP brute",
                     "  sniff [iface]     capture traffic",
                     "  inject <m>        sql|xss|cmd injection",
                     "  phish <mail>      clone login, steal session",
                     "  backdoor          persistence",
                     "  dump              mimikatz passwords",
                     "  decrypt <file>    crack hashes",
                     "  escalate          UAC bypass to SYSTEM",
                     "  ddos [ip]         botnet flood",
                     "  geo <ip> | rep <ip> | shodan <ip>  intel lookups",
                     "  ai <question>     chat helper (remembers, ai clear resets)",
                     "  op <ip> | op go     AI plans + runs a takeover",
                     "  key/hint/peek       malware-seal puzzle commands",
                     "  sound on|off        toggle the soundboard",
                     "  clean             wipe logs",
                     "  reveal            session status",
                     "  vault             loot vault",
                     "  restore           back to blue NYOMAN",
                     "  banner | clear | exit"]
        else:
            lines = ["NYOMAN HELP - commands (with or without /):",
                     "  help              this help",
                     "  info              system info, neofetch style",
                     "  banner            replay NYOMAN banner",
                     "  scan [ip|all]     Nmap 7.94 scan",
                     "  sniff [iface]     capture traffic",
                     "  decrypt <file>    hash cracking",
                     "  geo <ip>          city/country/isp lookup",
                     "  rep <ip>          abuse score lookup",
                     "  shodan <ip>       host context lookup",
                     "  ai <question>     chat helper (remembers, ai clear resets)",
                     "  apikey <n> <key>  store API key locally",
                     "  clean | reveal | vault | map  status / loot / hosts",
                     "  whoami | ver | date | ip",
                     "  [LOCKED] hack exploit payload brute inject phish",
                     "           backdoor dump escalate ddos",
                     "  unlock: /force OpenNoni  (terminal password gate)",
                     "  clear | exit"]
        if self.secret_unlocked:
            lines.append("  matrix | timebomb | blackout | meltdown | fireworks | eas | fakevirus")
        else:
            lines.append("  hint: there are hidden commands. Try: force OpenSecret")
        for l in lines:
            self.term_print(l, "cyan")
        self.term_print("  Tab completes commands + IPs. Enter picks a suggestion, Enter again runs.", "dim")

    def _c_info(self, _args=None):
        import platform, socket, getpass
        try:
            user = getpass.getuser()
        except Exception:
            user = "admin"
        try:
            host = socket.gethostname()
        except Exception:
            host = "nyoman-os"
        self.term_print(user + "@" + host, "cyan")
        self.term_print("------------------------------", "dim")
        self.term_print("OS      : NyomanOS 2.1 LTS x86_64", "cyan")
        self.term_print("Kernel  : 6.9.0-nyoman", "cyan")
        self.term_print("Shell   : nyoman-sh 2.1", "cyan")
        self.term_print("Nmap    : 7.94  msf6 ready", "cyan")
        try:
            self.term_print("Arch    : " + platform.machine(), "dim")
            self.term_print("CPU     : " + str(__import__("os").cpu_count()) + " cores", "dim")
            self.term_print("Python  : " + platform.python_version(), "dim")
        except Exception:
            pass

    def _c_banner(self, args=None):
        fast = args and "fast" in args
        art = NONI_ART if self.hacked else NYOMAN_ART
        logo = NYOMAN_LOGO
        for line in logo:
            self.term_print(line, "red" if self.hacked else "cyan")
            if not fast:
                time.sleep(0.03)
        for line in art:
            self.term_print(line, "red" if self.hacked else "cyan")
            if not fast:
                time.sleep(0.03)
        self.term_print("NONI // ACCESS GRANTED" if self.hacked else "NYOMAN // SYSTEM ONLINE", "yellow")

    def _c_whoami(self, _args=None):
        import socket, getpass
        try:
            self.term_print(getpass.getuser() + "@" + socket.gethostname(), "cyan")
        except Exception:
            self.term_print("admin@nyoman-os", "cyan")

    def _c_ver(self, _args=None):
        import platform
        self.term_print(platform.system() + " " + platform.release() + " " + platform.version(), "cyan")

    def _c_date(self, _args=None):
        self.term_print(datetime.datetime.now().strftime("%a %b %d %H:%M:%S %Y"), "cyan")

    def _c_ip(self, _args=None):
        self.term_print("eth0: " + rand_ip(), "cyan")

    def _c_map(self, _args=None):
        self.term_print("Global net: " + str(len(self.nodes)) + " nodes. Open MAP tab - drag globe to rotate.", "yellow")
        for n in self.nodes:
            st = "COMPROMISED" if n["compromised"] else ("SCANNED" if n["scanned"] else "online")
            self.term_print("  " + n["ip"] + "  " + n["city"] + "  " + n["host"] + "  [" + st + "] data:" + str(len(n["data"])), "green" if n["compromised"] else "dim")
        self.root.after(0, self._draw_globe)
        self.root.after(0, self._refresh_map)
        self.root.after(0, lambda: self.show_page("map"))

    def _c_clear(self, _args=None):
        self.term_out.after(0, lambda: (self.term_out.configure(state="normal"), self.term_out.delete("1.0", "end"), self.term_out.configure(state="disabled")))
        self.root.after(150, self._boot_sequence)

    def _c_exit(self, _args=None):
        self.term_print("Closing session...", "yellow")
        time.sleep(0.8)
        self.root.after(0, self.root.destroy)

    # ---------- long ops with failure chance ----------
    def _c_scan(self, args):
        target = args[0] if args else "192.168.1.1"
        if target == "all":
            for n in list(self.nodes):
                self._scan_one(n["ip"])
                time.sleep(0.15)
            return
        self._scan_one(target)

    def _scan_one(self, target):
        node = self._ensure_node(target)
        self.target = target
        if target not in self.scanned:
            self.scanned.append(target)
        self.term_print("[*] Starting Nmap 7.94 scan on " + target + "...", "yellow")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Resolving " + target + "... 1 host up.", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[*] Host is up (0.004s latency).", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[*] OS detection: Windows 10 22H2 / Windows Server 2019", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Scanning 1000 TCP ports + top 100 UDP...", "yellow")
        self._sleep(0.4, 0.6)
        opens = 0
        for port, svc, state in SCAN_TABLE:
            r = random.random()
            st = state
            if r < 0.12:
                st = "open" if state != "open" else "closed"
            if st == "open":
                opens += 1
                self.term_print("[+] " + str(port) + "/tcp  open   " + svc + "  (syn-ack 0.00" + str(random.randint(1, 9)) + "s)", "green")
            elif st == "filtered":
                self.term_print("[!] " + str(port) + "/tcp  filtered " + svc + "  (no-response)", "yellow")
            else:
                self.term_print("[ ] " + str(port) + "/tcp  closed " + svc, "dim")
            self._sleep(0.12, 0.25)
        self._sleep(0.3, 0.5)
        self.term_print("[*] Running smb-vuln-ms17-010, http-title, ssl-cert scripts...", "yellow")
        self._sleep(0.4, 0.6)
        self.term_print("[+] smb-vuln-ms17-010: VULNERABLE", "green")
        self.term_print("[+] http-title: Client Login Portal v2.4", "green")
        self.term_print("[+] ssl-cert: CN=client.local expires 2027-03-11", "green")
        self._sleep(0.2, 0.4)
        self.term_print("[+] Nmap done: 1 IP (" + target + ") - " + str(opens) + " open in 3.42s", "yellow")
        self.term_print("[!] Vulnerable: SMBv1 enabled, RDP exposed, MSSQL sa/blank -> try exploit", "yellow")
        self.term_print("[!] Next: brute " + target + "   exploit " + target, "cyan")
        node["scanned"] = True
        try:
            g = self.intel_geo(target)
            self.term_print("[+] geo: " + str(g.get("city")) + ", " + str(g.get("country")) + " (" + str(g.get("source")) + ")", "cyan")
            r = self.intel_rep(target)
            self.term_print("[+] reputation: " + str(r.get("score")) + "/100 (" + str(r.get("source")) + ")", "cyan")
        except Exception:
            pass
        self.root.after(0, self._draw_globe)
        self.root.after(0, self._refresh_map)
        self.status("Scanned " + target)

    def _c_exploit(self, args):
        target = args[0] if args else (self.target or "192.168.1.1")
        self.target = target
        node = self._ensure_node(target)
        self.term_print("[*] msf6 > use exploit/windows/smb/ms17_010_eternalblue", "cyan")
        self._sleep()
        self.term_print("[*] msf6 exploit > set RHOSTS " + target, "cyan")
        self._sleep(0.2, 0.35)
        self.term_print("[*] msf6 exploit > set LHOST " + rand_ip() + "  set LPORT 4444", "cyan")
        self._sleep(0.2, 0.35)
        self.term_print("[*] msf6 exploit > set PAYLOAD windows/x64/meterpreter/reverse_tcp", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Checking SMBv1... VULNERABLE (MS17-010)", "yellow")
        self._sleep(0.4, 0.6)
        self.term_print("[*] Binding to \\\\browser pipe...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Grooming kernel pool...", "green")
        self._sleep(0.4, 0.6)
        for i in (10, 25, 42, 68, 89, 100):
            self.term_print("[*] Sending exploit buffer... " + str(i) + "%", "dim")
            self._sleep(0.2, 0.35)
        if self._fail_roll(0.2):
            self.term_print("[*] Exploit failed: pipe busy, target reset connection.", "red")
            self._sleep(0.2, 0.4)
            self.term_print("[!] Retry: exploit " + target + "  or scan again for timing.", "yellow")
            self.status("Exploit failed on " + target)
            return
        self.term_print("[+] Overwrite completed - SYSTEM token hijacked", "green")
        self._sleep(0.2, 0.4)
        self.term_print("[+] SMB session opened (PIPE \\\\browser)", "green")
        self._sleep(0.2, 0.4)
        self.term_print("[*] Stage (268288 bytes) to 445...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[+] Meterpreter session 1 opened (" + rand_ip() + ":4444 -> " + target + ":445)", "yellow")
        self.sessions.append("1: " + target + ":445 SYSTEM")
        node["scanned"] = True
        node["compromised"] = True
        got = self._harvest(node, count=1)
        self._sleep(0.2, 0.3)
        self.term_print("  Session info: ARCH x64 / SYSTEM / " + node["host"], "cyan")
        self.term_print("  Harvested: " + ", ".join(got), "cyan")
        self.term_print("[!] Next: payload reverse_shell   escalate   dump", "yellow")
        self.root.after(0, self._draw_globe)
        self.root.after(0, self._refresh_map)
        self.status("Session 1 on " + target)

    def _c_hack(self, _args=None):
        # only reachable in NONI mode (gate enforced in _run_command)
        self.term_print("[*] NONI breach run... opening panels...", "yellow")
        colors = ["red", "yellow", "red", "yellow", "red", "yellow"]
        for i in range(1, 9):
            self.term_print("[*] Panel " + str(i) + "/8: " + colors[(i - 1) % len(colors)] + " channel rolling...", "dim")
            self._sleep(0.12, 0.25)
        self.term_print("[*] Dumping directory tree + credential spray...", "green")
        self._sleep(0.4, 0.6)
        for i in range(1, 5):
            self.term_print("  C:\\Windows\\System32\\file" + str(random.randint(100, 999)) + ".dll ... OK", "dim")
            self._sleep(0.1, 0.2)
        if self._fail_roll(0.15):
            self.term_print("[*] Breach blocked by EDR. Rotate payload and retry hack.", "red")
            self.status("Breach blocked")
            return
        self.term_print("[+] Client breached - Noni.Syntax", "yellow")
        self._sleep(0.3, 0.5)
        for line in NONI_ART:
            self.term_print(line, "red")
        self.term_print("NONI // CORE ONLINE", "red")
        self.status("NONI breach complete")

    def _c_restore(self, _args=None):
        if not self.hacked:
            self.term_print("[!] Nothing to restore - enter NONI first via /force OpenNoni.", "yellow")
            return
        self.term_print("[*] Restoring system... closing panels...", "yellow")
        self._sleep(0.4, 0.6)
        self.term_print("[*] Repair: tasklist clean, ipconfig renewed, services verified...", "green")
        self._sleep(0.4, 0.6)
        self.term_print("[+] System Restored", "green")
        self.hacked = False
        self.sessions = []
        self.payloads = []
        self.escalated = False
        self.backdoor = False
        try:
            self.root.after(0, self._apply_blue_theme)
        except Exception:
            pass
        for line in NYOMAN_ART:
            self.term_print(line, "cyan")
        self.term_print("NYOMAN // SYSTEM ONLINE", "green")

    def _c_payload(self, args):
        avail = ["reverse_shell", "keylogger", "ransomware", "miner", "stealer", "rootkit"]
        if not args or args[0] not in avail:
            self.term_print("Available payloads: " + ", ".join(avail), "cyan")
            self.term_print("Usage: payload reverse_shell", "cyan")
            return
        name = args[0]
        lhost = rand_ip()
        self.payloads.append(name)
        self.term_print("[*] msfvenom -p windows/x64/" + name + " LHOST=" + lhost + " LPORT=4444 -f exe -o " + name + ".exe", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Encoding with x86/shikata_ga_nai x3...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Encrypting loader with AES-256...", "green")
        self._sleep(0.3, 0.5)
        for i in (512, 1024, 1536, 2048, 2560, 3072):
            self.term_print("[*] Writing " + str(i) + "/3072 bytes...", "dim")
            self._sleep(0.12, 0.25)
        if self._fail_roll(0.15):
            self.term_print("[*] Payload blocked: AV signature hit. Re-encode and retry.", "red")
            return
        self.term_print("[+] Saved as " + name + ".exe (3072 bytes, undetected 0/72)", "green")
        self._sleep(0.2, 0.4)
        self.term_print("[*] Uploading via session 1 -> C:\\Windows\\Temp\\", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Migrating to explorer.exe...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[+] " + name + " running PID " + str(random.randint(2000, 6000)), "yellow")
        if name == "reverse_shell":
            self.term_print("[*] nc -lvnp 4444 listening...", "cyan")
            self._sleep(0.2, 0.35)
            self.term_print("[+] Reverse shell caught - C:\\Windows\\system32\\cmd.exe", "green")
        elif name == "keylogger":
            self.term_print("[+] Captured: [admin typed P@ssw0rd123]", "green")
            self.term_print("[+] Captured: [outlook: client@mail.local]", "green")
            self.term_print("[+] Log saved to loot/keystrokes.log", "green")
            self.creds.append("keylog:admin")
        elif name == "ransomware":
            self.term_print("[!] 128 files encrypted: C:\\Users\\client\\Documents\\*.docx", "yellow")
            self.term_print("[!] Ransom note: READ_TO_DECRYPT.txt - 0.5 BTC", "yellow")
        elif name == "miner":
            self.term_print("[+] XMRig started - 4.2 KH/s to pool.noni:3333", "green")
        elif name == "stealer":
            self.term_print("[+] Browsers scraped: 14 passwords, 6 cookies -> loot/stealer.zip", "green")
            self.creds.append("stealer:14")
        elif name == "rootkit":
            self.term_print("[+] Rootkit hooked NtQuerySystemInformation - hidden", "green")

    def _c_inject(self, args):
        mode = args[0] if args else ""
        if mode not in ("sql", "xss", "cmd"):
            self.term_print("Usage: inject sql | inject xss | inject cmd", "cyan")
            return
        if mode == "sql":
            self.term_print("[*] Testing ' OR 1=1 -- on /login.php?id=1...", "yellow")
            self._sleep(0.3, 0.5)
            self.term_print("[*] WAF bypass with /**/ obfuscation...", "green")
            self._sleep(0.3, 0.5)
            if self._fail_roll(0.18):
                self.term_print("[*] WAF blocked payload. Try xss or cmd vector.", "red")
                return
            self.term_print("[+] SQLi confirmed: MySQL 8.0.36 backend", "green")
            self._sleep(0.2, 0.4)
            self.term_print("[*] Databases: information_schema, client_db, shop...", "green")
            self._sleep(0.3, 0.5)
            self.term_print("[*] Tables: users, orders, credit_cards...", "green")
            self._sleep(0.3, 0.5)
            self.term_print("[*] Dumping client_db.users (128 rows)...", "yellow")
            self._sleep(0.4, 0.6)
            self.term_print("  id | user    | pass_md5", "cyan")
            self.term_print("   1 | admin   | 5f4dcc3b5aa765d61d8327deb882cf99", "cyan")
            self.term_print("   2 | client  | e99a18c428cb38d5f260853678922e03", "cyan")
            self.term_print("   3 | support | d8578edf8458ce06fbc5bb76a58c5ca4", "cyan")
            self.term_print("[+] Dumped 128 rows to loot/creds.txt", "green")
            self.creds.append("sql:128 rows")
            self.term_print("[!] Next: decrypt  or  dump", "yellow")
        elif mode == "xss":
            self.term_print("[*] Reflecting <script> on /search?q= ...", "yellow")
            self._sleep(0.3, 0.5)
            self.term_print("[*] Bypassing CSP with //noni/x.js ...", "green")
            self._sleep(0.3, 0.5)
            self.term_print("[+] XSS fired: session cookie captured", "green")
            self.term_print("[+] Keystrokes streaming to Noni panel", "green")
            self.creds.append("xss:cookie")
        else:
            self.term_print("[*] Testing ; whoami on /ping?host= ...", "yellow")
            self._sleep(0.3, 0.5)
            self.term_print("[+] Command injection: nt authority\\system", "green")
            self._sleep(0.2, 0.4)
            self.term_print("[+] Output: Client-PC  10.0.2." + str(random.randint(5, 50)), "green")

    def _c_backdoor(self, _args=None):
        self.term_print("[*] Installing persistence...", "yellow")
        self._sleep(0.3, 0.5)
        self.term_print("[*] schtasks /create ArkSvc /tr C:\\Windows\\Temp\\svc.exe /sc onlogon", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[+] Task ArkSvc created", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[*] reg add HKCU\\...\\Run /v ArkSvc /d svc.exe", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[+] Registry Run key set", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[*] sc create ArkSvc binPath= C:\\Windows\\Temp\\svc.exe start= auto", "cyan")
        self._sleep(0.3, 0.5)
        if self._fail_roll(0.12):
            self.term_print("[*] Service creation denied. Escalate first.", "red")
            return
        self.term_print("[+] Service ArkSvc installed", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[+] Backdoor verified - callback every 60s", "green")
        self.term_print("[!] C2: https://noni:443/beacon - AES channel", "yellow")
        self.backdoor = True

    def _c_dump(self, _args=None):
        self.term_print("[*] mimikatz # privilege::debug", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[+] Privilege '20' OK", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[*] mimikatz # sekurlsa::logonpasswords", "cyan")
        self._sleep(0.4, 0.6)
        self.term_print("  User Name   : Administrator", "cyan")
        self.term_print("  Domain      : CLIENT-PC", "cyan")
        self.term_print("  NTLM        : 31d6cfe0d16ae931b73c59d7e0c089c0", "cyan")
        self.term_print("  Cleartext   : P@ssw0rd123", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("  User Name   : client", "cyan")
        self.term_print("  Cleartext   : Summer2026!", "cyan")
        self._sleep(0.2, 0.4)
        self.term_print("[*] lsass.dmp parsed - 4 tickets...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[+] 2 hashes + 2 cleartext -> loot/hashes.txt", "green")
        self.creds.append("mimikatz:2")
        self.term_print("[!] Next: decrypt hashes.txt   brute rdp", "yellow")

    def _c_escalate(self, args):
        ip = args[0] if args else (self.target or "")
        node = self._find_node(ip) if ip else None
        self.term_print("[*] whoami => client\\user (Medium Integrity)...", "cyan")
        self._sleep(0.3, 0.5)
        self.term_print("[*] whoami /priv => SeShutdown disabled", "cyan")
        self._sleep(0.2, 0.4)
        self.term_print("[*] UAC bypass SilentClean + CMSTPLUA...", "yellow")
        self._sleep(0.4, 0.6)
        self.term_print("[*] Token steal from winlogon.exe PID 640...", "green")
        self._sleep(0.4, 0.6)
        if self._fail_roll(0.2):
            self.term_print("[*] UAC bypass failed: defender flagged CMSTPLUA. Retry.", "red")
            return
        self.term_print("[*] Impersonating SYSTEM token...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[+] whoami => NT AUTHORITY\\SYSTEM", "green")
        self.term_print("[+] Integrity: SYSTEM - Level 16", "green")
        self.term_print("[+] Privileges: SeDebug, SeBackup, SeImpersonate ENABLED", "green")
        self.term_print("[!] Persistent admin -> backdoor", "yellow")
        self.escalated = True
        if node:
            node["compromised"] = True
            node["root"] = True
            got = self._harvest(node, count=random.randint(2, 4))
            self.term_print("[+] Harvested from " + ip + ": " + ", ".join(got), "cyan")
            self.root.after(0, self._draw_globe)
            self.root.after(0, self._refresh_map)

    def _c_clean(self, _args=None):
        self.term_print("[*] Checking traces...", "yellow")
        self._sleep(0.2, 0.35)
        for log in ("Application", "Security", "System", "PowerShell", "Sysmon", "Firewall"):
            self.term_print("[*] Clearing " + log + " log... [CLEARED]", "green")
            self._sleep(0.15, 0.3)
        self.term_print("[*] wevtutil cl Application ... OK", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[*] del /q %TEMP%\\*.log  del Prefetch\\SVC*.pf", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[*] timestomp svc.exe - same as kernel32.dll", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[+] Tracks wiped. You were never here. Noni.Syntax", "yellow")
        self.cleaned = True

    def _c_brute(self, args):
        target = args[0] if args else (self.target or "192.168.1.1")
        self.target = target
        self.term_print("[*] Hydra starting on " + target + " rdp with rockyou-40k...", "yellow")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Loaded 40217 logins, 4 threads...", "green")
        self._sleep(0.2, 0.4)
        users = ["admin", "administrator", "client", "support"]
        for i, u in enumerate(users, 1):
            self.term_print("[*] Trying " + u + ":P@ssw0rd123... failed", "dim")
            self._sleep(0.2, 0.35)
            self.term_print("[*] Trying " + u + ":Summer2026!... failed", "dim")
            self._sleep(0.2, 0.35)
            if u == "client":
                if self._fail_roll(0.2):
                    self.term_print("[*] Rate limited by RDP. Slow down and retry brute " + target, "red")
                    return
                self.term_print("[+] [" + str(i) + "][rdp] host:" + target + " login:" + u + " password:Summer2026!", "green")
                self.creds.append("brute:" + u)
                break
        self.term_print("[*] 1 valid password found in 8.2s", "green")
        self._sleep(0.2, 0.35)
        self.term_print("[+] RDP login OK - use exploit " + target, "yellow")

    def _c_sniff(self, args):
        iface = args[0] if args else "Ethernet0"
        self.term_print("[*] Capture on " + iface + " promiscuous...", "yellow")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Filter: tcp port 80 or dns...", "cyan")
        self._sleep(0.2, 0.35)
        for i in range(1, 7):
            ip = rand_ip()
            if i % 2:
                self.term_print("[" + str(i) + "] " + ip + " -> 8.8.8.8 DNS query login.client.local", "green")
            else:
                self.term_print("[" + str(i) + "] " + ip + " POST /login user=admin pass=P@ssw0rd1" + str(i) + " 200 OK", "green")
            self._sleep(0.25, 0.4)
        self.term_print("[+] 6 packets, 2 credentials -> loot/sniff.pcap", "green")
        self.term_print("[+] HTTP auth: admin:Summer2026!", "green")
        self.creds.append("sniff:2")

    def _c_ddos(self, args):
        target = args[0] if args else (self.target or "192.168.1.1")
        self.term_print("[*] Resolving " + target + "... 1 host", "yellow")
        self._sleep(0.2, 0.35)
        self.term_print("[*] Arming botnet: 1240 nodes online...", "yellow")
        self._sleep(0.4, 0.6)
        for i in (12, 38, 67, 94):
            gbps = round(i * 0.42, 1)
            self.term_print("[*] Flooding " + target + ":80 SYN 50k pps... " + str(i) + "%  " + str(gbps) + " Gbps", "green")
            self._sleep(0.3, 0.5)
        if self._fail_roll(0.15):
            self.term_print("[*] Flood absorbed by edge cache. Retarget or retry.", "red")
            return
        self.term_print("[+] Target latency 4200ms - loss 87%", "yellow")
        self.term_print("[+] 52.4 Gbps sustained", "yellow")

    def _c_phish(self, args):
        mail = args[0] if args else "client@mail.local"
        self.term_print("[*] Cloning https://login.client.local -> noni-phish...", "yellow")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Sending mail to " + mail + " via smtp-relay...", "green")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Subject: Password expires in 24h - verify now", "cyan")
        self._sleep(0.4, 0.6)
        if self._fail_roll(0.18):
            self.term_print("[*] Mail quarantined by spam filter. Try another address.", "red")
            return
        self.term_print("[+] Click from " + mail + " - IP " + rand_ip(), "green")
        self._sleep(0.3, 0.5)
        self.term_print("[+] Credentials: client / Summer2026!", "green")
        self.term_print("[+] Session cookie + MFA token replayed", "green")
        self.creds.append("phish:" + mail)

    def _c_decrypt(self, args):
        f = args[0] if args else "loot/hashes.txt"
        self.term_print("[*] Loading " + f + " - 2 NTLM, 1 MD5...", "yellow")
        self._sleep(0.3, 0.5)
        self.term_print("[*] Wordlist rockyou + rules best64...", "cyan")
        self._sleep(0.2, 0.4)
        for p in ("123456", "password", "Summer2026!", "P@ssw0rd123"):
            tag = "CRACKED" if p in ("Summer2026!", "P@ssw0rd123") else "miss"
            self.term_print("[*] Trying " + p + "... " + tag, "green" if tag == "CRACKED" else "dim")
            self._sleep(0.25, 0.4)
        self.term_print("[+] 2/3 cracked in 4.1s", "green")
        self.term_print("  Summer2026! -> e99a18c428cb38d5f260853678922e03", "cyan")
        self.term_print("  P@ssw0rd123 -> 5f4dcc3b5aa765d61d8327deb882cf99", "cyan")
        self.term_print("[+] Saved to loot/cracked.txt", "green")
        self.creds.append("cracked:2")

    def _c_reveal(self, _args=None):
        self.term_print("SESSION STATUS:", "red" if self.hacked else "yellow")
        self.term_print("--------------------------------------------", "dim")
        self.term_print("Target    : " + (self.target or "none - scan first"), "cyan")
        sc = ", ".join(self.scanned) if self.scanned else "none"
        self.term_print("Scanned   : " + sc, "cyan")
        se = ", ".join(self.sessions) if self.sessions else "none - exploit"
        self.term_print("Sessions  : " + se, "cyan")
        pl = ", ".join(self.payloads) if self.payloads else "none"
        self.term_print("Payloads  : " + pl, "cyan")
        cr = ", ".join(self.creds) if self.creds else "none - dump / brute / phish"
        self.term_print("Creds     : " + cr, "cyan")
        self.term_print("Escalated : " + ("YES SYSTEM" if self.escalated else "no - escalate"), "cyan")
        self.term_print("Backdoor  : " + ("INSTALLED" if self.backdoor else "no - backdoor"), "cyan")
        self.term_print("Cleaned   : " + ("YES" if self.cleaned else "no - clean"), "cyan")
        tr = "ACTIVE" if self._tracing() else "none"
        self.term_print("Heat      : " + str(int(self.heat)) + "/100  Trace: " + tr, "cyan")
        self.term_print("--------------------------------------------", "dim")
        hist = self.history[-12:]
        self.term_print("History (" + str(len(self.history)) + "): " + (", ".join(hist) if hist else "empty"), "cyan")

    def _c_vault(self, _args=None):
        self.term_print("  .--.  NONI VAULT  .--.", "yellow")
        self.term_print("  Target  : " + (self.target or "none"), "cyan")
        self.term_print("  Sessions: " + (", ".join(self.sessions) if self.sessions else "none"), "cyan")
        self.term_print("  Payloads: " + (", ".join(self.payloads) if self.payloads else "none"), "cyan")
        self.term_print("  Loot creds (" + str(len(self.creds)) + "):", "cyan")
        if self.creds:
            for c in self.creds[-8:]:
                self.term_print("    - " + c, "green")
        else:
            self.term_print("    - empty - dump / brute / phish first", "dim")
        self.term_print("  Files   : loot/hashes.txt  loot/creds.txt  loot/sniff.pcap", "cyan")
        self.term_print("[+] Vault sealed.", "green")

    def _c_harvest(self, args):
        if not args:
            self.term_print("Usage: harvest <ip>", "red")
            return
        n = self._find_node(args[0])
        if not n or not n["data"]:
            self.term_print("No data on " + args[0] + " yet. Run exploit first.", "red")
            return
        self.term_print("Harvested from " + args[0] + " (" + str(len(n["data"])) + " files):", "yellow")
        for d in n["data"]:
            self.term_print("  - " + d, "green")

    def _c_matrix(self, _args=None):
        self.term_print("[*] Matrix rain 8s...", "yellow")
        glyphs = "01$#@%&*<>/\\|+="
        start = time.time()
        while time.time() - start < 8:
            line = "".join(random.choice(glyphs) for _ in range(70))
            self.term_print(line, "dim")
            time.sleep(0.08)
        self.term_print("[+] Wake up.", "green")

    def _c_timebomb(self, args):
        secs = 10
        if args and args[0].isdigit():
            secs = max(3, min(15, int(args[0])))
        self.term_print("TIMEBOMB " + str(secs) + "s", "red")
        for i in range(secs, 0, -1):
            self.term_print(str(i) + "...", "red")
            time.sleep(0.5)
        self.term_print("BOOM - defused at 0.00s.", "yellow")

    def _c_blackout(self, _args=None):
        self.term_print("[*] Power cut in 3...", "yellow")
        time.sleep(1)
        self.term_print("NO SIGNAL - NONI GRID OFFLINE", "red")
        time.sleep(2)
        self.term_print("[+] Power restored.", "green")

    def _c_meltdown(self, _args=None):
        self.term_print("[*] Overheating core...", "yellow")
        time.sleep(0.5)
        self.term_print(":(", "cyan")
        self.term_print("Your PC ran into a problem. NONI_KERNEL_FAULT", "cyan")
        for i in (10, 35, 60, 85, 100):
            self.term_print("Collecting info... " + str(i) + "%", "dim")
            time.sleep(0.4)
        self.term_print("[+] Just kidding - no reboot.", "green")

    def _c_fireworks(self, args):
        secs = 8
        if args and args[0].isdigit():
            secs = max(3, min(15, int(args[0])))
        self.term_print("[*] Fireworks " + str(secs) + "s...", "yellow")
        start = time.time()
        while time.time() - start < secs:
            x = random.randint(0, 50)
            self.term_print(" " * x + "*** NYOMAN ***", "cyan")
            time.sleep(0.35)
        self.term_print("[+] Show over.", "green")

    def _c_eas(self, args):
        if not args or args[0] in ("list", "help"):
            self.term_print("EAS CHANNELS: 1 missile  2 tornado  3 tsunami  4 quake  5 biohazard", "red")
            self.term_print("Usage: eas 1", "cyan")
            return
        titles = {"1": "BALLISTIC MISSILE THREAT INBOUND", "2": "TORNADO WARNING",
                  "3": "TSUNAMI WARNING", "4": "7.8 EARTHQUAKE", "5": "BIOHAZARD LOCKDOWN"}
        t = titles.get(args[0], "EMERGENCY ALERT")
        self.term_print("=" * 40, "red")
        self.term_print("EMERGENCY ALERT SYSTEM", "red")
        self.term_print(t, "yellow")
        self.term_print("Seek shelter. This is not a drill.", "cyan")
        self.term_print("=" * 40, "red")

    def _c_fakevirus(self, _args=None):
        self.term_print("WARNING: Threat detected - Trojan:Win32/Noni.Syntax", "red")
        chars = "#$%&@!?/\\|<>*+=01"
        start = time.time()
        n = 0
        while time.time() - start < 6:
            n += 1
            noise = "".join(random.choice(chars) for _ in range(50))
            self.term_print(noise, "dim")
            if n % 4 == 0:
                self.term_print("[Defender] Scanning file" + str(n) + ".dll ... THREAT", "red")
            time.sleep(0.12)
        self.term_print("[+] Scan complete. System clean.", "green")

    # ---------- globe map ----------
    def _build_map(self, parent):
        tk.Label(parent, text="GLOBAL NETWORK - drag globe to rotate, scroll list below", fg=CYAN, bg=BG, font=FONT_BIG).pack(anchor="w", pady=4)
        self.globe = tk.Canvas(parent, height=260, bg="#020617", highlightthickness=0)
        self.globe.pack(fill="x", pady=(0, 6))
        self.globe.bind("<ButtonPress-1>", self._globe_press)
        self.globe.bind("<B1-Motion>", self._globe_drag)
        self.globe.bind("<ButtonRelease-1>", self._globe_click)
        outer = tk.Frame(parent, bg=BG)
        outer.pack(fill="both", expand=True)
        self.map_canvas = tk.Canvas(outer, bg="#020617", highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=self.map_canvas.yview)
        self.map_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.map_canvas.pack(side="left", fill="both", expand=True)
        self.map_inner = tk.Frame(self.map_canvas, bg="#020617")
        self.map_win = self.map_canvas.create_window((0, 0), window=self.map_inner, anchor="nw")
        self.map_inner.bind("<Configure>", lambda _e: self.map_canvas.configure(scrollregion=self.map_canvas.bbox("all")))
        self.globe.bind("<Configure>", lambda _e: self._draw_globe())
        self.map_canvas.bind("<Configure>", lambda e: self.map_canvas.itemconfig(self.map_win, width=e.width))

    def _project(self, lat, lon, cx, cy, r):
        lo = lon + self._pan_lon
        while lo > 180:
            lo -= 360
        while lo < -180:
            lo += 360
        la = max(-75, min(75, lat + self._pan_lat))
        x = cx + (lo / 180.0) * r * 0.92
        y = cy - (la / 75.0) * r * 0.85
        # hide far side
        visible = abs(lo) < 95
        return x, y, visible

    def _draw_globe(self):
        try:
            c = self.globe
            W = c.winfo_width() or 800
            H = 260
            c.delete("all")
            cx, cy, r = W // 2, H // 2, 105
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#1e3a8a", width=2)
            for k in range(1, 4):
                rr = r * k / 4
                c.create_oval(cx - rr, cy - rr * 0.9, cx + rr, cy + rr * 0.9, outline="#132c5e", width=1)
            for lon in range(-150, 151, 30):
                x0, _, _ = self._project(0, lon, cx, cy, r)
                c.create_line(x0, cy - r, x0, cy + r, fill="#132c5e")
            c.create_line(cx - r, cy, cx + r, cy, fill="#1d4ed8")
            # graticule labels
            for n in self.nodes:
                x, y, vis = self._project(n["lat"], n["lon"], cx, cy, r)
                if n["compromised"]:
                    col = GREEN
                elif n["scanned"]:
                    col = YELLOW
                else:
                    col = DIM
                if vis:
                    c.create_oval(x - 5, y - 5, x + 5, y + 5, fill=col, outline="")
                    c.create_text(x, y - 11, text=n["ip"], fill=col, font=("Consolas", 7))
                else:
                    # edge tick for far-side nodes
                    ex = cx + (90 if ((n["lon"] + self._pan_lon) % 360) < 180 else -90) * 0 + (r + 8) * (1 if ((n["lon"] + self._pan_lon + 540) % 360 - 180) > 0 else -1)
                    c.create_text(min(max(ex, 20), W - 20), y, text="· " + n["city"], fill="#334155", font=("Consolas", 7))
            c.create_text(10, 12, anchor="w", text="drag to rotate globe", fill=DIM, font=("Consolas", 8))
        except Exception:
            pass

    def _globe_press(self, e):
        self._drag = (e.x, self._pan_lon, self._pan_lat)

    def _globe_drag(self, e):
        if self._drag:
            dx = e.x - self._drag[0]
            self._pan_lon = (self._drag[1] + dx * 0.4) % 360
            if self._pan_lon > 180:
                self._pan_lon -= 360
            self._draw_globe()

    def _globe_click(self, e):
        # click a node -> quick scan prompt in terminal
        try:
            c = self.globe
            W = c.winfo_width() or 800
            cx, cy, r = W // 2, 130, 105
            best, bd = None, 16
            for n in self.nodes:
                x, y, vis = self._project(n["lat"], n["lon"], cx, cy, r)
                if not vis:
                    continue
                d = math.hypot(x - e.x, y - e.y)
                if d < bd:
                    bd, best = d, n
            # only treat as click if barely moved
            if self._drag and abs(e.x - self._drag[0]) > 6:
                self._drag = None
                return
            self._drag = None
            if best:
                self.term_in.delete(0, "end")
                self.term_in.insert(0, "exploit " + best["ip"])
                self.show_page("terminal")
                self.term_in.focus_set()
                self._update_suggest()
                self.status("Target selected: " + best["ip"])
        except Exception:
            pass

    def _refresh_map(self):
        try:
            for w in self.map_inner.winfo_children():
                w.destroy()
            for n in self.nodes:
                if n["compromised"]:
                    dot, scol, stxt = "●", GREEN, "COMPROMISED" + ("+ROOT" if n["root"] else "")
                elif n["scanned"]:
                    dot, scol, stxt = "●", YELLOW, "SCANNED"
                else:
                    dot, scol, stxt = "●", DIM, "ONLINE"
                card = tk.Frame(self.map_inner, bg=PANEL2, padx=10, pady=8)
                card.pack(fill="x", padx=8, pady=4)
                top = tk.Frame(card, bg=PANEL2)
                top.pack(fill="x")
                tk.Label(top, text=dot + "  " + n["ip"] + "  " + n["city"], fg=scol, bg=PANEL2, font=FONT_BIG).pack(side="left")
                tk.Label(top, text=stxt, fg=scol, bg=PANEL2, font=FONT_SMALL).pack(side="right")
                tk.Label(card, text=n["host"] + "  |  " + n["os"] + "  |  harvested: " + str(len(n["data"])), fg=GRAY, bg=PANEL2, font=FONT_SMALL, anchor="w").pack(fill="x")
                if n["data"]:
                    tk.Label(card, text="  " + ", ".join(n["data"][-3:]), fg=DIM, bg=PANEL2, font=FONT_SMALL, anchor="w", wraplength=700, justify="left").pack(fill="x")
                btns = tk.Frame(card, bg=PANEL2)
                btns.pack(fill="x", pady=(4, 0))
                for label, cmd in (("SCAN", "scan " + n["ip"]), ("EXPLOIT", "exploit " + n["ip"]), ("DUMP", "dump")):
                    b = tk.Button(btns, text=label, bg="#12315e", fg="#dbeafe", font=("Consolas", 8, "bold"), relief="flat", padx=8, pady=2,
                                  command=lambda c=cmd: self._quick_cmd(c))
                    b.pack(side="left", padx=(0, 6))
        except Exception:
            pass

    def _quick_cmd(self, cmd):
        self.show_page("terminal")
        self._remember(cmd)
        self.term_print(self._prompt() + " " + cmd, "gray")
        threading.Thread(target=self._run_command, args=(cmd,), daemon=True).start()

    # ---------- scanner / attack / logs ----------
    def _build_scanner(self, parent):
        tk.Label(parent, text="NETWORK SCANNER - Nmap 7.94", fg=CYAN, bg=BG, font=FONT_BIG).pack(anchor="w", pady=4)
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=4)
        tk.Label(row, text="Target:", fg=GRAY, bg=BG, font=FONT).pack(side="left")
        self.scan_target = tk.Entry(row, bg=PANEL2, fg=GREEN, font=FONT, insertbackground=GREEN, relief="flat")
        self.scan_target.insert(0, "scan all")
        self.scan_target.pack(side="left", padx=8, ipady=4)
        ttk.Button(row, text="START SCAN", style="Accent.TButton", command=self._gui_scan).pack(side="left")
        self.scan_bar = ttk.Progressbar(parent, style="Green.Horizontal.TProgressbar", mode="determinate", maximum=100)
        self.scan_bar.pack(fill="x", pady=6)
        self.scan_out = self._make_output(parent)

    def _gui_scan(self):
        raw = self.scan_target.get().strip() or "all"
        tgt = "all" if raw.lower() in ("all", "scan all") else raw
        self._append(self.scan_out, "[*] Nmap 7.94 scan on " + tgt + "...")
        def _work():
            targets = list(self.nodes) if tgt == "all" else [self._ensure_node(tgt)]
            total = max(1, len(targets) * len(SCAN_TABLE))
            for node in targets:
                self.root.after(0, self._append, self.scan_out, "-- " + node["ip"] + " (" + node["host"] + ", " + node["city"] + ") --")
                opens = 0
                for p, svc, st in SCAN_TABLE:
                    time.sleep(random.uniform(0.08, 0.2))
                    if random.random() < 0.12:
                        st = "open" if st != "open" else "closed"
                    if st == "open":
                        opens += 1
                        node["scanned"] = True
                    self.root.after(0, self.scan_bar.step, 100 / total)
                    self.root.after(0, self._append, self.scan_out, str(p) + "/tcp " + st + " " + svc)
                self.root.after(0, self._append, self.scan_out, "Done: " + str(opens) + " open on " + node["ip"])
            self.root.after(0, self._append, self.scan_out, "Nmap done.")
            self.root.after(0, self._draw_globe)
            self.root.after(0, self._refresh_map)
            self.root.after(0, lambda: self.status("Scanner done"))
        threading.Thread(target=_work, daemon=True).start()

    def _build_attack(self, parent):
        tk.Label(parent, text="ATTACK MODULE", fg=RED, bg=BG, font=FONT_BIG).pack(anchor="w", pady=4)
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=4)
        tk.Label(row, text="Target:", fg=GRAY, bg=BG, font=FONT).pack(side="left")
        self.attack_target = tk.Entry(row, bg=PANEL2, fg=GREEN, font=FONT, insertbackground=GREEN, relief="flat", width=22)
        self.attack_target.insert(0, "10.0.0.42")
        self.attack_target.pack(side="left", padx=8, ipady=4)
        self.attack_method = tk.StringVar(value="Exploit")
        tk.OptionMenu(row, self.attack_method, "Exploit", "Payload", "Brute", "DDoS", "Inject", "Phish", "Escalate").pack(side="left")
        ttk.Button(row, text="LAUNCH", style="Accent.TButton", command=self._gui_attack).pack(side="left", padx=8)
        self.attack_bar = ttk.Progressbar(parent, style="Green.Horizontal.TProgressbar", mode="determinate", maximum=100)
        self.attack_bar.pack(fill="x", pady=6)
        self.attack_out = self._make_output(parent)

    def _gui_attack(self):
        t = self.attack_target.get().strip() or rand_ip()
        m = self.attack_method.get()
        self._append(self.attack_out, "[*] Launching " + m + " on " + t + "...")
        def _work():
            node = self._ensure_node(t)
            steps = ["Resolving " + t, "Binding pipe", "Grooming pool", "Sending buffer", "Hijacking token", "Opening session"]
            for s in steps:
                time.sleep(random.uniform(0.2, 0.4))
                self.root.after(0, self.attack_bar.step, 100 / len(steps))
                self.root.after(0, self._append, self.attack_out, "  " + s)
            if random.random() < 0.18:
                self.root.after(0, self._append, self.attack_out, "  FAILED: target reset. Retry.")
            else:
                node["compromised"] = True
                node["scanned"] = True
                got = self._harvest(node, count=random.randint(1, 3))
                self.root.after(0, self._append, self.attack_out, "  Session opened: +" + ", ".join(got))
            self.root.after(0, self._append, self.attack_out, "Operation complete.")
            self.root.after(0, self._draw_globe)
            self.root.after(0, self._refresh_map)
        threading.Thread(target=_work, daemon=True).start()

    def _build_logs(self, parent):
        tk.Label(parent, text="SYSTEM LOGS", fg=CYAN, bg=BG, font=FONT_BIG).pack(anchor="w", pady=4)
        btn_row = tk.Frame(parent, bg=BG)
        btn_row.pack(fill="x", pady=4)
        ttk.Button(btn_row, text="START FEED", style="Accent.TButton", command=self._logs_start).pack(side="left")
        ttk.Button(btn_row, text="STOP", style="Accent.TButton", command=self._logs_stop).pack(side="left", padx=6)
        self.logs_out = self._make_output(parent)

    def _logs_start(self):
        if self.log_streaming:
            return
        self.log_streaming = True
        def _feed():
            n = 0
            while self.log_streaming:
                n += 1
                t = random.choice(LOG_TEMPLATES).format(ip=rand_ip(), port=random.randint(1024, 65535), n=n)
                ts = datetime.datetime.now().strftime("%H:%M:%S")
                self.root.after(0, self._append, self.logs_out, "[" + ts + "] " + t)
                time.sleep(1.2)
        threading.Thread(target=_feed, daemon=True).start()

    def _logs_stop(self):
        self.log_streaming = False

    # ---------- intel / APIs (cached, offline fallback) ----------
    API_DIR = "."
    def _api_paths(self):
        # frozen exe: store next to the exe (persistent). __file__ under
        # --onefile points into a temp _MEI dir that is wiped every run.
        try:
            if getattr(sys, "frozen", False):
                base = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "nyoman_api.json")
                return base
        except Exception:
            pass
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nyoman_api.json")
        return base

    def _api_legacy_paths(self):
        out = []
        try:
            here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nyoman_api.json")
            if here != self._api_paths():
                out.append(here)
        except Exception:
            pass
        try:
            out.append(os.path.join(os.getcwd(), "nyoman_api.json"))
        except Exception:
            pass
        return out

    def _load_api_state(self):
        try:
            for k in list(self.api_keys):
                v = os.environ.get("NYOMAN_" + k.upper(), "")
                if v:
                    self.api_keys[k] = v
            if os.environ.get("NYOMAN_API_URL"):
                self.api_url = os.environ["NYOMAN_API_URL"]
            if os.environ.get("NYOMAN_API_MODEL"):
                self.api_model = os.environ["NYOMAN_API_MODEL"]
        except Exception:
            pass
        try:
            tried = [self._api_paths()] + self._api_legacy_paths()
            seen = set()
            for fp in tried:
                if fp in seen:
                    continue
                seen.add(fp)
                if os.path.exists(fp):
                    d = json.loads(open(fp, encoding="utf-8").read())
                    for k in self.api_keys:
                        if d.get(k):
                            self.api_keys[k] = d[k]
                    if d.get("api_url"):
                        self.api_url = d["api_url"]
                    if d.get("api_model"):
                        self.api_model = d["api_model"]
                    if "muted" in d:
                        self.muted = bool(d["muted"])
                    if d.get("cache"):
                        self.api_cache = d.get("cache", {})
                    break
        except Exception:
            pass

    def _save_api_state(self):
        try:
            fp = self._api_paths()
            open(fp, "w", encoding="utf-8").write(json.dumps(
                {"abuseipdb": self.api_keys.get("abuseipdb", ""),
                 "shodan": self.api_keys.get("shodan", ""),
                 "openai": self.api_keys.get("openai", ""),
                 "api_url": getattr(self, "api_url", "https://api.openai.com/v1"),
                 "api_model": getattr(self, "api_model", "gpt-4o-mini"),
                 "muted": bool(getattr(self, "muted", False)),
                 "cache": dict(list(self.api_cache.items())[-80:])}, indent=2))
        except Exception:
            pass

    def _http_json(self, url, headers=None, timeout=6):
        req = urllib.request.Request(url, headers=headers or {"User-Agent": "NyomanOS/2.1"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))

    def intel_geo(self, ip):
        key = "geo:" + ip
        if key in self.api_cache:
            d = dict(self.api_cache[key])
            d["cached"] = True
            return d
        try:
            if ip.startswith("192.168.") or ip.startswith("10."):
                raise ValueError("private-range")
            d = self._http_json("http://ip-api.com/json/" + urllib.parse.quote(ip) + "?fields=status,country,city,lat,lon,isp,query")
            if d.get("status") == "success":
                out = {"ip": ip, "country": d.get("country", "?"), "city": d.get("city", "?"),
                       "lat": d.get("lat"), "lon": d.get("lon"), "isp": d.get("isp", "?"),
                       "source": "ip-api.com", "cached": False}
                self.api_cache[key] = out
                self._save_api_state()
                return out
            raise ValueError("geo-fail")
        except Exception:
            n = self._find_node(ip)
            if n:
                out = {"ip": ip, "country": "mesh", "city": n.get("city", "?"),
                       "lat": n.get("lat"), "lon": n.get("lon"), "isp": "nyoman-mesh",
                       "source": "local mesh DB", "cached": False}
            else:
                out = {"ip": ip, "country": "unknown", "city": "unknown",
                       "lat": None, "lon": None, "isp": "unknown",
                       "source": "local mesh DB", "cached": False}
            return out

    def intel_rep(self, ip):
        key = "rep:" + ip
        if key in self.api_cache:
            d = dict(self.api_cache[key])
            d["cached"] = True
            return d
        try:
            akey = self.api_keys.get("abuseipdb", "")
            if not akey:
                raise ValueError("no-key")
            d = self._http_json(
                "https://api.abuseipdb.com/api/v2/check?ipAddress=" + urllib.parse.quote(ip) + "&maxAgeInDays=90",
                headers={"Key": akey, "Accept": "application/json"}, timeout=7)
            dd = d.get("data", {})
            out = {"ip": ip, "score": dd.get("abuseConfidenceScore", 0),
                   "reports": dd.get("totalReports", 0),
                   "country": dd.get("countryCode", "?"),
                   "source": "AbuseIPDB", "cached": False}
            self.api_cache[key] = out
            self._save_api_state()
            return out
        except Exception:
            h = abs(hash(ip)) % 100
            n = self._find_node(ip)
            boost = 40 if (n and n.get("compromised")) else 0
            out = {"ip": ip, "score": min(100, (h // 3) + boost),
                   "reports": (h % 9) + (3 if boost else 0),
                   "country": "mesh", "source": "local heuristic (no API key)",
                   "cached": False}
            return out

    def intel_host(self, ip):
        key = "host:" + ip
        if key in self.api_cache:
            d = dict(self.api_cache[key])
            d["cached"] = True
            return d
        try:
            skey = self.api_keys.get("shodan", "")
            if not skey:
                raise ValueError("no-key")
            d = self._http_json("https://api.shodan.io/shodan/host/" + urllib.parse.quote(ip) + "?key=" + urllib.parse.quote(skey), timeout=7)
            ports = [str(x.get("port")) for x in d.get("data", [])[:8]]
            out = {"ip": ip, "ports": ports or ["80"],
                   "org": d.get("org", "?"), "os": d.get("os", "?"),
                   "source": "Shodan", "cached": False}
            self.api_cache[key] = out
            self._save_api_state()
            return out
        except Exception:
            n = self._find_node(ip)
            out = {"ip": ip, "ports": ["22", "80", "443"] if not n else [],
                   "org": "nyoman-mesh", "os": (n or {}).get("os", "?"),
                   "source": "local mesh DB (no API key)", "cached": False}
            return out

    AI_SYSTEM = ("You are the onboard assistant inside NyomanOS, a simulated "
        "red-team console. Commands: scan [ip|all], exploit [ip], payload <name>, "
        "brute, sniff, inject <sql|xss|cmd>, phish, backdoor, dump, decrypt, "
        "escalate, ddos, clean, reveal, vault, map, harvest, geo/rep/shodan <ip>. "
        "Dangerous commands (hack exploit payload brute inject phish backdoor dump "
        "escalate ddos) are locked until the user runs /force OpenNoni with password "
        "Noni, which turns the core red (NONI mode). Workflow: scan all -> map -> "
        "exploit <ip> -> dump -> escalate -> backdoor -> clean. Keep answers short, "
        "plain text, no markdown, max 6 lines, and give exact commands to type.")

    def intel_ai(self, question, remember=True):
        try:
            okey = self.api_keys.get("openai", "")
            base = (getattr(self, "api_url", "") or "https://api.openai.com/v1").rstrip("/")
            model = getattr(self, "api_model", "") or "gpt-4o-mini"
            if not okey and "localhost" not in base and "127.0.0.1" not in base:
                raise ValueError("no-key")
            import urllib.request as _u
            hist = getattr(self, "ai_history", [])[-20:]
            msgs = [{"role": "system", "content": self.AI_SYSTEM}] + hist + [
                {"role": "user", "content": question[:1500]}]
            body = json.dumps({"model": model, "messages": msgs,
                               "max_tokens": 500}).encode()
            headers = {"Content-Type": "application/json"}
            if okey:
                headers["Authorization"] = "Bearer " + okey
            req = _u.Request(base + "/chat/completions", data=body, headers=headers)
            with _u.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
                ans = d["choices"][0]["message"]["content"].strip()
                if remember:
                    try:
                        self.ai_history = (hist + [{"role": "user", "content": question[:1500]},
                                                  {"role": "assistant", "content": ans}])[-20:]
                    except Exception:
                        pass
                label = base.replace("https://", "").replace("http://", "")
                return {"answer": ans, "source": label + " / " + model, "cached": False}
        except Exception:
            q = question.lower()
            if "scan" in q:
                a = "Run: scan all, then scan <ip>. Open ports 445/3389 + SMBv1 = try exploit <ip>."
            elif "exploit" in q:
                a = "Flow: scan -> exploit <ip> -> dump -> escalate -> backdoor -> clean. Watch fail rate; retry on reset."
            elif "noni" in q:
                a = "NONI gate: type /force OpenNoni, password is Noni. Dangerous commands stay locked until the core turns red."
            elif "payload" in q:
                a = "Try: payload reverse_shell after a session. Keylogger/stealer drop creds into vault."
            else:
                a = "Try: help, map, scan all, geo <ip>, rep <ip>, reveal. Set keys in INTEL tab for live lookups."
            return {"answer": a + "  [local guide - no API key]", "source": "local", "cached": False}

    def _build_intel(self, parent):
        T = self.T
        tk.Label(parent, text="INTEL // APIs with offline fallback", fg=T["accent2"],
                 bg=T["bg"], font=FONT_BIG).pack(anchor="w", pady=4)
        grid = tk.Frame(parent, bg=T["bg"])
        grid.pack(fill="x", pady=4)
        self.api_entries = {}
        for i, (k, label) in enumerate([("abuseipdb", "AbuseIPDB key:"), ("shodan", "Shodan key:"),
                                        ("openai", "LLM key (or ollama):")]):
            tk.Label(grid, text=label, fg=GRAY, bg=T["bg"], font=FONT).grid(row=i, column=0, sticky="w", padx=(0, 6), pady=2)
            e = tk.Entry(grid, bg=T["panel2"], fg=T["text"], font=FONT, relief="flat", width=34, show="•")
            e.grid(row=i, column=1, sticky="w", ipady=4, pady=2)
            if self.api_keys.get(k):
                e.insert(0, self.api_keys[k])
            self.api_entries[k] = e
        tk.Label(grid, text="LLM endpoint:", fg=GRAY, bg=T["bg"], font=FONT).grid(row=3, column=0, sticky="w", padx=(0, 6), pady=2)
        self.api_url_entry = tk.Entry(grid, bg=T["panel2"], fg=T["text"], font=FONT, relief="flat", width=34)
        self.api_url_entry.grid(row=3, column=1, sticky="w", ipady=4, pady=2)
        self.api_url_entry.insert(0, getattr(self, "api_url", "https://api.openai.com/v1"))
        tk.Label(grid, text="LLM model:", fg=GRAY, bg=T["bg"], font=FONT).grid(row=4, column=0, sticky="w", padx=(0, 6), pady=2)
        self.api_model_entry = tk.Entry(grid, bg=T["panel2"], fg=T["text"], font=FONT, relief="flat", width=34)
        self.api_model_entry.grid(row=4, column=1, sticky="w", ipady=4, pady=2)
        self.api_model_entry.insert(0, getattr(self, "api_model", "gpt-4o-mini"))
        ttk.Button(grid, text="SAVE KEYS", style="Accent.TButton",
                   command=self._save_keys_from_ui).grid(row=0, column=2, rowspan=5, padx=10)
        row = tk.Frame(parent, bg=T["bg"])
        row.pack(fill="x", pady=4)
        tk.Label(row, text="Target:", fg=GRAY, bg=T["bg"], font=FONT).pack(side="left")
        self.intel_target = tk.Entry(row, bg=T["panel2"], fg=T["accent"], font=FONT,
                                     insertbackground=T["accent"], relief="flat", width=24)
        self.intel_target.insert(0, "192.168.1.1")
        self.intel_target.pack(side="left", padx=8, ipady=4)
        for label, fn in (("GEO", self._gui_geo), ("REPUTATION", self._gui_rep),
                          ("HOST", self._gui_host)):
            ttk.Button(row, text=label, style="Accent.TButton", command=fn).pack(side="left", padx=3)
        self.intel_out = self._make_output(parent)
        self._append(self.intel_out, "Intel ready. Keys optional - everything falls back to local mesh DB.")
        self._append(self.intel_out, "Terminal: geo <ip> | rep <ip> | shodan <ip> | ai <question>")
        self._append(self.intel_out, "Keys: apikey <name> <key> | apiurl <url> | aimodel <name>  (Ollama: http://localhost:11434/v1 + llama3.1)")

    def _save_keys_from_ui(self):
        for k, e in self.api_entries.items():
            self.api_keys[k] = e.get().strip()
        try:
            self.api_url = self.api_url_entry.get().strip() or "https://api.openai.com/v1"
            self.api_model = self.api_model_entry.get().strip() or "gpt-4o-mini"
        except Exception:
            pass
        self._save_api_state()
        self._append(self.intel_out, "Keys + endpoint saved to nyoman_api.json (local only).")
        self.status("API keys saved")

    def _intel_target(self):
        try:
            v = self.intel_target.get().strip()
        except Exception:
            v = ""
        return v or "192.168.1.1"

    def _gui_geo(self):
        ip = self._intel_target()
        self._append(self.intel_out, "[*] geo " + ip + " ...")
        threading.Thread(target=self._geo_worker, args=(ip, self.intel_out), daemon=True).start()

    def _gui_rep(self):
        ip = self._intel_target()
        self._append(self.intel_out, "[*] reputation " + ip + " ...")
        threading.Thread(target=self._rep_worker, args=(ip, self.intel_out), daemon=True).start()

    def _gui_host(self):
        ip = self._intel_target()
        self._append(self.intel_out, "[*] host " + ip + " ...")
        threading.Thread(target=self._host_worker, args=(ip, self.intel_out), daemon=True).start()

    def _geo_worker(self, ip, widget):
        d = self.intel_geo(ip)
        tag = " [cached]" if d.get("cached") else ""
        self.root.after(0, self._append, widget,
                        "[+] " + ip + " -> " + str(d.get("city")) + ", " + str(d.get("country")) + " (" + str(d.get("source")) + ")" + tag)
        if d.get("lat") is not None:
            self.root.after(0, self._append, widget,
                            "    lat " + str(d.get("lat")) + " lon " + str(d.get("lon")) + " isp " + str(d.get("isp")))

    def _rep_worker(self, ip, widget):
        d = self.intel_rep(ip)
        tag = " [cached]" if d.get("cached") else ""
        self.root.after(0, self._append, widget,
                        "[+] " + ip + " score " + str(d.get("score")) + "/100 reports " + str(d.get("reports")) + " (" + str(d.get("source")) + ")" + tag)

    def _host_worker(self, ip, widget):
        d = self.intel_host(ip)
        tag = " [cached]" if d.get("cached") else ""
        self.root.after(0, self._append, widget,
                        "[+] " + ip + " org " + str(d.get("org")) + " os " + str(d.get("os")) + " ports " + ",".join(d.get("ports", [])) + tag + " (" + str(d.get("source")) + ")")

    def _c_geo(self, args):
        ip = args[0] if args else (self.target or "192.168.1.1")
        self.term_print("[*] geo " + ip + " ...", "yellow")
        threading.Thread(target=self._geo_term_worker, args=(ip,), daemon=True).start()

    def _geo_term_worker(self, ip):
        d = self.intel_geo(ip)
        tag = " [cached]" if d.get("cached") else ""
        self.term_print("[+] " + ip + " -> " + str(d.get("city")) + ", " + str(d.get("country")) + " via " + str(d.get("source")) + tag, "green")
        if d.get("lat") is not None:
            self.term_print("    isp " + str(d.get("isp")), "cyan")
        n = self._find_node(ip)
        if n and d.get("city") and d.get("city") not in ("unknown",):
            pass

    def _c_rep(self, args):
        ip = args[0] if args else (self.target or "192.168.1.1")
        self.term_print("[*] reputation " + ip + " ...", "yellow")
        threading.Thread(target=self._rep_term_worker, args=(ip,), daemon=True).start()

    def _rep_term_worker(self, ip):
        d = self.intel_rep(ip)
        tag = " [cached]" if d.get("cached") else ""
        self.term_print("[+] " + ip + " abuse " + str(d.get("score")) + "/100, " + str(d.get("reports")) + " reports (" + str(d.get("source")) + ")" + tag, "green")

    def _c_shodan(self, args):
        ip = args[0] if args else (self.target or "192.168.1.1")
        self.term_print("[*] host " + ip + " ...", "yellow")
        threading.Thread(target=self._host_term_worker, args=(ip,), daemon=True).start()

    def _host_term_worker(self, ip):
        d = self.intel_host(ip)
        tag = " [cached]" if d.get("cached") else ""
        self.term_print("[+] " + ip + " " + str(d.get("org")) + " / " + str(d.get("os")) + " ports " + ",".join(d.get("ports", [])) + tag, "green")

    def _c_ai(self, args):
        if args and args[0].lower() == "clear":
            self.ai_history = []
            self.term_print("[+] chat memory cleared.", "green")
            return
        q = " ".join(args) if args else "what should I do next?"
        self.term_print("[*] ai: " + q, "yellow")
        threading.Thread(target=self._ai_term_worker, args=(q,), daemon=True).start()

    def _ai_term_worker(self, q):
        d = self.intel_ai(q)
        src = d.get("source", "")
        self.term_print("[+] " + d["answer"] + "   [" + src + "]", "cyan")

    OP_SYSTEM = ("You are the operator brain inside NyomanOS, a simulated "
        "red-team console. Reply with a numbered takeover plan using ONLY these "
        "exact commands: scan <ip>, exploit <ip>, dump, escalate [ip], "
        "backdoor, clean, brute <ip>, phish <mail>, sniff. Max 7 steps, one "
        "command per line as `N. command args`, plain text, no markdown, no "
        "explanation outside one short line per step.")

    def _c_op(self, args):
        if not args:
            self.term_print("Usage: op <ip> | op go [ip] | op abort", "cyan")
            self.term_print("Plans a takeover with the AI, then runs it step by step.", "dim")
            return
        sub = args[0].lower()
        if sub == "abort":
            self._pending_op = None
            self.term_print("[*] Operation scrubbed.", "yellow")
            return
        if sub == "go":
            tgt = args[1] if len(args) > 1 else (self._pending_op or {}).get("target")
            if not tgt:
                self.term_print("Nothing planned. Run: op <ip> first.", "red")
                return
            threading.Thread(target=self._op_go_worker, args=(tgt,), daemon=True).start()
            return
        threading.Thread(target=self._op_plan_worker, args=(args[0],), daemon=True).start()

    def _op_plan_worker(self, target):
        node = self._ensure_node(target)
        self.target = target
        state = ("scanned" if node["scanned"] else "unscanned") + ", " + \
            ("compromised" if node["compromised"] else "clean") + ", " + \
            ("root" if node["root"] else "no-root")
        self.term_print("[*] Operator analysing " + target + " (" + node["host"] + ", " +
                        node["os"] + ", " + state + ") ...", "yellow")
        q = ("Plan a takeover of " + target + " [" + node["host"] + " / " + node["os"] +
             "]. State: " + state + ". Sessions: " +
             (", ".join(self.sessions) if self.sessions else "none") + ".")
        d = self.intel_ai(self.OP_SYSTEM + " " + q, remember=False)
        self.term_print("--- OPERATOR PLAN (" + d.get("source", "?") + ") ---", "yellow")
        for line in d["answer"].splitlines():
            line = line.strip()
            if line:
                self.term_print("  " + line, "cyan")
        self._pending_op = {"target": target}
        if self.hacked:
            self.term_print("[!] Type: op go   to execute.  op abort   to scrub.", "yellow")
        else:
            self.term_print("[LOCKED] Execution needs NONI core. /force OpenNoni first,", "red")
            self.term_print("then: op go", "red")

    def _op_go_worker(self, target):
        if not self.hacked:
            self.term_print("[LOCKED] Operator blocked: enter NONI first (/force OpenNoni).", "red")
            return
        node = self._ensure_node(target)
        self.term_print("=== OPERATOR TAKEOVER: " + target + " ===", "yellow")
        flow = []
        if not node["scanned"]:
            flow.append(("Recon sweep", lambda: self._c_scan([target])))
        flow.append(("Breach", lambda: self._c_exploit([target])))
        flow.append(("Credential harvest", lambda: self._c_dump([])))
        if not node["root"]:
            flow.append(("Privilege escalation", lambda: self._c_escalate([target])))
        flow.append(("Persistence", lambda: self._c_backdoor([])))
        for name, fn in flow:
            self.term_print("--- operator: " + name + " ---", "yellow")
            try:
                fn()
            except Exception as ex:
                self.term_print("Step failed (" + name + "): " + str(ex), "red")
            lname = name.lower()
            if "recon" in lname:
                self._add_heat(6)
            elif "breach" in lname:
                self._add_heat(18)
            elif "harvest" in lname or "credential" in lname:
                self._add_heat(12)
            elif "escalation" in lname or "privilege" in lname:
                self._add_heat(14)
            elif "persist" in lname:
                self._add_heat(15)
            time.sleep(0.6)
        self.term_print("=== TAKEOVER COMPLETE: " + target + " ===", "yellow")
        self.term_print("Loot: harvest " + target + "   Status: reveal", "cyan")
        self._pending_op = None
        self.status("Operator op complete on " + target)

    def _c_apikey(self, args):
        if len(args) < 2:
            have = ", ".join(k + "=" + ("set" if v else "empty") for k, v in self.api_keys.items())
            self.term_print("Usage: apikey <abuseipdb|shodan|openai> <key>", "cyan")
            self.term_print("Now: " + have, "dim")
            self.term_print("Endpoint: " + getattr(self, "api_url", "?") + "  Model: " + getattr(self, "api_model", "?"), "dim")
            self.term_print("Change: apiurl <url> | aimodel <name>. Stored in nyoman_api.json only.", "dim")
            return
        name, key = args[0].lower(), args[1]
        if name not in self.api_keys:
            self.term_print("Unknown key name. Use abuseipdb | shodan | openai.", "red")
            return
        self.api_keys[name] = key
        self._save_api_state()
        try:
            if hasattr(self, "api_entries") and name in self.api_entries:
                e = self.api_entries[name]
                e.delete(0, "end")
                e.insert(0, key)
        except Exception:
            pass
        self.term_print("[+] " + name + " key saved locally.", "green")

    def _c_apiurl(self, args):
        if not args:
            self.term_print("Now: " + getattr(self, "api_url", "?"), "cyan")
            self.term_print("Usage: apiurl http://localhost:11434/v1   (Ollama, no key needed)", "dim")
            return
        self.api_url = args[0].rstrip("/")
        self._save_api_state()
        try:
            self.api_url_entry.delete(0, "end")
            self.api_url_entry.insert(0, self.api_url)
        except Exception:
            pass
        self.term_print("[+] endpoint saved: " + self.api_url, "green")

    def _c_aimodel(self, args):
        if not args:
            self.term_print("Now: " + getattr(self, "api_model", "?"), "cyan")
            self.term_print("Usage: aimodel llama3.1   (must exist in Ollama: ollama pull llama3.1)", "dim")
            return
        self.api_model = args[0]
        self._save_api_state()
        try:
            self.api_model_entry.delete(0, "end")
            self.api_model_entry.insert(0, self.api_model)
        except Exception:
            pass
        self.term_print("[+] model saved: " + self.api_model, "green")

    def _c_key(self, args):
        if not self._sealed():
            self.term_print("No seal active. Nothing to unlock.", "dim")
            return
        guess = (" ".join(args) if args else "").strip().upper()
        if not guess:
            self.term_print("Usage: key <answer>", "cyan")
            return
        if guess == self.malware["puzzle"]["answer"].upper():
            self._unseal_malware()
        else:
            self.malware["attempts"] += 1
            try:
                self.lock_status.configure(
                    text="Attempts: %d   |   key <answer> | hint | peek" % self.malware["attempts"])
            except Exception:
                pass
            self.term_print("[DENIED] Wrong key. The seal feeds on failure.", "red")
            self._sfx("bad")
            if self.malware["attempts"] % 3 == 0:
                self.term_print("Tip: try hint for a nudge.", "dim")

    def _c_hint(self, _args=None):
        if not self._sealed():
            self.term_print("No seal active.", "dim")
            return
        pz = self.malware["puzzle"]
        i = min(self.malware["hints"], len(pz["hints"]) - 1)
        self.term_print("[HINT] " + pz["hints"][i], "yellow")
        self.malware["hints"] = min(self.malware["hints"] + 1, len(pz["hints"]) - 1)
        self._sfx("type")

    def _c_peek(self, _args=None):
        if not self._sealed():
            self.term_print("No seal active.", "dim")
            return
        self.term_print("-- SEAL: " + self.malware["name"] + " --", "red")
        for line in self.malware["puzzle"]["lines"]:
            self.term_print("  " + line, "cyan")

    def _c_sound(self, args):
        if args and args[0].lower() in ("off", "mute", "0"):
            self.muted = True
            self.term_print("Sound off.", "dim")
        elif args and args[0].lower() in ("on", "unmute", "1"):
            self.muted = False
            self.term_print("Sound on.", "green")
            self._sfx("ok")
        else:
            self.term_print("Sound: " + ("off" if self.muted else "on") + "  (sound on|off)", "cyan")
            return
        self._save_api_state()

    # ---------- login ----------
    def _build_login(self):
        self.login_frame = tk.Frame(self.root, bg=BG)
        self.login_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        center = tk.Frame(self.login_frame, bg=BG)
        center.place(relx=0.5, rely=0.5, anchor="center")
        self.login_canvas = tk.Canvas(center, width=200, height=200, bg=BG, highlightthickness=0)
        self.login_canvas.pack()
        self._spin_angle = 0.0
        self._spin_active = True
        self._spin_n()
        tk.Label(center, text="NYOMAN", fg=GREEN, bg=BG, font=("Consolas", 22, "bold")).pack(pady=(6, 0))
        tk.Label(center, text="// SECURE LOGIN", fg=CYAN, bg=BG, font=("Consolas", 10)).pack(pady=(0, 14))
        form = tk.Frame(center, bg=BG)
        form.pack()
        tk.Label(form, text="Username", fg=GRAY, bg=BG, font=FONT).grid(row=0, column=0, sticky="w", pady=2)
        self.login_user = tk.Entry(form, bg=PANEL2, fg="#dbeafe", font=FONT_BIG, insertbackground=GREEN, relief="flat", width=28)
        self.login_user.grid(row=1, column=0, ipady=6, pady=(0, 8))
        tk.Label(form, text="Password", fg=GRAY, bg=BG, font=FONT).grid(row=2, column=0, sticky="w", pady=2)
        self.login_pass = tk.Entry(form, bg=PANEL2, fg="#dbeafe", font=FONT_BIG, insertbackground=GREEN, relief="flat", width=28, show="•")
        self.login_pass.grid(row=3, column=0, ipady=6)
        self.login_pass.bind("<Return>", lambda _e: self._try_login())
        self.login_user.bind("<Return>", lambda _e: self.login_pass.focus_set())
        self.login_error = tk.Label(center, text="", fg=RED, bg=BG, font=FONT)
        self.login_error.pack(pady=(8, 0))
        ttk.Button(center, text="LOGIN", style="Login.TButton", command=self._try_login).pack(pady=10, fill="x")
        self.login_user.focus_set()

    def _spin_n(self):
        if not getattr(self, "_spin_active", False):
            return
        try:
            c = self.login_canvas
            c.delete("all")
            cx, cy, w, h = 100, 100, 62, 78
            scale = math.cos(self._spin_angle)
            c.create_oval(20, 20, 180, 180, outline="#1e3a8a", width=2)
            c.create_oval(30, 30, 170, 170, outline="#1d4ed8", width=1)
            x0, x1 = cx - w * scale, cx + w * scale
            left, right = (x0, x1) if x0 < x1 else (x1, x0)
            width = max(1, int(10 * abs(scale) + 2))
            col = "#60a5fa" if abs(scale) > 0.35 else "#1d4ed8"
            c.create_line(left, cy - h, left, cy + h, fill=col, width=width)
            c.create_line(right, cy - h, right, cy + h, fill=col, width=width)
            c.create_line(left, cy - h, right, cy + h, fill=GREEN, width=width)
            self._spin_angle += 0.12
            c.after(50, self._spin_n)
        except Exception:
            return

    def _try_login(self):
        user = self.login_user.get().strip()
        pw = self.login_pass.get()
        if user.lower() == "admin" and pw == "Nyoman":
            self.login_error.configure(text="", fg=GREEN)
            self._sfx("ok")
            self._login_success()
        else:
            self.login_error.configure(text="ACCESS DENIED — invalid credentials", fg=RED)
            self.status("Login failed")
            self._sfx("deny")

    def _login_success(self):
        self.logged_in = True
        self.login_error.configure(text="ACCESS GRANTED — welcome, Admin", fg=GREEN)
        self.status("Login OK // transitioning...")
        self.login_user.configure(state="disabled")
        self.login_pass.configure(state="disabled")
        self._slide_n_to_side(step=0)

    def _slide_n_to_side(self, step=0):
        try:
            total = 22
            if step < total:
                frac = 0.5 - (0.42 * (step + 1) / total)
                for child in self.login_frame.place_slaves():
                    child.place_configure(relx=frac)
                self.root.after(30, lambda: self._slide_n_to_side(step + 1))
            else:
                self._spin_active = False
                self.login_frame.destroy()
                self._boot_sequence()
                self._logs_start()
                self.status("Module: TERMINAL // ready")
                self.term_in.focus_set()
        except Exception:
            try:
                self.login_frame.destroy()
            except Exception:
                pass
            self._boot_sequence()
            self._logs_start()

    # ---------- helpers ----------
    def _make_output(self, parent):
        txt = tk.Text(parent, bg="#020617", fg=GREEN, font=FONT, height=14, state="disabled", relief="flat", padx=10, pady=10, wrap="word")
        txt.pack(fill="both", expand=True)
        return txt

    def _append(self, widget, text):
        try:
            widget.configure(state="normal")
            widget.insert("end", text + "\n")
            widget.see("end")
            widget.configure(state="disabled")
        except Exception:
            pass

    def _tick_clock(self):
        try:
            self.clock.configure(text=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            now = time.time()
            if now - self._last_heat_action > 8 and self.heat > 0 and not self._tracing():
                self.heat = max(0, self.heat - 1)
            T = getattr(self, "T", None) or {}
            if self._tracing():
                left = int(self.trace_deadline - now)
                if left <= 0:
                    self._trace_busted()
                else:
                    mm, ss = left // 60, left % 60
                    if ss % 2 == 0:
                        self._sfx("tick")
                    try:
                        blink = "● TRACE" if ss % 2 == 0 else "○ TRACE"
                        self.heat_label.configure(
                            text="%s %d:%02d" % (blink, mm, ss),
                            fg=T.get("danger", "#ff5555"))
                    except Exception:
                        pass
            else:
                try:
                    h = int(self.heat)
                    col = T.get("accent", "#2ea6ff")
                    if h >= TRACE_AT - 10:
                        col = T.get("danger", "#ff5555")
                    elif h >= 40:
                        col = T.get("warn", "#facc15")
                    elif h <= 0:
                        col = T.get("dim", "#5a7aa0")
                    self.heat_label.configure(text="HEAT %d" % h, fg=col)
                except Exception:
                    pass
        except Exception:
            pass
        self.root.after(1000, self._tick_clock)


def main():
    root = tk.Tk()
    NyomanApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
