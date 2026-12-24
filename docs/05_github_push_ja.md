# 05. GitHubへの初回push（開発用PC）

対象: https://github.com/kosukechun/kosuke-SOLIDWORKS-codex

以下は対象リポジトリが空の場合に自分の開発用PCから初回pushする手順です。社内のCAD・解析データを公開リポジトリへpushしないでください。

1. ZIPを新しいフォルダに展開。PowerShellでそのフォルダに移動し、README.md、swbridge、scripts、docs、tests、examplesが直下にあることを確認。
2. リモートに変更がないことを確認（リモートが空である場合の手順）。

```powershell
git ls-remote https://github.com/kosukechun/kosuke-SOLIDWORKS-codex.git
```

すでにコミットがあれば、空リポジトリ前提の手順を止め、cloneした既存リポジトリへの安全なマージを行う。

3. 空の場合、展開先で次を実行。個人設定が未登録ならGit identityを本人の適切なname/emailで指定。

```powershell
git init -b main
git remote add origin https://github.com/kosukechun/kosuke-SOLIDWORKS-codex.git
git add .
git status
git diff --cached --stat
git commit -m "Add SOLIDWORKS MCP and automation bridge v0.1.0"
git push -u origin main
```

Git認証はGit Credential Manager等の正式なログイン手順で実施。パスワードやトークンをチャットに貼らない。GitHubでmainの内容とREADMEを確認する。

4. 会社PCへの配置は会社が承認した経路・ソフトウェア利用ポリシーに従う。GitHubからcloneできる場合はREADMEの導入手順へ。

ChatGPTの連携から再度pushする場合は、GitHub上の連携アプリに対象リポジトリへのContents書き込み権限が付与されていることを確認し、必要な場合のみ連携を再設定する。権限が管理者により制限されていれば、正規の申請を行う。
