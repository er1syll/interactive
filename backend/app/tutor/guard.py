"""Answer-leak guard for hints mode (docs/06_ai_modules.md §2.5).

The tutor never sees the expected answers, but a model can still compute one
(T = 2π√(L/g) is easy). Before the due date, every number in a hints-mode answer
is checked against the student's own expected values: a number that would be
graded correct is masked before it leaves the server, and the answer is flagged
for the teacher.

Works on a stream: text is passed on up to the last whitespace, so a number split
across two chunks ("2,1" + "06") is checked whole.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable

MASK = "•••"
NUMBER = re.compile(r"(?<![\w.,])[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


class LeakGuard:
    def __init__(
        self, expected: Iterable[tuple[float, float]], allowed: Iterable[float] = ()
    ) -> None:
        """``expected``: (value, absolute tolerance) pairs; ``allowed``: numbers that are
        fine to say even if they happen to match (the student's own parameter values)."""
        self.expected = list(expected)
        self.allowed = list(allowed)
        self.masked = 0
        self._pending = ""

    def feed(self, text: str) -> str:
        """Safe text to send now; a trailing partial word waits for the next chunk."""
        self._pending += text
        cut = max(self._pending.rfind(" "), self._pending.rfind("\n"))
        if cut < 0:
            return ""
        ready, self._pending = self._pending[: cut + 1], self._pending[cut + 1 :]
        return self._clean(ready)

    def flush(self) -> str:
        ready, self._pending = self._pending, ""
        return self._clean(ready)

    def _clean(self, text: str) -> str:
        return NUMBER.sub(self._check, text)

    def _check(self, match: re.Match[str]) -> str:
        raw = match.group(0)
        text, start, end = match.string, match.start(), match.end()
        if (start > 0 and text[start - 1] == "[") or text[end : end + 1] == "]":
            return raw  # a citation marker such as [12] or [11, 12]
        if self.leaks(raw):
            self.masked += 1
            return MASK
        return raw

    def leaks(self, raw: str) -> bool:
        digits = raw.lstrip("+-")
        if digits.isdigit() and len(digits) == 1:
            return False  # "в 2 раза", "2π": single digits are too coarse to be an answer
        try:
            value = float(raw.replace(",", "."))
        except ValueError:
            return False
        if any(math.isclose(value, a, rel_tol=1e-9, abs_tol=1e-12) for a in self.allowed):
            return False
        return any(abs(value - e) <= tol for e, tol in self.expected)
