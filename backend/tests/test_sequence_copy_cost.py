"""Issue #342: function-scope slices, concatenation and repetition of proven lists."""

import ast

import pytest

from app.analyzers.complexity_analyzer import ComplexityAnalyzer

HEADER = "def f(a: list, b: list, c: tuple, n: int):\n"


def analyze(body):
    tree = ast.parse(HEADER + "    " + body + "\n")
    before = ast.dump(tree, include_attributes=True)
    result = ComplexityAnalyzer().analyze(tree)
    assert ast.dump(tree, include_attributes=True) == before
    return result


@pytest.mark.parametrize("body", [
    "return a[:]",
    "return a[1:]",
    "return a[::2]",
    "return a[:n]",
    "return c[1:]",
    "return a + b",
    "return a + [1]",
    "return c + c",
    "return a * 2",
    "return a * n",
    "joined = a + b\n    return joined",
])
def test_input_sized_copy_is_linear_time_and_space(body):
    result = analyze(body)
    assert result.time_complexity == "O(n)"
    assert result.space_complexity == "O(n)"
    assert result.confidence == "HIGH"


@pytest.mark.parametrize("body", [
    "return a[:3]",
    "return a[1:4]",
    "return [1, 2] * 3",
    "return [1] + [2]",
    "return [] * n",
    "return [*[]] * n",
    "return len(a)",
])
def test_constant_sized_or_empty_results_stay_constant(body):
    result = analyze(body)
    assert result.time_complexity == "O(1)"
    assert result.space_complexity == "O(1)"


def test_in_place_extension_is_linear_time_without_new_space():
    result = analyze("a += b\n    return a")
    assert result.time_complexity == "O(n)"
    assert result.space_complexity == "O(1)"


def test_extension_by_a_literal_stays_constant():
    result = analyze("a += [1]\n    return a")
    assert result.time_complexity == "O(1)"


def test_list_repetition_allocation_is_not_counted_twice():
    result = analyze("return [0] * n")
    allocations = [a for f in result.function_analyses for a in f.get("detected_allocations", [])]
    assert result.time_complexity == "O(n)"
    assert result.space_complexity == "O(n)"
    assert not any(a.get("type") == "Sequence Copy" for a in allocations)


def test_concatenation_inside_a_loop_is_charged_per_iteration():
    result = analyze("for i in range(n):\n        joined = a + b")
    assert result.time_complexity == "O(n²)"


def test_unannotated_receiver_is_not_treated_as_a_list():
    tree = ast.parse("def f(items):\n    return items[:]\n")
    result = ComplexityAnalyzer().analyze(tree)
    assert result.time_complexity != "O(n)"


def test_custom_getitem_receiver_is_not_priced_as_a_list_copy():
    code = (
        "class View:\n"
        "    def __getitem__(self, key):\n"
        "        return 1\n"
        "def f(v: View):\n"
        "    return v[:]\n"
    )
    result = ComplexityAnalyzer().analyze(ast.parse(code))
    fn = next(x for x in result.function_analyses if x["name"] == "f")
    assert fn["space_complexity"] == "O(1)"


def test_copies_inside_deferred_lambdas_are_not_charged_eagerly():
    tree = ast.parse("def register(cb):\n    pass\n\ndef f(a: list, b: list):\n    register(lambda: a + b)\n")
    result = ComplexityAnalyzer().analyze(tree)
    fn = next(x for x in result.function_analyses if x["name"] == "f")
    assert fn["space_complexity"] == "O(1)"


def test_sequence_copy_is_not_executed(tmp_path):
    marker = tmp_path / "executed"
    code = f"open({str(marker)!r}, 'w').close()\n" + HEADER + "    return a + b\n"
    result = ComplexityAnalyzer().analyze(ast.parse(code))
    fn = next(x for x in result.function_analyses if x["name"] == "f")
    assert fn["time_complexity"] == "O(n)"
    assert not marker.exists()
