# AI Relay — desktop app

One prompt, three model slots, one authority. Gemini Hydrogen drafts, GPT Free
critiques, Gemini Neon synthesises; every intermediate turn stays visible. The
last stage is the **primary source** — its text is the answer the app presents.

No API keys. No local server. The app drives the normal ChatGPT and Gemini web
sessions you are already signed into, through a dedicated Chrome profile.

## Modes

| Mode | Pipeline | Final authority |
| --- | --- | --- |
| Standard | Gemini Hydrogen → GPT Free | GPT Free |
| Advanced | Gemini Hydrogen → GPT Free → Gemini Neon | Gemini Neon |
| Full Debate | Gemini Hydrogen → Gemini Neon → GPT Free → Gemini Neon | Gemini Neon |

Every stage prompt contains the original prompt verbatim. Earlier answers are
labelled, never silently rewritten.

## Chat mode

Switch the composer to **Chat** to run a multi-model discussion instead of a
fixed relay pipeline. Pick two or three models, one prompt:

- **Round 1 is independent.** Every model answers the same prompt without seeing
  a same-round answer.
- **Rounds 2+ are cross-review.** Each model gets the whole labelled transcript,
  so it can agree, disagree, correct itself, clarify or revise. Consensus is not
  forced.
- **Status is structured, not guessed.** Each turn must end with
  `STATUS: AGREE | DISAGREE | REVISE | NEEDS_INFORMATION | COMPLETE`. The engine
  parses that line and never infers agreement from wording similarity.
- **Consensus stops the chat** only when every active model reports AGREE or
  COMPLETE (toggle **Stop on agreement** off for open-ended conversation).
- **Safeguards:** configurable maximum rounds and wall-clock limit, per-model
  failure isolation, circular-argument detection, and manual **Stop**.
- **Summary, not an edit.** The orchestrator writes a deterministic summary from
  the real turns: final positions, agreed solution or open disagreements,
  revisions, failed participants and the stop reason. It never rewrites or merges
  model text and never fabricates consensus.

Chat uses the same SQLite history, event bridge, provider adapters, Gemini mode
mapping and background/focus rules as Relay mode. Relay mode is unchanged.

## Architecture

```
desktop/
  electron/main.js      window, tray, notifications, sidecar lifecycle
  electron/preload.js   narrow IPC bridge (no node in the renderer)
  renderer/             HTML/CSS/JS UI, live stage cards, history, settings
relaycore/
  bridge.py             line-delimited JSON over stdin/stdout
  orchestrator.py       fixed relay pipelines, prompt preservation, events
  chat.py               multi-model discussion, statuses, limits, summary
  storage.py            SQLite conversations/messages/settings
  providers.py          Chrome + per-stage Gemini modes, focus warnings
hub/                    proven Playwright automation (ChatGPT + Gemini)
```

The window never listens on a port. Electron spawns the Python sidecar and talks
to it over pipes, so "background relay" does not depend on localhost.

Messages are written when a stage starts and updated while text streams. If the
app or engine dies mid-run, the next start marks that message as interrupted
instead of leaving a job stuck in `running`.

## First run

1. Install dependencies (development): `pip install -r requirements-hub.txt`,
   then `npm install` in `desktop/`.
2. `npm start`.
3. **Settings → Open model tabs**, sign in to ChatGPT and Gemini in the Chrome
   window that appears.
4. **Settings → Discover modes**, then assign a Gemini mode to **Hydrogen** and
   one to **Neon**. The picker is read live, so account/mode changes do not
   require a code change.
5. **Check models** should report both providers signed in with a composer.
6. Send a prompt.

Sessions live in `hubprofile/` in development and
`%APPDATA%\AI Relay\hubprofile` in the packaged app. Sign in once per profile.

## Focus behaviour (Gemini)

