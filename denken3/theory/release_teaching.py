"""Bind the checked explanation edition to a future signed release."""

from pathlib import Path

from ..catalog.checkpoint import sha256_file
from ..circuits import SVG
from ..exam import ENV, ROOT, explanation, part_number, trusted
from ..models import digest
from . import teaching_revision


def solution_block(entries):
    solutions = []
    for name, entry in entries.items():
        item = entry.item
        solutions.append({
            "id": name, "figure": trusted(entry.result["solution_figure"], SVG, "svg"),
            "parts": [{"id": p.id, "number": part_number(item, n),
                       **teaching_revision.revise(item, p, explanation(entry, p))}
                      for n,p in enumerate(item.parts)],
        })
    return ENV.get_template("release-teaching.html.j2").render(solutions=solutions)


def teaching_binding(entries):
    return {"edition": teaching_revision.VERSION,
            "content_sha256": digest(solution_block(entries)),
            "template_sha256": sha256_file(ROOT / "templates/release-teaching.html.j2"),
            "implementation_sha256": sha256_file(Path(teaching_revision.__file__))}


def apply(html, entries):
    first = html.index("<template data-solution=")
    end = html.index('<script type="application/json" id="exam-data">', first)
    # Only the trusted inert explanation region is replaced. Questions, JS, and
    # scoring data remain those emitted by the current approved exam builder.
    return html[:first] + solution_block(entries) + "\n" + html[end:]
