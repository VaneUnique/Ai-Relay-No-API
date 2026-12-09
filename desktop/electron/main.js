/* Electron main process: window, tray, notifications and the Python sidecar. */

const {
  app,
  BrowserWindow,
  Tray,
  Menu,
  Notification,
  dialog,
  ipcMain,
  nativeImage,
  shell,
} = require("electron");
const { spawn, execFile } = require("child_process");
const path = require("path");
const fs = require("fs");

const ROOT = path.resolve(__dirname, "..", "..");
const SMOKE = process.argv.includes("--smoke");
const HIDDEN = process.argv.includes("--hidden");
const SMOKE_OUT = process.env.SMOKE_OUT || path.join(ROOT, "transcripts", "smoke.png");

let win = null;
let tray = null;
let child = null;
let quitting = false;
let minimizeToTray = true;
let notificationsEnabled = true;
let restartingSidecar = false;
let shutdownStarted = false;

const pending = new Map();
let seq = 0;
let buffer = "";

function dataDir() {
  const dir = path.join(app.getPath("userData"), "data");
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

function sidecarCommand() {
  if (app.isPackaged) {
    const exe = path.join(process.resourcesPath, "sidecar", "relaycore.exe");
    return { command: exe, args: ["--data-dir", dataDir()], cwd: path.dirname(exe) };
  }
  return {
    command: process.env.PYTHON || "python",
    args: ["-m", "relaycore", "--data-dir", dataDir()],
    cwd: ROOT,
  };
}

function startSidecar() {
  if (child) return;
  const { command, args, cwd } = sidecarCommand();
  // The spawn result is kept locally: when the engine is restarted, the old
  // process' exit handler must never touch the newly spawned one.
  const proc = spawn(command, args, {
    cwd,
    windowsHide: true,
    stdio: ["pipe", "pipe", "pipe"],
    env: { ...process.env, AI_RELAY_HOME: app.getPath("userData") },
  });
  child = proc;

  proc.stdout.setEncoding("utf8");
  proc.stdout.on("data", (chunk) => {
    buffer += chunk;
    let index;
    while ((index = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, index).trim();
      buffer = buffer.slice(index + 1);
      if (line) onSidecarLine(line);
    }
  });

  proc.stderr.setEncoding("utf8");
  proc.stderr.on("data", (text) => process.stderr.write(`[sidecar] ${text}`));

  proc.on("exit", (code) => {
    if (child !== proc) return; // a restart already replaced this process
    child = null;
    for (const [, entry] of pending) {
      entry.reject(new Error("the sidecar process stopped"));
    }
    pending.clear();
    if (!quitting && !restartingSidecar) {
      notify("Relay engine stopped", "The background process exited. Reopen the app to restart it.");
      send("sidecar_exit", { code });
    }
  });

  proc.on("error", (error) => {
    dialog.showErrorBox(
      "Relay engine unavailable",
      `Could not start the Python engine.\n\n${error.message}\n\nIn development, ` +
        "install requirements-hub.txt. In the packaged app, reinstall the app."
    );
  });
}

function killTree(proc) {
  if (!proc || !proc.pid) return;
  // The engine owns Playwright's Chrome process. Killing only the engine can
  // leave Chrome holding the profile lock, which breaks the next launch.
  execFile("taskkill", ["/pid", String(proc.pid), "/T", "/F"], () => {});
}

function restartEngine() {
  return new Promise((resolve) => {
    restartingSidecar = true;
    const old = child;
    child = null;
    // Requests aimed at the old engine will never be answered.
    for (const [, entry] of pending) {
      entry.reject(new Error("the relay engine restarted"));
    }
    pending.clear();

    const finish = () => {
      startSidecar();
      setTimeout(() => {
        restartingSidecar = false;
      }, 3000).unref?.();
      resolve({ ok: true });
    };

    if (!old) {
      finish();
      return;
    }

    let settled = false;
    const settle = () => {
      if (settled) return;
      settled = true;
      finish();
    };
    old.once("exit", settle);
    try {
      old.stdin.write(JSON.stringify({ id: 0, cmd: "shutdown" }) + "\n");
    } catch (error) {
      // The engine is already dead (or its pipe broke). It cannot answer, so
      // kill any Chrome it left behind and move on quickly.
      killTree(old);
      setTimeout(() => {
        if (!settled) settle();
      }, 1500).unref?.();
    }
    setTimeout(() => {
      if (settled) return;
      killTree(old);
      settle();
    }, 10000).unref?.();
  });
}

function onSidecarLine(line) {
  let message;
  try {
    message = JSON.parse(line);
  } catch (error) {
    process.stderr.write(`[sidecar] bad line: ${line}\n`);
    return;
  }
  if (message.event) {
    if (win && !win.isDestroyed()) {
      win.webContents.send("relay:event", message);
    }
    if (message.event === "focus_required") {
      const away =
        !win || win.isDestroyed() || !win.isVisible() || !win.isFocused();
      if (away) {
        notify("Keyboard input required", message.data.message);
        if (win && !win.isDestroyed()) win.flashFrame(true);
      }
    }
    if (message.event === "run_finished" && message.data.status === "done") {
      const away =
        !win || win.isDestroyed() || !win.isVisible() || !win.isFocused();
      if (away) {
        notify("Final answer ready", "The relay finished. Open AI Relay to read it.");
        if (win && !win.isDestroyed()) win.flashFrame(true);
      }
    }
    if (message.event === "chat_finished" && message.data.status === "done") {
      const away =
        !win || win.isDestroyed() || !win.isVisible() || !win.isFocused();
      if (away) {
        notify("Discussion ready", "The chat finished. Open AI Relay to read it.");
        if (win && !win.isDestroyed()) win.flashFrame(true);
      }
    }
    return;
  }
  const entry = pending.get(message.id);
  if (!entry) return;
  pending.delete(message.id);
  if (message.ok) entry.resolve(message.data);
  else entry.reject(new Error(message.error || "request failed"));
}

function send(event, data) {
  if (win && !win.isDestroyed()) {
    win.webContents.send("relay:event", { event, data });
  }
}

function request(cmd, payload = {}, timeout = 120000) {
  if (!child || !child.stdin.writable) {
    throw new Error("the relay engine is not running");
  }
  const id = ++seq;
  // The protocol id and command must win: some payloads (conversation/delete)
  // legitimately carry their own "id" field.
  const line = JSON.stringify({ ...payload, id, cmd });
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`${cmd} timed out`));
    }, timeout);
    pending.set(id, {
      resolve: (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      reject: (error) => {
        clearTimeout(timer);
        reject(error);
      },
    });
    child.stdin.write(line + "\n");
  });
}

