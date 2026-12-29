# macOS の Zed

設定を変えるときは、[settings.json](../home/.chezmoitemplates/zed/settings.json)、
[keymap.json](../home/.chezmoitemplates/zed/keymap.json)、
[tasks.json](../home/.chezmoitemplates/zed/tasks.json) を直接編集します。
3 ファイルとも Zed の JSON 形式です。VS Code のインストールや設定ファイルは必要ありません。

chezmoi は [Zed 用テンプレート](../home/dot_config/zed/) で、これらの値を
`~/.config/zed/` にある既存の JSONC に統合します。テーマ、アイコン、エージェント、
テレメトリーは端末側の値を優先します。初期テーマは Lara Honya Night です。
キー割り当ては同じ `context` の該当キー、タスクは同じ `label` の項目を更新します。
設定の追加時に対象部分の書式やコメントが変わる場合があります。認証やワークスペースの信頼情報は配布しません。
Windows と Linux には既存のテーマだけを配布します。

```sh
chezmoi diff -- ~/.config/zed/settings.json ~/.config/zed/keymap.json ~/.config/zed/tasks.json
chezmoi apply --parent-dirs -- ~/.config/zed/settings.json ~/.config/zed/keymap.json ~/.config/zed/tasks.json
```

## キー操作

Zed の `base_keymap` に `VSCode` を選び、行編集やタブ移動などを上書きします。

| キー | 操作 |
|---|---|
| ⌘P、⌘⇧P、⌘⇧F | ファイル検索、コマンドパレット、プロジェクト検索 |
| ⌘R、⌘⇧R | ファイル内、プロジェクト内のシンボル検索 |
| ⌘⇧D、⌘J、⌃⇧K | 行の複製、結合、削除 |
| ⌃⌘G、⌘⇧L | 全一致を選択、選択を行ごとに分割 |
| ⌘1〜9、⌃1〜3 | タブ、ペインを番号で選択 |
| ⌘⇧B、⌘⌥⇧D、⌘⌥J | タスク一覧、デバッグパネル、下部ドック |

## プロジェクトとタスク

各 SDK は別途用意します。⌘⇧B から CMake の構成・ビルド・テスト、Flutter の実行・テスト・解析、
Rust の全ターゲット検査・ワークスペーステストをプロジェクトのルートで実行できます。
Dart と Python は開いているファイルが対象です。Python のセル実行には Jupyter カーネルを選び、
`# %%` で区切って ⌃⇧Enter を使います。Ruby LSP はプロジェクト側で用意します。

`.code-workspace` は JSONC として開きます。複数のルートは `zed -a PATH` で追加します。

## ターミナルから開く

`zed` が PATH にある環境で [code](../home/dot_local/bin/executable_code) を使えます。
別の `code` が PATH にある場合や、`~/.local/bin/code` が他のファイルやリンクの場合は配布を見送ります。
`type -a code` で所有元を確認できます。引数はファイルを開くためだけに Zed へ渡します。

```sh
chezmoi diff -- ~/.local/bin/code
chezmoi apply --parent-dirs -- ~/.local/bin/code
code .
code -r "existing project"
code -n "another project"
code -g "my file.py:12:3"
code -d "old file" "new file"
code --wait "commit message"
```
