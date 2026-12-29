# Windows のユーザー設定

chezmoi は `~/.config/powershell/windows-preferences.ps1` と関連ファイルを Windows に配布します。
レジストリの変更は端末で明示的に実行します。PowerShell 7 で、まず変更予定を確認できます。

```powershell
& "$HOME/.config/powershell/windows-preferences.ps1"
& "$HOME/.config/powershell/windows-preferences.ps1" -Action Apply
& "$HOME/.config/powershell/windows-preferences.ps1" -Action Restore
```

通常の `chezmoi apply` は、この操作を実行しません。ユーザー設定の Apply と Restore は標準ユーザーで実行します。
アプリ削除、サービス、スタートアップ、実行ポリシー、セキュリティ保護、ログインシェルの変更は含みません。

対象は Windows 10 build 19041〜21999 と Windows 11 build 22000〜29999 です。
[設定一覧](../home/dot_config/powershell/windows-preferences.psd1) に値と対応ビルドを記録しています。
bootstrap の従来設定から、透過とアニメーション、メニュー遅延、提案表示、Windows 10 のニュースと関心事項、
Windows 11 のタスクバー左寄せとウィジェット、検索ハイライト、スタートメニューの提案を選んでいます。
シェルの再起動を自動実行せず、変更後のサインアウトと再ログインで表示を確認します。

初回の変更前に `%LOCALAPPDATA%\dotfiles\preferences\User.json` に元の値、型、未設定の状態を記録します。
以後の Apply は最初の値を保持し、現在の値が同じならレジストリとバックアップを更新しません。
Apply と Restore はバックアップを読む前にファイルの排他ロックを取得し、変更がすべて終わるまで保持します。
同じバックアップに対する実行が進行中の場合、別の呼び出しは変更前に停止します。`.lock` ファイルは解放後も残ります。
Restore は最初の値に戻し、元が未設定ならその値だけを削除します。空になったキー自体は残ります。
Apply 後に別のツールや Windows 設定から値を変更した場合は、Restore が変更前に停止します。
その項目を確認してから、手動で戻すか、設定一覧の値に合わせて再度 Restore を実行してください。
バックアップは復元後も残ります。別の基準値を採用する場合はファイルを端末内で保管し直してから再度 Apply します。

Caps Lock と左 Ctrl の入れ替えは端末ごとに選びます。配布している AutoHotkey は Alt+Space だけを設定しており、
この2キーとは競合しません。PowerToys Keyboard Manager や別の AutoHotkey スクリプトを使っている場合は、
同じキーへの割り当てがないことを確認します。Preview は標準ユーザーで実行できます。

```powershell
& "$HOME/.config/powershell/windows-preferences.ps1" -Profile KeyboardSwap
```

入れ替える端末で管理者 PowerShell を明示的に開き、同じアカウントで次を実行します。
既存の異なる `Scancode Map` がある場合は上書きせず停止します。
元の状態は `%LOCALAPPDATA%\dotfiles\preferences\KeyboardSwap.json` に保持します。
既に同じマップが設定されている場合は変更もバックアップ作成も行わず、既存設定の所有権を引き継ぎません。

```powershell
& "$HOME/.config/powershell/windows-preferences.ps1" -Profile KeyboardSwap -Action Apply
& "$HOME/.config/powershell/windows-preferences.ps1" -Profile KeyboardSwap -Action Restore
```

キーの入れ替えと復元は再起動後に有効になります。管理者権限の取得、再起動、既存のマッピングの削除は自動実行しません。

テストはレジストリに接続しない設定ストアで初回適用、再適用、復元、バージョン分岐、競合を検証します。
Windows 以外の PowerShell 7 でも実行できます。

```powershell
pwsh -NoProfile -File tests/windows-preferences.ps1
```
