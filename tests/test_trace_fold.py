"""狭い画面のトレース表（値がずっと同じ列をたたむ、横スクロールの案内）のテスト。

本物の style.css と app.js を読み込んだページを、画面なしの Chrome で幅 360px と 1024px の枠に開いて確かめる。
Chrome がなければ飛ばす。GitHub Actions 上でも飛ばす（手元の preflight で確かめる）。
"""

import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from giji.render import trace_table_html

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "site" / "static"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME = (os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
          or shutil.which("chromium-browser") or (MAC_CHROME if Path(MAC_CHROME).exists() else None))

pytestmark = pytest.mark.skipif("GITHUB_ACTIONS" in os.environ, reason="GitHub Actions 上では実行しません")

LONG = "{5, 12, 18, 6, 17, 9, 15, 11}"


def table(columns: dict, focus_var=None) -> str:
    """columns は 変数名 -> 行ごとの値（"" は、その行にその変数がない）。本物の表の作り方を使う。"""
    count = len(next(iter(columns.values())))
    rows = [{"index": i + 1, "line": 3, "what": "条件判定（真）", "proc": "f", "depth": 1, "mark": "",
             "cells": {name: (values[i], False) for name, values in columns.items()}}
            for i in range(count)]
    return trace_table_html(list(columns), rows, focus_var)


SEARCH = {"data": [LONG] * 4, "target": ["9"] * 4, "i": ["1", "2", "3", "4"]}

# 識別子 -> 中身
CASES = {
    "search": table(SEARCH),
    "late": table({"data": [LONG] * 3, "tmp": ["未定義", "8", "8"], "n": ["", "8", "8"]}),
    "asked": table({"data": [LONG] * 3, "i": ["1", "2", "3"]}, focus_var="data"),
    "wide": table({"a": [LONG, "{1}", LONG], "b": ["{1}", LONG, "{1}"], "k": ["3", "3", "3"]}),
    "hint": f'<div class="hints"><details class="hint" open><summary>ヒント</summary>{table(SEARCH)}</details></div>',
    "mock": f'<details class="hint" open><summary>トレース表を見る</summary>{table(SEARCH)}</details>',
    # 解説ページと同じ形（1ステップずつ表示が付く）
    "stepper": f'<article><h2 id="example">例題</h2>{table(SEARCH)}</article>',
}

# 枠の中で調べること（JavaScript）
PROBE = r"""
function probe(doc, win) {
  var out = {};
  Array.prototype.forEach.call(doc.querySelectorAll('[data-case]'), function (box) {
    var wrap = box.querySelector('.giji-trace-wrap');
    var note = box.querySelector('.const-note');
    var button = note && note.querySelector('button');
    function shown(el) { return !!el && win.getComputedStyle(el).display !== 'none'; }
    function state() {
      return {
        columns: Array.prototype.filter.call(wrap.querySelectorAll('thead th[data-var]'), shown)
          .map(function (th) { return th.getAttribute('data-var'); }),
        hints: box.querySelectorAll('.scroll-hint').length,
        overflow: wrap.scrollWidth > wrap.clientWidth + 4,
        note: shown(note) ? note.querySelector('span').textContent : null,
        expanded: button ? button.getAttribute('aria-expanded') : null,
        label: button ? button.textContent : null
      };
    }
    var result = { first: state() };
    if (shown(button)) {
      button.click(); result.opened = state();
      button.click(); result.closed = state();
    }
    var start = Array.prototype.filter.call(box.querySelectorAll('.step-controls button'),
      function (b) { return b.textContent === '1ステップずつ表示'; })[0];
    if (start) { start.click(); result.step = state(); }
    out[box.getAttribute('data-case')] = result;
  });
  return out;
}
"""


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    if not CHROME:
        pytest.skip("Chrome がありません")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    body = "".join(f'<div data-case="{name}">{inner}</div>' for name, inner in CASES.items())
    inner = (f'<!doctype html><meta charset="utf-8"><style>{css}</style><body><main>{body}</main>'
             f"<script>{js}</script>")
    frames = "".join(f'<iframe id="w{w}" style="width:{w}px;height:700px;border:0" srcdoc="{html.escape(inner)}"></iframe>'
                     for w in (360, 1024))
    outer = (f'<!doctype html><meta charset="utf-8"><body>{frames}<pre id="result"></pre><script>{PROBE}\n'
             "window.addEventListener('load', function () { var out = {};"
             "[360, 1024].forEach(function (w) { var f = document.getElementById('w' + w);"
             "out[w] = probe(f.contentDocument, f.contentWindow); });"
             "document.getElementById('result').textContent = encodeURIComponent(JSON.stringify(out)); });</script>")
    folder = tmp_path_factory.mktemp("trace-fold")
    page = folder / "page.html"
    page.write_text(outer, encoding="utf-8")
    command = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               f"--user-data-dir={folder / 'profile'}", "--window-size=1200,900", "--virtual-time-budget=3000",
               "--dump-dom", page.as_uri()]
    if sys.platform.startswith("linux"):
        command.insert(1, "--no-sandbox")          # CI のコンテナでは、サンドボックスを作れないことがある
    done = subprocess.run(command, capture_output=True, text=True, timeout=90)
    found = re.search(r'<pre id="result">([^<]+)</pre>', done.stdout)
    assert found, done.stderr[-1500:]
    from urllib.parse import unquote
    return json.loads(unquote(found.group(1)))