function notify(title, body) {
  if (!notificationsEnabled) return;
  if (!Notification.isSupported()) return;
  const notification = new Notification({ title, body, silent: false });
  notification.on("click", () => showWindow());
  notification.show();
}

function trayIcon() {
  const iconPath = path.join(__dirname, "..", "assets", "icon.png");
  const image = nativeImage.createFromPath(iconPath);
  return image.isEmpty() ? nativeImage.createEmpty() : image.resize({ width: 20, height: 20 });
}

function createTray() {
  try {
    tray = new Tray(trayIcon());
  } catch (error) {
    return;
  }
  const menu = Menu.buildFromTemplate([
    { label: "Open AI Relay", click: () => showWindow() },
    {
      label: "Stop current relay",
      click: () => {
        try {
          request("stop").catch(() => {});
        } catch (error) {
          /* engine not running */
        }
      },
    },
    { type: "separator" },
    {
      label: "Quit",
      click: () => {
        quitting = true;
        app.quit();
      },
    },
  ]);
  tray.setToolTip("AI Relay");
  tray.setContextMenu(menu);
  tray.on("click", () => showWindow());
  tray.on("double-click", () => showWindow());
}

function showWindow() {
  if (!win) return;
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

function createWindow() {
  win = new BrowserWindow({
    width: 1320,
    height: 880,
    minWidth: 980,
    minHeight: 640,
    backgroundColor: "#0f1113",
    // Start in the tray only when a tray icon exists to reopen the window.
    show: !SMOKE && !(HIDDEN && tray),
    autoHideMenuBar: true,
    title: "AI Relay",
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  win.loadFile(path.join(__dirname, "..", "renderer", "index.html"));

  // The renderer is a local app: links never navigate it. Open them in the
  // real browser instead.
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (event, url) => {
    try {
      const current = new URL(win.webContents.getURL());
      const target = new URL(url);
      if (target.protocol === "file:" && target.pathname === current.pathname) return;
    } catch (error) {
      /* fall through: treat it as external */
    }
    event.preventDefault();
    if (/^https?:\/\//i.test(url)) shell.openExternal(url);
  });

  win.on("close", (event) => {
    if (!quitting && minimizeToTray) {
      event.preventDefault();
      win.hide();
    }
  });

  win.on("focus", () => win.flashFrame(false));

  win.webContents.on("console-message", (_event, level, message) => {
    if (SMOKE || level >= 2) process.stderr.write(`[renderer] ${message}\n`);
  });

  if (SMOKE) {
    win.webContents.on("did-finish-load", () => {
      setTimeout(async () => {
        try {
          const image = await win.webContents.capturePage();
          fs.mkdirSync(path.dirname(SMOKE_OUT), { recursive: true });
          fs.writeFileSync(SMOKE_OUT, image.toPNG());
          process.stderr.write(`[smoke] screenshot: ${SMOKE_OUT}\n`);
        } catch (error) {
          process.stderr.write(`[smoke] failed: ${error.message}\n`);
        }
        quitting = true;
        app.quit();
      }, 3500);
    });
  }
}

ipcMain.handle("relay:request", async (_event, cmd, payload) => {
  const safe = payload && typeof payload === "object" ? payload : {};
  return request(cmd, safe);
});

ipcMain.handle("file:pick", async () => {
  const result = await dialog.showOpenDialog(win, {
    properties: ["openFile", "multiSelections"],
    filters: [
      { name: "Text", extensions: ["txt", "md", "json", "csv", "log", "py", "js", "ts", "html", "css"] },
      { name: "All files", extensions: ["*"] },
    ],
  });
  if (result.canceled) return { files: [] };
  const files = [];
  for (const file of result.filePaths) {
    try {
      const stat = fs.statSync(file);
      if (stat.size > 512 * 1024) {
        files.push({ name: path.basename(file), error: "file is larger than 512 KB" });
        continue;
      }
      files.push({ name: path.basename(file), content: fs.readFileSync(file, "utf8") });
    } catch (error) {
      files.push({ name: path.basename(file), error: error.message });
    }
  }
  return { files };
});

ipcMain.handle("app:action", async (_event, action, value) => {
  if (action === "set-minimize-to-tray") minimizeToTray = !!value;
  if (action === "set-notifications") notificationsEnabled = !!value;
  if (action === "set-launch-at-login") {
    app.setLoginItemSettings({
      openAtLogin: !!value,
      args: ["--hidden"],
    });
  }
  if (action === "quit") {
    quitting = true;
    app.quit();
  }
  if (action === "restart-sidecar") {
    await restartEngine();
  }
  return { ok: true };
});

if (app.requestSingleInstanceLock()) {
  app.on("second-instance", () => showWindow());
  app.whenReady().then(() => {
    app.setAppUserModelId("com.lionel.airelay");
    startSidecar();
    // Tray first: --hidden may only skip showing the window when there is a
    // tray icon to reopen it from.
    if (!SMOKE) createTray();
    createWindow();
    app.on("activate", () => showWindow());
  });
} else {
  // Two engines sharing one Chrome profile would corrupt the session.
  app.quit();
}

app.on("before-quit", (event) => {
  quitting = true;
  const proc = child;
  if (!proc) return;
  if (shutdownStarted) {
    // A second Quit click while the engine is closing must not orphan Chrome.
    event.preventDefault();
    return;
  }
  shutdownStarted = true;
  // Let the engine cancel the turn and close Chrome, so a quick relaunch does
  // not find the profile still locked.
  event.preventDefault();
  const finish = () => app.exit(0);
  proc.once("exit", finish);
  try {
    proc.stdin.write(JSON.stringify({ id: 0, cmd: "shutdown" }) + "\n");
  } catch (error) {
    // No pipe: the engine cannot close its own Chrome, so do it for it.
    killTree(proc);
    setTimeout(finish, 1200).unref?.();
    return;
  }
  setTimeout(() => {
    killTree(proc);
    finish();
  }, 12000).unref?.();
});

app.on("window-all-closed", () => {
  if (!minimizeToTray) {
    quitting = true;
    app.quit();
  }
});
