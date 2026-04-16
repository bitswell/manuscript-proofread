"""HTML markup for inline corrections."""

from __future__ import annotations

import html
import re


def build_correction_markup(corr: dict) -> str:
    """Build the ``<span class="correction">…</span>`` HTML for one correction."""
    original = html.escape(corr["original"])
    corrected = html.escape(corr.get("corrected", ""))
    comment = html.escape(corr.get("comment", "Correction"))
    corr_id = html.escape(corr.get("id", ""))

    if corrected:
        aria_label = (
            f"Correction: replace {original} with {corrected} \u2014 "
            f"{comment}. Click to review."
        )
    else:
        aria_label = f"Correction: {original} \u2014 {comment}."

    parts = [
        f'<span class="correction" role="button" tabindex="0" '
        f'data-comment="{comment}" data-id="{corr_id}" '
        f'aria-label="{aria_label}">'
        f'<span class="original">{original}</span>'
    ]
    if corrected:
        parts.append(f'<span class="corrected" aria-hidden="true">{corrected}</span>')
    parts.append(f'<span class="margin-note sr-only">{comment}</span></span>')
    return "".join(parts)


def _needs_word_boundary(s: str) -> bool:
    return bool(s) and (s[0].isalnum() or s[0] == "_" or s[-1].isalnum() or s[-1] == "_")


def apply_correction_to_line(line: str, corr: dict) -> tuple[str, bool]:
    """Replace the first matching occurrence of ``corr['original']`` with markup.

    Uses word boundaries when the original starts/ends with a word character so
    that ``Vivian`` doesn't match inside ``Viviana``. Returns ``(new_line, applied)``.
    """
    original = html.escape(corr["original"])
    if not original:
        return line, False

    markup = build_correction_markup(corr)

    if _needs_word_boundary(original):
        pattern = r"(?<!\w)" + re.escape(original) + r"(?!\w)"
        new_line, n = re.subn(pattern, lambda m: markup, line, count=1)
        if n > 0:
            return new_line, True

    if original in line:
        return line.replace(original, markup, 1), True

    return line, False
