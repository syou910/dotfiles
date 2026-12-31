# dotfiles

[chezmoi](https://www.chezmoi.io/) で macOS・Windows・Linux の設定を管理します。
管理対象は [home/.chezmoiignore](home/.chezmoiignore) と各テンプレートの OS 分岐で決まります。

## OS 別の管理対象

| 対象 | 設定 |
|---|---|
| 全 OS | Git、SSH、GitHub CLI、Codex、OpenCode、Antigravity CLI、Zed テーマ、mise の既定ツール |
| macOS・Linux | fish（pure / Iceberg）、tmux、[Hadron のクライアント設定](docs/hadron-clients.md)、Codex の外部エージェント |
| macOS | [Zed の設定と code コマンド](docs/zed.md)、Ghostty、Colima、Docker、Rex、Computer Use、Resolve MCP、Codex の RTK / Hadron フック |
| Windows | PowerShell 7、Windows Terminal、AutoHotkey v2（`~/AutoHotKey/mackeybind.ahk`）、[任意のユーザー設定](docs/windows-preferences.md) |

Git の credential helper は macOS で `osxkeychain`、Windows で `manager` を使います。
GitHub の HTTPS URL は SSH に書き換えます。鍵は各端末で用意し、個別のホスト設定は
`~/.ssh/config.local` に置きます。秘密鍵と `config.local` は管理対象外です。

## セットアップと更新

[bootstrap](https://github.com/syou910/bootstrap) の `setup.sh`（macOS・Linux）または
`setup.ps1`（Windows）でセットアップします。
既存の環境ではソースの変更とホームへの反映を分けて確認できます。

```sh
chezmoi cd
git status --short --branch
# 未コミットの編集があれば保全してから更新
git pull --ff-only
chezmoi diff
chezmoi apply
```

`.chezmoiroot` が指す [home/](home/) 配下が管理元です。
たとえば `home/dot_gitconfig.tmpl` は `~/.gitconfig` に展開されます。
テキストの改行は `.gitattributes` で LF に統一しています。
変更内容は `chezmoi diff <対象>` で確認し、`chezmoi apply <対象>` でファイル単位でも反映できます。

## シェルと mise

ツールの導入は bootstrap が担当します。[mise のユーザー設定](home/dot_config/mise/private_config.toml.tmpl) は
`~/.config/mise/config.toml` の未指定の項目に Node.js の `lts` と `npm:@google/clasp` の `latest` を補います。
端末で指定したバージョンや他の設定を保持し、プロジェクトの設定ファイルには触れません。
項目を補うときは TOML を再出力するためコメントや書式が変わります。
通常の適用でパッケージのインストールやログインシェルの変更は行いません。

fish と PowerShell は存在するユーザー用ディレクトリと mise の shims をセッションの PATH に加えます。
shims の既定は Unix で `~/.local/share/mise/shims`、Windows で `%LOCALAPPDATA%\mise\shims` です。
Homebrew やプロファイルが既に mise を初期化していれば、そのフックを使います。
anyenv、autojump などの旧環境は残し、利用できるときだけ初期化します。

macOS のログイン時に zsh を使う端末では、既存の `~/.zprofile` で `brew shellenv` と
`~/.local/bin` を確認してください。Prezto などが管理するリンクはそのまま使えます。
ログインシェルを変更する場合は端末ごとに選びます。確認は新しいシェルで行います。

```sh
node --version
clasp --version
```

## Windows

PowerShell 7 は `~/Documents/PowerShell/Microsoft.PowerShell_profile.ps1` から
`~/.config/powershell/profile.ps1` を読み込みます。`~/OneDrive/Documents` が既にある場合は
OneDrive 側にも同じ読み込み用ファイルを置きます。macOS と Linux では `~/Documents` 自体を管理しません。

Windows Terminal は `~/AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState`
がある場合だけ `settings.json` を更新します。既存のプロファイルやキー割り当てを保持し、
既定のフォントを JetBrains Mono、配色を Iceberg にします。JSON の再出力時にコメントや書式は失われます。
GitHub CLI の設定は `~/AppData/Roaming/GitHub CLI/`、Zed のテーマは `~/AppData/Roaming/Zed/themes/` に置きます。

表示効果やタスクバーなどの設定は `& "$HOME/.config/powershell/windows-preferences.ps1"` で変更予定を確認できます。
通常の適用はファイルの配布までです。反映・復元と、管理者権限を要する Caps Lock と左 Ctrl の入れ替えは
[Windows のユーザー設定](docs/windows-preferences.md) を参照してください。

## GitHub の読み取り専用アクセス

`ghro` は `~/.config/ghro/token` にある専用の読み取り専用 PAT で `gh` を起動します。
権限は発行時に GitHub 側で読み取り専用に設定してください。トークンは各端末で個別に保存し、
本人だけが読み取れるようにします（Unix ではファイルの権限を `600` に設定）。
ファイルがない場合や空の場合は処理を中止します。書き込みには通常の `gh` を使います。

macOS・Linux では `~/.local/bin/ghro`、Windows では PowerShell プロファイルが PATH に加える
`~/.config/powershell/bin/ghro.ps1` を使います。プロファイルを読み込まない場合も直接実行できます。

```powershell
& "$HOME/.config/powershell/bin/ghro.ps1" api repos/syou910/dotfiles --jq .default_branch
```

## Codex

親モデルは macOS で Astra、Windows・Linux で Sol です。
[共通設定と OS 別設定](home/.chezmoitemplates/codex-settings.toml.tmpl) を
[既存の config.toml](home/dot_codex/private_config.toml.tmpl) にマージします。
プロジェクトの信頼状態、フック承認、アプリが管理するプラグインや Node REPL の設定は端末内に保持します。
コマンドの個別許可を記録する `~/.codex/rules/default.rules` も端末ごとに管理します。

macOS・Linux では [外部エージェントの導入手順](home/dot_codex/local-marketplaces/external-agents/README.md)
に沿って必要なプラグインを登録できます。Windows では Unix のプロセス制御に依存するプラグインを配置しません。

Codex CLI で `Ctrl+G` を押すと、入力中の下書きを外部エディタで編集できます。
エディタには `VISUAL` の値を使い、未設定の場合は `EDITOR` の値を使います。
macOS で Gemini が起動する場合は、Chrome の「設定」→「AI イノベーション」→「Gemini in Chrome」で
起動用の「キーボード ショートカット」だけを消去します。これは端末ごとの設定です。

### macOS のコマンド出力

Codex では `git status` などをそのまま実行します。Bash の PreToolUse フックは
`rtk hook codex` に判定を任せ、応答が空か `{}` の場合だけ、元の入力を
`hadron hook decide --client codex` に渡します。元の出力を確認するには
`rtk bypass <コマンド>` で再実行します。

macOS の `/usr/bin/python3`、Homebrew 版 RTK、`~/.local/bin/hadron` を使います。
フックだけを復元するときは、次の順に実行します。

```sh
chezmoi diff -- ~/.local/bin/codex-rtk-hadron ~/.codex/hooks.json
chezmoi apply --parent-dirs -- ~/.local/bin/codex-rtk-hadron ~/.codex/hooks.json
python3 -B -m unittest discover -s tests -b
```

新しい Codex セッションで `/hooks` を開き、Bash の書き換えが
`codex-rtk-hadron` 1件であることを確認します。初回は使用する各プロファイルで
内容を確認して信頼登録します。信頼状態は端末ごとに保持します。
Rex の SessionStart など、圧縮と無関係のフックはそのまま残ります。

RTK と Hadron の個別フックを追加すると書き換えが競合します。
配布版の `RTK.md` は編集せず、Codex の実行方針は `~/.codex/AGENTS.md` で管理します。
`hadron doctor --check-hooks` は独自フックと `[hooks.state]` も競合候補として表示するため、
実際の登録件数は Codex の `/hooks` で確認してください。

## Antigravity CLI の自動実行

`agentMode: auto` で編集・安全なコマンドを自動実行し、リスクの高い操作は確認します。
`enableTerminalSandbox: true` と `allowNonWorkspaceAccess: false` を設定し、
ワークスペース外へのアクセスを無条件には許可しません。
`toolPermission: proceed-in-sandbox` は Auto モード以外でもサンドボックス内だけ自動実行し、
外での実行は確認するための設定です。

モデルと信頼済みワークスペースは端末の既存値を保持し、新規環境では信頼リストを空にします。
個別コマンドの恒久許可は持たず、`permissions.allow` は空にします。
確認時はその都度の許可を使い、具体的なブランチ名・パスを含む許可を設定へ保存しない運用にします。
`--dangerously-skip-permissions` は使用しません。
Auto モードの安全性判定とサンドボックスは、ワークスペース内のデータ破壊を完全に防ぐものではありません。

仕様: [実行モードと権限](https://antigravity.google/docs/permissions)、
[ターミナルサンドボックス](https://antigravity.google/docs/sandbox)。

### macOS・Linux の Hadron 連携

既存の MCP サーバと追加オプションを残し、Hadron の起動コマンドと引数を更新します。
Hadron 0.16.2 の生成形式に合わせて、agy の PreToolUse フックと MCP を管理します。
`~/.local/bin/hadron` が必要です。フックは `hadron hook decide --client antigravity`、
MCP は `hadron mcp serve` を起動します。パスは chezmoi のホームディレクトリから展開します。
チケット付きの実行には、同じディレクトリにある `hadron-ticketed` から `hadron` への相対リンクを使います。

書き換え対象は `git status`、`git status --short`、`git diff --no-ext-diff --stat` のみです。
一致したコマンドは使い捨てチケット付きの wrap に置き換え、フックがその実行を自動承認します。
`permissions.allow` に Hadron 全体の恒久許可は追加しません。
対象を増やす場合も読み取りコマンドを引数まで固定し、ワイルドカードを避けてください。
停止するには `[interop].antigravity_allow_patterns` を空配列にして反映します。
`wrap = "yield"` は既存の他クライアントにも影響するため指定していません。

次のコマンドで Hadron 関連の設定だけを復元・確認できます。

```sh
chezmoi diff -- ~/.local/bin/hadron-ticketed ~/.config/hadron/config.toml ~/.gemini/config/mcp_config.json ~/.gemini/config/plugins/hadron/hooks.json ~/.gemini/config/plugins/hadron/plugin.json
chezmoi apply --parent-dirs -- ~/.local/bin/hadron-ticketed ~/.config/hadron/config.toml ~/.gemini/config/mcp_config.json ~/.gemini/config/plugins/hadron/hooks.json ~/.gemini/config/plugins/hadron/plugin.json
agy plugin validate ~/.gemini/config/plugins/hadron --strict
agy plugin list
agy mcp list
hadron doctor --check-hooks
```

`--parent-dirs` は初回導入時に必要な親ディレクトリも作成します。
反映後は agy を再起動し、対象コマンドと Hadron MCP が利用できることを確認します。
doctor は他クライアントの未設定も報告するため、Antigravity の検査項目を確認してください。
上記の個別適用では Gemini CLI の設定・認証やシェルの API 接続先は変更しません。
通常の適用では Gemini CLI と Copilot CLI にも Hadron MCP を登録します。
既存設定の扱いと端末ごとの proxy の有効化・解除は [Hadron のクライアント設定](docs/hadron-clients.md) を参照してください。

## テスト

macOS・Linux では Python 3.11 以降、chezmoi、jq を使います。PowerShell 7 がある場合は
Windows 用ラッパーのテストも実行します。各テストは一時ホームとテスト用の認証情報を使用します。

```sh
python3 -B -m unittest discover -s tests -b
python3 -B -m unittest discover -s home/dot_codex/local-marketplaces/external-agents/tests -b
```

Windows では次のテストで一時ホームへ 2 回適用し、設定の保持と差分の有無を検証します。

```powershell
pwsh -NoProfile -File tests/windows-smoke.ps1
```

macOS・Linux でも PowerShell 7 から `pwsh -NoProfile -File tests/windows-smoke.ps1 -SimulateWindows` を実行できます。
Windows 向けのテンプレートと模擬ストアを検証します。Windows 固有の挙動は標準ユーザーの Windows 環境で確認します。