**Background mode** (Settings → Background mode) keeps a real Chrome window
minimized in the background and drives Gemini purely with CDP keyboard events
— JS-focus the composer/picker (never a synthetic click), then type with CDP
keys. Live checks showed Gemini answers CDP input in focused and minimized
windows, but its Neon mode **refuses fully headless sessions**, so background
mode deliberately uses a minimized window instead of headless Chrome. A full
background-mode relay has been verified end-to-end (see
`tools/live_relay_check.py --background`, which also samples the foreground
window and fails if Chrome ever takes it). With background mode on a relay
**never steals focus**: you can keep gaming or working while it runs. Soft
sound effects (Settings → Sound effects, on by default) mark only relay
finished / relay failed / keyboard-needed moments, so you can hear progress
without watching.

With background mode **off**, Gemini stages use **real OS keystrokes**, raise
the Chrome window, and type. The app therefore:

- shows a banner and a desktop notification before taking the keyboard;
- verifies the foreground window is a real `chrome.exe`, belongs to the app's
  own Chrome profile, **and shows the expected tab** before every keystroke, so
  a Gemini stage cannot type into the ChatGPT tab;
- refuses to type into any other window, retries focus, and reports a focus
  error instead of guessing;
- needs no focus at all for ChatGPT stages or for waiting on replies.

Relays keep running while the app is minimized to the tray. If another app
grabs focus repeatedly while Gemini is typing, that stage can still fail with a
clear focus error — bring Chrome forward and retry.

Gemini mode switching uses JS focus plus OS navigation keys, never synthetic
CDP clicks. A synthetic click is enough to make Gemini answer with a canned
refusal on some accounts.

## Window, tray and settings

- **Minimize to tray** (on by default) keeps relays running after the window is
  closed; the tray icon reopens it. Notifications announce stage changes and
  focus takeovers, and clicking one opens the window.
- **Start with Windows** launches the app in the tray (`--hidden`).
- **Settings → Restart engine** restarts the Python sidecar without closing the
  app; the open conversation is reloaded afterwards.
- **Settings → Quit** (and tray → Quit) stops the engine, closes its Chrome
  window, and exits cleanly so the profile is never left locked.

## Data

- Conversations, messages, settings and mode mapping:
  `%APPDATA%\AI Relay\data\relay.db`
- History: every run, including intermediate turns; delete from the sidebar.
- Nothing is uploaded anywhere; model traffic goes only to OpenAI/Google via
  your browser session.

If the engine dies mid-run, the next start marks the unfinished turn as
interrupted instead of leaving it stuck. **Settings → Restart engine** brings
the engine back without closing the app, and the open conversation is reloaded
with the partial turn intact.

## Build the `.exe`

```powershell
# 1. Python sidecar (onedir, bundles the Playwright driver)
powershell -ExecutionPolicy Bypass -File tools\build_sidecar.ps1

# 2. Electron installer (NSIS)
cd desktop
npm run dist
```

Output: `dist/AI Relay Setup <version>.exe` plus an unpacked build. The installer
includes the sidecar under `resources/sidecar`; the target machine needs Google
Chrome but not Python or Node.

## Tests

```powershell
python -m relaycore selftest   # pipelines, prompt preservation, storage, crash recovery, chat mode
python -m hub selftest         # browser-free relay logic
```

The packaged engine can prove its own modules load, without opening Chrome:

```powershell
& "resources\sidecar\relaycore.exe" --selftest
```

A full end-to-end check drives the packaged engine through one real run
(Full Debate by default) and asserts stage order, final authority and history:

```powershell
python -X utf8 tools\live_relay_check.py
```

It opens Chrome, types with real keystrokes and takes over the keyboard, so do
not use the mouse or keyboard while it runs. Add `--mode standard` for a shorter
run, or `--background` for the headless background-mode variant, which never
takes focus and asserts exactly that while it runs.

Chat Mode has its own live check: it runs a two-model discussion, then asserts
independent round 1, cross-review round 2, parsed statuses, the deterministic
summary and the stored conversation:

```powershell
python -X utf8 tools\live_chat_check.py --background
```

`--participants` and `--rounds` change the cast and depth. Both live checks
refuse to run without a signed-in `hubprofile` and the Gemini mode mapping.

Development Node is kept portable in `tools/node/` (git-ignored) so nothing is
installed system-wide.
