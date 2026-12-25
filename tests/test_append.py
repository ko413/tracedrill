"""31番から足す問題（テンプレートの append）：探索の3題材の「見つからない」場合。"""
import json
from pathlib import Path

import pytest

from giji.generator import append_variant, load_template

ROOT = Path(__file__).resolve().parent.parent
TOPICS = ("linear-search-001", "binary-search-001", "substring-search-001")


def brute_force(topic: str, params: dict) -> int:
    """生成器を使わずに、戻り値を求める（要素番号は 1 から。なければ 0）。"""
    if topic == "substring-search-001":
        return "".join(params["text"]).find("".join(params["pat"])) + 1
    data, target = params["data"], params["target"]
    return data.index(target) + 1 if target in data else 0


def arguments(call: str) -> list:
    """「find({1, 2}, 3)」の引数を、Python の値にする。"""
    inside = call[call.index("(") + 1:-1]
    return json.loads("[" + inside.replace("{", "[").replace("}", "]") + "]")


def saved(topic: str, number) -> dict:
    name = number if isinstance(number, str) else f"{number:02d}"
    return json.loads((ROOT / "problems" / topic / f"{name}.json").read_text(encoding="utf-8"))


def order_of(topic: str) -> str:
    return load_template(ROOT / "templates" / "basic" / f"{topic}.yaml").append["order"]


@pytest.mark.parametrize("topic", TOPICS)
def test_order_has_five_of_each_and_is_mixed(topic):
    order = order_of(topic)
    assert len(order) == 10 and order.count("x") == 5 and order.count("o") == 5
    assert order not in ("xxxxxooooo", "oooooxxxxx")


@pytest.mark.parametrize("topic", TOPICS)
def test_saved_answers_match_a_direct_search(topic):
    names = ("text", "pat") if topic == "substring-search-001" else ("data", "target")
    for number, kind in enumerate(order_of(topic), start=31):
        snap = saved(topic, number)
        expected = brute_force(topic, dict(zip(names, arguments(snap["call"]))))
        assert (expected == 0) == (kind == "x"), number
        questions = {q["type"]: q for q in snap["practice"]["questions"]}
        assert "fill_blank" not in questions and len(snap["practice"]["questions"]) == 3, number
        returned = questions["return_value"]
        assert returned["answer"] == str(expected), number
        assert "0" in [c["text"] for c in returned["choices"]], number      # 0 があるかで見分けられない
        assert snap["exam"] is not None, number
        variable = "middle" if topic == "binary-search-001" else "i"      # 解説が、実際に返す変数を指している
        lines = returned["explain"] + snap["exam"]["explain"]
        assert all(f"戻り値になる {variable} は" in line for line in lines if line.startswith("戻り値になる")), number
        assert ("等しい要素がない" in snap["explanation"] or "全部は一致しない" in snap["explanation"]) == (kind == "x")
        if topic == "linear-search-001" and kind == "x":
            assert questions["var_at_line"]["answer"] == str(len(arguments(snap["call"])[0]) + 1), number


@pytest.mark.parametrize("topic", TOPICS)
def test_appended_problems_are_new(topic):
    old = {(s["source"], s["call"]) for s in [saved(topic, n) for n in range(1, 31)] + [saved(topic, "example")]}
    new = [(s["source"], s["call"]) for s in (saved(topic, n) for n in range(31, 41))]
    assert len(set(new)) == 10 and not old & set(new)


def test_appending_leaves_the_base_template_alone():
    template = load_template(ROOT / "templates" / "basic" / "linear-search-001.yaml")
    variant = append_variant(template, "x")
    assert template.params["target"] == {"type": "element", "of": "data"}
    assert list(variant.params) == ["data", "target"] and variant.params["target"]["type"] == "int"
    assert variant.id == template.id and [q["type"] for q in template.questions][-1] == "fill_blank"


def test_explanation_pages_link_to_a_not_found_problem(tmp_path):
    from test_build import run_build                 # 問題数を減らしたビルドでも、リンクが切れないこと
    code, dist = run_build(tmp_path)
    assert code == 0
    for topic in TOPICS:
        page = (dist / "algo" / topic / "index.html").read_text(encoding="utf-8")
        number = 4 + order_of(topic).index("x")      # このビルドは 2＋1 問なので、追加分は 04 から
        assert f'<a href="/q/{topic}/{number:02d}/">見つからない場合の問題を解く</a>' in page
        assert "%%" not in page
