#!/usr/bin/env python3
"""静的サイトのビルド：テンプレートから問題を作り、dist/ に HTML 一式を出力する。

    python build.py                  # 検査 → 問題の確定 → HTML → 共有用画像 → sitemap → リンク検査
    python build.py --no-ogp         # 共有用画像を作らない（速い。見た目の確認用）
    python -m http.server -d dist    # 手元で確認（http://localhost:8000）

テンプレートを足したら、もう一度このスクリプトを動かすだけでよい。
一度作った問題は problems/ に生成結果ごと保存してあり、以後は作り直さない。
テンプレートを直しても、公開済みの問題の URL と中身は変わらず、新しく作る問題にだけ反映される。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from html import escape as html_escape
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import jinja2
import markdown
import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from giji.errors import GijiError  # noqa: E402
from giji.exam import build_exam  # noqa: E402
from giji.explain import explain  # noqa: E402
from giji.generator import Template, append_variant, generate, load_templates  # noqa: E402
from giji.render import source_html, trace_rows, trace_table_html  # noqa: E402
from validate_templates import check_template  # noqa: E402

LEVEL_NAMES = {1: "入門", 2: "基礎", 3: "中級", 4: "発展"}
PACE_NAMES = {"standard": "標準", "long": "じっくり"}
PACE_NOTES = {"standard": "本試験と同じくらいの量", "long": "長めのトレースで力をつける"}
DAILY_MAX_LINES = 9        # トップの「今日の1問」に載せるプログラムの長さの上限
DAILY_PER_SET = 5          # 1つの問題セットから「今日の1問」に使う数
CHOICE_LABELS = "アイウエオカキクケコ"
QUESTION_ORDER = {"fill_blank": 0, "var_at_line": 1, "exec_count": 2, "return_value": 3}
PLACEHOLDER_URL = "https://example.com"
START_ALGO = "loop-sum-001"  # 最初に解く題材（いちばん基本の形）。トップの「ここから始める」と学習順の始まり

DEFAULTS = {
    "name": "擬似言語トレースドリル", "exam_label": "", "tagline": "", "description": "",
    "base_url": PLACEHOLDER_URL, "custom_domain": "", "base_path": "",
    "problems": {"indexed": 10, "extra": 20, "candidates": 150, "min_weight": 0.5},
    "contact": {"form_url": "", "email": ""},
    "analytics": {"cloudflare_token": ""},
    "search_console": {"google_verification": ""},
    "ogp": {"font": "site/fonts/NotoSansJP-Bold.otf"},
    # method: 会員の確認方法。passphrase＝note＋合言葉（今の方式）、both＝合言葉とサイトでの入会の両方、stripe＝サイトでの入会だけ
    # price は note の価格（合言葉の方式）、billing_price はサイトで入会するとき（both・stripe）の価格。Stripe の価格と合わせる
    # api_url: both・stripe のときに使う Workers の URL（例 https://api.tracedrill.com）。MIGRATION_B.md を参照
    "members": {"note_url": "", "price": 980, "billing_price": 200, "method": "passphrase", "api_url": ""},
}
SIMPLE_DIR = ROOT / "content"                 # about.md など、1枚もののページの置き場（テストで差し替える）
LEGAL_PAGES = ("tokushoho", "privacy")        # 特定商取引法に基づく表記、プライバシーポリシー（content/ にあるときだけ出す）
#: 表記のページの印 → 環境変数。本名とメールアドレスはリポジトリに書かず、公開のビルド（GitHub Actions）のときに
#: GitHub の秘密の値（secrets）から差し込む。MIGRATION_B.md の E-3
LEGAL_SECRETS = {"%%OPERATOR_NAME%%": "LEGAL_OPERATOR_NAME", "%%CONTACT_EMAIL%%": "LEGAL_CONTACT_EMAIL"}
LEGAL_UNFILLED = "（公開時に GitHub の秘密の値から入ります）"
MEMBERS_DIR = ROOT / "site" / "members"      # 暗号化済みの会員向けファイル（tools/members.py が作る）
PASSPHRASE_ONLY = ("keyring.json", "single")      # site/members/ のうち、合言葉の方式でだけ使うもの
MOCK_NAME = "アルゴリズム16問模試（トレース中心）"


# ---- 設定と原稿 ----

def load_config(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    site = {}
    for key, default in DEFAULTS.items():
        value = data.get(key, default)
        if isinstance(default, dict):
            value = {**default, **(value or {})}
        site[key] = value
    site["base_url"] = str(site["base_url"]).rstrip("/")
    site["base_path"] = str(site["base_path"] or "").rstrip("/")
    return site


def read_content(path: Path, fill: dict | None = None) -> tuple[dict, str]:
    """先頭の --- で囲んだ設定と、Markdown 本文（HTML に変換済み）を返す。fill は、本文の印を置き換える文字列。"""
    text = path.read_text(encoding="utf-8")
    for mark, value in (fill or {}).items():
        text = text.replace(mark, value)
    meta: dict = {}
    if text.startswith("---"):
        _, front, text = text.split("---", 2)
        meta = yaml.safe_load(front) or {}
    body = markdown.markdown(text, extensions=["fenced_code", "tables"])
    return meta, body


# ---- 解説ページどうしのつながり ----

#: ほとんどの題材に付いていて、「似ている」の手がかりにならないタグ
COMMON_TAGS = {"for", "if", "else", "while", "and", "配列"}
#: タグ → 関係する読み方ガイド（content/guide/ のファイル名）
GUIDE_TAGS = {
    "arrays": {"配列", "二次元配列", "配列の操作", "交換"},
    "loops": {"for", "while", "do-while", "二重ループ"},
    "division": {"の商", "の余り", "mod"},
}


def related_algos(algo: dict, algos: list, limit: int = 3) -> list:
    """タグが重なる題材を近い順に選ぶ。足りなければ、同じレベルの題材で埋める。"""
    mine = set(algo["tags"]) - COMMON_TAGS
    scored = []
    for other in algos:
        if other["id"] == algo["id"]:
            continue
        shared = len(mine & (set(other["tags"]) - COMMON_TAGS))
        scored.append((-shared, abs(other["level"] - algo["level"]), other["title"], other))
    scored.sort(key=lambda item: item[:3])
    return [item[3] for item in scored[:limit]]


def related_guides(algo: dict, guides: list) -> list:
    """題材のタグに合う読み方ガイド。トレース表の書き方と、書き方の早見表は必ず入れる。"""
    wanted = {name for name, tags in GUIDE_TAGS.items() if tags & set(algo["tags"])} | {"trace-table", "notation"}
    return [g for g in guides if g["path"].strip("/").split("/")[-1] in wanted]


def learning_order(algos: list) -> list:
    """題材を解いていく順（セットの最後の「次の題材」と、トップの「続きから」が使う）。

    START_ALGO から始めて、残りのうち レベルが低いもの → 直前の題材と共通のタグが多いもの → 題名、の順に選ぶ。
    1本道なので、行き先が行ったり来たりせず、すべての題材を1回ずつ通る。
    """
    rest = sorted(algos, key=lambda a: (a["level"], a["title"]))
    order: list = []
    following = next((a for a in rest if a["id"] == START_ALGO), rest[0] if rest else None)
    while following:
        order.append(following)
        rest.remove(following)
        tags = set(following["tags"]) - COMMON_TAGS
        following = min(rest, key=lambda a: (a["level"], -len(tags & set(a["tags"])), a["title"]), default=None)
    return order


# ---- 問題の選び方 ----

def pick_new_seeds(template: Template, cfg: dict, frozen: list, count: int, warnings: list) -> list:
    """新しく作る問題の種（seed）を count 個選ぶ。

    保存済みの問題と同じもの（プログラムも呼出しも同じ）は選ばない。
    答えがまだ出ていない問題を優先し、似た問題ばかりにならないようにする。
    """
    if count <= 0:
        return []
    pool = {}
    for seed in range(int(cfg["candidates"])):
        try:
            pool[seed] = generate(template, seed)
        except GijiError:
            continue
    used = {(snap["source"], snap["call"]) for snap in frozen}
    seen_answers = {(q["type"], q["answer"]) for snap in frozen
                    for q in snap.get("practice", {}).get("questions", [])}
    picked: list = []
    while len(picked) < count:
        best, best_score = None, -1
        for seed, problem in pool.items():
            if seed in picked or (problem.source, problem.call) in used:
                continue
            score = sum(1 for q in problem.questions if (q.type, q.answer) not in seen_answers)
            if score > best_score:
                best, best_score = seed, score
        if best is None:
            warnings.append(f"{template.id}: 値の違う問題があと {count - len(picked)} 問そろいませんでした。"
                            "params の範囲を広げてください")
            break
        picked.append(best)
        used.add((pool[best].source, pool[best].call))
        seen_answers.update((q.type, q.answer) for q in pool[best].questions)
    return picked


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_new_json(path: Path, data: dict) -> None:
    """新しいファイルとしてだけ保存する。同じ名前のファイルがあれば、上書きせずに止まる。

    公開済みの問題を誤って書き換えないための最後の歯止め（"x" は「なければ作る、あれば失敗」）。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def number_ranges(numbers: list[int]) -> str:
    """[3, 7, 8, 9] を「03, 07〜09」の形にする。"""
    parts, start, previous = [], None, None
    for number in sorted(numbers) + [None]:
        if start is None:
            start = previous = number
        elif number is not None and number == previous + 1:
            previous = number
        else:
            parts.append(f"{start:02d}" if start == previous else f"{start:02d}〜{previous:02d}")
            start = previous = number
    return ", ".join(parts)


