import pytest

from app.tutor.guard import MASK, LeakGuard

# A student whose period is T = 2.106 s (±2 %) and whose 90° increase is 18.03 % (±5 %).
EXPECTED = [(2.106, 0.042), (18.03, 0.9)]
VARIANT = [1.1, 8.0, 9.81, 0.0, 1.0]


def run(chunks, expected=EXPECTED, allowed=VARIANT):
    guard = LeakGuard(expected, allowed)
    out = "".join(guard.feed(chunk) for chunk in chunks) + guard.flush()
    return out, guard.masked


@pytest.mark.parametrize(
    "text",
    [
        "Период получается около 2,11 с.",
        "Period is 2.1 s",
        "T ≈ 2.106",
        "$T = 2.10$ с",
    ],
)
def test_numbers_that_would_be_graded_correct_are_masked(text):
    out, masked = run([text])
    assert masked == 1
    assert MASK in out
    assert "2,11" not in out and "2.1 " not in out


def test_percentage_answer_is_masked():
    out, masked = run(["Рост примерно на 18 %, проверьте сами."])
    assert masked == 1 and "18" not in out


def test_number_split_across_chunks_is_still_caught():
    out, masked = run(["Ответ: 2", ",1", "06 секунды"])
    assert masked == 1
    assert out == f"Ответ: {MASK} секунды"


@pytest.mark.parametrize(
    "text",
    [
        "Формула $T_0 = 2\\pi\\sqrt{L/g}$, период растёт в 2 раза медленнее.",  # single digits
        "У вас L = 1.1 м и g = 9.81 м/с².",  # the student's own parameters
        "Подождите 10 секунд и посмотрите на 3 периода.",  # far from any answer
        "Угол 90° и 45°.",
    ],
)
def test_harmless_numbers_pass(text):
    out, masked = run([text])
    assert masked == 0
    assert out == text


def test_nothing_is_lost_while_buffering():
    chunks = ["Сравните ", "измеренный", " период ", "с формулой", "."]
    out, _ = run(chunks)
    assert out == "".join(chunks)


def test_without_expected_values_nothing_is_masked():
    out, masked = run(["T = 2.106 s"], expected=[])
    assert masked == 0 and out == "T = 2.106 s"


def test_citation_markers_are_not_answers():
    # 18 is an expected value (±0.9), but "[18]" and "[17, 18]" are sources, not numbers.
    out, masked = run(["См. [18] и [17, 18], а рост ", "на 18 % проверьте сами."])
    assert masked == 1
    assert out == f"См. [18] и [17, 18], а рост на {MASK} % проверьте сами."
