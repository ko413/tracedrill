"""問題セットの最後からの行き先と、トップの「続きから」のテスト。

前半はビルドした HTML を調べる。後半は画面なしの Chrome を node_route_check.js で操作して確かめる
（Chrome か Node がなければ飛ばす。GitHub Actions 上でも飛ばす）。
"""
import functools
import json
import os
import re
import shutil
import subprocess
import threading
from http.server import ThreadingHTTPServer

import pytest

from test_build import ROOT, build, run_build
from test_ui import CHROME, _Quiet


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    code, dist = run_build(tmp_path_factory.mktemp("route-site"))
    assert code == 0
    return dist


def read(site, path):
    return (site / path.strip("/") / "index.html").read_text(encoding="utf-8")


def route(site):
    """トップに埋め込んだ学習順：[[セットの識別子, 問題数], …]。"""
    return json.loads(re.search(r'id="route-data">(.*?)</script>', read(site, "/"), re.S).group(1))


def end_links(html):
    """解答後の案内と、下の送りの右側にある「次へ」のリンク。"""
    near = re.findall(r'<p class="next-near"><a class="button" href="([^"]+)">(.*?)</a></p>', html)
    pager = re.findall(r'<a class="button" href="([^"]+)">([^<]*)</a>', html.split('<nav class="pager">')[1])
    return near, pager


# ---- 学習順 ----

def _algo(name, level, *tags):
    return {"id": name, "title": name, "level": level, "tags": list(tags)}


def test_learning_order_goes_up_by_level_then_by_shared_tags():
    algos = [_algo("loop-sum-001", 1, "mod"), _algo("a-plain", 1), _algo("z-mod", 1, "mod"),
             _algo("b-sort", 2, "整列"), _algo("c-mod", 2, "mod"), _algo("d-hard", 3, "mod")]
    # 始めは loop-sum。以後は、残りのうちレベルが低いもの → 直前と共通のタグが多いもの → 題名の順
    assert [a["id"] for a in build.learning_order(algos)] == \
        ["loop-sum-001", "z-mod", "a-plain", "b-sort", "c-mod", "d-hard"]


def test_learning_order_without_the_usual_start_begins_at_the_easiest():
    assert [a["id"] for a in build.learning_order([_algo("b", 2), _algo("a", 1)])] == ["a", "b"]
    assert build.learning_order([]) == []


def test_route_covers_every_set_once_with_standard_before_long(site):
    sets = [name for name, _ in route(site)]
    assert sorted(sets) == sorted(p.name for p in (site / "q").iterdir())
    assert sets[:2] == ["loop-sum-002", "loop-sum-001"]           # 標準 → じっくり
    for name, count in route(site):
        assert sorted(p.name for p in (site / "q" / name).iterdir()) == [f"{n:02d}" for n in range(1, count + 1)]


# ---- セットの最後の問題からの行き先 ----

def test_end_of_standard_set_leads_to_the_long_set_of_the_same_topic(site):
    last = dict(route(site))["loop-sum-002"]
    near, pager = end_links(read(site, f"q/loop-sum-002/{last:02d}"))
    assert near and set(near) == {("/q/loop-sum-001/01/", "同じ題材のじっくりの問題へ →")}
    assert pager == [near[0]]


def test_end_of_every_set_follows_the_route(site):
    order = route(site)
    titles = {}
    for index, (name, count) in enumerate(order):
        html = read(site, f"q/{name}/{count:02d}")
        near, pager = end_links(html)
        assert near and len(set(near)) == 1 and pager == [near[0]], name
        href, text = near[0]
        if index + 1 == len(order):                               # 学習順の最後だけは、一覧へ戻る
            assert (href, text) == ("/#algorithms", "ほかのアルゴリズムへ")
            continue
        following = order[index + 1][0]
        assert href == f"/q/{following}/01/", name
        titles[name] = text
    assert titles["loop-sum-001"].startswith("次の題材「") and titles["loop-sum-001"].endswith("」へ →")
    assert "じっくり" not in titles["loop-sum-001"]


