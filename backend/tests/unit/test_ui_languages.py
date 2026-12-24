import time

import pytest

from app.ui_languages import placeholders


def test_placeholders_are_found_whatever_the_spacing() -> None:
    assert placeholders("{{ n }} of {{max}}, {{n}} {x} {{") == {"n", "max"}


@pytest.mark.parametrize("text", ["{{" + " " * 1998, "{{ " * 666, "{" * 2000, "{{a" * 666])
def test_a_crafted_text_takes_no_time(text: str) -> None:
    # A pattern that tried every split of the spaces took seconds here (CodeQL alert).
    started = time.perf_counter()
    assert placeholders(text) == set()
    assert time.perf_counter() - started < 0.5
