import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import audit_colab_proposals as A  # noqa: E402


def gov(**kw):
    g = {"approval_status": A.APPROVAL, "auto_apply_prohibited": True,
         "requires_independent_audit_by": "Codex",
         "source_commit_sha": A.PINNED_SHA, "corpus_pack_sha256": A.CORPUS_SHA}
    g.update(kw)
    return g


def make(d: Path, **gkw):
    w = lambda n, o: (d / n).write_text(json.dumps(o), encoding="utf-8")
    w("manifest.json", {"governance": gov(**gkw), "pinned_commit_sha": A.PINNED_SHA})
    w("solver_tuning_3forms.json", {"governance": gov(), "weight": 0.5})
    w("golden_param_ranges.json", {"governance": gov(), "r": {"lo": 1, "hi": 2}})
    w("semantic_audit_summary.json", {"governance": gov(), "theory": {"review_flagged_pairs_sample_ids_only": ["a-b", "c-d"]}})
    w("diversity_thresholds.json", {"governance": gov(), "t": 0.8})
    w("llm_audit_report.json", {
        "governance": gov(), "opamp_noninv_iin_intentional_hold_verified": True,
        "summary": {"audited_items": 2},
        "items": [
            {"id": "x1", "route": "r1", "stage_a": {"stem": "SECRET"}, "flagged_for_review": True,
             "stage_b": {"distractor_correction_accuracy_score": 2, "improvement_tags": ["t"]}},
            {"id": "x2", "route": "r2", "stage_b": {"distractor_correction_accuracy_score": 5}}]})


def run(tmp_path, *extra):
    return A.main([str(tmp_path), "--md-out", str(tmp_path / "o.md"),
                   "--json-out", str(tmp_path / "o.json"), *extra])


def test_ok_and_no_private(tmp_path):
    make(tmp_path)
    assert run(tmp_path) == 0
    out = json.loads((tmp_path / "o.json").read_text())
    assert out["governance"]["auto_apply_prohibited"] is True
    assert out["review_items"]["nb04"]["flagged_count"] == 1
    assert out["review_items"]["nb03"]["pair_ids"] == ["a-b", "c-d"]
    assert "SECRET" not in (tmp_path / "o.json").read_text() + (tmp_path / "o.md").read_text()


def test_bad_sha(tmp_path):
    make(tmp_path, source_commit_sha="0" * 40)
    assert run(tmp_path) == 1


def test_auto_apply_false(tmp_path):
    make(tmp_path, auto_apply_prohibited=False)
    assert run(tmp_path) == 1


def test_missing_governance(tmp_path):
    make(tmp_path)
    (tmp_path / "manifest.json").write_text("{}")
    assert run(tmp_path) == 1
