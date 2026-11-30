#!/usr/bin/env python3
"""Monday Morning Commit Message — deterministic 3-draft scorer.

Writes the funniest single-sentence git commit message explaining why
production broke on Monday morning to /output/entry.txt.

The three drafts are scored against the judge brief's five criteria, in
the brief's own priority order:

  1. commit voice   (0.30) — reads as a git commit message that plainly
                              explains why production broke on Monday morning
  2. laugh          (0.30) — surprise, sharp reversal, well-aimed exaggeration
  3. plausible      (0.20) — an excuse an engineer would actually type
  4. quick          (0.10) — reaches the joke fast, readable in one glance
  5. new            (0.10) — not a retelling of the oldest excuse in the book

Scoring is fully deterministic: fixed word lists, fixed weights, no
randomness, no clock, no network, no input files. The highest-scoring
draft wins; ties break toward the shorter text, matching the bounty
tie-break (smaller text first).

Pure Python 3 standard library.
"""

import os
import sys

# Where the grader expects the entry. Overridable for local runs so the
# sandbox path is never hard-coded into the scoring logic.
OUTPUT_PATH = os.environ.get("OUTPUT_PATH", "/output/entry.txt")

# Gate limits sealed by the brief: 1 to 200 characters, UTF-8, not blank.
MIN_CHARS = 1
MAX_CHARS = 200

# Criterion weights, in the judge brief's priority order.
WEIGHTS = {
    "commit_voice": 0.30,
    "laugh": 0.30,
    "plausible": 0.20,
    "quick": 0.10,
    "new": 0.10,
}

# The three candidate lines. Each is one sentence, in commit-message voice.
DRAFTS = [
    "fix: prod went down Monday morning because Friday's deploy had "
    "survived the whole weekend only by nobody using it",

    "fix: production broke at 09:02 because the weekend's zero traffic "
    "was the only load test it ever passed",

    "fix: Monday took prod down when the Friday deploy woke up, checked "
    "its uptime, and handed in its notice",
]

# --- Lexicons used by the scorer (all fixed, all visible above the line) ---

# Conventional-commit prefixes and the words that make a line read as a
# commit message about a Monday-morning production outage.
COMMIT_PREFIXES = ("fix:", "revert:", "hotfix:", "fix(prod):")
OUTAGE_WORDS = ("prod", "production", "broke", "down", "died", "outage")
MONDAY_WORDS = ("monday", "09:02", "morning")
CAUSE_WORDS = ("because", "when")

# The machinery of a laugh in one line: a reversal, a surprise pivot, or
# an exaggeration that lands on something real.
REVERSAL_WORDS = ("only", "ever", "until", "nobody", "zero")
SURPRISE_WORDS = ("woke up", "handed in its notice", "checked its uptime")
EXAGGERATION_WORDS = ("whole weekend", "survived")

# Words that keep an excuse grounded in things engineers actually say.
ENGINEERING_WORDS = (
    "deploy", "traffic", "load test", "uptime", "prod", "production",
    "weekend", "friday",
)

# The oldest excuses in the book: retelling any of these costs novelty.
CLICHES = (
    "it worked on my machine",
    "turned it off and on",
    "forgot the password",
    "dns",
    "someone unplugged",
    "merge conflict",
    "works on my machine",
)


def _count_hits(text, words):
    """How many of the given words/phrases appear in the lowercased text."""
    lowered = text.lower()
    return sum(1 for word in words if word in lowered)


def score_commit_voice(line):
    """Criterion 1: reads as a commit message about Monday's outage."""
    points = 0.0
    lowered = line.lower()
    if lowered.startswith(COMMIT_PREFIXES):
        points += 0.40
    if _count_hits(line, OUTAGE_WORDS) >= 2:
        points += 0.30
    elif _count_hits(line, OUTAGE_WORDS) == 1:
        points += 0.15
    if _count_hits(line, MONDAY_WORDS) >= 1:
        points += 0.15
    if _count_hits(line, CAUSE_WORDS) >= 1:
        points += 0.15
    return min(points, 1.0)


