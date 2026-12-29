# 01. インストール・Codex接続

> **会社PCにビルド環境がない場合は先に[10 ビルド不要版](10_portable_ja.md)と[最短PDF](quickstart_windows.pdf)を参照。** 以下はソース版の手順です。

> **初めての方は [00：Codexに「長方形の箱を作成して」とお願いするまで](00_first_box_ja.md) を先に読んでください。** Windowsの画面、コマンドの入力場所、アカウントやトークン、MCPの設定、テンプレート作成まで具体的に解説しています。このページは詳細リファレンスです。

> v0.5.0: この手順に加え、C#・Cythonのビルドが必要です。setup.ps1 の直後に build-hybrid.ps1 を実行するか、承認済みのバイナリを配置してください。[06_ハイブリッド版](06_hybrid_ja.md)を参照。

## 前提

- SOLIDWORKS Desktopをインストール・起動できるWindows PC（64 bit）。
- Codexデスクトップアプリ、IDE拡張、またはCLI。実行先は同じWindowsログインセッション。WSL・クラウド実行から直接Windows COMに接続する構成ではない。
- Python 64 bit 3.11〜3.14、Git（ZIP展開でも可）。
- 権限は会社の情報管理方針に従う。管理者権限の強制昇格、ファイアウォールの変更や制限回避は不要。
- 初期モードは読み取り専用。作業対象は専用workspaceに保存した承認済みのコピーのみ。

## 1. 配置

PowerShellを起動し、適切な作業フォルダへ移動してcloneする。

```powershell
Set-Location "$env:USERPROFILE"
git clone https://github.com/kosukechun/kosuke-SOLIDWORKS-codex.git
Set-Location kosuke-SOLIDWORKS-codex
python --version
```

GitHubへの接続が許可されていない場合は、会社の正式なソフトウェア受け入れ経路を利用し、ソースと依存物を配置すること。制限を迂回しない。Zipを使用する場合は展開先で以下を実行。

## 2. 依存ライブラリを入れる

```powershell
.\scripts\setup.ps1
```

Pythonの場所が異なる場合:

```powershell
.\scripts\setup.ps1 -PythonExe "C:\Path\To\python.exe"
```

スクリプトが許可されない環境では、管理された方法で実行するか、次の手動コマンドを実施（企業ポリシーに従う）。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
New-Item -ItemType Directory -Force work
```

ライブラリは主に `mcp`（MCP SDK）、`pydantic`（入力検証）、`pywin32`（Windows COM）で、SDKの推移的依存も入る。仮想環境のみを作るため通常Python本体のグローバル環境は変更しない。導入時にパッケージの取得が発生する。実行時はMCPサーバー自身に外部HTTP接続を実装していない。

### オフラインの依存導入

同じWindowsアーキテクチャ・Pythonバージョンの、パッケージ取得が許可されたビルドPCで:

```powershell
python -m pip download --only-binary=:all: -r requirements.txt -d wheelhouse
```

社内許可された経路でwheelhouseを移送・検査し、会社PCで:

```powershell
.\scripts\setup.ps1 -OfflineWheelhouse .\wheelhouse
```

または:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse -r requirements.txt
```

取得した依存が完全であることを `pip check` で確認。異なるPythonバージョンのwheelを使わない。運用時は承認済みバージョンを `pip freeze` で記録する。C#/.NETとCythonのビルド用依存・配布手順は06を参照。依存は範囲指定であり、厳格な再現性には別途社内の固定バージョン・ハッシュ検証が必要。

## 3. SOLIDWORKSを起動してAPIを確認

SOLIDWORKSを普通に起動して、同じユーザー・セッションで **Windows PowerShell 5.1** の以下を実行する。

```powershell
.\scripts\test-connection.ps1
```

代替:

```powershell
$sw = [Runtime.InteropServices.Marshal]::GetActiveObject("SldWorks.Application")
$sw.RevisionNumber()
```

バージョンが返ればCOM接続の第一段階成功。操作中のSOLIDWORKSのダイアログを閉じておく。複数起動時はMCPが意図しないインスタンスへ接続する可能性があるため、初回は1インスタンスにする。CodexもSOLIDWORKSも通常の同一ユーザーで起動する。

## 4. MCP設定を作る

プロジェクトのルートで:

```powershell
.\scripts\mcp-config.ps1 -RequireNative
```

設定が画面に出る。このスクリプトは既存設定を変更しない。

### Codexデスクトップ

設定 → MCP servers（バージョンによって名称が多少異なる）→ Add server。名前 solidworks、STDIO方式。コマンドに `.venv\Scripts\python.exe` の絶対パス、引数に `-m` と `swbridge.server`、作業ディレクトリにプロジェクトの絶対パスを設定。環境変数は表示された内容と一致させる。画面からcwdやenvを指定できない場合は以下のTOMLを使う。

