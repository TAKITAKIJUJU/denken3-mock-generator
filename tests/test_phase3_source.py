import pytest
from denken3.phase3_source import parse_key_column, key_shape, R7_LAW, R7_THEORY


def test_private_key_column_normalizes_and_ignores_only_non_question_rows():
    assert parse_key_column('見出し\n問１  ２  5\n問２（ａ）  １  ６', with_points=True)=={(1,"main"):(2,5),(2,"a"):(1,6)}


@pytest.mark.parametrize("raw", ["問1 1 5\n問1 2 5","問2 2","問3 9 5","問4(a) 2 5 1","見出しのみ"])
def test_explicitly_rejects_incomplete_or_duplicated_key_columns(raw):
    with pytest.raises(ValueError):
        parse_key_column(raw,with_points=True)


@pytest.mark.parametrize("profile", [R7_THEORY,R7_LAW])
def test_key_contract_does_not_accept_other_points_or_a_missing_b(profile):
    rules=profile.rules()
    sample={(int(s["number"]),r):(1,p) for s in rules["slots"]
            for r,p in zip(("main",) if s["section"]=="A" else ("a","b"),s["points"],strict=True)}
    key_shape(profile,sample,with_points=True)
    bad=sample.copy()
    bad[next(reversed(bad))]=(1,1)
    with pytest.raises(ValueError):
        key_shape(profile,bad,with_points=True)
    bad.pop(next(reversed(bad)))
    with pytest.raises(ValueError):
        key_shape(profile,bad,with_points=True)
