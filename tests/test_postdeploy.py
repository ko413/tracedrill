"""公開後の確認（tools/postdeploy_check.py）のテスト。公開サイトにはつながず、手元でビルドしたページで確かめる。

GitHub Actions では実行しない。ブラウザを使う分は、Playwright と Chrome がなければ飛ばす。
"""
import functools
import importlib.util
import os
import shutil
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_build import ROOT, build, run_build

if "GITHUB_ACTIONS" in os.environ:
    pytest.skip("公開後の確認の道具は、GitHub Actions では使いません", allow_module_level=True)

spec = importlib.util.spec_from_file_location("postdeploy_check", ROOT / "tools" / "postdeploy_check.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


# ---- 反映待ち（ブラウザも通信も使わない） ----

class Clock:
    def __init__(self):
        self.now = 0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def make_files(folder, **files):
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return list(files)


def test_waits_until_the_public_files_match_and_stops_refetching_matched_ones(tmp_path):
    names = make_files(tmp_path, app="new-app", style="same")
    clock, asked = Clock(), []

    def fetch(name):
        asked.append(name)
        return {"app": b"new-app" if clock.now >= 60 else b"old-app", "style": b"same"}[name]

    left = tool.wait_for_deploy(tmp_path, names, fetch, wait=600, interval=30, pause=0,
                                sleep=clock.sleep, clock=clock.time, log=lambda text: None)
    assert left == [] and clock.now == 60
    assert asked.count("style") == 1 and asked.count("app") == 3


def test_gives_up_after_the_waiting_time_and_names_the_files(tmp_path):
    names = make_files(tmp_path, app="new", style="same")
    clock = Clock()

    def fetch(name):
        if name == "app":
            raise OSError("つながらない")
        return b"same"

    left = tool.wait_for_deploy(tmp_path, names, fetch, wait=90, interval=30, pause=0,
                                sleep=clock.sleep, clock=clock.time, log=lambda text: None)
    assert left == ["app"] and clock.now == 90


def test_actions_status_is_skipped_without_gh():
    assert tool.actions_status(which=lambda name: None) is None


def test_only_the_keys_url_of_the_api_is_let_through_and_only_for_stripe():
    stripe = {"members": {"method": "stripe", "api_url": "https://api.example.com/"}}
    assert tool.keys_url_of(stripe) == "https://api.example.com/keys"
    assert tool.keys_url_of({"members": {"method": "passphrase", "api_url": "https://api.example.com"}}) == ""
    assert tool.keys_url_of({"members": {"method": "stripe"}}) == ""
    assert tool.keys_url_of({}) == ""

    class Route:
        def __init__(self, url, method="GET"):
            self.request = SimpleNamespace(url=url, method=method)
            self.aborted = False
        def abort(self):
            self.aborted = True
        def fetch(self):
            return SimpleNamespace(status=200, headers={}, body=lambda: b"{}")
        def fulfill(self, **kwargs):
            pass

    network = tool.Network("https://site.example", 0, "https://api.example.com/keys")
    for url, method, blocked in (("https://api.example.com/keys", "GET", False),
                                 ("https://api.example.com/keys", "POST", True),
                                 ("https://api.example.com/login", "GET", True),
                                 ("https://api.example.com/portal", "GET", True),
                                 ("https://static.cloudflareinsights.com/beacon.min.js", "GET", True)):
        route = Route(url, method)
        network.handle(route)
        assert route.aborted is blocked, (url, method)


# ---- 手元のページで、ひととおり動かす ----

class Site(SimpleHTTPRequestHandler):
    """GitHub Pages と同じように、ないページには 404.html を 404 で返す。"""
    seen: list = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        type(self).seen.append(self.path)
        super().do_GET()

    def send_error(self, code, message=None, explain=None):
        page = Path(self.directory) / "404.html"
        if code != 404 or not page.exists():
            return super().send_error(code, message, explain)
        body = page.read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(folder):
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not (ROOT / "site" / "members" / "sample.json").exists():
        pytest.skip("site/members/ がまだありません")
    # テストのサイトは合言葉の方式。本物の鍵束は使わず、ダミーを置く（stripe の間、リポジトリに鍵束はない）
    members = tmp_path_factory.mktemp("postdeploy-members") / "members"
    shutil.copytree(ROOT / "site" / "members", members, ignore=shutil.ignore_patterns("keyring.json", "single"))
    (members / "keyring.json").write_text("{}", encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(build, "MEMBERS_DIR", members)
        code, dist = run_build(tmp_path_factory.mktemp("postdeploy-site"), analytics={"cloudflare_token": "dummy"})
    assert code == 0
    return dist


@pytest.fixture(scope="module")
def chrome():
    api = pytest.importorskip("playwright.sync_api")
    try:
        with api.sync_playwright() as playwright:
            playwright.chromium.launch(channel="chrome").close()
    except api.Error:
        pytest.skip("Chrome がありません")


def run_tool(base, site, shots, capsys, browsers="chrome"):
    code = tool.main(["--url", base, "--site", str(site), "--wait", "0", "--pause", "0",
                      "--browsers", browsers, "--shots", str(shots), "--no-gh"])
    return code, capsys.readouterr().out


def test_every_item_is_ok_on_a_healthy_site(built, chrome, tmp_path, capsys):
    server, base = serve(built)
    try:
        code, out = run_tool(base, built, tmp_path / "shots", capsys)
    finally:
        server.shutdown()
    assert code == 0, out
    assert "NG" not in out
    for item in ("トップが開く", "会員ページの入口が開く", "404 ページが開く", "横はみ出しがない", "未設定",
                 "ヒントを1つずつ開ける", "本番形式にヒントと顔文字が出ない", "もう1つヒントを見る"):
        assert item in out, item
    assert "cloudflareinsights" in out                    # 計測の通信は、止めたことを表示する
    assert not (tmp_path / "shots").exists()              # NG がなければ、画面は保存しない


def test_broken_pages_are_reported_with_screenshots(built, chrome, tmp_path, capsys):
    broken = tmp_path / "broken"
    shutil.copytree(built, broken)
    guide = broken / "guide" / "index.html"
    guide.write_text(guide.read_text(encoding="utf-8").replace(
        "</main>", '<div style="width:2000px">幅が広すぎる（未設定）</div></main>'), encoding="utf-8")
    (broken / "members" / "index.html").unlink()
    server, base = serve(broken)
    try:
        code, out = run_tool(base, built, tmp_path / "shots", capsys)
    finally:
        server.shutdown()
    assert code == 1, out
    ng = [line for line in out.splitlines() if line.startswith("NG")]
    assert any("一致" in line for line in ng), out
    assert any("横はみ出し" in line and "ガイド" in line for line in ng), out
    assert any("会員ページの入口が開く" in line for line in ng), out
    shots = list((tmp_path / "shots").glob("*.png"))
    assert shots and str(shots[0].parent) in out


def test_webkit_that_is_not_installed_is_explained_and_chrome_goes_on(built, chrome, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "none"))
    server, base = serve(built)
    try:
        code, out = run_tool(base, built, tmp_path / "shots", capsys, browsers="chrome,webkit")
    finally:
        server.shutdown()
    assert code == 0, out
    assert "playwright install webkit" in out and "[Chrome]" in out and "OK  [WebKit]" not in out


@pytest.mark.parametrize("name", ["021_rate_limit_message", "022_claim_retry_and_refused"])
def test_the_members_page_checks_pass_on_a_stripe_build_without_calling_the_real_api(chrome, tmp_path, name):
    from playwright.sync_api import sync_playwright

    sys.path.insert(0, str(ROOT / "tools"))
    import sandbox_build

    site = tmp_path / "site"
    assert sandbox_build.build_sandbox(site) == 0                  # API は localhost:8787（何も動いていない）
    check = next(module for module in tool.load_checks() if module.__name__.endswith(name))
    results = []
    server, base = serve(site)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            ctx = tool.Context("Chrome", browser, tool.Network(base, 0, sandbox_build.API_URL + "/keys"), site, {}, tmp_path / "shots", results)
            check.check(ctx)
            ctx.close()
            browser.close()
    finally:
        server.shutdown()
    assert len(results) >= 4 and all(ok for _, _, ok, _, _ in results), [(r[1], r[3]) for r in results if not r[2]]


@pytest.mark.parametrize("published", [False, True], ids=["404", "published"])
def test_stripe_mode_is_ok_only_when_the_keyring_is_not_published(chrome, tmp_path, published):
    from playwright.sync_api import sync_playwright

    site = tmp_path / "site"
    (site / "members").mkdir(parents=True)
    (site / "members" / "index.html").write_text('<div data-member-api="https://api.example.com"></div>', encoding="utf-8")
    if published:
        (site / "members" / "keyring.json").write_text("{}", encoding="utf-8")
    check = next(module for module in tool.load_checks() if module.__name__.endswith("012_keyring_not_published"))
    results = []
    server, base = serve(site)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            ctx = tool.Context("Chrome", browser, tool.Network(base, 0), site, {}, tmp_path / "shots", results)
            check.check(ctx)
            ctx.close()
            browser.close()
    finally:
        server.shutdown()
    [(_, label, ok, message, _shot)] = results
    assert "404" in label
    assert ok is not published, message
    if published:
        assert "応答が 200" in message
