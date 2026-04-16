"""Diff utilities for extracting corrections from two text revisions."""

from __future__ import annotations

import difflib
import re
from typing import List, Tuple


def _tokenize(text: str) -> List[str]:
    return re.findall(r"\S+|\s+", text)


def compute_word_diff(original: str, corrected: str) -> List[Tuple[str, str]]:
    """Word-level diff between two strings.

    Returns ``[(op, text), ...]`` where ``op`` is ``"equal"``, ``"delete"``,
    or ``"insert"``. Whitespace is preserved inside each token run.
    """
    orig_tokens = _tokenize(original)
    corr_tokens = _tokenize(corrected)

    matcher = difflib.SequenceMatcher(None, orig_tokens, corr_tokens)
    result: List[Tuple[str, str]] = []

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            result.append(("equal", "".join(orig_tokens[i1:i2])))
        elif op == "replace":
            result.append(("delete", "".join(orig_tokens[i1:i2])))
            result.append(("insert", "".join(corr_tokens[j1:j2])))
        elif op == "delete":
            result.append(("delete", "".join(orig_tokens[i1:i2])))
        elif op == "insert":
            result.append(("insert", "".join(corr_tokens[j1:j2])))

    return result


def extract_corrections_from_diff(original_text: str, corrected_text: str) -> List[dict]:
    """Compare two texts paragraph-by-paragraph and emit one correction per word change.

    Each correction is a dict with keys: ``original``, ``corrected``,
    ``context_before``, ``context_after``, ``comment``, ``diff_line`` (1-based
    line number in ``corrected_text``).
    """
    from manuscript_proofread.corrections import auto_comment

    orig_lines = original_text.strip().split("\n")
    corr_lines = corrected_text.strip().split("\n")

    matcher = difflib.SequenceMatcher(None, orig_lines, corr_lines)
    corrections: List[dict] = []

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op != "replace":
            continue
        for oi, ci in zip(range(i1, i2), range(j1, j2)):
            orig_para = orig_lines[oi]
            corr_para = corr_lines[ci]
            word_diff = compute_word_diff(orig_para, corr_para)

            for idx, (dtype, text) in enumerate(word_diff):
                if dtype != "delete":
                    continue
                insert_text = ""
                if idx + 1 < len(word_diff) and word_diff[idx + 1][0] == "insert":
                    insert_text = word_diff[idx + 1][1]

                before = ""
                after = ""
                for bi in range(idx - 1, -1, -1):
                    if word_diff[bi][0] == "equal":
                        words = word_diff[bi][1].strip().split()
                        before = " ".join(words[-6:])
                        break
                for ai in range(idx + 1, len(word_diff)):
                    if word_diff[ai][0] == "equal":
                        words = word_diff[ai][1].strip().split()
                        after = " ".join(words[:6])
                        break

                corrections.append(
                    {
                        "original": text.strip(),
                        "corrected": insert_text.strip(),
                        "context_before": before,
                        "context_after": after,
                        "comment": auto_comment(text.strip(), insert_text.strip()),
                        "diff_line": ci + 1,
                    }
                )

    return corrections
