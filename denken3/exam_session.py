"""Versioned scoring profiles for the three subjects and a technical UI preview."""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from .exam import ENV, build
from .models import ID, Model, Positive, Text


class SessionProfile(Model):
    id: ID
    revision: Positive
    subject: Literal["theory", "power", "law"]
    session: date
    minutes: Positive
    paper_url: Text
    answers_url: Text
    rules_state: Literal["recorded-topic-and-scoring", "provisional"]
    legal_reference_day: date | None = None
    a: tuple[Positive, ...]
    required_b: tuple[tuple[Positive, Positive], ...]
    optional_b: tuple[tuple[Positive, Positive], ...] = ()
    maximum: Positive = 100

    @model_validator(mode="after")
    def all_paths_have_same_maximum(self):
        mandatory = sum(self.a) + sum(sum(pair) for pair in self.required_b)
        if not self.a or any(mandatory + sum(pair) != self.maximum for pair in self.optional_b or ((0, 0),)):
            raise ValueError("scoring routes have different maxima")
        if len(self.optional_b) == 1:
            raise ValueError("selection must have at least two alternatives")
        if self.legal_reference_day and self.subject != "law":
            raise ValueError("only law has a statutory reference day")
        return self

    @property
    def targets(self):
        return len(self.a) + 2 * (len(self.required_b) + len(self.optional_b))

    @property
    def graded_targets(self):
        return len(self.a) + 2 * (len(self.required_b) + bool(self.optional_b))


def _profile(subject, number, minutes, a, required_b, **kwargs):
    root = "https://www.shiken.or.jp/chief/upload/20250831_ch_third"
    return SessionProfile(id=f"{subject}-r7-upper", revision=1, subject=subject, session=date(2025, 8, 31),
                          minutes=minutes, paper_url=f"{root}_q{number}.pdf", answers_url=f"{root}_a{number}.pdf",
                          a=a, required_b=required_b, **kwargs)


THEORY = _profile("theory", "01", 90, (5,) * 14, ((5, 5),) * 2, optional_b=((5, 5),) * 2,
                  rules_state="recorded-topic-and-scoring")
POWER = _profile("power", "02", 90, (5,) * 14, ((5, 5),) * 3, rules_state="provisional")


def technical_preview(rules, entries, *, minutes=90):
    """Extend the existing fixture view without changing the frozen release renderer."""
    if type(minutes) is not int or not 1 <= minutes <= 100:
        raise ValueError("invalid preview time")
    _, html, _ = build(rules, entries)
    controls = ENV.get_template("practice-controls.html.j2").render(minutes=minutes)
    # The fixed renderer owns the outer document. The controls use its existing
    # form, result and retry interfaces and are never attached to a release.
    main, end = html.rsplit("</main>", 1)
    return main + controls + "</main>" + end
