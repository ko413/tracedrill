#!/usr/bin/env python3
"""Stripe のテスト環境を手元で試すためのサイトを作る（公開はしない）。

    python tools/sandbox_build.py                     # dist/sandbox/ に作る
    python -m http.server 8000 -d dist/sandbox        # http://localhost:8000/members/ を開く

site.yaml と content/ は読むだけで、書き換えない。違いは次のとおり。
  ・会員の確認は stripe（サイトで入会）。API は手元の Workers（http://localhost:8787）
  ・特定商取引法に基づく表記とプライバシーポリシーは、drafts/legal/ の下書きを使う（content/ にあれば、そちら）
  ・本名とメールアドレスは偽の値を入れる（公開のビルドでは GitHub の秘密の値から入る）
  ・アクセスの計測は入れない（手元の表示を、本番の数字に混ぜない）
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402

API_URL = "http://localhost:8787"          # wrangler dev の既定の番号
FAKE_NAME = "試験用の偽の名前"                # 表記のページに差し込む偽の値（本物の秘密の値は使わない）
FAKE_EMAIL = "fake@example.invalid"


def build_sandbox(out: Path) -> int:
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        settings = yaml.safe_load((ROOT / "site.yaml").read_text(encoding="utf-8"))
        settings["members"] = {**(settings.get("members") or {}), "method": "stripe", "api_url": API_URL}
        settings["analytics"] = {"cloudflare_token": ""}
        config = work / "site.yaml"
        config.write_text(yaml.safe_dump(settings, allow_unicode=True), encoding="utf-8")

        content = work / "content"
        shutil.copytree(build.SIMPLE_DIR, content)
        for name in build.LEGAL_PAGES:
            if not (content / f"{name}.md").exists():
                draft = (ROOT / "drafts" / "legal" / f"{name}.md").read_text(encoding="utf-8")
                (content / f"{name}.md").write_text(draft.split("<!-- ---8<---")[0], encoding="utf-8")

        original, build.SIMPLE_DIR = build.SIMPLE_DIR, content
        saved = {v: os.environ.get(v) for v in build.LEGAL_SECRETS.values()}
        os.environ.update(LEGAL_OPERATOR_NAME=FAKE_NAME, LEGAL_CONTACT_EMAIL=FAKE_EMAIL)
        try:
            # --frozen：problems/ には何も書かない
            return build.main(["--config", str(config), "--out", str(out), "--frozen", "--no-ogp", "--no-validate"])
        finally:
            build.SIMPLE_DIR = original
            for variable, value in saved.items():
                os.environ.pop(variable, None) if value is None else os.environ.__setitem__(variable, value)


def main() -> int:
    out = ROOT / "dist" / "sandbox"
    code = build_sandbox(out)
    if code == 0:
        print(f"\n手元の確認用のサイトを作りました: {out}")
        print("次に: python -m http.server 8000 -d dist/sandbox  →  http://localhost:8000/members/")
    return code


if __name__ == "__main__":
    sys.exit(main())