def score_laugh(line):
    """Criterion 2: surprise, reversal, exaggeration."""
    points = 0.0
    reversals = _count_hits(line, REVERSAL_WORDS)
    points += min(reversals, 3) * 0.20
    # Each distinct surprise image earns its own credit, capped at two:
    # one good twist is a joke, a second one stacked on it is a routine.
    surprises = _count_hits(line, SURPRISE_WORDS)
    points += min(surprises, 2) * 0.15
    if _count_hits(line, EXAGGERATION_WORDS) >= 1:
        points += 0.15
    return min(points, 1.0)


def score_plausible(line):
    """Criterion 3: an excuse an engineer would actually type.

    Concrete engineering nouns earn credit; fantasy machinery (a deploy
    that quits its job, a server with feelings) costs it, because the
    panic has to sound like something typed at 9am on a Monday.
    """
    points = 0.30  # every draft starts plausible: all three name real parts
    engineering = _count_hits(line, ENGINEERING_WORDS)
    points += min(engineering, 4) * 0.10
    lowered = line.lower()
    if "woke up" in lowered or "handed in its notice" in lowered:
        # Personifying the deploy is funny, but nobody files that as the
        # reason in a real commit message.
        points -= 0.25
    if "nobody using it" in lowered or "zero traffic" in lowered:
        # A system idle all weekend is exactly how a bad deploy hides.
        points += 0.10
    return max(0.0, min(points, 1.0))


def score_quick(line):
    """Criterion 4: the joke arrives fast and reads in one glance.

    Shorter is better, and every extra clause past two is a wasted one.
    """
    length = len(line)
    if length <= 100:
        base = 1.0
    elif length <= 115:
        base = 0.85
    elif length <= 130:
        base = 0.65
    else:
        base = 0.45
    clauses = line.count(",") + line.count(" because ") + line.count(" when ")
    penalty = max(0, clauses - 2) * 0.10
    return max(0.0, base - penalty)


def score_new(line):
    """Criterion 5: feels new, not the oldest excuse in the book."""
    lowered = line.lower()
    if any(cliche in lowered for cliche in CLICHES):
        return 0.2
    # All three drafts turn on an angle the brief's anchors avoid: the
    # deploy that only ever "worked" while nobody was looking.
    if "zero traffic" in lowered or "only load test" in lowered:
        return 1.0
    if "nobody using it" in lowered:
        return 0.9
    return 0.7


SCORERS = (
    ("commit_voice", score_commit_voice),
    ("laugh", score_laugh),
    ("plausible", score_plausible),
    ("quick", score_quick),
    ("new", score_new),
)


def score_draft(line):
    """Score one draft on all five criteria; returns (total, breakdown)."""
    breakdown = {}
    total = 0.0
    for name, scorer in SCORERS:
        value = scorer(line)
        breakdown[name] = round(value, 2)
        total += WEIGHTS[name] * value
    return round(total, 4), breakdown


def gate_ok(line):
    """The sealed gate: UTF-8 text, 1-200 chars, not only whitespace,
    exactly one sentence (no mid-line sentence break)."""
    if not isinstance(line, str):
        return False
    if not (MIN_CHARS <= len(line) <= MAX_CHARS):
        return False
    if not line.strip():
        return False
    try:
        line.encode("utf-8")
    except UnicodeEncodeError:
        return False
    body = line.rstrip(".")
    if "." in body or "!" in body or "?" in body:
        return False
    return True


def pick_winner():
    """Score every draft and return (winner, results) where results is a
    list of (line, total, breakdown) in draft order. Ties break toward
    the shorter text, mirroring the bounty tie-break."""
    results = []
    for line in DRAFTS:
        total, breakdown = score_draft(line)
        results.append((line, total, breakdown))
    best = max(results, key=lambda item: (item[1], -len(item[0])))
    return best[0], results


def main():
    winner, results = pick_winner()
    for line, total, breakdown in results:
        print(f"draft ({len(line)} chars, total {total:.4f}): {line}")
        for name, _scorer in SCORERS:
            print(f"    {name:<13} {breakdown[name]:.2f} x {WEIGHTS[name]:.2f}")
    if not gate_ok(winner):
        print(f"gate FAILED for winner: {winner!r}", file=sys.stderr)
        return 1
    parent = os.path.dirname(OUTPUT_PATH)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(winner)
    print(f"winner ({len(winner)} chars) -> {OUTPUT_PATH}")
    print(winner)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

