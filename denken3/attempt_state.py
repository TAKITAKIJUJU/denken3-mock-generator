"""Server-side scoring for isolated practice sessions.

No release route is defined here. A caller must establish a verified,
authorized paper before it can create a session.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ResponseSlot:
    id: str
    points: int
    choices: frozenset[str]
    correct: str

    def __post_init__(self):
        if self.points <= 0 or len(self.choices) != 5 or self.correct not in self.choices:
            raise ValueError("invalid scoring target")


class Attempt:
    def __init__(self, mandatory, alternatives, *, maximum, deadline):
        groups = [tuple(mandatory), *map(tuple, alternatives.values())]
        all_ids = [part.id for group in groups for part in group]
        if (not groups[0] or len(all_ids) != len(set(all_ids)) or len(alternatives) == 1
                or any(not group for group in groups)):
            raise ValueError("invalid attempt routes")
        points = sum(part.points for part in groups[0])
        if any(points+sum(p.points for p in group)!=maximum for group in (groups[1:] or [()])):
            raise ValueError("scoring route does not equal maximum")
        self._mandatory = groups[0]
        self._optional = dict(zip(alternatives,groups[1:],strict=True))
        self.maximum = maximum
        self.deadline = deadline
        self._result = None
        self._answers = {}
        self._selected = None

    def _route(self, selected):
        if self._optional:
            if selected not in self._optional:
                raise ValueError("choose one optional route")
            return (*self._mandatory,*self._optional[selected])
        if selected is not None:
            raise ValueError("this paper has no optional route")
        return self._mandatory

    def save(self, answers, *, selected=None, now, allow_unselected=False):
        """Replace the saved snapshot before the deadline without exposing solutions."""
        if self._result is not None:
            raise ValueError("attempt is already final")
        if now >= self.deadline:
            raise ValueError("attempt has timed out")
        if self._optional and selected is None and allow_unselected:
            if len({len(group) for group in self._optional.values()}) != 1:
                raise ValueError("unselected B routes must have the same response count")
            route = self._mandatory
        else:
            route = self._route(selected)
        active = {p.id:p for p in route}
        if any(key not in active or not isinstance(value,str) or value not in active[key].choices
               for key,value in answers.items()):
            raise ValueError("answer is outside the active scoring route")
        self._answers, self._selected = dict(answers), selected

    def progress(self):
        return {"selected":self._selected,"answers":self._answers.copy(),"final":self._result is not None}

    def submit(self, answers, *, selected=None, now, allow_unselected=False):
        if self._result is not None:
            raise ValueError("attempt is already final")
        if now >= self.deadline:
            if answers or (selected is not None and selected != self._selected):
                raise ValueError("attempt has timed out")
        else:
            self.save(answers,selected=selected,now=now)
        if now >= self.deadline and allow_unselected and self._optional and self._selected is None:
            if len({len(group) for group in self._optional.values()}) != 1:
                raise ValueError("unselected B routes must have the same response count")
            self._result = self._grade(self._mandatory) | {"unselected": len(next(iter(self._optional.values())))}
        else:
            self._result = self._grade(self._route(self._selected))
        return self._result.copy()

    def _grade(self, used):
        return {"score": sum(p.points for p in used if self._answers.get(p.id) == p.correct),
                "maximum": self.maximum,
                "unanswered": sum(p.id not in self._answers for p in used)}
