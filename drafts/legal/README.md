# drafts/legal/ — 公開前の下書き

ここにあるファイルは**公開されません**（ビルドは `content/` だけを読みます）。
公開するときは `content/` に移し、「（公開前に記入）」（制定日）と【　】を埋めます（手順は `MIGRATION_B.md` の E-3）。
本名とメールアドレスは**書きません**。`%%OPERATOR_NAME%%`・`%%CONTACT_EMAIL%%` の印のまま置き、公開のビルドで GitHub の秘密の値から差し込みます。

| ファイル | 移す先 | 公開される URL |
|---|---|---|
| `tokushoho.md` | `content/tokushoho.md` | `/tokushoho/`（検索に載せない） |
| `privacy.md` | `content/privacy.md` | `/privacy/` |

- `content/` に置くと、全ページのフッターにリンクが自動で出ます。
- `python tools/preflight.py` と pytest は、`content/` に「（公開前に記入）」、【　】、`---8<---` が残っていると NG にします。
- `content/` に本名やメールアドレスを書いても NG です（このリポジトリは public で、履歴に残るため）。
- どちらも**法律の専門家が確認したものではありません**。公開するときは、`---8<---` の行から下を消してください。
