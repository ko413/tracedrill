"""静的サイトのビルドの通しテスト（問題数を減らし、共有用画像は作らない）。"""
import importlib.util
import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

import pytest
import yaml

pytest.importorskip("jinja2")
pytest.importorskip("markdown")

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build", ROOT / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def run_build(tmp_path, templates=None, extra_args=(), **overrides):
    config = {"name": "テストサイト", "exam_label": "科目B", "tagline": "説明",
              "base_url": "https://drill.example", "custom_domain": "drill.example",
              "problems": {"indexed": 2, "extra": 1, "candidates": 40, "min_weight": 0.5}}
    config.update(overrides)
    (tmp_path / "site.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    args = ["--config", str(tmp_path / "site.yaml"), "--out", str(tmp_path / "dist"),
            "--problems", str(tmp_path / "problems"), "--no-ogp", "--no-validate"]
    if templates:
        args += ["--templates", str(templates)]
    args += list(extra_args)
    code = build.main(args)
    return code, tmp_path / "dist"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    code, dist = run_build(tmp_path_factory.mktemp("site"))
    assert code == 0                      # リンク切れがあると 1 になる
    return dist


def test_every_kind_of_page_is_written(site):
    for path in ("index.html", "404.html", "about/index.html", "for-teams/index.html",
                 "guide/index.html", "guide/trace-table/index.html", "algo/loop-sum-001/index.html",
                 "q/loop-sum-001/01/index.html", "q/loop-sum-001/03/index.html",
                 "sitemap.xml", "robots.txt", "static/app.js", "static/style.css", ".nojekyll"):
        assert (site / path).exists(), path
    assert (site / "CNAME").read_text().strip() == "drill.example"


def test_problem_page_has_title_description_ogp_and_numbered_program(site):
    page = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    # 解説ページと同じく、検索で使われる呼び名を先頭に置く。「基本情報 科目B」は1回だけ（サイト名の後ろには重ねない）
    title = re.search(r"<title>(.*?)</title>", page).group(1)
    assert re.fullmatch(r".+の擬似言語トレース 練習問題01｜基本情報 科目B｜テストサイト", title), title
    assert '<h1>条件に合う要素の合計　問題01</h1>' in page                 # ページの中の見出しは変えていない
    description = re.search(r'<meta name="description" content="([^"]*)">', page).group(1)
    assert description.startswith("基本情報技術者試験 科目Bの擬似言語「") and "練習問題01" in description[:60]
    assert '<link rel="canonical" href="https://drill.example/q/loop-sum-001/01/">' in page
    assert 'property="og:image" content="https://drill.example/ogp/loop-sum-001-01.png"' in page
    assert 'name="twitter:card" content="summary_large_image"' in page
    assert re.search(r'<meta name="description" content="[^"]{40,}">', page)
    assert '<td class="no">1</td>' in page and 'class="giji-trace"' in page
    assert "noindex" not in page


def test_quiz_data_matches_the_questions_on_the_page(site):
    page = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    quiz = json.loads(re.search(r'id="quiz-data">(.*?)</script>', page, re.S).group(1))
    assert len(quiz["practice"]) == page.count('data-kind="practice"')
    assert all(q["answer"] in "アイウエ" for q in quiz["practice"])
    # 奇数番は空欄補充を出し、戻り値の設問は出さない（問題文が戻り値を明かすため）
    kinds = [q["type"] for q in quiz["practice"]]
    assert kinds[0] == "fill_blank" and "return_value" not in kinds
    even = (site / "q/loop-sum-001/02/index.html").read_text(encoding="utf-8")
    even_kinds = [q["type"] for q in json.loads(
        re.search(r'id="quiz-data">(.*?)</script>', even, re.S).group(1))["practice"]]
    assert "return_value" in even_kinds and "fill_blank" not in even_kinds


def test_extra_problems_are_noindex_and_left_out_of_sitemap(site):
    extra = (site / "q/loop-sum-001/03/index.html").read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex,follow">' in extra
    sitemap = (site / "sitemap.xml").read_text(encoding="utf-8")
    assert "https://drill.example/q/loop-sum-001/01/" in sitemap
    assert "https://drill.example/q/loop-sum-001/03/" not in sitemap
    assert "https://drill.example/algo/loop-sum-001/" in sitemap
    assert "404" not in sitemap
    assert "Sitemap: https://drill.example/sitemap.xml" in (site / "robots.txt").read_text()


def test_algorithm_page_has_guide_text_example_trace_and_problem_links(site):
    page = (site / "algo/while-gcd-001/index.html").read_text(encoding="utf-8")
    assert "トレースのコツ" in page and "よくある間違い" in page
    assert 'class="giji-trace"' in page
    assert page.count('href="/q/while-gcd-001/') == 3


def test_published_problems_do_not_change_when_the_template_is_edited(tmp_path):
    import shutil
    templates = tmp_path / "templates"
    shutil.copytree(ROOT / "templates" / "basic", templates)
    _, dist = run_build(tmp_path, templates=templates)
    page = "q/loop-sum-001/01/index.html"
    before = (dist / page).read_text(encoding="utf-8")
    saved = tmp_path / "problems" / "loop-sum-001" / "01.json"
    saved_before = saved.read_text(encoding="utf-8")
    assert json.loads(saved_before)["trace"]["rows"]            # トレースまで保存してある

    # 公開後にテンプレートを直す：説明文と誤答を変える
    path = templates / "loop-sum-001.yaml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("k の倍数だけを合計して返す", "k で割り切れる要素の和を返す")
    text = text.replace('      - "i mod k ＝ 0"\n', '      - "i mod k ＝ 1"\n')
    path.write_text(text, encoding="utf-8")

    _, dist = run_build(tmp_path, templates=templates,
                        problems={"indexed": 3, "extra": 1, "candidates": 40, "min_weight": 0.5})
    assert (dist / page).read_text(encoding="utf-8") == before   # 既存のページは1文字も変わらない
    assert saved.read_text(encoding="utf-8") == saved_before
    newest = (dist / "q/loop-sum-001/04/index.html").read_text(encoding="utf-8")
    assert "k で割り切れる要素の和を返す" in newest             # 新しい問題には反映される
    assert "k で割り切れる要素の和を返す" not in before


def test_new_problems_avoid_repeating_saved_ones(tmp_path):
    run_build(tmp_path)
    run_build(tmp_path, problems={"indexed": 4, "extra": 2, "candidates": 60, "min_weight": 0.5})
    folder = tmp_path / "problems" / "while-gcd-001"
    calls = [json.loads(p.read_text(encoding="utf-8"))["call"] for p in sorted(folder.glob("0*.json"))]
    assert len(calls) == 6 and len(set(calls)) == 6


def test_analytics_and_contact_come_from_settings(tmp_path):
    _, dist = run_build(tmp_path, analytics={"cloudflare_token": "tok123"},
                        contact={"form_url": "https://forms.example/abc", "email": ""})
    about = (dist / "about/index.html").read_text(encoding="utf-8")
    assert "static.cloudflareinsights.com/beacon.min.js" in about and "tok123" in about
    assert 'href="https://forms.example/abc"' in about and "mailto:" not in about


