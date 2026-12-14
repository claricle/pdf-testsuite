#!/usr/bin/env python3
"""Generate the synthetic corpus fixtures, byte-exactly and deterministically.

Every fixture is hand-assembled from string templates with computed xref
offsets, so the output is stable across machines and Python versions.
Run from the repository root:  python3 script/generate-synthetic.py
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SYNTHETIC = ROOT / "corpus" / "synthetic"


def build_pdf(objects, trailer, version="1.7", leading=b"", eol=b"\n"):
    """Assemble a classic-xref PDF from `oid, gen, body` tuples."""
    out = bytearray(leading)
    out += b"%PDF-" + version.encode() + eol
    offsets = []
    for oid, gen, body in objects:
        offsets.append(len(out))
        out += b"%d %d obj\n" % (oid, gen) + body + eol + b"endobj\n"
    xref_position = len(out)
    out += b"xref\n0 %d\n" % (len(objects) + 1)
    out += b"0000000000 65535 f\n"
    for offset in offsets:
        out += b"%010d 00000 n\n" % offset
    out += b"trailer\n" + trailer + eol
    out += b"startxref\n%d\n%%%%EOF\n" % xref_position
    return bytes(out)


def catalog(pages_oid):
    return b"<< /Type /Catalog /Pages %d 0 R >>" % pages_oid


def pages(kids, count=None):
    count = len(kids) if count is None else count
    kids_text = b" ".join(b"%d 0 R" % kid for kid in kids)
    return b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids_text, count)


def page(parent_oid):
    return b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] >>" % parent_oid


FIXTURES = {}


# 1. The classic minimal file: catalog, pages tree, one page.
FIXTURES["minimal-classic.pdf"] = build_pdf(
    [(1, 0, catalog(2)), (2, 0, pages([3])), (3, 0, page(2))],
    b"<< /Size 4 /Root 1 0 R >>",
)

# 2. A stream whose payload ends with CR: the self-validating /Length keeps
#    that byte, and exactly one EOL is stripped before endstream.
stream_body = b"stream\na\rB\nendstream"
FIXTURES["stream-self-validating-length.pdf"] = build_pdf(
    [
        (1, 0, catalog(2)),
        (2, 0, pages([])),
        (3, 0, b"<< /Length 3 >>\n" + stream_body),
    ],
    b"<< /Size 4 /Root 1 0 R >>",
)

# 3. A stream whose /Length lies: the scanner fallback applies and exactly
#    one EOL is stripped from the scanned span.
FIXTURES["stream-scan-fallback.pdf"] = build_pdf(
    [
        (1, 0, catalog(2)),
        (2, 0, pages([])),
        (3, 0, b"<< /Length 2 >>\nstream\npayload bytes\nendstream"),
    ],
    b"<< /Size 4 /Root 1 0 R >>",
)

# 4. Literal-string escapes: CRLF-style escapes, nested parens, octal
#    (three digits, masked to one octet), and an escaped backslash.
FIXTURES["string-escapes.pdf"] = build_pdf(
    [
        (1, 0, catalog(2)),
        (2, 0, pages([])),
        (
            3,
            0,
            b"<< /Title (Hello\\nWorld \\050paren\\051 \\\\backslash \\777octal) >>",
        ),
    ],
    b"<< /Size 4 /Root 1 0 R >>",
)

# 5. Name escapes and a hexadecimal string with an odd nibble count.
FIXTURES["name-and-hex-escapes.pdf"] = build_pdf(
    [
        (1, 0, b"<< /A#20B /X#23Y >>"),
        (
            2,
            0,
            b"<< /Type /Catalog /Pages 3 0 R /ID [<DEADBEEF0> <CAFEBABE>] >>",
        ),
        (3, 0, pages([])),
    ],
    b"<< /Size 4 /Root 2 0 R >>",
)

# 6. Comments and unusual whitespace everywhere a token boundary allows.
FIXTURES["comments-and-whitespace.pdf"] = build_pdf(
    [
        (
            1,
            0,
            b"<< % a comment inside the dict\n/Type /Catalog /Pages 2 0 R >>",
        ),
        (2, 0, pages([])),
        (3, 0, page(2)),
    ],
    b"<< /Size 4 /Root 1 0 R >>",
)

# 7. Empty arrays and dictionaries, and the three scalar keywords.
FIXTURES["empty-structures.pdf"] = build_pdf(
    [
        (1, 0, b"<< /Empty [] /EmptyDict << >> /N null /T true /F false >>"),
        (2, 0, pages([])),
        (
            3,
            0,
            b"<< /Type /Catalog /Pages 2 0 R /Box [] /Names << >> >>",
        ),
    ],
    b"<< /Size 4 /Root 3 0 R >>",
)

# 8. Two xref subsections: a free header entry and a gap in the numbering.
FIXTURES["multi-subsection-xref.pdf"] = build_pdf(
    [(4, 0, catalog(2)), (5, 0, pages([])), (6, 0, page(5))],
    b"<< /Size 7 /Root 4 0 R >>",
)
# Rewrite the xref of fixture 8 with subsections by hand.
_fix = FIXTURES["multi-subsection-xref.pdf"]
_mark = _fix.index(b"xref")
_offsets = []
_cursor = _fix.index(b"%PDF-")
for _body in (b"4 0 obj", b"5 0 obj", b"6 0 obj"):
    _cursor = _fix.index(_body, _cursor)
    _offsets.append(_cursor)
FIXTURES["multi-subsection-xref.pdf"] = (
    _fix[:_mark]
    + b"xref\n0 1\n0000000000 65535 f\n4 3\n"
    + b"".join(b"%010d 00000 n\n" % o for o in _offsets)
    + _fix[_fix.index(b"trailer"):]
)

# 9. Leading garbage before the header (Acrobat tolerance).
FIXTURES["leading-garbage.pdf"] = build_pdf(
    [(1, 0, catalog(2)), (2, 0, pages([])), (3, 0, page(2))],
    b"<< /Size 4 /Root 1 0 R >>",
    leading=b"% junk comment\r\n\xff\xfe binary noise\r\n",
)

# 10. (invalid) Objects but no startxref: the structure cannot be walked.
FIXTURES["missing-startxref.pdf"] = (
    b"%%PDF-1.7\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
)

# 11. (invalid) A literal string that never closes.
FIXTURES["unterminated-string.pdf"] = (
    b"%%PDF-1.7\n"
    b"1 0 obj\n<< /Type /Catalog /Title (never closed >>\nendobj\n"
    b"startxref\n9\n%%EOF\n"
)

# 12. (invalid) Malformed number text where a value is expected.
FIXTURES["malformed-number.pdf"] = (
    b"%%PDF-1.7\n"
    b"1 0 obj\n<< /Type 1.2.3 /Pages 2 0 R >>\nendobj\n"
    b"startxref\n9\n%%EOF\n"
)


def main() -> None:
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    for name, content in sorted(FIXTURES.items()):
        (SYNTHETIC / name).write_bytes(content)
    print(f"wrote {len(FIXTURES)} synthetic fixtures into {SYNTHETIC}")


if __name__ == "__main__":
    main()
