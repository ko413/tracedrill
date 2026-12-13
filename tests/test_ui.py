"""画面の使いやすさ（α の印、キーボード操作、ヒントと形式の説明、問題数の表示、模試へのリンク）のテスト。

前半はビルドした HTML を調べる。後半は画面なしの Chrome を node_ui_check.js で操作して確かめる
（Chrome か Node がなければ飛ばす。GitHub Actions 上でも飛ばす）。
"""
import functools
import json
import os
import re
import shutil
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from test_build import ROOT, elements, run_build

MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME = (os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
          or shutil.which("chromium-browser") or (MAC_CHROME if Path(MAC_CHROME).exists() else None))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    code, dist = run_build(tmp_path_factory.mktemp("ui-site"))
    assert code == 0
    return dist


def read(site, path):
    return (site / path / "index.html").read_text(encoding="utf-8")


# ---- ビルドした HTML ----

def test_choices_of_one_question_share_one_radio_group(site):
    """同じ設問の選択肢は name が同じ（1つだけ選べる。Tab 1回で次へ進め、矢印で選び直せる）。"""
    for path in sorted((site / "q").rglob("index.html")):
        html = path.read_text(encoding="utf-8")
        groups = re.findall(r'data-kind="practice".*?</fieldset>', html, re.S)
        names = [set(re.findall(r'type="radio" name="([^"]+)"', group)) for group in groups]
        assert names and all(len(found) == 1 for found in names), path
        assert len({next(iter(found)) for found in names}) == len(names), path      # 設問どうしは別のグループ


def test_both_hints_are_inside_one_disclosure(site):
    html = read(site, "q/loop-sum-001/01")
    hints = html.split('class="hints"')[1].split('data-kind="practice"')[0]
    assert hints.count("<details") == 1 and hints.count("<summary") == 1
    assert '<summary data-kaomoji="hint">ヒントを見る</summary>' in hints
    # 中身は今までどおり（2つの見出し、説明、表）
    assert hints.index("ヒント1：トレース表の枠を見る") < hints.index("この列で表を作り、文を1つ実行するたびに1行足していきます。") \
        < hints.index('class="giji-trace"')
    if "ヒント2" in hints:
        assert "続きを同じ要領で書いていきます。太字は、その文で値が変わった変数です。" in hints
        assert hints.count('class="giji-trace"') == 2


def test_format_explanation_is_short_until_opened(site):
    html = read(site, "q/loop-sum-001/01")
    switch = html.split('class="mode-switch"')[1].split('<section class="mode"')[0]
    assert '<details class="mode-help">' in switch and "<summary>形式のちがい</summary>" in switch
    folded = switch.split("<summary>形式のちがい</summary>")[1].split("</details>")[0]
    assert "練習モードは行番号つきで順に解く形式、本番形式は公開問題と同じ体裁の1問です。" in folded


def test_algorithm_headings_add_up_to_the_total(site):
    for path in sorted((site / "algo").glob("*/index.html")):
        html = path.read_text(encoding="utf-8")
        total = int(re.search(r"練習問題を解く（全(\d+)問）", html).group(1))
        headings = re.findall(r'<h2 id="(?:standard|long)">.*?</h2>', html)
        counts = [int(re.search(r"（(?:全)?(\d+)問", heading).group(1)) for heading in headings]
        assert headings and sum(counts) == total, path
    html = read(site, "algo/loop-sum-001")                   # indexed 2 + extra 1
    assert "（全3問：はじめの2問＋追加1問）</h2>" in html


def test_algorithm_heading_without_extras_stays_short(tmp_path):
    code, dist = run_build(tmp_path, problems={"indexed": 2, "extra": 0, "candidates": 40, "min_weight": 0.5})
    assert code == 0
    heading = re.search(r'<h2 id="long">.*?</h2>', read(dist, "algo/loop-sum-001")).group(0)     # 追加のないセット
    assert heading.endswith("（2問）</h2>")


def test_last_problem_links_to_the_mock_only_once_in_the_body(site):
    if not (ROOT / "site" / "members" / "sample.json").exists():
        pytest.skip("site/members/ がまだありません")
    last = read(site, "q/loop-sum-001/03")
    assert 'class="mock-cta"' not in last and elements(last, "set-end")
    for number in ("01", "02"):
        assert read(site, f"q/loop-sum-001/{number}").count('class="mock-cta"') == 1


# ---- 本物のブラウザで ----

class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def _marked_line_length(path):
    lines = re.findall(r'<td>([^<]*)<span class="marker">', path.read_text(encoding="utf-8"))
    return max((len(line) for line in lines), default=0)


@pytest.fixture(scope="module")
def screen(site):
    if "GITHUB_ACTIONS" in os.environ:
        pytest.skip("GitHub Actions 上では実行しません")
    if not CHROME or not shutil.which("node"):
        pytest.skip("Chrome か Node がありません")
    marked = max(sorted((site / "q").rglob("index.html")), key=_marked_line_length)     # α の行がいちばん長いページ
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        done = subprocess.run(
            ["node", str(ROOT / "tests" / "node_ui_check.js"), f"http://127.0.0.1:{server.server_port}",
             CHROME, "/" + marked.parent.relative_to(site).as_posix() + "/"],
            capture_output=True, text=True, timeout=180)
    finally:
        server.shutdown()
    assert done.returncode == 0, done.stderr[-1500:]
    return json.loads(done.stdout)


@pytest.mark.parametrize("width", ["360", "390"])
@pytest.mark.parametrize("page", ["problem", "mock"])
def test_alpha_mark_is_visible_without_sideways_scroll_on_phones(screen, width, page):
    found = screen["markers"][width][page]
    assert found["shown"] >= 1 and found["off"] == 0, found


def test_alpha_mark_stays_at_the_end_of_the_line_on_wide_screens(screen):
    assert screen["markers"]["1280"]["problem"]["display"] != "block"
    assert screen["markers"]["1280"]["mock"]["display"] != "block"


def test_only_one_choice_can_be_selected(screen):
    assert len(screen["keyboard"]["radios"]) == 1


@pytest.mark.parametrize("form", ["practice", "exam", "daily"])
def test_one_tab_to_the_answer_button_then_focus_moves_to_the_result(screen, form):
    found = screen["keyboard"][form]
    assert found["tabs"] == 1, found
    assert found["result"] and found["verdict"] and found["verdictOnScreen"], found


def test_tab_after_the_result_goes_forward_not_back_to_the_top(screen):
    assert screen["keyboard"]["practice"]["nextInsideResultOrLater"]