def test_share_image_is_1200_by_630(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    font = ROOT / "site" / "fonts" / "NotoSansJP-Bold.otf"
    if not font.exists():
        pytest.skip("フォントがない")
    build.draw_card(tmp_path / "card.png", font, "サイト名", "問題01", "最大公約数（互除法）", "設問の文")
    assert Image.open(tmp_path / "card.png").size == (1200, 630)


def test_problem_page_offers_exam_format_without_line_numbers(site):
    page = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    quiz = json.loads(re.search(r'id="quiz-data">(.*?)</script>', page, re.S).group(1))
    assert quiz["exam"]["answer"] in "アイウエオカ"
    exam = page.split('id="mode-exam"')[1].split('class="review"')[0]
    assert 'data-mode="exam"' in page and "本番形式" in page
    assert "解答群の中から選べ。" in exam and "，" in exam
    assert 'class="giji-code plain"' in exam and 'class="no"' not in exam
    assert 4 <= exam.count('name="exam"') <= 6


def test_blank_is_filled_in_place_instead_of_swapping_programs(site):
    page = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    practice = page.split('id="mode-practice"')[1].split('data-kind="practice"')[0]
    assert practice.count('class="program"') == 1
    assert 'class="blank" data-blank="ａ"' in practice
    assert "program-blank" not in page and "program-full" not in page


def test_frozen_build_stops_when_a_problem_is_not_saved(tmp_path, capsys):
    # 保存済みの問題が1つもない状態で --frozen：止まり、何も保存しない
    code, _ = run_build(tmp_path, extra_args=["--frozen"])
    out = capsys.readouterr().out
    assert code == 1
    assert "手元で python build.py を実行し、problems/ をコミットしてください。" in out
    assert not (tmp_path / "problems").exists()

    # 手元でビルドして保存したあとなら、--frozen でも通る
    assert run_build(tmp_path)[0] == 0
    assert run_build(tmp_path, extra_args=["--frozen"])[0] == 0

    # 問題数を増やしたのに保存していない場合も止まり、どのテンプレートかを示す
    code, _ = run_build(tmp_path, extra_args=["--frozen"],
                        problems={"indexed": 3, "extra": 1, "candidates": 40, "min_weight": 0.5})
    out = capsys.readouterr().out
    assert code == 1 and "loop-sum-001: 問題04（1問）" in out
    assert not (tmp_path / "problems" / "loop-sum-001" / "04.json").exists()


def snapshot_bytes(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*.json"))}


def test_only_the_missing_number_is_generated_and_nothing_else_is_rewritten(tmp_path, capsys):
    import shutil
    templates = tmp_path / "templates"
    shutil.copytree(ROOT / "templates" / "basic", templates)
    sizes = {"indexed": 4, "extra": 2, "candidates": 60, "min_weight": 0.5}
    assert run_build(tmp_path, templates=templates, problems=sizes)[0] == 0
    store = tmp_path / "problems"
    before = snapshot_bytes(store)
    assert len([k for k in before if k.startswith("loop-sum-001/0")]) == 6

    # テンプレートの解説を書き換え、途中の1問（03）だけを消す
    path = templates / "loop-sum-001.yaml"
    text = path.read_text(encoding="utf-8")
    assert "真になった要素だけを sum に足していくので" in text
    path.write_text(text.replace("真になった要素だけを sum に足していくので", "【書き換えた解説】なので"),
                    encoding="utf-8")
    (store / "loop-sum-001" / "03.json").unlink()

    # --frozen は、実際に存在しない番号だけを不足として示す
    capsys.readouterr()
    assert run_build(tmp_path, templates=templates, problems=sizes, extra_args=["--frozen"])[0] == 1
    out = capsys.readouterr().out
    assert "loop-sum-001: 問題03（1問）" in out
    assert "04" not in out.split("loop-sum-001: 問題")[1].split("\n")[0]
    assert not (store / "loop-sum-001" / "03.json").exists()

    # ふつうのビルドは、03 だけを作る
    assert run_build(tmp_path, templates=templates, problems=sizes)[0] == 0
    out = capsys.readouterr().out
    assert "新しく作って保存した問題: 1 問" in out
    after = snapshot_bytes(store)
    assert set(after) == set(before)
    changed = [name for name in before if after[name] != before[name]]
    assert changed == ["loop-sum-001/03.json"]         # ほかの JSON は1バイトも変わらない

    # 作り直した 03 だけが新しい解説になり、番号も 03 のまま。保存済みの問題とも重ならない
    rebuilt = json.loads(after["loop-sum-001/03.json"])
    assert rebuilt["number"] == 3 and "【書き換えた解説】" in rebuilt["explanation"]
    others = [json.loads(after[f"loop-sum-001/{n:02d}.json"]) for n in (1, 2, 4, 5, 6)]
    assert all("【書き換えた解説】" not in snap["explanation"] for snap in others)
    assert (rebuilt["source"], rebuilt["call"]) not in {(s["source"], s["call"]) for s in others}


def test_several_gaps_are_filled_in_place(tmp_path, capsys):
    sizes = {"indexed": 4, "extra": 3, "candidates": 60, "min_weight": 0.5}
    run_build(tmp_path, problems=sizes)
    store = tmp_path / "problems"
    folder = store / "while-gcd-001"
    for name in ("02.json", "05.json", "06.json", "example.json"):
        (folder / name).unlink()
    before = snapshot_bytes(store)

    capsys.readouterr()
    assert run_build(tmp_path, problems=sizes, extra_args=["--frozen"])[0] == 1
    out = capsys.readouterr().out
    assert "while-gcd-001: 問題02, 05〜06（3問）" in out and "while-gcd-001: 解説ページの例題" in out

    assert run_build(tmp_path, problems=sizes)[0] == 0
    after = snapshot_bytes(store)
    assert all(after[name] == data for name, data in before.items())
    assert sorted(set(after) - set(before)) == [f"while-gcd-001/{n}" for n in
                                               ("02.json", "05.json", "06.json", "example.json")]
    assert [json.loads(after[f"while-gcd-001/{n:02d}.json"])["number"] for n in (2, 5, 6)] == [2, 5, 6]


def test_saving_refuses_to_overwrite_an_existing_file(tmp_path):
    target = tmp_path / "01.json"
    build.save_new_json(target, {"a": 1})
    with pytest.raises(FileExistsError):
        build.save_new_json(target, {"a": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}


def test_home_shows_one_problem_first_and_keeps_a_short_description(site):
    page = (site / "index.html").read_text(encoding="utf-8")
    first_screen, rest = page.split('id="algorithms"')
    assert 'id="daily-body"' in first_screen and 'class="giji-code"' in first_screen
    assert first_screen.count('name="daily"') == 4 and "解答する" in first_screen
    # 「今日の1問」は説明文の中ではなく、問題の枠のすぐ上の独立した見出し
    assert re.search(r'<h2 class="daily-title" id="daily-label">今日の1問</h2>\s*<span class="daily-meta" id="daily-meta">[^<]+</span>\s*</div>\s*<div class="question" id="daily-body">', first_screen)
    assert "今日の1問" not in first_screen.split('id="speech"')[1].split(">", 1)[1].split("</p>")[0]
    assert 'class="home-about"' in rest and "トレース" in rest           # 説明文は最初の画面の下に残す
    daily = json.loads(re.search(r'id="daily-data">(.*?)</script>', page, re.S).group(1))
    assert len(daily) >= 7                                             # 日替わりにできるだけの数がある
    assert all(item["answer"] in "アイウエ" and len(item["choices"]) == 4 for item in daily)
    assert all((site / item["path"].strip("/") / "index.html").exists() for item in daily)
    titles = [item["title"] for item in daily]
    assert all(a != b for a, b in zip(titles, titles[1:]))             # 同じアルゴリズムが続かない


def test_daily_problems_are_short_beginner_standard_ones(site):
    page = (site / "index.html").read_text(encoding="utf-8")
    daily = json.loads(re.search(r'id="daily-data">(.*?)</script>', page, re.S).group(1))
    for item in daily:
        assert item["level"] == "入門"
        assert item["source_html"].count("<tr") <= 9


def test_hints_sit_under_the_questions_and_do_not_reach_the_asked_step(site):
    # 2026-12：1画面に設問1つの形にして、ヒントは選択肢の下の小さなリンクの行に移した（中身の確認は同じ）
    page = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    hints = page.split('class="hints"')[1].split("この題材の解説")[0]
    assert "ヒント1：トレース表の枠を見る" in hints
    quiz = json.loads(re.search(r'id="quiz-data">(.*?)</script>', page, re.S).group(1))
    asked = [q["step"] for q in quiz["practice"] if q.get("step")]
    shown = [int(n) for n in re.findall(r'data-step="(\d+)"', hints)]
    if "ヒント2" in hints:
        assert shown and (not asked or max(shown) < min(asked))


def test_standard_and_long_sets_share_one_explanation_page(site):
    algo = (site / "algo/loop-sum-001/index.html").read_text(encoding="utf-8")
    assert 'id="standard"' in algo and 'id="long"' in algo
    assert algo.index('id="standard"') < algo.index('id="long"')       # 標準を先に並べる
    assert 'href="/q/loop-sum-002/01/"' in algo and 'href="/q/loop-sum-001/01/"' in algo
    assert not (site / "algo/loop-sum-002").exists()                   # 解説ページは増やさない

    added = (site / "q/loop-sum-002/01/index.html").read_text(encoding="utf-8")
    old = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    # 追加した版だけ「（標準）」が付く。元からあるページには付けない（2026-11-16 に、題名の形そのものは検索向けに変えた）
    assert re.search(r"<title>[^<]+の擬似言語トレース 練習問題01（標準）｜基本情報 科目B｜", added)
    assert re.search(r"<title>[^<（]+の擬似言語トレース 練習問題01｜基本情報 科目B｜", old)
    assert "<h1>条件に合う要素の合計（標準）　問題01</h1>" in added and "<h1>条件に合う要素の合計　問題01</h1>" in old
    assert 'class="badge pace-standard">標準' in added and 'class="badge pace-long">じっくり' in old
    assert 'href="/algo/loop-sum-001/#standard"' in added


def test_levels_use_the_new_names_and_assignments(site):
    home = (site / "index.html").read_text(encoding="utf-8")
    assert "本試験相当" not in home
    beginner = home.split('id="level-1"')[1].split('id="level-2"')[0]
    middle = home.split('id="level-3"')[1].split("このサイトについて")[0]
    assert "再帰呼出しの戻り値" in beginner
    assert "二次元配列の行ごとの合計" in middle and "同じ文字が続く最長の長さ" in middle


def test_member_pages_are_built_from_prepared_files_only(site):
    """会員ページとサンプル模試：ビルドは site/members/ を配るだけで、private/ を読まない。"""
    members_dir = ROOT / "site" / "members"
    if not (members_dir / "sample.json").exists():
        pytest.skip("site/members/ がまだありません")
    sample = (site / "mock" / "sample" / "index.html").read_text(encoding="utf-8")
    page = (site / "members" / "index.html").read_text(encoding="utf-8")
    for html in (sample, page):
        assert 'id="members-app"' in html and "/static/member.js" in html and "/static/mock.js" in html
    assert 'data-sample="/members/sample.json"' in sample and "noindex" not in sample
    assert "月額980円" in re.sub(r"<[^>]+>", "", page)           # 数字だけ大きく見せるので、タグを除いて読む
    # 配るのは、暗号化済みのファイルと目次・鍵束・サンプルだけ
    copied = sorted(str(p.relative_to(site / "members")) for p in (site / "members").rglob("*.json"))
    expected = sorted(str(p.relative_to(members_dir)) for p in members_dir.rglob("*.json"))
    assert copied == expected
    for path in (site / "members" / "data").glob("*.json"):
        box = json.loads(path.read_text(encoding="utf-8"))
        assert set(box) == {"v", "alg", "iv", "ct"}          # 中身は読めない形
    # 先行公開中のテンプレートの問題ページは、公開サイトのどこにもない
    private_templates = ROOT / "private" / "templates"
    if private_templates.exists():
        for template in private_templates.glob("*.yaml"):
            assert not (site / "algo" / template.stem).exists() and not (site / "q" / template.stem).exists()
    sitemap = (site / "sitemap.xml").read_text(encoding="utf-8")
    assert "/mock/sample/" in sitemap and "/members/" in sitemap
    assert 'href="/mock/sample/">模試を始める</a>' in (site / "index.html").read_text(encoding="utf-8")


def test_kaomoji_only_in_the_agreed_places(site):
    """顔文字：1ファイルにまとめ、決めた場所だけに出す。問題文・本番形式・会員ページには出さない。"""
    source = (ROOT / "site" / "static" / "kaomoji.js").read_text(encoding="utf-8")
    faces = re.findall(r"'([^']+)'", source[source.index("var FACES"):source.index("var WORDS")])
    assert 8 <= len(set(faces)) <= 20       # 2026-12：不正解用を6個足したので、上限を12から20に（運営者の指示）

    # 顔文字そのものは kaomoji.js にしかない（HTML・ほかの JS・問題データには書かれていない）
    for path in list(site.rglob("*.html")) + list(site.rglob("*.json")) + list((site / "static").glob("*.js")):
        if path.name == "kaomoji.js":
            continue
        text = path.read_text(encoding="utf-8")
        assert not any(face in text for face in faces), path

    home = (site / "index.html").read_text(encoding="utf-8")
    assert 'class="greeting-face" aria-hidden="true" data-kaomoji="icon"' in home and "/static/kaomoji.js" in home
    assert re.findall(r'data-kaomoji="(\w+)"', home) == ["icon"]

    problem = next(p for p in sorted((site / "q").rglob("index.html")))
    html = problem.read_text(encoding="utf-8")
    practice, exam = html.split('id="mode-exam"')
    assert practice.count('<summary data-kaomoji="hint">') >= 1
    assert "data-kaomoji" not in exam                      # 本番形式には目印がない
    assert set(re.findall(r'data-kaomoji="(\w+)"', html)) == {"hint"}

    members = site / "members" / "index.html"
    if members.exists():
        assert "kaomoji.js" not in members.read_text(encoding="utf-8")     # 会員ページは読み込まない
        assert "kaomoji.js" in (site / "mock" / "sample" / "index.html").read_text(encoding="utf-8")

    script = (ROOT / "site" / "static" / "app.js").read_text(encoding="utf-8")
    assert "grade(examSection, quiz.exam.answer, false)" in script   # 本番形式の答え合わせは元の文言のまま


def test_algorithm_pages_use_search_names_and_link_to_related_pages(site):
    """解説ページ：検索で使われる呼び名をタイトルと見出しに入れ、関連する題材・ガイド・模試へつなぐ。"""
    page = (site / "algo/stack-basic-001/index.html").read_text(encoding="utf-8")
    title = re.search(r"<title>(.*?)</title>", page).group(1)
    assert title.startswith("スタックの擬似言語をトレースで解説｜練習問題") and "基本情報 科目B" in title
    description = re.search(r'<meta name="description" content="(.*?)">', page).group(1)
    assert "擬似言語「スタック」" in description and "全ステップのトレース表つき" in description
    assert '<h2 id="program">スタックのプログラム（擬似言語）</h2>' in page
    assert '<h2 id="example">例題のトレース表' in page

    related = page.split("関連するアルゴリズム")[1].split("読み方に迷ったら")[0]
    links = re.findall(r'href="(/algo/[^"]+/)"', related)
    assert len(links) == 3 and "/algo/stack-basic-001/" not in links
    guides = page.split("読み方に迷ったら")[1].split("すべてのアルゴリズム")[0]
    assert "/guide/trace-table/" in guides and "/guide/notation/" in guides and "/guide/arrays/" in guides
    assert "/mock/sample/" in guides

    # 題名しかない題材（topic がない）でも壊れない。問題ページからも関連へ進める
    problem = next(iter(sorted((site / "q" / "stack-basic-001").rglob("index.html")))).read_text(encoding="utf-8")
    block = problem.split('class="note related-links"')[1].split("</p>")[0]
    assert block.count("/algo/") == 3 and "/guide/notation/" in block


def test_every_algorithm_has_a_search_name():
    for path in sorted((ROOT / "content" / "algo").glob("*.md")):
        assert re.search(r"^topic: \S", path.read_text(encoding="utf-8"), re.M), path.name


def test_notation_cheat_sheet_uses_confirmed_notation_only(site):
    page = (site / "guide/notation/index.html").read_text(encoding="utf-8")
    for text in ("擬似言語の書き方 早見表", "繰返し処理を終了する", "未定義の値", "の末尾 に", "大域:", "endwhile"):
        assert text in page, text
    assert "<table>" in page
    # IPA の公開問題で確認できなかった書き方は、サイトのどの原稿にも書かない
    for source in list((ROOT / "content").rglob("*.md")) + list((ROOT / "templates").rglob("*.yaml")):
        assert "未定義でない" not in source.read_text(encoding="utf-8"), source
    assert "/guide/notation/" in (site / "guide/index.html").read_text(encoding="utf-8")


def test_mock_steps_are_counted_through_addresses_with_landing_pages(site):
    """模試の開始・採点の計測：アドレスを切り替えて数える。切り替え先には、元へ戻すだけのページがある。"""
    if not (ROOT / "site" / "members" / "sample.json").exists():
        pytest.skip("site/members/ がまだありません")
    for parent in ("mock/sample", "members"):
        for step in ("started", "graded"):
            html = (site / parent / step / "index.html").read_text(encoding="utf-8")
            assert 'content="noindex"' in html and f'url=/{parent}/"' in html
    sitemap = (site / "sitemap.xml").read_text(encoding="utf-8")
    assert "started" not in sitemap and "graded" not in sitemap
    sample = (site / "mock/sample/index.html").read_text(encoding="utf-8")
    assert 'data-step-base="/mock/sample/"' in sample and 'data-algo-base="/algo/"' in sample
    script = (ROOT / "site" / "static" / "mock.js").read_text(encoding="utf-8")
    assert "countStep('started')" in script and "countStep('graded')" in script


def test_member_page_shows_what_members_get_now_and_counts_join_clicks(site):
    """会員ページ：いま解ける回数と、無料と会員の比較表。入会ボタンを押した回数も数える。"""
    members_dir = ROOT / "site" / "members"
    if not (members_dir / "index.json").exists():
        pytest.skip("site/members/ がまだありません")
    kinds = [b["kind"] for b in json.loads((members_dir / "index.json").read_text(encoding="utf-8"))["bundles"]]
    page = (site / "members" / "index.html").read_text(encoding="utf-8")
    text = re.sub(r"<[^>]+>", "", page)
    assert "月額980円" in text and "いつでも解約できます" not in text      # 料金は設定（site.yaml）から出す。「いつでも解約」はサイトの方式だけ
    assert "無料のサンプル模試を解いてみる" in page and page.count("特定商取引法に基づく表記") <= 1
    for benefit in ("毎月の新しい模試が解ける", "過去の模試もすべて解ける", "新しいドリルを先に解ける"):
        assert benefit in page
    assert "解約すると、支払った期間の終わりまで使えます。" in page
    table = page.split('<table class="compare">')[1].split("</table>")[0]
    assert table.count("<tr>") == 7 and f"いま{kinds.count('mock')}回分" in table
    drill_row = re.sub(r"\s+", "", re.search(r"<tr><th>新しいアルゴリズムのドリル</th>.*?</tr>", table).group(0))
    assert "<td>1か月後</td><td>すぐ</td>" in drill_row
    shown = re.search(r"練習問題（(\d+)題材・(\d+)問）", table)        # 題材数と問題数は、ビルドした実際の数から出す
    assert shown and int(shown.group(1)) == len(list((site / "algo").iterdir())) and int(shown.group(2)) > 0
    assert "kaomoji" not in page and "data-kaomoji" not in page        # 会員ページに顔文字は出さない

    join = (site / "members" / "join" / "index.html").read_text(encoding="utf-8")
    assert 'content="noindex"' in join and 'url=/members/"' in join
    assert "join" not in (site / "sitemap.xml").read_text(encoding="utf-8")
    script = (ROOT / "site" / "static" / "mock.js").read_text(encoding="utf-8")
    assert "countStep('join')" in script and "target: '_blank'" in script


def test_entry_pages_put_the_next_action_first(site):
    """入口のページ：次にすること（解く・始める・入会する）を、説明より前に置く。"""
    algo = (site / "algo/binary-search-001/index.html").read_text(encoding="utf-8")
    cta = algo.index('class="page-cta"')
    assert 'href="/q/binary-search-001/01/">練習問題を解く' in algo[cta:cta + 300]
    assert cta < algo.index('id="program"')                         # プログラムや解説より前
    header = algo.split('<header class="site-header">')[1].split("</header>")[0]
    assert header.count("<a ") <= 5 and 'class="skip-link" href="#main"' in algo and '<main id="main">' in algo

    problem = next(iter(sorted((site / "q" / "binary-search-001").rglob("index.html")))).read_text(encoding="utf-8")
    if (ROOT / "site" / "members" / "sample.json").exists():
        assert 'class="mock-cta"' in problem and "/mock/sample/" in problem.split('class="mock-cta"')[1][:200]
        sample = (site / "mock/sample/index.html").read_text(encoding="utf-8")
        assert sample.index('id="mock-app"') < sample.index("情報セキュリティ")   # 始めるボタンの枠が、注意書きより前
        assert sample.count("data-hide-on-start") == 2
        home = (site / "index.html").read_text(encoding="utf-8")
        assert home.index('class="home-mock"') < home.index('id="algorithms"')      # 模試の案内は、長い一覧より前
        assert 'href="/members/">会員</a>' in header
    script = (ROOT / "site" / "static" / "mock.js").read_text(encoding="utf-8")
    for needle in ("mock-progress:", "続きから再開する", "未解答：", "summary.focus("):
        assert needle in script, needle


def test_combination_table_rows_are_clickable_in_both_scripts():
    """組合せ表：行のどこを押しても選べる処理が、問題ページ（app.js）と模試（mock.js）の両方にある。"""
    for name, hook in (("app.js", "document.addEventListener('click', pickComboRow)"),
                       ("mock.js", "paper.addEventListener('click', pickComboRow)")):
        script = (ROOT / "site" / "static" / name).read_text(encoding="utf-8")
        assert "function pickComboRow(event)" in script and hook in script, name
        assert "closest('input, label, a')" in script          # 丸・ラベルを直接押したときは、ブラウザの動きのまま
        assert "new Event('change', { bubbles: true })" in script


def test_home_lists_every_algorithm_in_level_groups_that_work_without_scripts(site):
    page = (site / "index.html").read_text(encoding="utf-8")
    section = page.split('id="algorithms"')[1].split("</section>")[0]
    groups = re.findall(r'<div class="level-group" id="level-(\d+)">\s*<h3>(.+?)</h3>(.*?)</div>', section, re.S)
    assert len(groups) >= 3 and [name for _, name, _ in groups][:3] == ["入門", "基礎", "中級"]
    assert '<div class="level-tabs" role="tablist" aria-label="レベル" hidden>' in section   # タブは、動くときだけ出す
    assert "<details" not in section and 'class="level-group" id="level-1" hidden' not in section
    listed = 0
    for level, _, body in groups:
        links = re.findall(r'<li data-progress-set="[a-z0-9-]+" data-progress-total="\d+"><a href="([^"]+)">', body)
        assert links and f'aria-controls="level-{level}"' in section                  # HTML に全部のリンクがある
        listed += len(links)
    assert listed == section.count('<li data-progress-set=')                        # 分類の外に置き去りの題材がない
    assert "pace-standard" not in section
    # 一覧より上の順番は変えない：今日の1問 → 模試の案内 → 一覧
    order = [page.index(mark) for mark in ('id="daily"', 'id="algorithms"')]
    assert order == sorted(order)


# ---- 会員の確認方法（A案＝合言葉、B案＝サイトで入会）の切り替え ----

def _members_page(tmp_path, monkeypatch, members, legal=True, extra_args=()):
    if not (ROOT / "site" / "members" / "index.json").exists():
        pytest.skip("site/members/ がまだありません")
    simple = tmp_path / "content"
    simple.mkdir()
    for name in ("about.md", "for-teams.md"):
        (simple / name).write_text((ROOT / "content" / name).read_text(encoding="utf-8"), encoding="utf-8")
    if legal:
        for name in ("tokushoho.md", "privacy.md"):
            (simple / name).write_text((ROOT / "drafts" / "legal" / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(build, "SIMPLE_DIR", simple)
    code, dist = run_build(tmp_path, extra_args=extra_args, members=members)
    assert code == 0
    return dist, (dist / "members" / "index.html").read_text(encoding="utf-8")


def test_default_member_page_is_the_passphrase_one_and_has_no_trace_of_plan_b(tmp_path, monkeypatch):
    # content/ に表記のページを公開した後でも同じ結果になるように、表記のない原稿でビルドする
    site, html = _members_page(tmp_path, monkeypatch, {"price": 980}, legal=False)
    assert "/static/member.js" in html and "member-b.js" not in html and "data-member-api" not in html
    assert "合言葉" in html and "Stripe" not in html
    home = (site / "index.html").read_text(encoding="utf-8")
    assert "/tokushoho/" not in home and "/privacy/" not in home            # 下書きのうちは、リンクもページも出ない
    assert not (site / "tokushoho").exists() and not (site / "privacy").exists()
    assert (site / "static" / "member-b.js").exists()                       # ファイルは置いてあるが、どのページも読み込まない
    assert not [p for p in site.rglob("*.html") if "member-b.js" in p.read_text(encoding="utf-8")]


def test_both_mode_loads_passphrase_and_plan_b_side_by_side(tmp_path, monkeypatch):
    dist, html = _members_page(tmp_path, monkeypatch,
                               {"note_url": "https://note.com/x/membership", "price": 980, "method": "both",
                                "api_url": "https://api.drill.example/"})
    assert html.index("/static/member.js") < html.index("/static/member-b.js") < html.index("/static/mock.js")
    assert 'data-member-api="https://api.drill.example"' in html and 'data-price="200"' in html
    assert "月額200円" in re.sub(r"<[^>]+>", "", html) and "980" not in html                              # site.yaml の 980 は note の価格
    assert 'data-legal-url="/tokushoho/"' in html and 'data-privacy-url="/privacy/"' in html
    assert "data-join>会員になる" in html and "会員の方はメールでログイン" in html           # サイトでの入会が出る（合言葉の欄は member.js が出す）
    assert 'href="/tokushoho/"' in html and 'href="/privacy/"' in html
    assert "kaomoji.js" not in html
    for name, title in (("tokushoho", "特定商取引法に基づく表記"), ("privacy", "プライバシーポリシー")):
        assert f"<h1>{title}</h1>" in (dist / name / "index.html").read_text(encoding="utf-8")
    assert "/tokushoho/" in (dist / "index.html").read_text(encoding="utf-8")       # フッターからも行ける
    tokushoho = (dist / "tokushoho" / "index.html").read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex' in tokushoho                     # 表記のページは検索に載せない
    sitemap = (dist / "sitemap.xml").read_text(encoding="utf-8")
    assert "/tokushoho/" not in sitemap and "/privacy/" in sitemap
    for page in dist.rglob("index.html"):                                          # 全ページのフッターから行ける
        text = page.read_text(encoding="utf-8")
        if '<footer class="site-footer">' in text:
            assert 'href="/tokushoho/"' in text, page


def test_stripe_mode_drops_the_passphrase_module(tmp_path, monkeypatch):
    _, html = _members_page(tmp_path, monkeypatch, {"price": 980, "method": "stripe", "api_url": "https://api.drill.example"})
    assert "いつでも解約できます" in html and "<li>過去の模試もすべて解ける</li>" in html
    assert "/static/member.js" not in html and "/static/member-b.js" in html
    assert "data-join>会員になる" in html and "合言葉" not in html and "note で会員になる" not in html


def test_stripe_mode_does_not_publish_the_passphrase_keyring(tmp_path, monkeypatch):
    # リポジトリには stripe の間は鍵束がないので、複製にダミーを置いて確かめる
    public = tmp_path / "members-source"
    shutil.copytree(ROOT / "site" / "members", public)
    (public / "keyring.json").write_text("{}", encoding="utf-8")
    (public / "single").mkdir(exist_ok=True)
    (public / "single" / "mock-001.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(build, "MEMBERS_DIR", public)
    # 合言葉で開く鍵束（keyring.json と single/）は、サイトでの入会だけの方式では dist に出さない。ほかの会員向けファイルは出す
    dist, _ = _members_page(tmp_path / "s", monkeypatch, {"price": 980, "method": "stripe", "api_url": "https://api.drill.example"}) \
        if (tmp_path / "s").mkdir() is None else None
    assert not (dist / "members" / "keyring.json").exists() and not (dist / "members" / "single").exists()
    assert (dist / "members" / "index.json").exists() and (dist / "members" / "sample.json").exists()
    assert list((dist / "members" / "data").glob("*.json"))
    for method in ("passphrase", "both"):
        members = {"price": 980, "method": method}
        if method == "both":
            members["api_url"] = "https://api.drill.example"
        folder = tmp_path / method
        folder.mkdir()
        dist, _ = _members_page(folder, monkeypatch, members)
        assert (dist / "members" / "keyring.json").exists(), method          # 合言葉の方式に戻せば、また配られる


def test_plan_b_cannot_be_switched_on_without_api_url_or_legal_pages(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="api_url"):
        _members_page(tmp_path / "a", monkeypatch, {"method": "stripe", "api_url": ""}) if (tmp_path / "a").mkdir() is None else None
    with pytest.raises(SystemExit, match="tokushoho.md"):
        _members_page(tmp_path / "b", monkeypatch, {"method": "both", "api_url": "https://api.drill.example"}, legal=False) \
            if (tmp_path / "b").mkdir() is None else None
    with pytest.raises(SystemExit, match="members.method"):
        _members_page(tmp_path / "c", monkeypatch, {"method": "paypal"}) if (tmp_path / "c").mkdir() is None else None


def test_problem_page_titles_are_unique_and_match_the_algo_page_wording(site):
    titles = {}
    for page in sorted((site / "q").glob("*/*/index.html")):
        title = re.search(r"<title>(.*?)</title>", page.read_text(encoding="utf-8")).group(1)
        assert title not in titles, f"{page} と {titles.get(title)} の題名が同じ: {title}"
        titles[title] = page
        assert re.fullmatch(r".+の擬似言語トレース 練習問題\d{2}(（標準）|（じっくり）)?｜基本情報 科目B｜[^｜]+", title), title
    algo = (site / "algo" / "loop-sum-001" / "index.html").read_text(encoding="utf-8")
    topic = re.search(r"<title>(.+?)の擬似言語をトレースで解説", algo).group(1)
    first = re.search(r"<title>(.*?)</title>", (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")).group(1)
    assert first.startswith(topic + "の擬似言語トレース 練習問題01")


def test_learning_record_hooks_line_tip_and_share_row_are_in_the_pages(site):
    home = (site / "index.html").read_text(encoding="utf-8")
    algo = (site / "algo" / "loop-sum-001" / "index.html").read_text(encoding="utf-8")
    problem = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    for page in (home, algo, problem):
        assert page.index("/static/progress.js") < page.index("/static/app.js")
    assert 'id="progress-box" data-progress-scope="" hidden' in home
    assert re.search(r'<li data-progress-set="loop-sum-001" data-progress-total="\d+">', home)
    assert re.search(r'id="progress-box" data-progress-scope="[^"]*loop-sum-001/ [^"]*" hidden', algo)
    assert 'data-problem-id="loop-sum-001/01"' in problem and 'id="review-bar" hidden' in problem
    assert 'id="share-row" hidden' in problem and problem.count('class="note line-tip"') >= 1
    # 共有は、押したときにだけ開くリンク。ページに X のスクリプトや自動投稿は入れない
    for page in (home, algo, problem):
        assert "platform.twitter.com" not in page and "twitter.com/intent" not in page
    app = (ROOT / "site" / "static" / "app.js").read_text(encoding="utf-8")
    assert "https://twitter.com/intent/tweet?text=" in app and "noopener" in app
    # 会員ページの模試には共有を出さない（共有の指定は、無料サンプルの呼び出しにだけある）
    mock = (ROOT / "site" / "static" / "mock.js").read_text(encoding="utf-8")
    assert mock.count("share:") == 1 and "play(bundle, null)" in mock
    assert mock.index("function samplePage") < mock.index("share:")


def test_problem_page_is_ready_for_two_columns_step_trace_and_answer_time(site):
    problem = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    home = (site / "index.html").read_text(encoding="utf-8")
    algo = (site / "algo" / "loop-sum-001" / "index.html").read_text(encoding="utf-8")
    # 2列にするのは問題ページだけ（広い画面で、左にプログラム・右に設問）
    assert '<main id="main" class="wide">' in problem and '<main id="main">' in home and '<main id="main">' in algo
    practice = problem[problem.index('id="mode-practice"'):problem.index('<section class="review">')]
    assert practice.index('<div class="two-col">') < practice.index('<div class="col-program">') \
        < practice.index('<div class="program">') < practice.index('<div class="col-questions">') \
        < practice.index('data-kind="practice"') < practice.index('<div class="hints">')
    assert problem.count('<div class="two-col">') == problem.count('<div class="col-program">') == problem.count('<div class="col-questions">')
    style = (ROOT / "site" / "static" / "style.css").read_text(encoding="utf-8")
    assert ".two-col, .col-program, .col-questions { display: contents; }" in style      # 狭い画面では今までどおり1列
    wide = style[style.index("@media (min-width: 64rem)"):]
    assert ".problem.js .two-col { display: grid;" in wide and "position: sticky" in wide
    # 1ステップずつ表示と解答時間は、表の HTML を変えずに画面側で行う
    app = (ROOT / "site" / "static" / "app.js").read_text(encoding="utf-8")
    for text in ("1ステップずつ表示", "← 前へ", "次へ →", "すべて表示", "かかった時間：", "解答までの時間：", "visibilitychange"):
        assert text in app, text
    assert "step-controls" not in problem and 'class="giji-trace"' in problem
    mock = (ROOT / "site" / "static" / "mock.js").read_text(encoding="utf-8")
    assert "stopwatch" not in mock and "解答までの時間" not in mock                    # 模試の時間表示とは別のもの


def test_fill_blank_shows_each_choice_result_only_after_answering(site):
    page = (site / "q/loop-sum-001/01/index.html").read_text(encoding="utf-8")
    quiz = json.loads(re.search(r'id="quiz-data">(.*?)</script>', page, re.S).group(1))
    practice = page.split('id="mode-practice"')[1].split('id="mode-exam"')[0]
    block = practice.split('class="outcomes"')[1].split("</details>")[0]
    # 解答後にだけ表示する枠（.after-answer）の中にあり、その前には出ていない
    assert practice.index('class="result after-answer"') < practice.index('class="outcomes"')
    assert "実行結果を見る" not in practice.split('class="result after-answer"')[0]
    # 一覧は閉じた状態で、4つすべて。選んだ誤答の文は3つで、どれも隠してある
    assert '<details class="outcome-list">' in block and "<summary>" in block
    assert block.count("<li>") == 4 and block.count("（正解）</li>") == 1
    sentences = re.findall(r'<p class="outcome-chosen" data-choice="(.)" hidden>(.*?)</p>', block)
    assert len(sentences) == 3 and quiz["practice"][0]["answer"] not in [label for label, _ in sentences]
    assert all("正しくは" in text or "正しい選択肢では" in text for _, text in sentences)
    css = (site / "static" / "style.css").read_text(encoding="utf-8")
    assert ".problem.js .after-answer" in css
    # 本番形式（プログラムの空欄）にも同じ表示がある
    exam = page.split('id="mode-exam"')[1].split('class="review"')[0]
    assert exam.index('class="result after-answer"') < exam.index('class="outcomes"')
    assert exam.split('class="outcomes"')[1].split("</details>")[0].count("<li>") == exam.count('name="exam"')


def test_other_question_types_have_no_choice_results(site):
    page = (site / "q/loop-sum-001/02/index.html").read_text(encoding="utf-8")     # 偶数番は戻り値の設問
    practice = page.split('id="mode-practice"')[1].split('id="mode-exam"')[0]
    assert 'class="outcomes"' not in practice
    exam = json.loads((ROOT / "problems" / "loop-sum-001" / "02.json").read_text(encoding="utf-8"))["exam"]
    assert build.exam_outcomes({**exam, "form": "statement"}) is None


def test_every_saved_fill_blank_has_a_result_for_every_choice():
    found = 0
    for path in sorted((ROOT / "problems").glob("*/[0-9]*.json")):
        snap = json.loads(path.read_text(encoding="utf-8"))
        for question in snap["practice"]["questions"]:
            if question["type"] == "fill_blank":
                assert len(build.practice_outcomes(question)["rows"]) == len(question["choices"]), path
                found += 1
            else:
                assert build.practice_outcomes(question) is None
        exam = snap.get("exam")
        if exam and exam["form"] == "program_blank":
            assert len(build.exam_outcomes(exam)["rows"]) == len(exam["choices"]), path
    assert found > 0


def test_choice_result_sentences():
    lines = ["それぞれの選択肢を空欄に入れて、実際に動かした結果は次のとおりです。", "「a」→ 戻り値は 3（正解）", "「b」→ 戻り値は 5", "「c」→ 途中で止まる（配列の範囲外）",
             "「d」→ 繰返しが終わらない"]
    rows = build.choice_outcomes([(label, f"「{t}」") for label, t in zip("アイウエ", "abcd")], lines, "ア")["rows"]
    assert rows[0]["sentence"] is None
    assert rows[1]["sentence"] == "この選択肢を入れると、戻り値は 5 になります（正しくは 3）"
    assert rows[2]["result"] == "この選択肢では実行中にエラーになります"
    assert rows[2]["sentence"].startswith("この選択肢では実行中にエラーになります")
    assert rows[3]["sentence"] == "この選択肢を入れると、繰返しが終わりません（正しくは 戻り値は 3）"
    assert build.choice_outcomes([("ア", "「z」")], lines, "ア") is None


def test_only_an_exactly_matching_list_is_taken_out_of_the_explanation():
    heading = "それぞれの選択肢を空欄に入れて、実際に動かした結果は次のとおりです。"
    choices = [("ア", "「a」"), ("イ", "「b」")]
    block = [heading, "「a」→ 戻り値は 3（正解）", "「b」→ 戻り値は 5"]
    assert build.choice_outcomes(choices, ["前の文", *block, "後の文"], "ア")["rest"] == ["前の文", "後の文"]
    for broken in (block[1:],                                   # 見出しがない
                   [heading, block[1]],                         # 行が足りない
                   [heading, block[1], "別の文", block[2]],     # 間に別の文がある
                   [*block, *block]):                           # 一覧が2つある
        assert build.choice_outcomes(choices, broken, "ア") is None


def test_every_fill_blank_page_lists_the_results_once_and_keeps_the_rest(tmp_path):
    """公開する全ページ（保存済みの問題を読むだけ）で確かめる。"""
    from markupsafe import escape

    dist = tmp_path / "dist"
    assert build.main(["--config", str(ROOT / "site.yaml"), "--out", str(dist),
                       "--problems", str(ROOT / "problems"), "--frozen", "--no-ogp", "--no-validate"]) == 0

    def check(result_html, explain_lines, shown_choices):
        assert result_html.count('class="outcome-list"') == 1
        assert "実際に動かした結果は次のとおりです" not in result_html      # 古い一覧の見出し
        for shown in shown_choices:                                       # どの選択肢の結果も1回だけ
            assert result_html.count(str(escape(shown)) + "</code> → ") == 1
            assert str(escape(shown + "→ ")) not in result_html
        start = next(i for i, line in enumerate(explain_lines) if build.OUTCOME_HEADING.fullmatch(line))
        for line in explain_lines[:start] + explain_lines[start + 1 + len(shown_choices):]:
            assert f"<li>{escape(line)}</li>" in result_html
        assert "<strong>正解：" in result_html

    checked = 0
    pages = sorted((dist / "q").glob("*/*/index.html"))     # 出力した問題ページすべて
    assert len(pages) > 700
    for file in pages:
        path = ROOT / "problems" / file.parent.parent.name / f"{file.parent.name}.json"
        snap = json.loads(path.read_text(encoding="utf-8"))
        page = file.read_text(encoding="utf-8")
        results = [part.split("</section>")[0] for part in page.split('class="result after-answer"')[1:]]
        questions = snap["practice"]["questions"]
        for question, html in zip(questions, results):
            if question["type"] == "fill_blank":
                check(html, question["explain"], [f"「{c['text']}」" for c in question["choices"]])
                checked += 1
            else:
                assert all(f"<li>{escape(line)}</li>" in html for line in question["explain"]), path
        exam = snap.get("exam")
        if exam:
            html = results[len(questions)]
            if exam["form"] == "program_blank":
                names = exam["blanks"]
                check(html, exam["explain"], [
                    "，".join(f"{b}「{t}」" if len(names) > 1 else f"「{t}」" for b, t in zip(names, c["texts"]))
                    for c in exam["choices"]])
                checked += 1
            else:
                assert all(f"<li>{escape(line)}</li>" in html for line in exam["explain"]), path
        assert str(escape(snap["explanation"])) in page          # 下の「解説」欄の文章
    assert checked > 500


def build_published(out):
    """公開中の問題（problems/）と本番の設定でビルドする。--frozen なので problems/ には何も書かない。"""
    assert build.main(["--config", str(ROOT / "site.yaml"), "--out", str(out),
                       "--frozen", "--no-ogp", "--no-validate"]) == 0
    return {path.relative_to(out).as_posix(): path.read_text(encoding="utf-8") for path in out.rglob("*.html")}


def test_old_unset_wording_is_replaced_only_in_trace_cells_of_published_pages(tmp_path, monkeypatch):
    new = build_published(tmp_path / "new")
    with monkeypatch.context() as patch:
        patch.setattr(build, "saved_trace_html", build.trace_table_html)      # 置き換えないビルド
        old = build_published(tmp_path / "old")
    cell = re.compile(r"(<td[^>]*>)未設定(</td>)")
    assert any(cell.search(page) for name, page in old.items() if name.startswith("q/"))   # 古いデータが実際にある
    assert not [name for name, page in new.items() if cell.search(page)]
    # セルの置き換えのほかは、全ページが1文字も変わらない
    assert new.keys() == old.keys()
    assert not [name for name in new if new[name] != cell.sub(r"\g<1>未定義\g<2>", old[name])]


def test_unset_wording_outside_trace_cells_is_left_as_it_is():
    snap = json.loads((ROOT / "problems" / "array-reverse-001" / "01.json").read_text(encoding="utf-8"))
    snap["description"] = snap["explanation"] = "未設定"
    snap["practice"]["questions"][0]["prompt"] = "未設定"
    snap["practice"]["questions"][0]["choices"][0]["text"] = "未設定"
    snap["exam"]["body"] = ["未設定"]
    name = snap["trace"]["names"][0]
    snap["trace"]["rows"][0]["cells"][name] = ["{未設定, 1}", False]          # ちょうど「未設定」ではない値
    snap["trace"]["rows"][1]["cells"][name] = ["未設定", False]
    before = json.dumps(snap, ensure_ascii=False)
    view = build.view_from_snapshot(snap)
    assert view["problem"]["description"] == view["problem"]["explanation"] == "未設定"
    assert view["questions"][0]["prompt"] == view["questions"][0]["choices"][0]["text"] == "未設定"
    assert view["exam"]["body"] == ["未設定"]
    assert ">{未設定, 1}</td>" in view["trace_html"]
    assert ">未設定</td>" not in view["trace_html"] + view["hint_steps_html"]
    assert json.dumps(snap, ensure_ascii=False) == before                     # 元のデータは書き換えない


class _Ancestors(HTMLParser):
    """指定した class の要素ごとに、外側の要素の class と、中のリンク・文章を集める。"""
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}

    def __init__(self, target):
        super().__init__()
        self.target, self.stack, self.found, self.inside = target, [], [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if self.inside is None and self.target in classes:
            self.found.append({"outer": [c for _, cs, _ in self.stack for c in cs],
                               "kinds": [k for _, _, k in self.stack if k], "links": [], "text": ""})
            self.inside = len(self.stack)
        if tag == "a" and self.inside is not None:
            self.found[-1]["links"].append(attrs.get("href"))
        if tag not in self.VOID:
            self.stack.append((tag, classes, attrs.get("data-kind")))

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()[0] != tag:
            pass
        if self.inside is not None and len(self.stack) <= self.inside:
            self.inside = None

    def handle_data(self, data):
        if self.inside is not None:
            self.found[-1]["text"] += data


def elements(html, css_class):
    parser = _Ancestors(css_class)
    parser.feed(html)
    return parser.found


def test_next_link_sits_right_under_the_last_result(site):
    """次の問題：最後の設問と本番形式の結果の中（＝解答するまで隠れる所）にも置き、末尾の行き先と同じにする。"""
    for number, href in (("01", "/q/loop-sum-001/02/"), ("03", "/q/while-gcd-002/01/")):    # 03 はじっくりの最後 → 次の題材
        html = (site / f"q/loop-sum-001/{number}/index.html").read_text(encoding="utf-8")
        found = elements(html, "next-near")
        assert [f["kinds"] for f in found] == [["practice"], ["exam"]]
        for near in found:
            assert "after-answer" in near["outer"] and near["links"] == [href]
        practice = html.split('data-kind="practice"')
        assert 'class="next-near"' in practice[-1] and all('class="next-near"' not in p for p in practice[:-1])
        pager = html.split('<nav class="pager">')[1].split("</nav>")[0]
        assert f'href="{href}"' in pager                                   # 末尾のリンクは残す


def test_set_end_guides_to_the_mock_and_members_only_on_the_last_problem(site):
    """セットの最後の問題：解き終えたあとに、模試と会員ページの短い案内。金額と顔文字は入れない。"""
    if not (ROOT / "site" / "members" / "index.json").exists():
        pytest.skip("site/members/ がまだありません")
    last = (site / "q/loop-sum-001/03/index.html").read_text(encoding="utf-8")
    found = elements(last, "set-end")
    assert [f["kinds"] for f in found] == [["practice"], ["exam"]]
    for guide in found:
        assert "after-answer" in guide["outer"] and guide["links"] == ["/mock/sample/", "/members/"]
        assert "円" not in guide["text"] and "data-kaomoji" not in guide["text"]
    for number in ("01", "02"):
        assert 'class="set-end' not in (site / f"q/loop-sum-001/{number}/index.html").read_text(encoding="utf-8")


def test_every_guide_page_ends_with_the_sample_mock(site):
    if not (ROOT / "site" / "members" / "sample.json").exists():
        pytest.skip("site/members/ がまだありません")
    pages = sorted((site / "guide").rglob("index.html"))
    assert len(pages) >= 2
    for path in pages:
        article = path.read_text(encoding="utf-8").split("<article>")[1].split("</article>")[0]
        tail = article.rsplit('<p class="mock-cta">', 1)
        assert len(tail) == 2 and 'href="/mock/sample/"' in tail[1], path
        assert tail[1].strip().endswith("</p>") and tail[1].count("</p>") == 1 and "円" not in tail[1], path
    for name in ("about", "for-teams"):
        assert 'class="mock-cta"' not in (site / name / "index.html").read_text(encoding="utf-8")


def test_sample_result_puts_the_member_guide_after_the_review_rows():
    """結果の並び：点数 → 主ボタン → 間違えた問題 → 正解した問題（閉じる）→ 会員への案内。題材別の表はない。"""
    script = (ROOT / "site" / "static" / "mock.js").read_text(encoding="utf-8")
    grade = script[script.index("function grade("):script.index("function begin(")]
    assert "breakdownNode" not in script and "mock-breakdown" not in script
    order = ["mock-score", "mock-stats", "nextStepNode(", "'間違えた問題'", "review-more", "options.after()"]
    assert [grade.index(word) for word in order] == sorted(grade.index(word) for word in order)
    upsell = script[script.index("'mock-upsell'"):script.index("会員ページを見る")]
    assert "円" not in upsell and "Kaomoji" not in upsell
    assert "Kaomoji.say" in grade and grade.index("Kaomoji.say") < grade.index("mock-score")   # 顔文字は点数の前（会員の模試では kaomoji.js がなく出ない）


def test_404_page_has_its_own_tab_title(site):
    title = lambda name: re.search(r"<title>(.*?)</title>", (site / name).read_text(encoding="utf-8")).group(1)
    assert title("404.html") == "ページが見つかりません｜テストサイト"
    assert title("index.html") == "テストサイト｜説明"


# ---- 特定商取引法に基づく表記・プライバシーポリシーの下書き ----

def _published_part(name):
    return (ROOT / "drafts" / "legal" / name).read_text(encoding="utf-8").split("<!-- ---8<---")[0]


def test_tokushoho_draft_states_the_decided_terms_and_leaves_name_and_email_blank():
    text = _published_part("tokushoho.md")
    rows = dict(re.findall(r"^\| ([^|]+?) \| (.+?) \|$", text, re.M))
    for item in ("販売業者", "所在地", "電話番号"):
        assert rows[item] == "請求があった場合には遅滞なく開示いたします"
    assert rows["運営統括責任者"] == "%%OPERATOR_NAME%%" and rows["メールアドレス"] == "%%CONTACT_EMAIL%%"   # 本名は書かない
    assert "200円（税込）" in rows["販売価格"] and "クレジットカード" in rows["支払方法"]
    for item in ("サイトのURL", "サービスの内容", "商品代金以外に必要な料金", "支払時期", "提供時期",
                 "契約期間・自動更新", "解約の方法", "返金・キャンセル", "動作環境", "特別な販売条件"):
        assert rows.get(item), item
    refund = rows["返金・キャンセル"]
    assert "初めてご入会" in refund and "最初の1か月分だけ返金" in refund and "次の更新日の前日まで" in refund
    assert "2か月目以降は返金しません" in refund and "次の更新から請求されません" in refund
    assert "サイトの不具合" in refund and "月にかかわらず" in refund and "個別に対応" in refund and "返金を含みます" in refund
    assert "【" not in text


def test_privacy_draft_says_what_each_outside_service_receives():
    text = _published_part("privacy.md")
    for company in ("Stripe", "Cloudflare", "Resend"):
        assert re.search(rf"^\| {company}[^|]*\| [^|]+ \| [^|]+ \|$", text, re.M), company
    assert "note で入会した場合" not in text
    assert "連絡先：%%CONTACT_EMAIL%%" in text


# ---- 本名とメールアドレスは、公開のビルドのときに GitHub の秘密の値から差し込む ----

BOTH = {"price": 980, "method": "both", "api_url": "https://api.drill.example"}


def _legal_pages(dist):
    return [(dist / name / "index.html").read_text(encoding="utf-8") for name in ("tokushoho", "privacy")]


def test_name_and_email_are_filled_in_from_the_environment_when_building(tmp_path, monkeypatch):
    monkeypatch.setenv("LEGAL_OPERATOR_NAME", "試験 偽名")
    monkeypatch.setenv("LEGAL_CONTACT_EMAIL", "fake@example.invalid")
    dist, _ = _members_page(tmp_path, monkeypatch, BOTH, extra_args=("--require-legal",))
    tokushoho, privacy = _legal_pages(dist)
    assert "試験 偽名" in tokushoho and "fake@example.invalid" in tokushoho and "fake@example.invalid" in privacy
    assert "%%" not in tokushoho + privacy


def test_publishing_build_stops_when_a_secret_is_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("LEGAL_OPERATOR_NAME", raising=False)
    monkeypatch.setenv("LEGAL_CONTACT_EMAIL", "fake@example.invalid")
    with pytest.raises(SystemExit, match="LEGAL_OPERATOR_NAME"):
        _members_page(tmp_path / "a", monkeypatch, BOTH, extra_args=("--require-legal",)) if (tmp_path / "a").mkdir() is None else None
    monkeypatch.setenv("LEGAL_OPERATOR_NAME", "   ")                       # 空っぽも、設定していないのと同じ
    with pytest.raises(SystemExit, match="LEGAL_OPERATOR_NAME"):
        _members_page(tmp_path / "b", monkeypatch, BOTH, extra_args=("--require-legal",)) if (tmp_path / "b").mkdir() is None else None


def test_local_build_without_secrets_shows_a_note_instead_of_the_placeholder(tmp_path, monkeypatch):
    monkeypatch.delenv("LEGAL_OPERATOR_NAME", raising=False)
    monkeypatch.delenv("LEGAL_CONTACT_EMAIL", raising=False)
    dist, _ = _members_page(tmp_path, monkeypatch, BOTH)
    tokushoho, privacy = _legal_pages(dist)
    assert "%%" not in tokushoho + privacy and "GitHub の秘密の値から入ります" in tokushoho


def test_secret_values_cannot_break_the_page(tmp_path, monkeypatch):
    monkeypatch.setenv("LEGAL_OPERATOR_NAME", "山田 | <b>太郎</b>")
    monkeypatch.setenv("LEGAL_CONTACT_EMAIL", "a@example.invalid\n| 販売価格 | 0円 |")
    dist, _ = _members_page(tmp_path, monkeypatch, BOTH, extra_args=("--require-legal",))
    tokushoho, _ = _legal_pages(dist)
    assert "<b>" not in tokushoho and "&lt;b&gt;" in tokushoho
    rows = len(re.findall(r"^\| ", _published_part("tokushoho.md"), re.M))                # 見出しの行も含む
    assert tokushoho.count("<tr>") == rows and "&#124; 販売価格 &#124; 0円" in tokushoho   # 偽の行は増えず、文字として出る


def test_only_the_publishing_step_gets_the_secrets_and_requires_them():
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "run: python build.py --frozen --require-legal" in workflow
    assert workflow.count("secrets.LEGAL_OPERATOR_NAME") == 1 and workflow.count("secrets.LEGAL_CONTACT_EMAIL") == 1
    assert workflow.index("python -m pytest") < workflow.index("secrets.LEGAL_OPERATOR_NAME")      # テストには渡さない
