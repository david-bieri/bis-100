"""Text extraction that repairs letter-spaced OCR in the 2005 BIS scans.

About 40 scanned reports (1933-1987, mostly even years in English and odd years in French)
carry an OCR layer in which many words are set as "t h e q u e s t i o n": the OCR engine wrote a
space glyph between every letter of letter-spaced (justified) lines. The geometry tells the
two kinds of space apart: a spurious space is followed by the next letter with no gap, a real
word space is followed by a visible gap (about 5 pt at 9 pt type). `page_text_fixed` rebuilds
each line from its characters, keeping a space only when the gap after it is wider than
GAP * font size, and returns (blocks, n_dropped) where blocks mimic page.get_text("blocks").
The rule is applied only to lines where most tokens are single letters, so born-digital pages
(whose space glyphs also butt onto the next letter) and clean scan lines pass through unchanged."""
import re

GAP = 0.12  # fraction of the font size


def _line_text(line):
    """Rebuild a line; inside runs of 3+ single-letter tokens, drop space glyphs that butt onto
    the next letter (gap < GAP * font size). Everything else is kept exactly as extracted."""
    chars = [c for s in line["spans"] for c in s["chars"]]
    if not chars:
        return "", 0
    size = max((s["size"] for s in line["spans"]), default=9.0) or 9.0
    plain = "".join(c["c"] for c in chars)
    # token index of every char; tokens are maximal non-space runs
    tok_of, toks, cur = [], [], None
    for k, ch in enumerate(plain):
        if ch == " ":
            tok_of.append(None)
            cur = None
        else:
            if cur is None:
                toks.append([k, k])
                cur = len(toks) - 1
            toks[cur][1] = k
            tok_of.append(cur)
    single = [t[0] == t[1] and plain[t[0]].isalpha() for t in toks]
    in_run = [False] * len(toks)
    # MuPDF often cuts a letter-spaced short word ("o f", "t o") into a line of its own
    min_run = 2 if toks and all(single) else 3
    k = 0
    while k < len(toks):
        if single[k]:
            j = k
            while j + 1 < len(toks) and single[j + 1]:
                j += 1
            if j - k + 1 >= min_run:
                for x in range(k, j + 1):
                    in_run[x] = True
            k = j + 1
        else:
            k += 1
    out, dropped = [], 0
    for k, c in enumerate(chars):
        if c["c"] == " " and 0 < k < len(chars) - 1:
            prev_t = tok_of[k - 1]
            nxt_t = tok_of[k + 1]
            if prev_t is not None and nxt_t is not None and (in_run[prev_t] or in_run[nxt_t]):
                gap = chars[k + 1]["bbox"][0] - c["bbox"][2]
                if gap < GAP * size and plain[k - 1].isalpha() and plain[k + 1].isalpha():
                    dropped += 1
                    continue
        out.append(c["c"])
    return re.sub(r" {2,}", " ", "".join(out)), dropped


def page_blocks_fixed(page):
    """Like page.get_text("blocks") (x0, y0, x1, y1, text) but with letter-spacing repaired."""
    blocks, dropped = [], 0
    for b in page.get_text("rawdict")["blocks"]:
        if b.get("type", 0) != 0:
            continue
        lines = []
        for l in b.get("lines", []):
            t, d = _line_text(l)
            dropped += d
            lines.append(t)
        x0, y0, x1, y1 = b["bbox"]
        blocks.append((x0, y0, x1, y1, "\n".join(lines)))
    return blocks, dropped


def page_text_fixed(page):
    blocks, dropped = page_blocks_fixed(page)
    return "\n".join(b[4] for b in blocks), dropped
