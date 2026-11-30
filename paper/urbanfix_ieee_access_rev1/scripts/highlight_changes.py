"""Mark the changes of the revised manuscript with yellow highlights.

IEEE Access asks for the revised manuscript "with all individual changes highlighted
(preferably with the yellow highlight tool within the pdf file)". This script compares
the words of the submitted PDF with the words of the revised PDF and adds a yellow
highlight annotation over every word of the revision that is new or changed. The
revised PDF itself is not re-typeset, so the highlighted copy has exactly the pages of
the clean manuscript. Deleted text cannot be highlighted in the revision and is not shown.

Method:
- Words are read in content order from both PDFs and normalised (case, ligatures,
  quotes, dashes, end punctuation). A word hyphenated across a line break is joined.
- Running heads, page footers and the template's placeholder lines are left out.
- difflib finds the longest matching runs. Words in inserted or replaced runs are
  highlighted. An unchanged run shorter than MIN_KEEP words that sits between two
  changes is highlighted too, so a rewritten sentence that happens to reuse "of the"
  is marked as one change rather than as speckles.

Needs PyMuPDF (pip install pymupdf).

    python paper/urbanfix_ieee_access_rev1/scripts/highlight_changes.py

Defaults: submitted = paper/urbanfix_ieee_access/UrbanFix_IEEE_Access_with_Bios.pdf,
revised = paper/urbanfix_ieee_access_rev1/UrbanFix_IEEE_Access_rev1.pdf,
output = paper/urbanfix_ieee_access_rev1/UrbanFix_IEEE_Access_rev1_highlighted.pdf.
"""

import argparse
import difflib
import re
import unicodedata
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
OLD = ROOT / "paper/urbanfix_ieee_access/UrbanFix_IEEE_Access_with_Bios.pdf"
NEW = ROOT / "paper/urbanfix_ieee_access_rev1/UrbanFix_IEEE_Access_rev1.pdf"
OUT = ROOT / "paper/urbanfix_ieee_access_rev1/UrbanFix_IEEE_Access_rev1_highlighted.pdf"

MIN_KEEP = 3
YELLOW = (1.0, 0.92, 0.0)

# Lines that belong to the page template, not to the text.
SKIP_LINE = re.compile(
    r"^(VOLUME \d+, \d{4}\s*\d*|\d+\s*VOLUME \d+, \d{4}|P\. Pancholi et al\.:.*|"
    r"Date of publication xxxx.*|Digital Object Identifier 10\.1109/ACCESS.*)$"
)

TRANS = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"', "′": "'",
    "–": "-", "—": "-", "−": "-", " ": " ",
})


def norm(word):
    w = unicodedata.normalize("NFKC", word).translate(TRANS).lower()
    return w.strip(".,;:!?()[]{}\"'")


def read_words(path):
    """Return a list of (key, page_no, rect) in content order."""
    doc = pymupdf.open(path)
    out = []
    for pno, page in enumerate(doc):
        words = page.get_text("words")
        lines = {}
        for w in words:
            lines.setdefault((w[5], w[6]), []).append(w)
        skip = {k for k, ws in lines.items()
                if SKIP_LINE.match(" ".join(x[4] for x in ws).strip())}
        pending = None  # first half of a word hyphenated at a line end
        for i, w in enumerate(words):
            if (w[5], w[6]) in skip:
                continue
            text, rect = w[4], pymupdf.Rect(w[:4])
            nxt = words[i + 1] if i + 1 < len(words) else None
            if pending is not None:
                key = norm(pending[0][:-1] + text)
                out.append((key, pno, pending[1]))
                out.append((key, pno, rect))
                pending = None
                continue
            ends_line = nxt is None or (nxt[5], nxt[6]) != (w[5], w[6])
            if text.endswith("-") and len(text) > 2 and ends_line and nxt is not None:
                pending = (text, rect)
                continue
            key = norm(text)
            if key:
                out.append((key, pno, rect))
    doc.close()
    return out


def changed_flags(old_keys, new_keys):
    sm = difflib.SequenceMatcher(None, old_keys, new_keys, autojunk=False)
    flags = [False] * len(new_keys)
    ops = sm.get_opcodes()
    for tag, _, _, j1, j2 in ops:
        if tag in ("insert", "replace"):
            for j in range(j1, j2):
                flags[j] = True
    # Fill short unchanged islands between two changes.
    for k, (tag, _, _, j1, j2) in enumerate(ops):
        if tag != "equal" or j2 - j1 >= MIN_KEEP:
            continue
        before = k > 0 and ops[k - 1][0] in ("insert", "replace", "delete")
        after = k + 1 < len(ops) and ops[k + 1][0] in ("insert", "replace", "delete")
        if before and after:
            for j in range(j1, j2):
                flags[j] = True
    return flags


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--old", type=Path, default=OLD)
    ap.add_argument("--new", type=Path, default=NEW)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    old = read_words(args.old)
    new = read_words(args.new)
    flags = changed_flags([w[0] for w in old], [w[0] for w in new])

    doc = pymupdf.open(args.new)
    # Merge the rectangles of neighbouring changed words on one line into one highlight.
    per_page = {}
    for (key, pno, rect), changed in zip(new, flags):
        if changed:
            per_page.setdefault(pno, []).append(rect)
    n_annots = 0
    for pno, rects in per_page.items():
        page = doc[pno]
        merged = []
        for r in rects:
            last = merged[-1] if merged else None
            same_line = last is not None and abs(last.y0 - r.y0) < 2 and abs(last.y1 - r.y1) < 2
            if same_line and 0 <= r.x0 - last.x1 < 8:
                last.include_rect(r)
            else:
                merged.append(pymupdf.Rect(r))
        for r in merged:
            annot = page.add_highlight_annot(r)
            annot.set_colors(stroke=YELLOW)
            annot.set_info(title="Revision", content="New or changed in the revision")
            annot.update()
            n_annots += 1
    doc.set_metadata({**doc.metadata,
                      "title": "UrbanFix, revised manuscript with changes highlighted"})
    doc.save(args.out, garbage=3, deflate=True)
    doc.close()

    n_changed = sum(flags)
    print(f"submitted: {len(old)} words; revised: {len(new)} words")
    print(f"highlighted: {n_changed} words ({100 * n_changed / len(new):.1f} %) "
          f"in {n_annots} highlights on {len(per_page)} pages")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
