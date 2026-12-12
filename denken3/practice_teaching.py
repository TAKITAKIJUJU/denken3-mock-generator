"""A separately sealed, post-submission teaching edition for a personal bank."""

from dataclasses import replace

from .models import digest


def question_patch(question, parts):
    return {"previous": digest(question), "parts": parts}


class TeachingEdition:
    def __init__(self, document, seal, courses):
        if (not isinstance(document, dict) or set(document) != {"schema", "questions"}
                or document["schema"] != "personal-teaching-v1" or digest(document) != seal):
            raise ValueError("personal teaching seal differs")
        records = document["questions"]
        if not isinstance(records, dict) or not records:
            raise ValueError("personal teaching edition must contain changes")
        questions = {q["proof"]["digest"]: q for course in courses for q in course.questions}
        if records.keys() - questions.keys():
            raise ValueError("unknown or revoked teaching target")
        self._changes = {}
        for key, record in records.items():
            question = questions[key]
            if (not isinstance(record, dict) or set(record) != {"previous", "parts"}
                    or record["previous"] != digest(question)
                    or not isinstance(record["parts"], list)
                    or len(record["parts"]) != len(question["parts"])):
                raise ValueError("teaching target changed")
            parts = []
            for old, new in zip(question["parts"], record["parts"], strict=True):
                if (not isinstance(new, dict) or set(new) != {"lines", "rationales"}
                        or not _plain_text(new["lines"], minimum=1)
                        or not _plain_text(new["rationales"], minimum=5) or len(new["rationales"]) != 5):
                    raise ValueError("expected teaching text and five reasons")
                parts.append(old | {name: list(value) for name, value in new.items()})
            self._changes[key] = (record["previous"], parts)

    def apply(self, course):
        questions = []
        for q in course.questions:
            patch = self._changes.get(q["proof"]["digest"])
            if patch is None:
                questions.append(q)
                continue
            previous, parts = patch
            if previous != digest(q):
                raise ValueError("teaching target changed")
            questions.append(q | {"parts": parts})
        return replace(course, questions=tuple(questions))


def _plain_text(values, *, minimum):
    return (isinstance(values, list) and minimum <= len(values) <= 40
            and all(isinstance(s, str) and 0 < len(s) <= 4000 and s.strip() for s in values))
