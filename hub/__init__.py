"""Two-model hub: drives ChatGPT and Gemini web UIs over your existing logins.

No model API keys. A persistent Chrome profile holds the session cookies; the
hub just types into the composer, waits for the answer to settle, and routes
the text between the two tabs.
"""

__version__ = "0.1.0"