### 設定ファイルを直接編集（推奨）

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex" | Out-Null
notepad "$env:USERPROFILE\.codex\config.toml"
```

既存設定はバックアップし、他のMCP設定を消さずに、生成されたTOMLだけ追記する。同じ `[mcp_servers.solidworks]` があればブロック全体を差し替える。

記述例（パスは自身の会社PCに置換）:

```toml
[mcp_servers.solidworks]
command = 'C:\Users\YOUR_USER\kosuke-SOLIDWORKS-codex\.venv\Scripts\python.exe'
args = ["-m", "swbridge.server"]
cwd = 'C:\Users\YOUR_USER\kosuke-SOLIDWORKS-codex'
startup_timeout_sec = 30
tool_timeout_sec = 180
enabled = true

[mcp_servers.solidworks.env]
SWBRIDGE_WORKSPACE = 'C:\Users\YOUR_USER\kosuke-SOLIDWORKS-codex\work'
SWBRIDGE_BACKEND = "solidworks"
SWBRIDGE_CAD_ENGINE = "csharp"
SWBRIDGE_CSHARP_TRANSPORT = "stdio"
SWBRIDGE_NATIVE_MODE = "required"
SWBRIDGE_ALLOW_WRITE = "0"
PYTHONUTF8 = "1"
```

Codex CLIがPATH上にある場合は、PowerShellで `codex mcp list` と入力して登録確認。デスクトップの場合は、Codexを再起動 → このリポジトリのフォルダを選択 → Work inでThis computer（このコンピューター）/ Localを選び新規チャットを開きます。**通常の日本語を入力するCodexのメッセージ欄**へ半角の `/mcp` を入力し、solidworksが一覧に表示されることを確認します。PowerShellに `/mcp` を打つのではありません。詳しい画面の操作は[00のステップ7](00_first_box_ja.md#7-codexで接続を見つけるmcp-の意味と入力場所)。MCPサーバーはCodexが子プロセスとして起動する（通常、常駐や手動起動は不要）。

**チャットの入力先** はそのPC上のCodexの入力欄。ローカルプロジェクトを選択し、「solidworks MCPのstatusを呼び出して」と指示する。登録できているだけではCOM接続成功を保証しないのでstatusで確認する。

## 5. 最初の実機確認（読み取り専用）

- 新しい練習用パーツをSOLIDWORKSで作成または準備する。
- `work\practice.SLDPRT` に保存してアクティブにする。（別のフォルダ・未保存ファイルは対象外）。
- 以下の指示をチャットに入力。

> solidworks MCPのstatus、active_documentを実行。続けてpractice.SLDPRTのフィーチャー、寸法、質量特性を取得して。変更や保存はしないで。

もし既存モデルに外部参照がある場合は、部品だけをコピーせずSOLIDWORKSのPack and Go等の正式な手順で関連ファイルをまとめた独立コピーを作る。読み取りでも会社の承認範囲内で使う。

## 6. モデリングの有効化

SOLIDWORKSで空の部品テンプレート（.prtdot）の場所を確認する。システムオプションのファイルの検索／ドキュメントテンプレート、または既定テンプレートを確認。実際のインストール環境によって場所は違う。

```powershell
.\scripts\mcp-config.ps1 -EnableWrite -RequireNative -PartTemplate "C:\PATH\TO\Part.prtdot"
```

出力を既存MCP設定と置き換えて再起動する。テンプレートは練習用の空の部品テンプレートを使用。既存部品の寸法変更だけであればテンプレートは不要。設定を元に戻すにはEnableWriteを外して再生成する。

新規アセンブリを作る場合は空の `.asmdot` も作成し、`-AssemblyTemplate "実際のパス.asmdot"` を同時に指定します。詳細は[07 既存ファイル・アセンブリ操作](07_assembly_ja.md)を参照。既存アセンブリ編集には別のテンプレートは不要です。

変更を禁止する設定は `SWBRIDGE_ALLOW_WRITE = "0"`。有効化は `"1"`。初期設定では変更・エクスポート（ファイル作成）・保存・解析ケース作成は拒否される。
重要: これは本ツールの操作制限であり、Codex全体の権限や会社のアクセス制限の代替ではない。

## 7. SOLIDWORKSなしで確認する

```powershell
.\scripts\mcp-config.ps1 -Mock
```

TOMLの設定を差し替えて再起動し、「statusとpreview_profileで100mm×60mm×5mmの体積を検証して」と依頼。mock状態はプロセス内のメモリに限られる。実ファイルを出力しない。SOLIDWORKSに戻る場合は `-Mock` を外す。

## 8. 更新・停止・削除

- Codexを閉じ、運用データは別フォルダに保管したまま、承認された経路で `git pull`。依存変更があればsetupを再実施。
- MCPを停止するにはCodex設定で `enabled = false` または設定の該当ブロックを削除して再起動。
- 仮想環境を削除すればライブラリもこのプロジェクトから削除される。workにはCAD等があるので確認せず削除しない。
- GitHubは公開リポジトリであるため、会社PCから運用データやCADモデルをpushしない。社内運用のworkspaceはリポジトリ外に配置することも推奨（`-Workspace` で指定）。
