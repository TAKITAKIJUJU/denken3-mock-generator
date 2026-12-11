import pytest

from denken3.attempt_state import Attempt,ResponseSlot


def slot(key,points):
    return ResponseSlot(key,points,frozenset(str(n) for n in range(1,6)),"1")


def test_optional_route_and_replay():
    attempt=Attempt([slot("a",90)],{"b": [slot("b",10)],"c":[slot("c",10)]},maximum=100,deadline=20)
    with pytest.raises(ValueError,match="optional route"):
        attempt.submit({"a":"1"},now=10)
    with pytest.raises(ValueError,match="outside"):
        attempt.submit({"a":"1","c":"1"},selected="b",now=10)
    assert attempt.submit({"a":"1","c":"1"},selected="c",now=19)["score"]==100
    with pytest.raises(ValueError,match="already final"):
        attempt.submit({},now=20,selected="c")


def test_mixed_required_points_and_timeout():
    attempt=Attempt([slot("a",87),slot("b-a",6),slot("b-b",7)],{},maximum=100,deadline=20)
    with pytest.raises(ValueError,match="timed out"):
        attempt.submit({"a":"1"},now=20)
    assert attempt.submit({},now=21)=={"score":0,"maximum":100,"unanswered":3}
    partial=Attempt([slot("a",87),slot("b-a",6),slot("b-b",7)],{},maximum=100,deadline=20)
    assert partial.submit({"a":"1","b-b":"1"},now=10)["score"]==94


def test_saved_answers_survive_timeout_without_accepting_late_changes():
    attempt=Attempt([slot("a",90)],{"b":[slot("b",10)],"c":[slot("c",10)]},maximum=100,deadline=20)
    attempt.save({"a":"1"},selected="b",now=18)
    assert attempt.progress()=={"selected":"b","answers":{"a":"1"},"final":False}
    with pytest.raises(ValueError,match="timed out"):
        attempt.submit({},selected="c",now=21)
    assert attempt.submit({},now=21)["score"]==90
