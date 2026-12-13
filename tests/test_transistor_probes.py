from fractions import Fraction
from hashlib import sha256
import json

import pytest

from denken3.models import canonical
from denken3.theory.transistor_probes import BJT, FET, generate_probe


@pytest.mark.parametrize("name", [BJT, FET])
def test_seeded_transistor_model_and_display_bind(name):
    choices=[]
    for seed in (0,1,2,3,2187,2**31-1):
        blind, opened=generate_probe(name,seed)
        assert (blind,opened)==generate_probe(name,seed)
        assert blind["prompt"].count("最も近い")==1 and "［mA］" in blind["prompt"]
        assert set(blind)=={"stem","figure","prompt","options"}
        assert opened["input"]==sha256(canonical(blind)).hexdigest()
        opts=[Fraction(x) for x in blind["options"]]
        assert len(opts)==5 and opts==sorted(set(opts))
        exact=Fraction(opened["exact"])
        assert opts[opened["choice"]-1]==min(opts,key=lambda x:abs(x-exact))
        assert opened["release"]=="HOLD"
        assert len(opened["rationales"])==5
        choices.append(json.dumps(blind,ensure_ascii=False))
    assert len(set(choices))>2


@pytest.mark.parametrize("name,seed",[(BJT,True),(BJT,-1),(FET,2**31),("unknown",1)])
def test_probe_rejects_unbounded_or_unknown_input(name,seed):
    with pytest.raises(ValueError,match="invalid recipe or seed"):
        generate_probe(name,seed)
