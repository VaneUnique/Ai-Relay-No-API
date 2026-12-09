# NyomanOS

Windowed fake-hacking console (Python + tkinter, built to a single `.exe` with PyInstaller).

- Secure login (Admin / Nyoman) with spinning-N transition
- Linux-style terminal, full exploit suite ported from the console original
- NONI gate (`/force OpenNoni`, password `Noni`) unlocks locked weapons with a glitch takeover
- Draggable globe network map, heat/trace/counter-hack system, malware-seal puzzles
- Intel lookups (geo / reputation / Shodan), free local AI via Ollama + Qwen
- Soundboard (`sound on|off`), predictive autocomplete, blue/red themes

Run `NyomanOS.exe` — no install needed. Optional: Ollama + `qwen2.5:1.5b` for the `ai` command.
Build: `pyinstaller --noconsole --onefile --name NyomanOS nyoman_gui.py`

## AI Relay desktop app (β)

`desktop/` + `relaycore/` is the packaged workspace: Gemini Hydrogen → GPT Free
→ Gemini Neon with **Standard**, **Advanced** and **Full Debate** pipelines, a
primary-source final answer, live stage cards, persisted history, tray
operation, an optional fully-background mode (minimized background Chrome —
relays never steal focus, so you can game or work through them), soft completion
sounds, and Gemini mode mapping discovered from the real picker. It also has a
**Chat** mode: pick any models, give them the same prompt independently, then let
them review each other across rounds with explicit AGREE / DISAGREE / REVISE /
NEEDS_INFORMATION / COMPLETE statuses, agreement-only-when-stated consensus, and
a deterministic summary. It is a desktop `.exe` with no localhost server —
Electron talks to a Python sidecar over pipes.

See `desktop/README.md` for first-run sign-in, mode mapping, focus rules and the
build steps (`tools/build_sidecar.ps1`, then `npm run dist`).

## Relay hub (ChatGPT ⇄ Gemini, no API keys)

`hub/` is a local two-model relay. It drives the **web UIs** of ChatGPT and Gemini
inside one persistent Chrome profile, so authentication is your normal login —
no API keys, no tokens.

```
pip install -r requirements-hub.txt
python -m hub login     # sign in to both tabs once; cookies stay in hubprofile/
python -m hub serve     # opens http://127.0.0.1:8765
```

Optional — drive *your own* Chrome instead of the hub's fresh profile (best trust
signals, since it carries your history and extensions). Close Chrome, relaunch it
with the debug port, then start the hub against it; the hub only closes the tabs
it opened, never your browser:

```
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
python -m hub serve --attach 9222
```

Flow: the *author* model drafts, the *reviewer* gets the draft with a critique
instruction, then the reviewer's notes go back to the author for a rewrite.
`rounds` = number of critique cycles (messages = 1 + 2×rounds). Tick **pause
between hops** to approve each hand-off yourself.

By default the relay **reuses whatever conversation is already open** in each
tab, so runs don't litter both sidebars with new chats. Untick **reuse open
chat** (or start the server with `--new-chat`) to begin every run in a fresh
conversation.

- `python -m hub doctor` — check Chrome, packages, selectors, profile
- `python -m hub doctor --live` — open both sites and report which selector died
- `python -m hub selftest` — browser-free checks of the relay logic (no model messages used)
- transcript per run: `transcripts/<job>.json`

Caveats: automating consumer web UIs is against OpenAI/Google terms; free tiers
throttle hard; both sites change their DOM, so fix `hub/selectors.json` rather
than the code. On a Python version without `playwright` wheels (3.14 is new), use
3.12/3.13. `hubprofile/` holds live session cookies and is git-ignored — never commit it.

Two things that bite in practice:

- **Google rejects scripted sessions.** The hub masks `navigator.webdriver` before
  any page script runs; without that, Gemini answers every prompt with
  "System Error Encountered" even though the UI looks fine. It also refuses prompts
  that arrive as a single programmatic paste (one `input` event, no keystrokes):
  Gemini answers those with a canned "having a hard time" error in seconds. So the
  Gemini adapter **types** the prompt character-by-character in chunks, with uneven
  delays, and presses Enter — configurable under `typing` in `hub/selectors.json`
  (`false`/absent = fast paste, which is fine for ChatGPT).
- **Gemini's model is a per-profile "mode"** — Auto, Everyday help (4 Hydrogen),
  Detailed research (3.1 Pro), Code & analysis (4 Argon). The relay uses whatever
  that profile last selected. If replies start failing, switch the mode in the
  Gemini window (picker bottom-right) and check it with `python -m hub doctor --live`,
  which prints the current one. Pro is reliable but slow — measured up to ~2.5
  minutes per turn, against a few seconds for ChatGPT.
- **Gemini flags scripted input events.** The refusal ("I'm having a hard time
  fulfilling…") is triggered by the synthetic CDP **mouse click** into the
  composer, not by the text: with no CDP input event at all — JS `focus()` plus
  real OS keystrokes via `SendInput` (`hub/wininput.py`, `typing.method = "os"`)
  — the same `2+2` answers in ~6s. Consequences: the Gemini window must be
  focused while it types (it takes the keyboard for a few seconds per hop; no
  headless), focus is re-taken and typing retried if another app steals it, and
  "New chat" navigates to the URL instead of clicking the button. Typing is
  refused loudly rather than sent to whatever app is in front.
- **Occasional site-side errors.** Gemini sometimes answers with "I seem to be
  encountering an error" instead of a reply. The hub detects those phrases and
  retries once in a fresh chat; if it still fails you get a clear error instead of
  garbage in the transcript.
