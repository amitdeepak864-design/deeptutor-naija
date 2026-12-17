#!/usr/bin/env bash
# Build a "naija-exams" knowledge base from the bundled JAMB/WAEC/NECO material
# (syllabus maps, exam facts, resources, starter question bank), plus any
# extra documents you own, e.g. official syllabus PDFs or past-question booklets.
#
# Usage:  scripts/naija/build_kb.sh [extra-docs-dir]
# Needs an embedding model configured in Settings (or `deeptutor init`).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SKILLS="$ROOT/deeptutor/skills/builtin"
KB_NAME="${KB_NAME:-naija-exams}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

copy() { # copy <src> <dest-name>
  cp "$1" "$STAGE/$2"
}
for f in "$SKILLS"/naija-exam-syllabus/references/*.md; do copy "$f" "syllabus-$(basename "$f")"; done
for f in "$SKILLS"/naija-exam-practice/references/questions/*.md; do
  [ "$(basename "$f")" = README.md ] && continue
  copy "$f" "questions-$(basename "$f")"
done
for s in jamb-utme-coach waec-wassce-coach naija-admission-planner; do
  for f in "$SKILLS/$s"/references/*.md; do copy "$f" "$s-$(basename "$f")"; done
done
if [ "${1:-}" != "" ]; then
  find "$1" -maxdepth 2 -type f \( -iname '*.pdf' -o -iname '*.md' -o -iname '*.txt' -o -iname '*.docx' \) \
    -exec cp {} "$STAGE/" \;
fi

echo "Creating knowledge base '$KB_NAME' from $(ls "$STAGE" | wc -l) documents…"
deeptutor kb create "$KB_NAME" --docs-dir "$STAGE"
echo "Done. Select '$KB_NAME' in chat (or pass --kb $KB_NAME to 'deeptutor run')."
