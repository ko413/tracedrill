"""tools/preflight.py（コミット前の確認）のテスト。小さな git リポジトリを作って確かめる。"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import preflight  # noqa: E402


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    if not shutil.which("git"):
        pytest.skip("git がありません")
    (tmp_path / "problems" / "a-001").mkdir(parents=True)
    (tmp_path / "problems" / "a-001" / "01.json").write_text("{}", encoding="utf-8")
    (tmp_path / "site" / "members" / "data").mkdir(parents=True)
    (tmp_path / "site" / "members" / "data" / "mock-001.json").write_text("{}", encoding="utf-8")
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "a-001.yaml").write_text("id: a-001\n", encoding="utf-8")
    (tmp_path / "site.yaml").write_text("name: x\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text(".venv/\nprivate/\n", encoding="utf-8")
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "passphrase.json").write_text(json.dumps(
        {"current": {"month": "2026-12", "passphrase": "ABCD-EFGH-JKMN-PQRS"},
         "history": [{"month": "2026-11", "passphrase": "TUVW-XYZ2-3456-789A"}]}), encoding="utf-8")
    (tmp_path / "private" / "keys.json").write_text(json.dumps({"mock-001": "S0VZS0VZS0VZS0VZS0VZ"}), encoding="utf-8")
    for command in (["init", "-q"], ["add", "-A"],
                    ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "first"]):
        subprocess.run(["git", *command], cwd=tmp_path, check=True)
    monkeypatch.setattr(preflight, "ROOT", tmp_path)
    return tmp_path


def test_clean_repository_passes(repo):
    changes = preflight.changed_files()
    assert changes == [] and preflight.check_frozen(changes) == [] and preflight.check_ignore() == []
    assert preflight.check_secrets() == [] and preflight.check_notation() == [] and preflight.check_site_yaml(changes) == []


def test_adding_problems_is_fine_but_changing_or_deleting_is_caught(repo):
    (repo / "problems" / "a-001" / "02.json").write_text("{}", encoding="utf-8")              # 追加はよい
    (repo / "site" / "members" / "data" / "mock-002.json").write_text("{}", encoding="utf-8")
    assert preflight.check_frozen(preflight.changed_files()) == []
    (repo / "problems" / "a-001" / "01.json").write_text('{"x": 1}', encoding="utf-8")        # 変更
    (repo / "site" / "members" / "data" / "mock-001.json").unlink()                           # 削除
    problems = preflight.check_frozen(preflight.changed_files())
    assert problems == ["problems/a-001/01.json（変更）", "site/members/data/mock-001.json（削除）"]


def test_renaming_a_published_problem_counts_as_deleting_it(repo):
    subprocess.run(["git", "mv", "problems/a-001/01.json", "problems/a-001/09.json"], cwd=repo, check=True)
    assert "problems/a-001/01.json（削除）" in preflight.check_frozen(preflight.changed_files())


def test_secrets_in_committable_files_are_caught(repo):
    (repo / "PDCA_LOG.md").write_text("今月の合言葉は abcd… ではなく ABCDEFGHJKMNPQRS です\n", encoding="utf-8")   # ハイフンなしでも
    (repo / "notes.txt").write_text("先月: TUVW-XYZ2-3456-789A / 鍵 S0VZS0VZS0VZS0VZS0VZ\n", encoding="utf-8")
    problems = preflight.check_secrets()
    assert "PDCA_LOG.md に 合言葉（2026-12 分） が入っています" in problems
    assert "notes.txt に 合言葉（2026-11 分） が入っています" in problems
    assert "notes.txt に 鍵（mock-001） が入っています" in problems
    assert not any(p.startswith("private/") for p in problems)          # private/ の中は対象外


def test_private_folder_and_gitignore_lines_are_checked(repo):
    (repo / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    assert ".gitignore に private/ の行がありません" in preflight.check_ignore()
    subprocess.run(["git", "add", "-f", "private/keys.json"], cwd=repo, check=True)
    assert any("git に登録されています" in p for p in preflight.check_ignore())


def test_unconfirmed_notation_and_site_yaml_changes_are_caught(repo):
    (repo / "templates" / "b-001.yaml").write_text("source: |\n  while (p が 未定義でない)\n", encoding="utf-8")
    assert preflight.check_notation() == ["templates/b-001.yaml に「未定義でない」があります"]
    (repo / "site.yaml").write_text("name: y\n", encoding="utf-8")
    assert len(preflight.check_site_yaml(preflight.changed_files())) == 1


def test_service_secrets_and_local_secret_files_are_caught(repo):
    assert preflight.check_service_secrets() == []
    key = "sk_" + "live_" + "A1b2C3d4E5f6G7h8I9j0"            # テストの中でも、つなげて書く（この確認に自分が掛からないように）
    (repo / "worker").mkdir()
    (repo / "worker" / "wrangler.toml").write_text(f'STRIPE_SECRET_KEY = "{key}"\n', encoding="utf-8")
    (repo / "worker" / ".dev.vars").write_text("STRIPE_WEBHOOK_SECRET=x\n", encoding="utf-8")
    (repo / "notes.md").write_text("署名の鍵は " + "whsec_" + "0123456789abcdefABCDEF" + " です\n", encoding="utf-8")
    problems = preflight.check_service_secrets()
    assert any(p.startswith("worker/wrangler.toml に秘密の値らしいもの") for p in problems)
    assert any(p.startswith("worker/.dev.vars はコミットしてはいけない") for p in problems)
    assert any(p.startswith("notes.md に秘密の値らしいもの") for p in problems)
    assert not any("A1b2C3d4E5f6G7h8I9j0" in p for p in problems)          # 報告に、値そのものを出さない
    (repo / "price.md").write_text("価格の ID は price_1AbCdEfGhIjKlMnOpQrStUv、テスト用の決済は cs_test_a1b2c3d4e5f6g7h8\n", encoding="utf-8")
    assert not any(p.startswith("price.md") for p in preflight.check_service_secrets())   # 価格の ID などは秘密ではない


def test_unfilled_legal_drafts_are_caught_only_when_published(repo):
    (repo / "drafts" / "legal").mkdir(parents=True)
    (repo / "drafts" / "legal" / "tokushoho.md").write_text("| メール | 【連絡先】 |\n", encoding="utf-8")
    assert preflight.check_drafts() == []                                   # 下書きの置き場にある間は、何も言わない
    (repo / "content").mkdir()
    (repo / "content" / "tokushoho.md").write_text("| メール | 【連絡先】 |\n<!-- ---8<--- -->\n", encoding="utf-8")
    assert len(preflight.check_drafts()) == 2
    (repo / "content" / "tokushoho.md").write_text("| メール | info@example.com |\n", encoding="utf-8")
    assert preflight.check_drafts() == []


def test_operator_name_placeholder_blocks_publishing(repo):
    (repo / "content").mkdir(exist_ok=True)
    (repo / "content" / "tokushoho.md").write_text("制定日：（公開前に記入）\n", encoding="utf-8")
    assert any("公開前に記入" in problem for problem in preflight.check_drafts())


def test_published_legal_pages_of_this_repository_have_no_draft_marks():
    """GitHub Actions でも pytest は走るので、埋め忘れたまま push しても公開されない。"""
    assert preflight.check_drafts() == []


def test_real_name_or_email_in_the_legal_pages_is_caught(repo):
    (repo / "content").mkdir(exist_ok=True)
    page = repo / "content" / "tokushoho.md"
    page.write_text("| 運営統括責任者 | %%OPERATOR_NAME%% |\n| メールアドレス | %%CONTACT_EMAIL%% |\n", encoding="utf-8")
    assert preflight.check_legal_secrets() == []                       # 印のままなら OK（公開のビルドで差し込まれる）
    page.write_text("| 運営統括責任者 | 山田 太郎 |\n| メールアドレス | %%CONTACT_EMAIL%% |\n", encoding="utf-8")
    assert any("運営統括責任者" in problem for problem in preflight.check_legal_secrets())
    page.write_text("| 運営統括責任者 | %%OPERATOR_NAME%% |\n| メールアドレス | %%CONTACT_EMAIL%% |\n問合せは a@example.com へ\n", encoding="utf-8")
    assert any("メールアドレスらしい" in problem for problem in preflight.check_legal_secrets())
    (repo / "content" / "privacy.md").write_text("連絡先：山田 太郎\n", encoding="utf-8")
    assert any("privacy.md" in problem for problem in preflight.check_legal_secrets())


def test_a_table_row_about_email_in_the_privacy_policy_is_not_mistaken_for_the_contact_field(repo):
    (repo / "content").mkdir(exist_ok=True)
    (repo / "content" / "privacy.md").write_text(
        "連絡先：%%CONTACT_EMAIL%%\n| メールアドレス | Stripe に保存します | ログインに使います |\n", encoding="utf-8")
    assert preflight.check_legal_secrets() == []


def test_legal_pages_of_this_repository_hold_no_name_or_email():
    assert preflight.check_legal_secrets() == []


RING = json.dumps({"kdf": "PBKDF2-SHA256", "salt": "c2FsdA==", "iv": "aXY=", "ct": "Y3Q=", "iter": 1})


def test_keyring_in_the_public_folder_is_caught_only_in_stripe_mode(repo):
    (repo / "site" / "members" / "keyring.json").write_text(RING, encoding="utf-8")
    assert preflight.check_keyring() == []                                   # 合言葉の方式では置く
    (repo / "site.yaml").write_text("members:\n  method: stripe\n", encoding="utf-8")
    assert any("site/members/keyring.json" in p for p in preflight.check_keyring())


def test_keyring_shaped_file_anywhere_else_is_caught(repo):
    (repo / "private" / "keyring.json").write_text(RING, encoding="utf-8")   # .gitignore 済みなのでよい
    assert preflight.check_keyring() == []
    (repo / "copy.json").write_text(RING, encoding="utf-8")
    assert any("copy.json" in p for p in preflight.check_keyring())