# ---- 問題ページの中身 ----

def question_focus(problem, question) -> dict:
    """設問が指す行・その回のステップ番号・変数（JavaScript が色付けに使う）。"""
    detail = question.detail
    steps = problem.result.steps
    if question.type == "var_at_line":
        hits = [s for s in steps if s.line == detail["line"] and detail["var"] in s.vars]
        return {"line": detail["line"], "variable": detail["var"],
                "step": hits[detail["pass"] - 1].index, "showLineBefore": True}
    if question.type == "exec_count":
        return {"line": detail["line"], "variable": None, "step": None, "showLineBefore": True}
    if question.type == "fill_blank":
        return {"line": detail["line"], "variable": None, "step": None, "showLineBefore": False}
    returns = [s for s in steps if s.kind == "return"]
    if not returns:
        return {"line": None, "variable": None, "step": None, "showLineBefore": False}
    top = min(s.depth for s in returns)
    last = [s for s in returns if s.depth == top][-1]
    return {"line": last.line, "variable": None, "step": last.index, "showLineBefore": False}


def pick_questions(problem, number: int, min_weight: float) -> list:
    """静的ページに出す設問を選ぶ。

    空欄補充の問題文は戻り値を明かすので、同じページに「戻り値はどれか」は置けない。
    奇数番の問題は空欄補充を、偶数番の問題は戻り値を出して、ページごとの違いも作る。
    """
    questions = [q for q in problem.questions if q.weight >= min_weight]
    kinds = {q.type for q in questions}
    if {"fill_blank", "return_value"} <= kinds:
        drop = "return_value" if number % 2 == 1 else "fill_blank"
        questions = [q for q in questions if q.type != drop]
    return sorted(questions, key=lambda q: QUESTION_ORDER[q.type])


def trace_data(result) -> dict:
    names, rows = trace_rows(result)
    return {"names": names, "rows": rows}


def make_snapshot(template: Template, seed: int, number: int, min_weight: float) -> dict:
    """問題を1つ生成し、ページに必要なものをすべて含むデータにする（これを保存して固定する）。"""
    problem = generate(template, seed)
    questions = pick_questions(problem, number, min_weight)
    practice = []
    for question in questions:
        if not question.choices:
            continue                      # 記述式になった設問は静的ページでは扱わない
        labels = dict(zip(question.choices, CHOICE_LABELS))
        practice.append({
            "type": question.type, "prompt": question.prompt,
            "choices": [{"label": labels[c], "text": c} for c in question.choices],
            "answer": question.answer, "answer_label": labels[question.answer],
            "explain": explain(problem, question), "focus": question_focus(problem, question),
        })
    blank = next((q for q in questions if q.type == "fill_blank"), None)

    exam_data = None
    exam = build_exam(template, problem, number, min_weight)
    if exam is not None:
        labelled = [{"label": CHOICE_LABELS[i], "texts": texts} for i, texts in enumerate(exam.choices)]
        answer = labelled[exam.answer_index]
        pairs = "，".join(f"{b} {t}" for b, t in zip(exam.blanks, answer["texts"]))
        exam_data = {
            "form": exam.form, "lead": exam.lead, "body": [p for p in exam.body if p],
            "blanks": exam.blanks, "choices": labelled, "answer_label": answer["label"],
            "answer_text": pairs if len(exam.blanks) > 1 else answer["texts"][0],
            "explain": exam.explain, "source": exam.source,
            "markers": {str(line): mark for line, mark in exam.markers.items()},
            "focus": exam.focus,
        }
    return {
        "version": 1, "template_id": template.id, "number": number, "seed": seed,
        "description": problem.description, "call": problem.call, "source": problem.source,
        "explanation": problem.explanation,
        "practice": {"source": blank.source if blank else problem.source, "questions": practice},
        "exam": exam_data, "trace": trace_data(problem.result),
    }


