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
