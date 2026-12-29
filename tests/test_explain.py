"""戻り値の解説が、返していない変数を「戻り値になる」と説明しないこと。"""

import re
from pathlib import Path

import pytest

from giji import GenerationError
from giji.explain import explain
from giji.generator import generate, load_templates
from giji.interpreter import UNSET, format_value

ROOT = Path(__file__).resolve().parent.parent
# 先行公開中のテンプレート（private/）は、手元にあるときだけ確かめる（模試に使うため）
FOLDERS = [ROOT / "templates" / "basic", ROOT / "private" / "templates"]
TEMPLATES = [t for folder in FOLDERS if folder.is_dir() for t in load_templates(folder)]
NAMED = re.compile(r"戻り値になる (\S+) は")


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_named_variable_is_the_returned_expression(template):
    for seed in range(60):
        try:
            problem = generate(template, seed)
        except GenerationError:
            continue
        returns = [s for s in problem.result.steps if s.kind == "return"]
        if not returns:
            continue
        top = min(s.depth for s in returns)
        line = [s for s in returns if s.depth == top][-1].line
        # 実装とは別に、原文の行から返している式を読む
        returned = problem.source.split("\n")[line - 1].strip().removeprefix("return").strip()
        for question in problem.questions:
            if question.type != "return_value":
                continue
            names = NAMED.findall("\n".join(explain(problem, question)))
            for name in names:
                assert name == returned, f"seed {seed}: {line}行目は {returned} を返すのに {name} と説明"
            # 逆向き：途中で値が変わる変数1つを返すなら、その名前と変化を書く
            last = [s for s in returns if s.depth == top][-1]
            values = {format_value(s.vars[returned]) for s in problem.result.steps
                      if s.depth == last.depth and s.proc == last.proc
                      and returned in s.vars and s.vars[returned] is not UNSET}
            if len(values) > 1 and not any(s.depth > top for s in returns):
                assert names == [returned], f"seed {seed}: {returned} の変化の説明がない"