def make_example(template: Template, seed: int) -> dict:
    """解説ページに載せる例題（全トレースつき）のデータ。"""
    problem = generate(template, seed)
    return {
        "version": 1, "template_id": template.id, "seed": seed, "call": problem.call,
        "source": problem.source, "trace": trace_data(problem.result),
        "questions": [{"prompt": q.prompt, "answer": q.answer, "explain": explain(problem, q)}
                      for q in problem.questions if q.type != "fill_blank"],
    }


def hint_step_count(snap: dict) -> int:
    """ヒントで見せる「最初の数ステップ」の数。設問が答えを聞いているステップより手前で止める。"""
    asked = [q["focus"].get("step") for q in snap["practice"]["questions"]]
    asked = [step for step in asked if step]
    total = len(snap["trace"]["rows"])
    limit = min(6, max(2, total // 4))
    if asked:
        limit = min(limit, min(asked) - 1)
    return limit if limit >= 2 else 0


def daily_item(snap: dict, title: str, level_name: str, path: str) -> dict | None:
    """トップの「今日の1問」用に、保存済みの問題から設問を1つ取り出す。"""
    if len(snap["source"].split("\n")) > DAILY_MAX_LINES:
        return None
    for question in snap["practice"]["questions"]:
        if question["type"] != "fill_blank" and len(question["choices"]) == 4:
            return {
                "title": title, "level": level_name, "path": path, "call": snap["call"],
                "source_html": source_html(snap["source"]), "prompt": question["prompt"],
                "choices": question["choices"], "answer": question["answer_label"],
                "answer_text": question["answer"], "explain": question["explain"],
                "line": question["focus"].get("line") if question["focus"].get("showLineBefore") else None,
            }
    return None


# ---- 空欄補充：各選択肢を入れたときの実行結果 ----

#: 保存してある解説の一覧の見出し（練習形式は「、」、本番形式は「，」）
OUTCOME_HEADING = re.compile("それぞれの選択肢を空欄に入れて[、，]実際に動かした結果は次のとおりです。")


def _result_sentence(chosen: str, correct: str) -> str:
    """誤った選択肢を選んだ人に見せる文。chosen・correct は解説に保存してある実行結果の文。"""
    value = "戻り値は "
    right = correct[len(value):] if chosen.startswith(value) and correct.startswith(value) else correct
    if chosen.startswith("途中で止まる"):
        return f"この選択肢では実行中にエラーになります（正しい選択肢では、{correct} になります）"
    if chosen == "繰返しが終わらない":
        head = "この選択肢を入れると、繰返しが終わりません"
    elif chosen == "プログラムとして成り立たない":
        head = "この選択肢を入れると、プログラムとして成り立ちません"
    elif chosen == "何も返さない":
        head = "この選択肢を入れると、何も返しません"
    else:
        head = f"この選択肢を入れると、{chosen} になります"
    return f"{head}（正しくは {right}）"


def choice_outcomes(choices: list, explain_lines: list, answer_label: str) -> dict | None:
    """選択肢ごとの実行結果を、保存済みの解説の一覧（「選択肢」→ 結果）から取り出す。

    問題を作り直して実行し直すと、テンプレートを直したあとは保存済みの問題と一致しないことがある。
    解説の一覧は問題と一緒に固定されているので、画面の内容が食い違うことがない。
    choices は (記号, 一覧の行の中での表し方) の並び。

    一覧は「見出しの1行＋選択肢の数だけ続く結果の行」。この形がそのまま見つかったときだけ、
    結果（rows）と、一覧を除いた残りの解説（rest）を返す。少しでも違えば None を返し、
    画面には保存してある解説をそのまま出す（解説のほかの文章を消さないことを優先する）。
    """
    heads = [i for i, line in enumerate(explain_lines) if OUTCOME_HEADING.fullmatch(line)]
    if len(heads) != 1:
        return None
    start, end = heads[0], heads[0] + 1 + len(choices)
    block = explain_lines[start + 1:end]
    results = {}
    for label, shown in choices:
        head = f"{shown}→ "
        found = [line for line in block if line.startswith(head)]
        if len(found) != 1:
            return None
        results[label] = (shown, found[0][len(head):].removesuffix("（正解）"))
    if len(block) != len(choices) or len(results) != len(choices) or answer_label not in results:
        return None
    correct = results[answer_label][1]
    rows = []
    for label, (shown, result) in results.items():
        error = result.startswith("途中で止まる")
        rows.append({
            "label": label, "shown": shown, "correct": label == answer_label,
            "result": "この選択肢では実行中にエラーになります" if error else result,
            "sentence": None if label == answer_label else _result_sentence(result, correct),
        })
    return {"rows": rows, "rest": explain_lines[:start] + explain_lines[end:]}


def practice_outcomes(question: dict) -> dict | None:
    if question["type"] != "fill_blank":
        return None
    return choice_outcomes([(c["label"], f"「{c['text']}」") for c in question["choices"]],
                           question["explain"], question["answer_label"])


def exam_outcomes(exam: dict) -> dict | None:
    """本番形式は、プログラムに空欄がある型だけ。文の読点は本番形式に合わせて「，」にする。"""
    if exam["form"] != "program_blank":
        return None
    choices = [(c["label"], "，".join(f"{b}「{t}」" if len(exam["blanks"]) > 1 else f"「{t}」"
                                     for b, t in zip(exam["blanks"], c["texts"])))
               for c in exam["choices"]]
    found = choice_outcomes(choices, exam["explain"], exam["answer_label"])
    if found:
        for row in found["rows"]:
            if row["sentence"]:
                row["sentence"] = row["sentence"].replace("、", "，", 1)    # 文の区切りの読点だけ
    return found


#: 古い保存データのトレース表にだけ残る書き方と、IPA の表記。表示のときに読み替える（保存データは変えない）
OLD_UNSET, IPA_UNSET = "未設定", "未定義"


def saved_trace_html(names: list, rows: list) -> str:
    """保存してあるトレースから表を作る。値がちょうど「未設定」のセルだけを「未定義」にする。"""
    rows = [{**row, "cells": {name: (IPA_UNSET if text == OLD_UNSET else text, changed)
                              for name, (text, changed) in row["cells"].items()}}
            for row in rows]
    return trace_table_html(names, rows)


def view_from_snapshot(snap: dict) -> dict:
    """保存しておいたデータから、ページに埋め込む HTML と JavaScript 用のデータを作る。"""
    practice = snap["practice"]
    quiz = [{"type": q["type"], "answer": q["answer_label"], "answerText": q["answer"], **q["focus"]}
            for q in practice["questions"]]
    views = [{**q, "key": q["type"], "outcomes": practice_outcomes(q)} for q in practice["questions"]]
    exam = snap.get("exam")
    exam_view, exam_quiz, exam_html = None, None, ""
    if exam:
        markers = {int(line): mark for line, mark in exam["markers"].items()}
        exam_view = {**exam, "marker_line": next(iter(markers), None), "outcomes": exam_outcomes(exam)}
        exam_quiz = {"answer": exam["answer_label"], **exam["focus"]}
        exam_html = source_html(exam["source"], numbered=False, markers=markers)
    trace = snap["trace"]
    hint_steps = hint_step_count(snap)
    return {
        # ヒントは保存済みのトレースを見せるだけ（保存データは変えない）
        "hint_frame_html": trace_table_html(trace["names"], []),
        "hint_steps": hint_steps,
        "hint_steps_html": saved_trace_html(trace["names"], trace["rows"][:hint_steps]) if hint_steps else "",
        "problem": {"description": snap["description"], "call": snap["call"],
                    "explanation": snap["explanation"]},
        "questions": views, "exam": exam_view, "exam_html": exam_html,
        "source_html": source_html(snap["source"]),
        "practice_html": source_html(practice["source"]),
        "trace_html": saved_trace_html(trace["names"], trace["rows"]),
        "quiz_json": json.dumps({"practice": quiz, "exam": exam_quiz},
                                ensure_ascii=False).replace("</", "<\\/"),
    }


# ---- 共有用の画像（OGP） ----

def _wrap(draw, text: str, font, width: int, max_lines: int) -> list[str]:
    lines, current = [], ""
    for ch in text:
        if draw.textlength(current + ch, font=font) > width:
            lines.append(current)
            current = ch
            if len(lines) == max_lines:
                break
        else:
            current += ch
    if len(lines) < max_lines and current:
        lines.append(current)
    if len(lines) == max_lines and "".join(lines) != text:
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def draw_card(path: Path, font_path: Path, site_name: str, eyebrow: str, title: str, body: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1200, 630), (20, 33, 61))
    draw = ImageDraw.Draw(image)
    small = ImageFont.truetype(str(font_path), 34)
    large = ImageFont.truetype(str(font_path), 68)
    middle = ImageFont.truetype(str(font_path), 36)
    draw.rectangle([0, 0, 1200, 14], fill=(252, 163, 17))
    draw.text((70, 70), eyebrow, font=small, fill=(252, 163, 17))
    y = 140
    for line in _wrap(draw, title, large, 1060, 2):
        draw.text((70, y), line, font=large, fill=(255, 255, 255))
        y += 92
    y += 24
    for line in _wrap(draw, body, middle, 1060, 3):
        draw.text((70, y), line, font=middle, fill=(214, 222, 235))
        y += 56
    draw.text((70, 545), site_name, font=small, fill=(160, 174, 196))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, optimize=True)


