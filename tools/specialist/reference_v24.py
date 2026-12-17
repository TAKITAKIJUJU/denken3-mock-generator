"""Local-only v2.4 reference input and audit adapter. Never package the bank."""
import json
from pathlib import Path

from tools.production_cbt import validate_slot
from .review_tabs import validate_all_topics_parity


class Reference:
    def __init__(self, root):
        data = Path(root) / "data"
        mapping = json.loads((data / "integration_mapping.json").read_text())
        self.style = json.loads((data / "explanation_style_spec.json").read_text())
        self.records = {}
        for name in ("formulas_and_models", "knowledge_facts_and_traps"):
            for line in (data / (name + ".jsonl")).read_text().splitlines():
                row = json.loads(line)
                if row["id"] in self.records:
                    raise ValueError("duplicate reference")
                self.records[row["id"]] = row
        self.routes = {x["ref_id"]: x for x in mapping["entries"]}
        if self.routes.keys() != self.records.keys() or len(self.routes) != len(mapping["entries"]):
            raise ValueError("reference coverage")

    def audit(self, ref, item, easy_html, tactical_html):
        if self.routes[ref]["subject"] != item["subject"] or not all((easy_html, tactical_html)):
            raise ValueError("reference subject or rendered panels")
        validate_slot(item)
        validate_all_topics_parity(item, item["tabs"])
        if item["subject"] == "law" and not item.get("law_verified"):
            if not item.get("unverified_law") or "現行法令未確認（改正注意）" not in item["basis"]:
                raise ValueError("missing law warning")
        return {**item, "id": ref, "stem_html": item["stem"],
                self.style["tab_b_spec"]["key"]: easy_html,
                self.style["tab_a_spec"]["key"]: tactical_html}