def test_problems_in_the_middle_of_a_set_still_go_to_the_next_number(site):
    near, pager = end_links(read(site, "q/loop-sum-002/02"))
    assert set(near) == {("/q/loop-sum-002/03/", "次の問題 →")} and pager == [near[0]]


# ---- トップのボタン ----

def test_home_has_one_hidden_resume_button_below_the_daily_problem(site):
    html = read(site, "/")
    assert html.count('id="resume-link"') == 1
    button = '<p class="resume" hidden><a class="sub" id="resume-link" href="/q/loop-sum-002/01/">続きから</a></p>'
    assert html.index('id="daily-body"') < html.index(button) < html.index('id="algorithms"')


def test_resume_reads_the_record_on_the_device_and_sends_nothing():
    source = (ROOT / "site" / "static" / "app.js").read_text(encoding="utf-8")
    block = source.split("// ---- トップの「続きから」")[1].split("// ----")[0]
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "new Image", "setItem", "encodeURIComponent"):
        assert word not in block, word


# ---- 本物のブラウザで ----

@pytest.fixture(scope="module")
def screen(site):
    if "GITHUB_ACTIONS" in os.environ:
        pytest.skip("GitHub Actions 上では実行しません")
    if not CHROME or not shutil.which("node"):
        pytest.skip("Chrome か Node がありません")
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        done = subprocess.run(["node", str(ROOT / "tests" / "node_route_check.js"),
                               f"http://127.0.0.1:{server.server_port}", CHROME, json.dumps(route(site))],
                              capture_output=True, text=True, timeout=180)
    finally:
        server.shutdown()
    assert done.returncode == 0, done.stderr[-1500:]
    return json.loads(done.stdout)


def test_without_a_record_the_button_is_not_shown(screen):
    assert screen["noRecord"] == {"shown": False, "href": "/q/loop-sum-002/01/"}
    assert screen["brokenRecord"] == screen["noRecord"]


def test_with_a_record_the_button_goes_to_the_next_unsolved_problem(screen):
    assert screen["afterFirst"] == {"shown": True, "href": "/q/loop-sum-002/02/"}
    assert screen["acrossSets"]["href"] == "/q/loop-sum-001/01/"           # セットの最後の次は、次のセット
    assert screen["skipsSolved"]["href"] == "/q/loop-sum-002/03/"          # 解き終えた問題は飛ばす
    assert screen["newestWins"]["href"] == "/q/loop-sum-001/02/"           # 番号ではなく、最後に解いた日時で決める
    assert screen["wrapsAround"]["href"] == screen["noRecord"]["href"]     # 学習順の最後の次は、先頭の未着手へ


def test_when_everything_is_solved_the_button_goes_to_a_review_problem(screen):
    assert screen["allSolvedWithReview"] == {"shown": True, "href": "/q/loop-sum-001/02/"}
    assert screen["allCorrect"] == {"shown": True, "href": "/q/loop-sum-002/01/"}


def test_clearing_the_record_hides_the_button_again(screen):
    assert screen["cleared"] == screen["noRecord"]


@pytest.mark.parametrize("width", ["360", "390", "1280", "1440"])
def test_button_does_not_overflow_and_works_with_the_keyboard(screen, width):
    found = screen["layout"][width]           # 「続きから」は、1200px未満では「今日の1問」の下、1200px以上では右の欄
    assert found["sideways"] == 0 and found["bottom"] > 0, found
    if int(width) >= 1200:
        assert found["bottom"] <= found["screen"], found        # 右の欄は、最初の画面に入る
    assert found["tabbed"] and found["arrived"] == "/q/loop-sum-002/02/", found


@pytest.mark.parametrize("width", ["360", "390", "1280"])
def test_end_of_set_link_fits_and_is_reached_with_the_keyboard(screen, width):
    found = screen["setEnd"][width]
    assert found["sideways"] == 0 and found["focused"], found
    assert found["arrived"] == "/q/loop-sum-001/01/", found
