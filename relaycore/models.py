"""Core relay vocabulary: senders, modes, stage pipelines.

The orchestrator never invents stages at runtime: every mode is a fixed,
tested sequence. This is what keeps the three flows honest and auditable.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Sender(str, Enum):
    USER = "user"
    ORCHESTRATOR = "orchestrator"
    HYDROGEN = "gemini_hydrogen"
    GPT = "gpt_free"
    NEON = "gemini_neon"


LABELS: dict[Sender, str] = {
    Sender.USER: "User",
    Sender.ORCHESTRATOR: "Orchestrator",
    Sender.HYDROGEN: "Gemini Hydrogen",
    Sender.GPT: "GPT Free",
    Sender.NEON: "Gemini Neon",
}


class RelayMode(str, Enum):
    STANDARD = "standard"          # Hydrogen -> GPT
    ADVANCED = "advanced"          # Hydrogen -> GPT -> Neon
    FULL_DEBATE = "full_debate"    # Hydrogen -> Neon -> GPT -> Neon


MODE_LABELS: dict[RelayMode, str] = {
    RelayMode.STANDARD: "Standard",
    RelayMode.ADVANCED: "Advanced",
    RelayMode.FULL_DEBATE: "Full Debate",
}


@dataclass(frozen=True)
class Stage:
    """One model turn in a pipeline. `role` drives prompt construction."""

    id: str
    sender: Sender
    role: str  # draft | critique | review | final
    title: str


SEQUENCES: dict[RelayMode, tuple[Stage, ...]] = {
    RelayMode.STANDARD: (
        Stage("h1", Sender.HYDROGEN, "draft", "Initial answer"),
        Stage("g1", Sender.GPT, "final", "Review and final answer"),
    ),
    RelayMode.ADVANCED: (
        Stage("h1", Sender.HYDROGEN, "draft", "Initial answer"),
        Stage("g1", Sender.GPT, "critique", "Independent critique"),
        Stage("n1", Sender.NEON, "final", "Final synthesis"),
    ),
    RelayMode.FULL_DEBATE: (
        Stage("h1", Sender.HYDROGEN, "draft", "Initial answer"),
        Stage("n1", Sender.NEON, "review", "Advanced review"),
        Stage("g1", Sender.GPT, "critique", "Independent critique"),
        Stage("n2", Sender.NEON, "final", "Final synthesis"),
    ),
}


def sequence(mode: RelayMode) -> tuple[Stage, ...]:
    return SEQUENCES[mode]
