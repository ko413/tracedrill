"""変更ごとの確認：合言葉の鍵束を公開しない（2026-12-21）。

会員の方式が stripe のときは、/members/keyring.json（全部の模試の鍵が入っている）が公開サイトにないこと。
合言葉の方式（passphrase・both）のときは、あること（会員が合言葉で開けること）。
GitHub Pages は公開したファイルを最大10分ほど手前に置くので、NG のときは10分待ってからもう一度実行する。
"""

NAME = "合言葉の鍵束を公開していない"


def check(ctx):
    html = (ctx.site / "members" / "index.html").read_text(encoding="utf-8")
    stripe_only = "data-member-api" in html and "/static/member.js" not in html
    if stripe_only:
        with ctx.item("サイトでの入会だけの方式：/members/keyring.json は 404（公開されていない）"):
            ctx.open("/members/keyring.json", status=404)
    else:
        with ctx.item("合言葉の方式：/members/keyring.json がある"):
            ctx.open("/members/keyring.json", status=200)
