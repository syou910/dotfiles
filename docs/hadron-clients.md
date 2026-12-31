# Hadron のクライアント設定

バイナリの導入は bootstrap が担当します。dotfiles はローカルの起動コマンドを管理し、通常の適用でクライアントの起動、ログイン、サービス登録、サービスの再起動は行いません。

| クライアント | macOS・Linux の管理対象 | Windows |
|---|---|---|
| Codex | `~/.codex/config.toml` の MCP と、導入済みの Hadron プロファイルの Daybreak 対応。macOS は RTK / Hadron 統合フックも管理 | 通常の Codex 設定を管理し、Hadron は追加しない |
| OpenCode | `~/.config/opencode/opencode.jsonc` の MCP と `tui.json` の既定値 | ローカルの設定値を保持して既定値を補完。Hadron は追加しない |
| Gemini CLI | `~/.gemini/settings.json` の MCP。macOS は既存の Resolve 設定も保持して既定値を補完 | 配布しない |
| Antigravity CLI | `~/.gemini/config/mcp_config.json` の MCP、既存の Hadron PreToolUse プラグイン | 配布しない |
| Copilot CLI | `~/.copilot/mcp-config.json` の MCP | 配布しない |

他のクライアントのフックは追加しません。既にツールが生成したフックやプラグインを維持します。macOS の Codex は Bash の RTK と Hadron を統合フック 1 件にまとめ、SessionStart などの別のフックを保持します。

MCP は `hadron mcp serve` をローカルの標準入出力で起動します。既存の同じ登録が別名の場合はその名前を使い、`hadron` を追加しません。サーバの追加オプション、無効化、環境変数、他の MCP サーバを保持します。既に複数の別名で同じサーバを登録している場合、既存の登録は自動削除しません。

OpenCode、Gemini、Copilot の JSONC はコメントや末尾のカンマを読み取れます。管理する項目を補完する際も他の設定値を残し、再適用で変更がなければ既存の内容をそのまま返します。OpenCode の許可ルール、キーバインド、プラグインのローカル設定を優先します。Codex のフック信頼状態と各アプリの認証情報は端末内に保持します。

## 常駐 proxy の選択

API 通信の proxy を使う場合は、その端末で明示的に有効にします。次は Codex の ChatGPT 認証を使う場合です。

```sh
hadron-proxy install --client codex --codex-auth chatgpt --write
hadron-proxy status --client codex
```

解除は端末側で実行します。通常の解除は Codex が記録したフック信頼状態を保持します。

```sh
hadron-proxy uninstall --client codex
```

OpenCode なども必要なクライアントだけに `hadron-proxy install --client opencode --write` と `hadron-proxy uninstall --client opencode` を使います。認証方法と upstream は利用する接続先に合わせます。dotfiles の通常適用は proxy サービスや環境変数を有効化しません。

fish で Codex の `--profile hadron` または OpenCode のローカル接続先を使う場合、対応するサービスの稼働を確認してから、
使うクライアントの変数だけを設定し、新しいシェルを開きます。新規環境の既定は無効です。
従来の fish で有効だった接続先は維持します。明示的に無効にする場合は値を `0` にしてから新しいシェルを開きます。

```fish
set -U DOTFILES_CODEX_HADRON_PROXY 1
set -U DOTFILES_OPENCODE_HADRON_PROXY 1
```

既存の `OPENCODE_CONFIG_CONTENT` は上書きしません。端末の親プロセスから変数を継承している場合は設定元も確認します。

### Codex で Daybreak を切り替える

macOS・Linux で Codex 用の proxy を導入・再インストールしたら、Hadron が生成したプロファイルに次の設定を反映します。

```sh
chezmoi diff -- ~/.codex/hadron.config.toml
chezmoi apply -- ~/.codex/hadron.config.toml
```

新しく `codex --profile hadron` を起動し、`/model` で対応モデルを選びます。`/daybreak` を実行するたびにオンとオフが切り替わります。fish で Hadron のエイリアスが有効な場合は `codex` だけで起動できます。

chezmoi は `[model_providers.hadron-codex.capabilities]` に `cyber_access_programs = true` を補います。
これはプロバイダーが選択を受け付けることを Codex に伝える設定です。利用にはアカウントとモデルの対応が必要です。
既存の明示値と Codex が保存した `daybreak` の選択は保持します。プロファイルがない端末では作成しません。

## 検証

```sh
python3 -B -m unittest discover -s tests -p 'test_hadron_clients.py' -b
python3 -B -m unittest discover -s tests -p 'test_codex*py' -b
python3 -B -m unittest discover -s tests -p 'test_gemini_mcp.py' -b
```

クライアントと Hadron が PATH にない一時ホームで、新規設定と既存設定を 2 回適用します。別名の MCP、追加オプション、JSONC のコメント、Codex の信頼状態と無関係なフックを保持し、再適用後の内容と登録件数が変わらないことを確認します。不正な設定は生成を止め、元のファイルを変更しません。
