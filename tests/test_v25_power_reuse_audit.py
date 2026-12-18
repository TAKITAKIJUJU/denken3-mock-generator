"""Negative controls for the offline inventory probe. No real source materials."""
from hashlib import sha256
import os
import pytest

from tools.v25_power_reuse_audit import TOPIC, _checked_frame, _declared, _pinned, _save_new, audit


def test_pinned_loader_rejects_changed_bytes(tmp_path):
    p = tmp_path / "fixture.json"
    p.write_bytes(b'{"x":7}')
    digest = sha256(p.read_bytes()).hexdigest()
    assert _pinned(p, digest) == {"x": 7}
    p.write_bytes(b'{"x":8}')
    with pytest.raises(ValueError, match="pin mismatch"):
        _pinned(p, digest)


def test_no_b_in_a_domain_ceiling_and_no_category_aliasing():
    inventory = dict(_declared())
    assert len(inventory) == 31
    assert "pw_turbine_pair" not in inventory and "pw_feeder_pair" not in inventory
    assert set(TOPIC) <= inventory.keys()
    assert len(TOPIC) == 8
    assert "pw_cycle" not in TOPIC and "pw_qbank" not in TOPIC
    assert TOPIC["pw_steam_input"] == "power:汽力発電"


@pytest.mark.parametrize(("seed", "draws"), [(True, 1), (3, 0), (-1, 1), (3, 9), (2**64-1, 2)])
def test_invalid_seed_range_never_opens_corpus(seed, draws):
    with pytest.raises(ValueError, match="bounded seed"):
        audit(*([None] * 4), exam_sha256=None, practice_sha256=None, seed=seed, draws=draws)


def test_output_new_private_nonrepo_and_no_overwrite(tmp_path):
    userdir = tmp_path / "user"
    userdir.mkdir(mode=0o700)
    p = userdir / "out.json"
    _save_new(p, {"n": 3})
    assert p.stat().st_mode & 0o777 == 0o600
    before = p.read_bytes()
    with pytest.raises(FileExistsError):
        _save_new(p, {"n": 4})
    assert p.read_bytes() == before
    (userdir / "link").symlink_to(p)
    with pytest.raises(FileExistsError):
        _save_new(userdir / "link", {"n": 4})
    os.chmod(userdir, 0o755)
    with pytest.raises(ValueError, match="owner-only"):
        _save_new(userdir / "new", {})


def test_checkout_blocks_repository_other_repository_and_symlink_to_them(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="inside checkout"):
        _save_new(repo / "no", {}, root=repo)
    (repo / ".git").mkdir()
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/work\n")
    linked = tmp_path / "linked"
    linked.symlink_to(repo, target_is_directory=True)
    with pytest.raises(ValueError, match="Git checkout"):
        _save_new(linked / "no", {})
    assert not (repo / "no").exists()


def test_active_frame_must_be_recognized_and_from_right_corpus():
    with pytest.raises(ValueError, match="active frame"):
        _checked_frame({"subject":"theory"}, "original", "pin")
    fake = dict(schema="v25-sector-set/1",presentation="learner",subject="power",mode="practice",
                approval="isolated_only",field="distribution",law_date=None,max_points=25,
                duration_minutes=None,evidence={"corpus_count":538})
    with pytest.raises(ValueError, match="receipt or corpus"):
        _checked_frame(fake, "practice", "pin")