def narrow(pages, name):
    return pages["360"][name]


def test_narrow_screen_folds_columns_whose_value_never_changes(pages):
    first = narrow(pages, "search")["first"]
    assert first["columns"] == ["i"]
    assert first["note"] == f"ずっと同じ値：data = {LONG}　target = 9"
    assert first["expanded"] == "false" and first["label"] == "表にも列を出す"


def test_button_brings_the_columns_back_and_folds_them_again(pages):
    result = narrow(pages, "search")
    assert result["opened"]["columns"] == ["data", "target", "i"]
    assert result["opened"]["expanded"] == "true" and result["opened"]["label"] == "表の列をたたむ"
    assert result["closed"]["columns"] == ["i"] and result["closed"]["expanded"] == "false"


def test_scroll_hint_is_shown_only_while_the_table_overflows(pages):
    result = narrow(pages, "search")
    assert not result["first"]["overflow"] and result["first"]["hints"] == 0
    assert result["opened"]["overflow"] and result["opened"]["hints"] == 1
    assert not result["closed"]["overflow"] and result["closed"]["hints"] == 0
    wide = narrow(pages, "wide")["first"]
    assert wide["overflow"] and wide["hints"] == 1


def test_no_stale_hint_on_the_step_by_step_table(pages):
    result = narrow(pages, "stepper")
    assert result["first"]["hints"] == 0 and result["step"]["hints"] == 0
    assert result["opened"]["hints"] == 1 and result["closed"]["hints"] == 0


def test_value_assigned_later_is_not_treated_as_unchanging(pages):
    # tmp は 未定義 → 8 と変わるので残す。n は、ある行ではずっと 8 なのでたたむ
    first = narrow(pages, "late")["first"]
    assert first["columns"] == ["tmp"] and "tmp" not in first["note"] and "n = 8" in first["note"]


def test_column_the_question_asks_about_stays_visible(pages):
    assert narrow(pages, "asked")["first"]["columns"] == ["data", "i"]


def test_hint_tables_are_left_as_they_are(pages):
    first = narrow(pages, "hint")["first"]
    assert first["columns"] == ["data", "target", "i"] and first["note"] is None


def test_tables_in_mock_review_are_folded(pages):
    assert narrow(pages, "mock")["first"]["columns"] == ["i"]


def test_wide_screen_looks_as_before(pages):
    for name in CASES:
        first = pages["1024"][name]["first"]
        assert first["note"] is None, name
        assert set(first["columns"]) >= set(pages["360"][name]["first"]["columns"]), name
    assert pages["1024"]["search"]["first"]["columns"] == ["data", "target", "i"]


def test_mock_page_folds_the_tables_it_adds_after_grading():
    source = (STATIC / "mock.js").read_text(encoding="utf-8")
    assert "window.TraceFold.setup(" in source
