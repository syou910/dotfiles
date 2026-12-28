# OpenCode / Antigravity plugins for Codex

OpenCode と Antigravity（Gemini を使う `agy` CLI）を、それぞれ独立してインストールできる Codex プラグインです。同じローカル marketplace に2つを収録しています。片方だけでも利用できます。

## コマンド体系

Claude Code の `/codex:review` と同じ名前空間構成で、Codex の明示呼び出しは `$` を使います。`/opencode:review` や `/agy:rescue` の直接呼び出しは提供していません。

| OpenCode | Antigravity | 用途 |
| --- | --- | --- |
| `$opencode:review` | `$agy:review` | 差分・コード・設計のレビュー。修正は依頼しない |
| `$opencode:adversarial-review` | `$agy:adversarial-review` | 上位モデルで前提・反例・失敗シナリオを検証 |
| `$opencode:rescue` | `$agy:rescue` | 調査、デバッグ、修正、機能実装を任せる |
| `$opencode:research` | `$agy:research` | 軽量モデルで根拠・ファイル位置・文書などを収集 |
| `$opencode:task` | `$agy:task` | 計画、比較、文章作成などの汎用タスク |

例:

```text
$opencode:review --base main
$opencode:adversarial-review --base main
$agy:review この変更の競合状態を重点的に確認して
$agy:rescue このテスト失敗を調査して修正して
$agy:research 認証処理に関係するファイルと根拠を集めて
$opencode:task この設計の代替案を比較して
```

`--profile light|standard|advanced`、`--model <model>`、`--timeout <seconds>` を依頼に含めることもできます。タイムアウトは600秒です。レビューの `--base` はスキルがレビュー対象の指定として解釈し、ランナーへ直接渡しません。

## モデル割り当て

各プラグインの `models.json` でモデルを固定しています。CLI の最後に使ったモデルや既定設定には依存しません。

| プロファイル | 用途 | OpenCode | Antigravity |
| --- | --- | --- | --- |
| `advanced` | 反証レビュー | `opencode-go/deepseek-v4-pro` | `gemini-4-argon-high` |
| `standard` | 通常レビュー・実装・汎用タスク | `opencode-go/deepseek-v4.1-flash` | `gemini-3.8-flash-medium` |
| `light` | 情報収集 | `opencode-go/mimo-v2.6-flash` | `gemini-3.8-flash-low` |

OpenCode はログイン済みの Go プロバイダに統一し、反証レビューだけを高コストの Pro に割り当てています。情報収集には出力単価の低い MiMo Flash を使います。Antigravity の標準・軽量は同じ Flash モデルの思考量違いです。Argon の利用可否は契約プランに依存します。

優先順位は **明示した `--model` → 明示した `--profile` → 用途別の既定値** です。

```text
$opencode:rescue --profile advanced この難しい修正を任せたい
$agy:review --profile light 小さい差分を確認して
```

OpenCode のモデルを変更するときは [plugins/opencode/models.json](plugins/opencode/models.json)、Antigravity は [plugins/agy/models.json](plugins/agy/models.json) の `profiles` を編集します。用途の割り当ては同ファイルの `modes` にあり、`rescue` は runner の `implement` に対応します。変更後は chezmoi を反映し、対象プラグインを更新します。設定は runner がプラグイン自身の場所から読みます。

モデルは CLI に必ず明示し、`--dry-run` と `request.json` で実際のモデル・プロファイル・選択元を確認できます。設定不正時は実行前に失敗し、CLI 既定へのフォールバックや、上位モデルへの自動昇格・再試行はしません。

選定根拠（2026-10-30）: [OpenCode Go のモデル・料金表](https://opencode.ai/docs/go/) とローカルモデルカタログ、`agy models` および [Antigravity のモデル一覧](https://antigravity.google/docs/models)。OpenCode Go の表の価格はプランの利用枠計算にも使われるため、呼び出しごとの追加請求額とは限りません。Antigravity の正確なクォータ消費量・料金はここでは比較していません。

各プラグインはスキル・実行スクリプト・補助説明を自分のディレクトリ内に持ち、もう一方への依存はありません。`rescue` はタスクの委譲であり、会話全体の移植ではありません。実行はフォアグラウンドで、ジョブ管理用の `status` / `result` / `cancel` は提供していません。

## 導入

Python 3 と、使用する側の CLI のインストール・ログインが必要です。Antigravity プラグインは `agy` を使い、別の `gemini` CLI は使いません。

chezmoi から `~/.codex/local-marketplaces/external-agents` に配置して登録します。初回は親の `local-marketplaces` が存在しないため、apply の対象は `~/.codex/local-marketplaces` にします。

```sh
chezmoi diff --recursive ~/.codex/local-marketplaces
chezmoi apply --recursive ~/.codex/local-marketplaces
command codex plugin marketplace add ~/.codex/local-marketplaces/external-agents
command codex plugin add opencode@external-agents-local
command codex plugin add agy@external-agents-local
```

fish の `codex` エイリアスは `--profile hadron` を付与します。プラグイン管理は `--profile` 非対応なので、上記では `command codex` でエイリアスを回避しています。

必要なプラグインだけを追加して、新しい Codex セッションで利用してください。前の統合版 `external-agents@external-agents-local` をインストール済みの場合は、`command codex plugin remove external-agents@external-agents-local` で旧版を外してください。更新時は chezmoi の変更を反映し、対象の `command codex plugin add` を再実行します。

## 実行結果と権限

ランナーは依頼・終了状態の JSON と stdout / stderr を指定先に保存します。ログには依頼したコードや文章が含まれるため、Git 管理外の一時ディレクトリを使います。Codex が結果を読み、指摘や差分、検証結果を確認して取り込みます。

レビュー・反証レビュー・情報収集は編集禁止の指示を渡し、各 CLI の plan エージェント／モードを使います。OS レベルの読み取り専用保証はありません。実行時の権限はホスト環境と各 CLI に依存し、権限を無条件にスキップするオプションは付けません。編集タスクは必要に応じて Git worktree で分離します。

## 開発・検証

両プラグインの runner に同じ契約テストを実行します。偽 CLI を使うため、モデル呼び出しは行いません。

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
```

別リポジトリに切り出す場合は、chezmoi のソース名 `dot_agents` / `dot_codex-plugin` を、それぞれ通常の `.agents` / `.codex-plugin` に変換してください。配置後のディレクトリは通常の Codex ローカル marketplace として使えます。

形式の参考: https://developers.openai.com/plugins/build/plugins
