#!/usr/bin/env bash
# preview_pages.sh — render PDF pages to PNG so you can LOOK at the result.
# Usage: preview_pages.sh file.pdf [first_page] [last_page]   (default 1..4)
# Output: file-page-N.png next to the PDF (pdftoppm zero-pads N on long
# documents, e.g. -page-01.png). Open them and check CHECKLIST.md before
# handing the PDF over.
set -euo pipefail
if [ $# -lt 1 ]; then
  echo "usage: $0 file.pdf [first_page] [last_page]" >&2
  exit 2
fi
pdf="$1"; first="${2:-1}"; last="${3:-4}"
out="${pdf%.pdf}-page"
rm -f "${out}"-*.png   # don't list PNGs left over from an earlier build
if command -v pdftoppm >/dev/null; then
  pdftoppm -png -r 80 -f "$first" -l "$last" "$pdf" "$out"
else
  python3 - "$pdf" "$first" "$last" "$out" <<'PY'
import sys, fitz  # pip install pymupdf
pdf, a, b, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
d = fitz.open(pdf)
for i in range(a - 1, min(b, len(d))):
    d[i].get_pixmap(dpi=80).save(f"{out}-{i+1}.png")
PY
fi
ls -1 "${out}"-*.png
