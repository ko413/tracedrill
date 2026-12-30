"""手元で Stripe のテスト環境を試すためのビルド（tools/sandbox_build.py）と、B案の会員ページの通しの確認。

通しの確認は、Workers の本物のコードと会員ページを、画面なしの Chrome で操作する（Stripe とメールは偽物）。
Chrome か Node がなければ飛ばす。GitHub Actions 上でも飛ばす。
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from test_build import ROOT
from test_ui import CHROME

sys.path.insert(0, str(ROOT / "tools"))
import sandbox_build  # noqa: E402

needs_members = pytest.mark.skipif(not (ROOT / "site" / "members" / "index.json").exists(),
                                   reason="site/members/ がまだありません")


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    before = {path: path.read_bytes() for path in [ROOT / "site.yaml", *sorted((ROOT / "content").rglob("*.md"))]}
    out = tmp_path_factory.mktemp("sandbox") / "site"
    assert sandbox_build.build_sandbox(out) == 0
    assert {path: path.read_bytes() for path in
            [ROOT / "site.yaml", *sorted((ROOT / "content").rglob("*.md"))]} == before      # 設定も原稿も変えない
    return out


@needs_members
def test_sandbox_build_is_plan_b_pointing_at_the_local_worker(sandbox):
    html = (sandbox / "members" / "index.html").read_text(encoding="utf-8")
    assert 'data-member-api="http://localhost:8787"' in html and 'data-price="200"' in html
    assert "/static/member-b.js" in html and "/static/member.js" not in html
    legal = (sandbox / "tokushoho" / "index.html").read_text(encoding="utf-8")
    assert "公開前に確かめること" not in legal                                           # 下書きの内側のメモは出さない
    assert sandbox_build.FAKE_NAME in legal and sandbox_build.FAKE_EMAIL in legal and "%%" not in legal   # 偽の名前で動く
    assert not [p for p in sandbox.rglob("*.html") if "cloudflareinsights" in p.read_text(encoding="utf-8")]


@pytest.fixture(scope="module")
def journey(sandbox, tmp_path_factory):
    if os.environ.get("GITHUB_ACTIONS"):
        pytest.skip("GitHub Actions では Chrome のテストを飛ばす")
    if not CHROME or not shutil.which("node"):
        pytest.skip("Chrome か Node がありません")
    copy = tmp_path_factory.mktemp("journey") / "site"
    shutil.copytree(sandbox, copy)                      # 模試のファイルを、テスト用の鍵で作ったものに置き換えるため
    done = subprocess.run(["node", str(ROOT / "tests" / "node_member_b_journey.js"), str(copy), CHROME],
                          capture_output=True, text=True, timeout=180)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-2500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def check(found):
    assert found and all(found.values()), found


@needs_members
def test_terms_of_the_contract_are_visible_before_the_join_button(journey):
    check(journey["before"])


@needs_members
def test_members_page_opens_right_after_paying_without_any_passphrase(journey):
    check(journey["joined"])


@needs_members
def test_too_many_requests_ask_to_wait_and_keep_the_number_for_a_retry(journey):
    check(journey["limited"])


@needs_members
def test_after_a_lost_or_failed_claim_reloading_finishes_the_join(journey):
    check(journey["retry"])


@needs_members
def test_a_refused_claim_points_to_the_email_login_instead_of_joining_again(journey):
    check(journey["refused"])


@needs_members
def test_another_device_opens_with_the_link_sent_by_mail(journey):
    check(journey["otherDevice"])


@needs_members
def test_after_cancelling_the_member_loses_access_at_the_next_check(journey):
    check(journey["cancelled"])
