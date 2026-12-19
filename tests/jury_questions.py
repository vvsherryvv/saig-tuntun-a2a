"""Retry only failed question generation. A failed exercise is never replayed."""

import json
import time


def generate_questions(llm, count, **options):
    for attempt in range(3):
        response = llm.chat(**options)
        if response.get("ok"):
            try:
                questions = json.loads(response["content"])["questions"]
                if (
                    isinstance(questions, list)
                    and len(questions) == count
                    and all(isinstance(q, str) and q.strip() for q in questions)
                ):
                    return questions
            except (ValueError, TypeError, KeyError):
                pass
        if attempt < 2:
            print("Question generation retry", attempt + 1, flush=True)
            time.sleep(2**attempt)
    raise RuntimeError("Question generation failed after three attempts")