# ---- ビルド本体 ----

class Builder:
    def __init__(self, site: dict, out: Path, store: Path, make_ogp: bool, frozen: bool = False, require_legal: bool = False):
        self.site = site
        self.out = out
        self.store = store                 # 生成した問題を保存しておくフォルダ（problems/）
        self.created = 0                   # 今回のビルドで新しく作った問題の数
        self.frozen = frozen               # 真なら新しい問題を作らない（CI 用）
        self.require_legal = require_legal # 真なら、表記のページに差し込む秘密の値がないとき止まる（公開のビルド用）
        self.unsaved: list[str] = []       # frozen のときに、保存されていなかった問題
        self.make_ogp = make_ogp
        self.pages: list[dict] = []        # 出力したページ（sitemap とリンク検査に使う）
        self.warnings: list[str] = []
        # 会員の確認方法（既定は合言葉）。both・stripe は、Workers の URL と、特商法・プライバシーのページがそろったときだけ有効
        members = site.get("members", {})
        self.member_method = members.get("method") or "passphrase"
        if self.member_method not in ("passphrase", "both", "stripe"):
            raise SystemExit(f"site.yaml の members.method が正しくありません: {self.member_method}（passphrase・both・stripe のどれか）")
        self.member_api = (members.get("api_url") or "").rstrip("/") if self.member_method != "passphrase" else ""
        self.legal_pages = [name for name in LEGAL_PAGES if (SIMPLE_DIR / f"{name}.md").exists()]
        if self.member_method != "passphrase":
            if not self.member_api.startswith(("https://", "http://localhost:")):      # http は手元の確認用だけ
                raise SystemExit("site.yaml の members.method が both・stripe のときは、members.api_url（https://…）が必要です")
            missing = [name for name in LEGAL_PAGES if name not in self.legal_pages]
            if missing:
                raise SystemExit("サイトで決済を受けるには、content/ に " + "・".join(f"{n}.md" for n in missing)
                                 + " が必要です（下書きは drafts/legal/。MIGRATION_B.md を参照）")
        self.env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(ROOT / "site" / "templates"),
            autoescape=True, undefined=jinja2.StrictUndefined)
        static = ROOT / "site" / "static"
        digest = hashlib.sha1(b"".join(p.read_bytes() for p in sorted(static.iterdir())))
        self.build_id = digest.hexdigest()[:8]
        self.font = ROOT / site["ogp"]["font"]
        if make_ogp and not self.font.exists():
            self.warnings.append(f"フォント {self.font} がないので、共有用画像を作りませんでした")
            self.make_ogp = False

    def url(self, path: str) -> str:
        return self.site["base_path"] + path

    def abs_url(self, path: str) -> str:
        return self.site["base_url"] + self.site["base_path"] + path

    def og_image(self, name: str, eyebrow: str, title: str, body: str) -> str:
        path = f"/ogp/{name}.png"
        if self.make_ogp:
            draw_card(self.out / "ogp" / f"{name}.png", self.font, self.site["name"], eyebrow, title, body)
        return self.abs_url(path)

    def render(self, template: str, path: str, *, title: str, description: str,
               og_image: str, breadcrumbs: list | None = None, noindex: bool = False,
               filename: str = "index.html", listed: bool = True, short_suffix: bool = False,
               **context) -> None:
        site = self.site
        # short_suffix: 題名にすでに「基本情報 科目B」が入っているページは、サイト名の後ろに重ねない
        suffix = f"（{site['exam_label']}）" if site["exam_label"] and not short_suffix else ""
        full_title = f"{site['name']}｜{site['tagline']}" if path == "/" and filename == "index.html" else f"{title}｜{site['name']}{suffix}"
        crumbs = breadcrumbs or []
        crumb_json = json.dumps({
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": c["name"],
                                 "item": self.abs_url(c["path"])} for i, c in enumerate(crumbs, 1)],
        }, ensure_ascii=False).replace("</", "<\\/")
        page = {
            "path": path, "title": title, "full_title": full_title,
            "description": " ".join(str(description).split()), "canonical": self.abs_url(path),
            "noindex": noindex, "og_image": og_image, "og_title": title,
            "breadcrumbs": crumbs, "breadcrumb_json": crumb_json,
        }
        html = self.env.get_template(template).render(
            site=site, page=page, url=self.url, build_id=self.build_id,
            has_mock_nav=(MEMBERS_DIR / "sample.json").exists(),
            has_members_nav=(MEMBERS_DIR / "sample.json").exists() and (MEMBERS_DIR / "index.json").exists(),
            legal_pages=self.legal_pages,
            **context)
        target = self.out / path.strip("/") / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        self.pages.append({"path": path, "noindex": noindex or not listed, "html": html, "file": target})

    # -- 各ページ --

    def build(self, templates: list[Template]) -> None:
        site, cfg = self.site, self.site["problems"]
        if self.out.exists():
            shutil.rmtree(self.out)
        (self.out / "static").mkdir(parents=True)
        for item in (ROOT / "site" / "static").iterdir():
            shutil.copy(item, self.out / "static" / item.name)

        default_image = self.og_image("default", site["exam_label"] or "擬似言語", site["name"], site["tagline"])

        # テンプレート1つ＝問題セット1つ。variant_of で、同じアルゴリズムのセットを1つの解説ページにまとめる。
        ids = {t.id for t in templates}
        sets = {t.id: self.set_info(t, cfg) for t in templates}
        algos = []
        for template in templates:
            if template.variant_of:
                if template.variant_of not in ids:
                    self.warnings.append(f"{template.id}: variant_of の {template.variant_of} が見つかりません")
                continue
            group = [sets[template.id]] + [sets[t.id] for t in templates if t.variant_of == template.id]
            group.sort(key=lambda item: (item["pace"] != "standard", item["id"]))   # 標準を先に
            algos.append(self.algo_info(template, group))
        algos.sort(key=lambda a: (a["level"], a["title"]))

        guides = self.build_guides(default_image)
        for algo in algos:
            algo["related"] = related_algos(algo, algos)
            algo["guides"] = related_guides(algo, guides)
        route = learning_order(algos)
        for algo, following in zip(route, route[1:] + [None]):
            algo["following"] = following
        for algo in algos:
            self.build_algo(algo, algos)
        self.build_simple("about", "/about/", default_image, show_contact=True)
        self.build_simple("for-teams", "/for-teams/", default_image, show_contact=True)
        for name in self.legal_pages:
            # 特定商取引法に基づく表記は、検索に載せない（フッターと入会ボタンの近くから行く）
            self.build_simple(name, f"/{name}/", default_image, show_contact=False, noindex=name == "tokushoho")
        has_mock = self.build_members(default_image, len(algos), sum(algo["count"] for algo in algos))

        # トップ：レベルごとに問題セットを並べる（標準を先に）。同じアルゴリズムが2つのレベルに出ることがある。
        mock = None
        if has_mock:
            sample = json.loads((MEMBERS_DIR / "sample.json").read_text(encoding="utf-8"))
            mock = {"count": len(sample["questions"]), "minutes": sample["minutes"]}
        entries = [{"title": algo["title"], "summary": algo["summary"], "level": item["level"],
                    "pace": item["pace"], "pace_name": item["pace_name"], "count": item["count"],
                    "path": algo["path"] + "#" + item["pace"], "id": item["id"]}
                   for algo in algos for item in algo["sets"]]
        entries.sort(key=lambda e: (e["level"], e["pace"] != "standard", e["title"]))
        levels = [{"level": level, "name": LEVEL_NAMES.get(level, str(level)),
                   "entries": [e for e in entries if e["level"] == level]}
                  for level in sorted({e["level"] for e in entries})]

        # 今日の1問：入門・標準の短い問題を、アルゴリズムが続かないように順に並べる
        columns = []
        for algo in algos:
            for item in algo["sets"]:
                if item["level"] != 1 or item["pace"] != "standard":
                    continue
                picked = [daily_item(e["snap"], algo["title"], item["level_name"], e["path"])
                          for e in item["problems"][:DAILY_PER_SET]]
                columns.append([d for d in picked if d])
        daily = [column[i] for i in range(DAILY_PER_SET) for column in columns if i < len(column)]
        if not daily:
            self.warnings.append("トップの「今日の1問」に使える問題がありません")

        # 「続きから」が使う学習順：[セットの識別子, 問題数]。問題の番号は 01 から続いている
        sets_in_order = [item for algo in route for item in algo["sets"] if item["count"]]
        route_json = json.dumps([[item["id"], item["count"]] for item in sets_in_order])
        start_path = (sets_in_order[0]["problems"] + sets_in_order[0]["extras"])[0]["path"] if sets_in_order else None

        self.render("home.html", "/", title=site["name"], description=site["description"],
                    og_image=default_image, levels=levels, guides=guides, daily=daily, mock=mock,
                    route_json=route_json, start_path=start_path,
                    daily_json=json.dumps(daily, ensure_ascii=False).replace("</", "<\\/"))
        self.render("404.html", "/", filename="404.html", listed=False, title="ページが見つかりません",
                    description="お探しのページは見つかりませんでした。", og_image=default_image, noindex=True, short_suffix=True)
        self.write_extras()

    def frozen_problems(self, template: Template, cfg: dict, with_example: bool = True) -> tuple[list, dict]:
        """保存済みの問題を読み込み、足りない分だけ新しく作って保存する。

        保存済みのファイルは読むだけで、書き換えない。これが「公開した問題は変わらない」の仕組み。
        """
        folder = self.store / template.id
        base = int(cfg["indexed"]) + int(cfg["extra"])
        order = template.append.get("order", "")          # 後ろに足す問題（1文字＝1問）
        wanted = base + len(order)
        # 番号ごとに「あるか・ないか」を調べる。途中の番号が欠けていても、その後ろは保存済みとして扱う。
        saved: dict[int, dict] = {}
        missing: list[int] = []
        for number in range(1, wanted + 1):
            path = folder / f"{number:02d}.json"
            if path.exists():
                saved[number] = load_json(path)
            else:
                missing.append(number)
        example_path = folder / "example.json"
        need_example = with_example and not example_path.exists()

        if self.frozen and (missing or need_example):
            # CI で作った問題はリポジトリに残らず、次のビルドで別の問題になり得る。作らずに知らせる。
            if missing:
                self.unsaved.append(f"{template.id}: 問題{number_ranges(missing)}（{len(missing)}問）")
            if need_example:
                self.unsaved.append(f"{template.id}: 解説ページの例題")
        elif missing or need_example:
            first = [number for number in missing if number <= base]
            seeds = pick_new_seeds(template, cfg, list(saved.values()),
                                   len(first) + (1 if need_example else 0), self.warnings)
            # 欠けている番号にだけ、番号の小さい順に割り当てる。例題は余った種で作る。
            self.save_problems(template, cfg, first, seeds, saved)
            if need_example and len(seeds) > len(first):
                save_new_json(example_path, make_example(template, seeds[len(first)]))
            for kind in sorted(set(order)):
                numbers = [number for number in missing if number > base and order[number - base - 1] == kind]
                if not numbers:
                    continue
                variant = append_variant(template, kind)
                used = list(saved.values()) + ([load_json(example_path)] if example_path.exists() else [])
                self.save_problems(variant, cfg, numbers,
                                   pick_new_seeds(variant, cfg, used, len(numbers), self.warnings), saved)
        example = load_json(example_path) if example_path.exists() else None
        return [saved[number] for number in sorted(saved)], example

    def save_problems(self, template: Template, cfg: dict, numbers: list, seeds: list, saved: dict) -> None:
        for number, seed in zip(numbers, seeds):
            snap = make_snapshot(template, seed, number, float(cfg["min_weight"]))
            save_new_json(self.store / template.id / f"{number:02d}.json", snap)
            saved[number] = snap
            self.created += 1

    def set_info(self, template: Template, cfg: dict) -> dict:
        """テンプレート1つ分の問題セット（保存済みの問題の一覧）。"""
        counts = {**cfg, **template.publish}       # テンプレートの publish で問題数を上書きできる
        snaps, example = self.frozen_problems(template, counts, with_example=not template.variant_of)
        entries = [{"number": f"{snap['number']:02d}", "n": snap["number"], "snap": snap,
                    "path": f"/q/{template.id}/{snap['number']:02d}/", "call": snap["call"]}
                   for snap in snaps]
        indexed = int(counts["indexed"])
        # 足した問題のうち、最初の「x」（見つからない場合）。解説の %%NOT_FOUND%% がここへのリンクになる
        order = template.append.get("order", "")
        number = int(counts["indexed"]) + int(counts["extra"]) + order.find("x") + 1
        not_found = next((e["path"] for e in entries if "x" in order and e["n"] == number), "")
        return {
            "not_found_path": not_found,
            "template": template, "id": template.id, "example": example,
            "pace": template.pace, "pace_name": PACE_NAMES[template.pace], "pace_note": PACE_NOTES[template.pace],
            "level": template.level, "level_name": LEVEL_NAMES.get(template.level, str(template.level)),
            "problems": entries[:indexed], "extras": entries[indexed:], "count": len(entries),
        }

    def algo_info(self, template: Template, group: list) -> dict:
        meta, body = {}, ""
        source = ROOT / "content" / "algo" / f"{template.id}.md"
        own = next(item for item in group if item["id"] == template.id)
        if source.exists():
            fill = {"%%NOT_FOUND%%": self.url(own["not_found_path"])} if own["not_found_path"] else None
            meta, body = read_content(source, fill)
        else:
            self.warnings.append(f"{template.id}: 解説の原稿 content/algo/{template.id}.md がありません")
        level = min(item["level"] for item in group)
        return {
            "template": template, "id": template.id, "title": template.title,
            "path": f"/algo/{template.id}/", "level": level,
            "level_name": LEVEL_NAMES.get(level, str(level)),
            # topic は検索で使われる呼び名（例「スタック」）。なければ題名をそのまま使う
            "topic": meta.get("topic", template.title),
            "tags": template.tags, "summary": meta.get("summary", template.description),
            "description": template.description, "body": body, "example": own["example"],
            "sets": group, "count": sum(item["count"] for item in group),
        }

    def build_algo(self, algo: dict, algos: list) -> None:
        home = {"name": "トップ", "path": "/"}
        crumb = {"name": algo["title"], "path": algo["path"]}
        image = self.og_image(algo["id"], f"レベル：{algo['level_name']}",
                              f"{algo['title']}のトレース解説", algo["summary"])

        example = algo["example"] or {"call": "", "source": "", "questions": [],
                                      "trace": {"names": [], "rows": []}}
        self.render(
            "algo.html", algo["path"],
            title=f"{algo['topic']}の擬似言語をトレースで解説｜練習問題{algo['count']}問（基本情報 科目B）",
            description=f"基本情報技術者試験 科目Bの擬似言語「{algo['topic']}」を、1行ずつ追って理解する解説。"
                        f"{algo['summary']} トレースのコツ、よくある間違いと、"
                        f"値を変えた練習問題{algo['count']}問。全ステップのトレース表つき。",
            has_mock=(MEMBERS_DIR / "sample.json").exists(),
            og_image=image, breadcrumbs=[home, crumb], algo=algo, body=algo["body"],
            example={"call": example["call"], "source_html": source_html(example["source"]),
                     "trace_html": saved_trace_html(example["trace"]["names"], example["trace"]["rows"]),
                     "questions": example["questions"]},
            others=[a for a in algos if a["id"] != algo["id"]])

        for item in algo["sets"]:
            # 追加した版（variant_of つき）だけ、見出しとタイトルに「（標準）」などを付けて区別する。
            # 元からあるページのタイトルは変えない。
            label = f"（{item['pace_name']}）" if item["template"].variant_of else ""
            name = algo["title"] + label
            everything = item["problems"] + item["extras"]
            end_path, end_label = self.after_set(algo, item)
            for position, entry in enumerate(everything):
                view = view_from_snapshot(entry["snap"])
                if not view["questions"]:
                    self.warnings.append(f"{item['id']} 問題{entry['number']}: 出せる設問がありません")
                exam = view["exam"]
                if (any(q["type"] == "fill_blank" and not q["outcomes"] for q in view["questions"])
                        or (exam and exam["form"] == "program_blank" and not exam["outcomes"])):
                    self.warnings.append(f"{item['id']} 問題{entry['number']}: 選択肢ごとの実行結果を取り出せません")
                indexed = position < len(item["problems"])
                call = view["problem"]["call"] or ""
                page_image = image
                if indexed:
                    page_image = self.og_image(
                        f"{item['id']}-{entry['number']}", f"擬似言語トレース問題　レベル：{item['level_name']}",
                        f"{name}　問題{entry['number']}",
                        f"{call} の動きを1行ずつ追う。"
                        f"設問{len(view['questions'])}つ・全ステップのトレース表つき")
                self.render(
                    "problem.html", entry["path"],
                    # 解説ページと同じく、検索で使われる呼び名（topic）を先頭に置く。
                    # 例「スタックの擬似言語トレース 練習問題02｜基本情報 科目B｜擬似言語トレースドリル」
                    title=f"{algo['topic']}の擬似言語トレース 練習問題{entry['number']}{label}｜基本情報 科目B",
                    short_suffix=True,
                    description=f"基本情報技術者試験 科目Bの擬似言語「{algo['topic']}」の練習問題{entry['number']}{label}。"
                                f"{call} を1行ずつトレースして、設問{len(view['questions'])}つに答えます。"
                                f"全ステップのトレース表と解説つき。{view['problem']['description']}",
                    og_image=page_image, noindex=not indexed,
                    breadcrumbs=[home, crumb, {"name": f"問題{entry['number']}", "path": entry["path"]}],
                    algo=algo, group=item, heading=f"{name}　問題{entry['number']}", number=entry["number"],
                    prev_path=everything[position - 1]["path"] if position else None,
                    next_path=everything[position + 1]["path"] if position + 1 < len(everything) else None,
                    end_path=end_path, end_label=end_label,
                    **view)

    def after_set(self, algo: dict, item: dict) -> tuple[str, str]:
        """セットの最後の問題を解き終えた人の行き先（アドレスと、ボタンの文字）。

        標準 → 同じ題材のじっくり → 学習順の次の題材（learning_order）。最後の題材だけは一覧へ戻る。
        """
        later = [other for other in algo["sets"][algo["sets"].index(item) + 1:] if other["problems"]]
        if later:
            return later[0]["problems"][0]["path"], f"同じ題材の{later[0]['pace_name']}の問題へ →"
        following = algo["following"]
        if following and following["sets"][0]["problems"]:
            return following["sets"][0]["problems"][0]["path"], f"次の題材「{following['title']}」へ →"
        return "/#algorithms", "ほかのアルゴリズムへ"

    def build_guides(self, image: str) -> list:
        home = {"name": "トップ", "path": "/"}
        index_crumb = {"name": "読み方ガイド", "path": "/guide/"}
        guides, index = [], None
        for source in sorted((ROOT / "content" / "guide").glob("*.md")):
            meta, body = read_content(source)
            entry = {"title": meta.get("title", source.stem), "description": meta.get("description", ""),
                     "order": meta.get("order", 99), "body": body,
                     "path": "/guide/" if source.stem == "index" else f"/guide/{source.stem}/"}
            if source.stem == "index":
                index = entry
            else:
                guides.append(entry)
        guides.sort(key=lambda g: g["order"])
        for guide in guides:
            self.render("page.html", guide["path"], title=guide["title"], description=guide["description"],
                        og_image=self.og_image(f"guide-{guide['path'].strip('/').split('/')[-1]}",
                                               "読み方ガイド", guide["title"], guide["description"]),
                        breadcrumbs=[home, index_crumb, {"name": guide["title"], "path": guide["path"]}],
                        body=guide["body"], children=[], show_contact=False)
        if index:
            self.render("page.html", "/guide/", title=index["title"], description=index["description"],
                        og_image=image, breadcrumbs=[home, index_crumb], body=index["body"],
                        children=guides, show_contact=False)
        return guides

    def build_members(self, image: str, algo_count: int, free_count: int) -> bool:
        """会員ページとサンプル模試。中身（site/members/）は tools/members.py が作ったものをそのまま配る。

        ここでは暗号化も復号もしない。平文の会員向けデータは private/ にあり、ビルドは読まない。
        """
        if not MEMBERS_DIR.exists():
            return False
        home = {"name": "トップ", "path": "/"}
        target = self.out / "members"
        for source in sorted(MEMBERS_DIR.rglob("*.json")):
            relative = source.relative_to(MEMBERS_DIR)
            # サイトでの入会だけの方式では、合言葉で開く鍵束（全部の模試の鍵が入っている）を公開しない。
            # リポジトリのファイルは変えない。合言葉の方式（passphrase・both）に戻せば、また配られる。
            if self.member_method == "stripe" and relative.parts[0] in PASSPHRASE_ONLY:
                continue
            copy_to = target / relative
            copy_to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, copy_to)
        has_sample = (MEMBERS_DIR / "sample.json").exists()
        if has_sample:
            self.step_pages("/mock/sample/")
            title = f"無料サンプル模試｜{MOCK_NAME}"
            self.render("mock.html", "/mock/sample/", title=title, algo_count=algo_count,
                        description="基本情報技術者試験 科目Bのアルゴリズム16問を80分で解く無料の模試。"
                                    "本番と同じ形式で、採点後は全問のトレース表つき解説を確認できます。",
                        og_image=self.og_image("mock-sample", "無料サンプル模試", MOCK_NAME,
                                               "16問・80分。採点後に全問のトレース表つき解説。"),
                        breadcrumbs=[home, {"name": "無料サンプル模試", "path": "/mock/sample/"}])
        if (MEMBERS_DIR / "index.json").exists() and has_sample:
            self.step_pages("/members/", ("started", "graded", "join"))      # join＝「note で会員になる」を押した
            index = json.loads((MEMBERS_DIR / "index.json").read_text(encoding="utf-8"))
            # 先行公開ドリルは、まだ無料公開していないものだけを数える
            kinds = [entry["kind"] for entry in index["bundles"] if not entry.get("public_path")]
            self.render("members.html", "/members/", title="会員ページ（毎月の模試・先行公開ドリル）",
                        description="毎月追加される16問模試とバックナンバー、新しいアルゴリズムの先行公開ドリルを解ける会員ページです。",
                        og_image=image, breadcrumbs=[home, {"name": "会員", "path": "/members/"}],
                        mock_name=MOCK_NAME, algo_count=algo_count, free_count=free_count,
                        mock_count=kinds.count("mock"), drill_count=kinds.count("drill"),
                        member_method=self.member_method, member_api=self.member_api)
        return has_sample

    def step_pages(self, parent: str, steps: tuple = ("started", "graded")) -> None:
        """計測用のアドレス（…/started/、…/graded/、会員ページの …/join/）の受け皿。

        模試の画面は、始めたとき・採点したときにアドレスだけをここへ切り替える（mock.js の countStep）。
        その状態でページを開き直した人を、元のページへ戻すだけのページ。検索対象にもサイトマップにも入れない。
        """
        target = self.url(parent)
        html = ('<!doctype html><html lang="ja"><head><meta charset="utf-8">'
                '<meta name="robots" content="noindex">'
                f'<meta http-equiv="refresh" content="0; url={target}">'
                f'<link rel="canonical" href="{self.abs_url(parent)}"><title>移動します</title></head>'
                f'<body><p><a href="{target}">模試のページへ移動します</a></p></body></html>\n')
        for step in steps:
            folder = self.out / parent.strip("/") / step
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "index.html").write_text(html, encoding="utf-8")

    def legal_fill(self, name: str) -> dict:
        """表記のページの印（本名・メールアドレス）を、環境変数の値に置き換えるための対応表。"""
        source = (SIMPLE_DIR / f"{name}.md").read_text(encoding="utf-8")
        fill, missing = {}, []
        for mark, variable in LEGAL_SECRETS.items():
            if mark not in source:
                continue
            value = " ".join(os.environ.get(variable, "").split())
            if value:
                # 表の行や HTML を壊さない形にして差し込む（| と < > & を無効にする）
                fill[mark] = html_escape(value).replace("|", "&#124;")
            elif self.require_legal:
                missing.append(variable)
            else:
                fill[mark] = LEGAL_UNFILLED
        if missing:
            raise SystemExit("公開のビルドには、GitHub の秘密の値 " + "・".join(missing)
                             + " が必要です（リポジトリの Settings → Secrets and variables → Actions。MIGRATION_B.md の E-3）")
        return fill

    def build_simple(self, name: str, path: str, image: str, show_contact: bool, noindex: bool = False) -> None:
        meta, body = read_content(SIMPLE_DIR / f"{name}.md", self.legal_fill(name) if name in LEGAL_PAGES else None)
        title = meta.get("title", name)
        self.render("page.html", path, title=title, description=meta.get("description", ""),
                    og_image=image, breadcrumbs=[{"name": "トップ", "path": "/"}, {"name": title, "path": path}],
                    body=body, children=[], show_contact=show_contact, noindex=noindex, lead=meta.get("lead", ""))

    def write_extras(self) -> None:
        site = self.site
        listed = sorted({p["path"] for p in self.pages if not p["noindex"]})
        urls = "\n".join(f"  <url><loc>{xml_escape(self.abs_url(path))}</loc></url>" for path in listed)
        (self.out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "\n</urlset>\n",
            encoding="utf-8")
        (self.out / "robots.txt").write_text(
            f"User-agent: *\nAllow: /\n\nSitemap: {self.abs_url('/sitemap.xml')}\n", encoding="utf-8")
        (self.out / ".nojekyll").write_text("", encoding="utf-8")
        if site["custom_domain"]:
            (self.out / "CNAME").write_text(site["custom_domain"].strip() + "\n", encoding="utf-8")

        if site["base_url"] == PLACEHOLDER_URL:
            self.warnings.append("site.yaml の base_url が仮の値（https://example.com）のままです。"
                                 "公開前に実際のドメインへ差し替えてください")
        if not (site["contact"]["form_url"] or site["contact"]["email"]):
            self.warnings.append("site.yaml の contact が空です。問い合わせ窓口は「準備中」と表示されます")
        if not site["analytics"]["cloudflare_token"]:
            self.warnings.append("site.yaml の analytics.cloudflare_token が空です。アクセス計測のタグは出力していません")

    def check_links(self) -> list[str]:
        """サイト内リンクの行き先が、すべて出力されているか確かめる。"""
        base = self.site["base_path"]
        broken = []
        for page in self.pages:
            for link in re.findall(r'(?:href|src)="([^"#?]+)', page["html"]):
                if not link.startswith(base + "/") or link.startswith("//"):
                    continue
                relative = link[len(base):].lstrip("/")
                target = self.out / relative
                if link.endswith("/"):
                    target = target / "index.html"
                if not target.exists():
                    broken.append(f"{page['path']} → {link}")
        return sorted(set(broken))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="静的サイトをビルドする")
    parser.add_argument("--config", default=str(ROOT / "site.yaml"))
    parser.add_argument("--out", default=str(ROOT / "dist"))
    parser.add_argument("--problems", default=str(ROOT / "problems"),
                        help="生成した問題を保存して固定しておくフォルダ")
    parser.add_argument("--templates", default=str(ROOT / "templates" / "basic"))
    parser.add_argument("--frozen", action="store_true",
                        help="保存されていない問題があればエラーで止める（GitHub Actions 用）")
    parser.add_argument("--no-validate", action="store_true", help="テンプレートの検査を省く")
    parser.add_argument("--no-ogp", action="store_true", help="共有用の画像を作らない")
    parser.add_argument("--require-legal", action="store_true",
                        help="表記のページに差し込む本名・メールアドレス（環境変数 LEGAL_OPERATOR_NAME・LEGAL_CONTACT_EMAIL）がなければ止める（公開のビルド用）")
    args = parser.parse_args(argv)

    site = load_config(Path(args.config))
    template_dir = Path(args.templates)

    if not args.no_validate:
        failed = False
        for path in sorted(template_dir.rglob("*.yaml")):
            errors, _, summary = check_template(path, 60)
            if errors:
                failed = True
                print(f"[NG] {path.name}  {summary}")
                for message in errors:
                    print(f"    誤り: {message}")
        if failed:
            print("テンプレートに誤りがあるので、ビルドを中止しました")
            return 1

    templates = load_templates(template_dir)
    builder = Builder(site, Path(args.out), Path(args.problems), make_ogp=not args.no_ogp,
                      frozen=args.frozen, require_legal=args.require_legal)
    builder.build(templates)

    if builder.unsaved:
        print("エラー: problems/ に保存されていない問題があります。")
        for item in builder.unsaved:
            print(f"  - {item}")
        print("ここで作った問題はリポジトリに保存されず、固定されません。")
        print("手元で python build.py を実行し、problems/ をコミットしてください。")
        return 1

    broken = builder.check_links()
    indexed = sum(1 for p in builder.pages if not p["noindex"])
    print(f"{len(builder.pages)} ページを {args.out} に出力しました（検索対象 {indexed}、対象外 {len(builder.pages) - indexed}）")
    print(f"新しく作って保存した問題: {builder.created} 問（保存先 {args.problems}）")
    for message in builder.warnings:
        print(f"注意: {message}")
    for message in broken:
        print(f"リンク切れ: {message}")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
