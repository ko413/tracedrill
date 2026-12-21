#!/usr/bin/env python3
"""push のあとの公開サイトの確認を、まとめて行う。

    python tools/postdeploy_check.py                # 反映を待ってから、公開サイトを Chrome と WebKit で確かめる
    python tools/postdeploy_check.py --wait 0       # 待たずに、今の公開サイトを確かめる

流れ:
  1. 手元でビルドして（出力は /tmp。dist/ と problems/ は変えない）、公開中のファイルと中身が一致するまで待つ
  2. GitHub Actions の最新の実行結果を表示する（gh が使えるときだけ）
  3. 毎回の基本チェックと、tools/postdeploy_checks/ の変更ごとの確認を、ブラウザで行う
  4. 項目ごとの OK・NG を表示する。NG の画面は /tmp に保存する。1つでも NG なら終了コード 1

公開サイトに負荷をかけないように、通信は間をあけ、同じファイルは1回だけ取りに行く。
サイト以外への通信（アクセス計測の Cloudflare Web Analytics など）はすべて止める。
ただし、会員の方式が stripe のときだけ、api_url の /keys を GET で読む（会員ページの入口に必要。状態は変わらない）。
合言葉は使わない。private/ は読まない。

準備（手元で1回だけ。GitHub Actions では使わない）:
    pip install -r requirements-dev.txt
    python -m playwright install webkit
Chrome は、パソコンに入っている Google Chrome を使う。
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "tools" / "postdeploy_checks"      # 変更ごとの確認（1ファイル＝1つ）
WIDTHS = (360, 390, 1280)
BROWSERS = {"chrome": "Chrome", "webkit": "WebKit"}
MISSING_PATH = "/postdeploy-check-not-found/"
INSTALL_PLAYWRIGHT = "pip install -r requirements-dev.txt && python -m playwright install webkit"
INSTALL_WEBKIT = "python -m playwright install webkit"


class Failed(AssertionError):
    pass


def expect(ok, message: str) -> None:
    if not ok:
        raise Failed(message)


# ---- 手元のビルドと、反映待ち ----

def build_local(out: Path) -> None:
    """公開されるはずのページを out に作る。--frozen なので problems/ には何も足さない。"""
    done = subprocess.run([sys.executable, str(ROOT / "build.py"), "--frozen", "--no-ogp", "--no-validate",
                           "--out", str(out)], cwd=ROOT, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit("手元のビルドに失敗しました:\n" + (done.stdout + done.stderr)[-1500:])


def http_fetch(base: str):
    """公開中のファイルを読む関数を返す。毎回違う問い合わせを付けて、配信の古い控えを避ける
    （利用者が読むアドレス（?v=…）の控えに、古い中身を作らないためでもある）。"""
    def fetch(name: str) -> bytes:
        path = re.sub(r"(^|/)index\.html$", r"\1", name)
        request = urllib.request.Request(f"{base}/{path}?postdeploy={time.time_ns()}",
                                         headers={"User-Agent": "tracedrill-postdeploy-check"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read()
    return fetch


def wait_for_deploy(site: Path, names: list, fetch, wait: float, interval: float, pause: float,
                    sleep=time.sleep, clock=time.monotonic, log=print) -> list:
    """公開中の中身が手元のビルドと一致するまで待つ。戻り値は、時間内に一致しなかったファイル。"""
    left = list(names)
    deadline = clock() + wait
    while True:
        still = []
        for name in left:
            try:
                same = fetch(name) == (site / name).read_bytes()
            except OSError:                      # 404 やつながらないときは、まだ反映されていないとみなす
                same = False
            if not same:
                still.append(name)
            sleep(pause)
        left = still
        if not left or clock() >= deadline:
            return left
        log(f"… 反映を待っています（まだ一致しないファイル {len(left)} 件。{int(interval)}秒後にもう一度）")
        sleep(min(interval, max(0, deadline - clock())))


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def local_notes() -> list:
    notes = []
    if git("status", "--porcelain"):
        notes.append("注意: コミットしていない変更があります。公開サイトと一致しないことがあります")
    head, pushed = git("rev-parse", "HEAD"), git("rev-parse", "origin/main")
    if head and pushed and head != pushed:
        notes.append("注意: 手元の HEAD と origin/main が違います（push していないコミットがある可能性）")
    return notes


def actions_status(which=shutil.which):
    """GitHub Actions の最新の公開の実行。gh がない・使えないときは None。"""
    if not which("gh"):
        return None
    try:
        done = subprocess.run(["gh", "run", "list", "--workflow", "pages.yml", "--branch", "main", "--limit", "1",
                               "--json", "status,conclusion,headSha,url"],
                              cwd=ROOT, capture_output=True, text=True, timeout=30)
        runs = json.loads(done.stdout) if done.returncode == 0 else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return runs[0] if runs else None


# ---- 確かめるページを、手元のビルドから選ぶ ----

def page_path(site: Path, file: Path) -> str:
    return "/" + file.parent.relative_to(site).as_posix() + "/"


def pick_pages(site: Path) -> dict:
    """代表の問題（本番形式とヒント2つがあるもの。できれば、保存データに「未設定」が残る題材）と、
    ヒントが1つだけの問題を選ぶ。"""
    problem = single = old = None
    for file in sorted((site / "q").rglob("index.html")):
        html = file.read_text(encoding="utf-8")
        if "ヒント2：" not in html:
            single = single or page_path(site, file)
            continue
        if 'id="mode-exam"' not in html:
            continue
        problem = problem or page_path(site, file)
        saved = ROOT / "problems" / file.parent.parent.name / f"{file.parent.name}.json"
        if not old and saved.exists() and "未設定" in saved.read_text(encoding="utf-8"):
            old = page_path(site, file)
        if old and single:
            break
    problem = old or problem
    if not problem:
        raise SystemExit("確かめる問題ページが見つかりません")
    return {
        "top": "/", "algo": f"/algo/{problem.split('/')[2]}/", "problem": problem, "single": single,
        "guide": "/guide/", "mock": "/mock/sample/", "members": "/members/",
    }


def watched_files(site: Path, pages: dict) -> list:
    """一致を待つファイル。見た目と動き（static/）、確かめるページ、会員向けの目次、ページの一覧。"""
    names = ["static/" + p.name for p in sorted((site / "static").iterdir())]
    names += [path.lstrip("/") + "index.html" for path in pages.values() if path]
    names += ["404.html", "sitemap.xml", "members/index.json", "members/sample.json"]
    return [name for name in names if (site / name).is_file()]


# ---- ブラウザ ----

class Network:
    """ブラウザの通信を1か所に集める。サイト以外への通信は止め、同じアドレスは1回だけ取りに行く。"""

    def __init__(self, base: str, pause: float, keys_url: str = ""):
        self.base, self.pause = base, pause
        self.keys_url = keys_url        # 通してよいサイト以外のアドレス（GET の /keys だけ）。なければ空
        self.cache: dict = {}
        self.blocked: set = set()

    def signed_out(self, url: str, status: int) -> bool:
        return bool(self.keys_url) and url.split("?")[0] == self.keys_url and status in (401, 403)

    def handle(self, route) -> None:
        url = route.request.url
        own = url.startswith(self.base + "/") and "/cdn-cgi/" not in url
        keys = bool(self.keys_url) and url.split("?")[0] == self.keys_url
        if not (own or keys) or route.request.method != "GET":
            self.blocked.add(urlsplit(url).netloc + ("/cdn-cgi/" if "/cdn-cgi/" in url else ""))
            route.abort()
            return
        if url not in self.cache:
            time.sleep(self.pause)
            try:
                response = route.fetch()
            except Exception:                    # つながらないときは、ブラウザにも失敗として返す
                route.abort()
                return
            skip = ("content-encoding", "content-length", "transfer-encoding")
            headers = {k: v for k, v in response.headers.items() if k.lower() not in skip}
            self.cache[url] = (response.status, headers, response.body())
        status, headers, body = self.cache[url]
        route.fulfill(status=status, headers=headers, body=body)


class Context:
    """1つのブラウザでの確認。変更ごとの確認（tools/postdeploy_checks/）にも、これを渡す。

        with ctx.item("項目の名前"):          # 中で例外が出れば NG（画面を保存する）
            page = ctx.open(ctx.pages["problem"])
            expect(条件, "だめだった理由")
    """

    def __init__(self, name: str, browser, network: Network, site: Path, pages: dict, shots: Path, results: list):
        self.name, self.browser, self.network = name, browser, network
        self.site, self.pages, self.shots, self.results = site, pages, shots, results
        self.page = None
        self.errors: list = []

    def open(self, path: str, width: int = 360, status: int = 200):
        """新しい状態（学習記録なし）で path を開く。status と違う応答や、読み込めないファイルがあれば失敗。"""
        self.close()
        context = self.browser.new_context(viewport={"width": width, "height": 800}, service_workers="block")
        context.set_default_timeout(10000)
        context.route("**/*", self.network.handle)
        self.page = context.new_page()
        self.errors = []
        errors = self.errors
        self.page.on("pageerror", lambda error: errors.append(f"スクリプトのエラー: {error}"))

        def bad_response(response):
            if self.network.signed_out(response.url, response.status):     # ログインしていない /keys の 401・403 は正常
                return
            if response.status >= 400 and response.request.resource_type != "document":
                errors.append(f"読み込めない: {response.status} {urlsplit(response.url).path}")
        self.page.on("response", bad_response)
        response = self.page.goto(self.network.base + path, wait_until="load")
        expect(response and response.status == status, f"応答が {response and response.status}（{status} のはず）")
        return self.page

    def close(self) -> None:
        if self.page:
            self.page.context.close()
            self.page = None

    @contextlib.contextmanager
    def item(self, label: str):
        try:
            yield
            expect(not self.errors, " / ".join(self.errors[:3]))
        except Exception as error:
            shot = None
            if self.page:
                try:
                    self.shots.mkdir(parents=True, exist_ok=True)
                    shot = self.shots / f"{len(self.results):02d}-{self.name}.png"
                    self.page.screenshot(path=str(shot), full_page=True)
                except Exception:                # 画面が撮れなくても、NG の報告はする
                    shot = None
            message = str(error).strip().splitlines()
            self.results.append((self.name, label, False, message[0] if message else type(error).__name__, shot))
        else:
            self.results.append((self.name, label, True, "", None))
        finally:
            self.errors.clear()

    def overflow(self, label: str) -> None:
        """今のページを 360・390・1280px にして、ページ全体が横にはみ出さないことを確かめる。"""
        with self.item(f"横はみ出しがない（360・390・1280px）：{label}"):
            wide = []
            for width in WIDTHS:
                self.page.set_viewport_size({"width": width, "height": 800})
                self.page.wait_for_timeout(150)
                extra = self.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                if extra > 0:
                    wide.append(f"{width}px で {extra}px")
            expect(not wide, "はみ出し: " + "、".join(wide))
        self.page.set_viewport_size({"width": WIDTHS[0], "height": 800})


# ---- 毎回の基本チェック ----

#: (呼び名, pages のキー, 開けたと言える目印, 「未設定」を調べる)
ENTRANCES = (
    ("トップ", "top", "#daily-body input[type=radio]", False),
    ("解説", "algo", ".giji-trace", True),
    ("問題（練習）", "problem", "#mode-practice .program .giji-code", True),
    ("問題（本番形式）", "exam", "#mode-exam .program .giji-code", True),
    ("ガイド", "guide", "main h1", False),
    ("サンプル模試", "mock", ".mock-start .button", False),
    ("会員ページの入口", "members", "#member-pass, #member-email", False),     # 入力欄が出ることだけ。入力しない
)


def check_entrances(ctx: Context) -> None:
    for label, key, marker, trace in ENTRANCES:
        path = ctx.pages["problem"] + "#exam" if key == "exam" else ctx.pages[key]
        with ctx.item(f"{label}が開く"):
            ctx.open(path).locator(marker).first.wait_for(state="visible")
        if not ctx.page:
            continue
        ctx.overflow(label)
        if trace:
            with ctx.item(f"トレース表に「未設定」が出ていない：{label}"):
                expect("未設定" not in ctx.page.evaluate("document.body.textContent"), "「未設定」があります")
    with ctx.item("404 ページが開く"):
        page = ctx.open(MISSING_PATH, status=404)
        expect("ページが見つかりません" in page.inner_text("h1"), "404 の見出しがありません")
    if ctx.page:
        ctx.overflow("404")


def open_hints_in_order(page) -> None:
    """ヒントを1つ目、2つ目の順に開き、開くたびにそのヒントの表だけが増えることを確かめる。"""
    tables = page.locator(".hints .giji-trace-wrap")
    shown = lambda: [tables.nth(i).is_visible() for i in range(tables.count())]
    expect(shown() == [False, False], f"開く前の表の状態が違います: {shown()}")
    page.locator(".hints details.hint > summary").click()
    expect(shown() == [True, False], f"1つ目を開いた後の表の状態が違います: {shown()}")
    page.locator(".hints details.hint-more > summary").click()
    expect(shown() == [True, True], f"2つ目を開いた後の表の状態が違います: {shown()}")


def answer(page, section) -> None:
    section.locator("input[type=radio]").first.check()
    section.locator(".answer-button").click()
    section.locator(".verdict").wait_for(state="visible")
    expect(section.locator(".verdict").inner_text().strip(), "正解・不正解が表示されません")


def solve_practice(page) -> None:
    """練習形式を、設問ごとに「選ぶ → 解答する → 続ける」で最後まで進める。

    1画面に見えている設問は1つだけ。最後の設問のあとの「続ける」は、次の問題へのリンクなので押さない。
    """
    sections = page.locator(".question[data-kind=practice]")
    count = sections.count()
    expect(count, "設問がありません")
    for index in range(count):
        section = sections.nth(index)
        expect(page.locator(".question[data-kind=practice]:visible").count() == 1 and section.is_visible(),
               f"設問{index + 1}のとき、見えている設問が1つではありません")
        section.locator("input[type=radio]").first.check()
        section.locator(".answer-button").click()
        page.locator("#sheet-title").wait_for(state="visible")
        expect(page.locator("#sheet-title").inner_text().strip(), "正解・不正解が表示されません")
        if index < count - 1:
            page.locator("#sheet-next").click()
        else:
            expect(page.locator("#sheet-go").is_visible(), "最後の設問のあとに「続ける」のリンクがありません")


def kaomoji_faces() -> list:
    """kaomoji.js の FACES に書いてある顔文字。"""
    text = (ROOT / "site" / "static" / "kaomoji.js").read_text(encoding="utf-8")
    block = text.split("var FACES = {", 1)[1].split("};", 1)[0]
    return re.findall(r"'([^']*[^\x00-\x7f][^']*)'", block)


def check_problem(ctx: Context) -> None:
    with ctx.item("ヒントを1つずつ開ける"):
        open_hints_in_order(ctx.open(ctx.pages["problem"]))
    with ctx.item("練習形式で選択肢を選んで解答できる（全設問）"):
        solve_practice(ctx.open(ctx.pages["problem"]))
    if ctx.page:
        ctx.overflow("問題（練習・解答後）")
    with ctx.item("本番形式で選択肢を選んで解答できる"):
        page = ctx.open(ctx.pages["problem"] + "#exam")
        answer(page, page.locator(".question[data-kind=exam]"))
    with ctx.item("本番形式にヒントと顔文字が出ない"):
        page = ctx.page
        expect(page.locator("#mode-exam").is_visible(), "本番形式が表示されていません")
        expect(not page.locator(".hints").is_visible(), "ヒントが見えています")
        expect(page.locator("#mode-exam .hints, #mode-exam .kaomoji").count() == 0, "ヒントか顔文字の枠があります")
        shown = page.inner_text("main")
        expect("ヒント" not in shown, "「ヒント」の文字が見えています")
        found = [face for face in kaomoji_faces() if face in shown]
        expect(not found, "顔文字が出ています: " + " ".join(found))
    if ctx.page:
        ctx.overflow("問題（本番形式・解答後）")


def load_checks(folder: Path = CHECKS) -> list:
    """変更ごとの確認を読み込む。ファイル名の順。_ で始まるファイルは読まない。"""
    modules = []
    for path in sorted(folder.glob("[!_]*.py")):
        spec = importlib.util.spec_from_file_location(f"postdeploy_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        module.tool = SimpleNamespace(expect=expect, solve_practice=solve_practice)         # expect などを使えるように渡す
        spec.loader.exec_module(module)
        modules.append(module)
    return modules


def run_browser(ctx: Context, checks: list) -> None:
    steps = [("基本チェック（ページを開く）", check_entrances), ("基本チェック（問題ページ）", check_problem)]
    steps += [(module.NAME, module.check) for module in checks]
    for label, step in steps:
        try:
            step(ctx)
        except Exception as error:                            # 途中で止まっても、残りの確認は続ける
            with ctx.item(label):
                raise error
        finally:
            ctx.close()


def check_in_browsers(names: list, network: Network, site: Path, pages: dict, shots: Path, results: list) -> None:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise SystemExit("Playwright が入っていません。次を実行してください:\n  " + INSTALL_PLAYWRIGHT)
    checks = load_checks()
    with sync_playwright() as playwright:
        for key in names:
            name = BROWSERS[key]
            try:
                browser = (playwright.chromium.launch(channel="chrome") if key == "chrome"
                           else playwright.webkit.launch())
            except Error as error:
                if key == "webkit" and "Executable doesn't exist" in str(error):
                    print(f"注意: WebKit が入っていないので、飛ばします。入れ方: {INSTALL_WEBKIT}")
                else:
                    results.append((name, "ブラウザの起動", False, str(error).splitlines()[0], None))
                continue
            print(f"… {name} で確かめています", flush=True)
            try:
                run_browser(Context(name, browser, network, site, pages, shots, results), checks)
            finally:
                browser.close()


# ---- 全体 ----

def report(results: list) -> int:
    print()
    for browser, label, ok, detail, shot in results:
        print(f"{'OK' if ok else 'NG'}  {f'[{browser}] ' if browser else ''}{label}" + (f" — {detail}" if detail else ""))
        if shot:
            print(f"      画面: {shot}")
    failed = sum(1 for result in results if not result[2])
    print(f"\nNG が {failed} 件あります（全 {len(results)} 項目）。" if failed else f"\nすべて OK です（{len(results)} 項目）。")
    return 1 if failed else 0


def keys_url_of(config: dict) -> str:
    """会員の方式が stripe のときの、鍵を読むアドレス。合言葉の方式なら空（サイト以外へは出ない）。"""
    members = config.get("members") or {}
    if members.get("method") != "stripe" or not members.get("api_url"):
        return ""
    return str(members["api_url"]).rstrip("/") + "/keys"


def main(argv: list | None = None) -> int:
    config = yaml.safe_load((ROOT / "site.yaml").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description="push のあとの公開サイトの確認")
    parser.add_argument("--url", default=config["base_url"].rstrip("/") + (config.get("base_path") or "").rstrip("/"))
    parser.add_argument("--site", help="ビルド済みのフォルダ（指定しなければ、今ここでビルドする）")
    parser.add_argument("--wait", type=float, default=10, help="反映を待つ最大の時間（分）")
    parser.add_argument("--interval", type=float, default=30, help="反映を確かめる間隔（秒）")
    parser.add_argument("--pause", type=float, default=0.5, help="通信と通信の間にあける時間（秒）")
    parser.add_argument("--browsers", default="chrome,webkit")
    parser.add_argument("--shots", help="NG の画面を保存するフォルダ（指定しなければ /tmp の下に作る）")
    parser.add_argument("--no-gh", action="store_true", help="GitHub Actions の結果を調べない")
    args = parser.parse_args(argv)
    base = args.url.rstrip("/")
    browsers = [name.strip() for name in args.browsers.split(",") if name.strip()]
    if set(browsers) - set(BROWSERS):
        parser.error("--browsers は chrome・webkit から選びます")

    for note in local_notes():
        print(note)
    results: list = []
    with tempfile.TemporaryDirectory(prefix="tracedrill-build-") as temp:
        site = Path(args.site) if args.site else Path(temp) / "dist"
        if not args.site:
            print("… 手元でビルドしています", flush=True)
            build_local(site)
        pages = pick_pages(site)
        files = watched_files(site, pages)
        print(f"… {base} が手元のビルドと一致するか確かめています（{len(files)} ファイル）", flush=True)
        left = wait_for_deploy(site, files, http_fetch(base), args.wait * 60, args.interval, args.pause)
        results.append(("", "公開中のファイルが手元のビルドと一致する", not left,
                        "一致しない: " + "、".join(left[:5]) + (" ほか" if len(left) > 5 else "") if left else "", None))

        run = None if args.no_gh else actions_status()
        if run:
            state = run.get("conclusion") or run.get("status")
            same = run.get("headSha") == git("rev-parse", "HEAD")
            print(f"GitHub Actions の最新の実行: {state}（{'手元の HEAD' if same else '手元の HEAD とは別のコミット'}）"
                  f" {run.get('url', '')}")
            if run.get("status") == "completed":
                results.append(("", "GitHub Actions の最新の実行が成功した", run.get("conclusion") == "success",
                                "" if run.get("conclusion") == "success" else str(state), None))
        elif not args.no_gh:
            print("GitHub Actions の結果は調べられませんでした（gh が使えないので飛ばします）")

        shots = Path(args.shots) if args.shots else Path("/tmp") / f"tracedrill-postdeploy-{time.strftime('%Y%m%d-%H%M%S')}"
        network = Network(base, args.pause, keys_url_of(config))
        check_in_browsers(browsers, network, site, pages, shots, results)
        print(f"止めた通信（アクセス計測など）: {'、'.join(sorted(network.blocked)) or 'なし'}")
    return report(results)


if __name__ == "__main__":
    sys.exit(main())
