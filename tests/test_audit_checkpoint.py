import json

import pytest

from denken3.audit_checkpoint import BASE, BASE_SHA, PAPERS, REQUIRED, inventory, verify_tree
from denken3.catalog.checkpoint import CheckpointError
from denken3.knowledge.store import KnowledgeStore


def test_batch_private_checkpoint_rejects_added_and_changed_members(tmp_path):
    for name in REQUIRED - {"workbench.sqlite3"}:
        (tmp_path/name).write_text("fixture")
    KnowledgeStore(tmp_path/"workbench.sqlite3")
    for p in PAPERS:
        (tmp_path/p/"staged").mkdir(parents=True)
        (tmp_path/p/"staged/demo.json").write_text("{}")
        (tmp_path/p/"blind.html").write_text("<p>Fixture</p>")
        (tmp_path/p/"workspace.json").write_text('{"inputs":[{"id":"demo"}]}')
    manifest = {"format":"three-subject-followup-v1","commit":"a"*40,"baseline":[BASE,BASE_SHA],
                "files":inventory(tmp_path)}
    (tmp_path/"manifest.json").write_text(json.dumps(manifest))
    assert verify_tree(tmp_path)["files_verified"] == 19
    (tmp_path/"old-power/staged/demo.json").write_text('{"changed":true}')
    with pytest.raises(CheckpointError, match="manifest differs"):
        verify_tree(tmp_path)
    (tmp_path/"forbidden.pem").write_text("test bytes")
    with pytest.raises(CheckpointError, match="unknown"):
        verify_tree(tmp_path)
