# 00. はじめての方へ：Codexに「長方形の箱を作成して」とお願いするまで

> **会社PCにビルド環境がない場合は先に[10 ビルド不要版](10_portable_ja.md)と[最短PDF](quickstart_windows.pdf)を参照。** 以下はソース版の手順です。

**会社のWindows PCにSOLIDWORKSとCodexがインストール済みの方を想定しています。** このページを上から順番に進めてください。他のマニュアルを先に全部読む必要はありません。

完成目標：会社PC上のCodexのチャット欄に次の1文を入力し、SOLIDWORKSで新しい3D部品が開き、ファイルとして保存されること。

> 長方形の箱を作成して

初回の練習では、横100 mm × 縦60 mm × 高さ（押し出し厚さ）30 mmの中身が詰まった直方体を作ります。ふた付き・中空の箱ではありません。穴や別の外形を指定する練習は、その後に進めます。中空箱の肉厚設定は現時点では未実装です。

> **現在はv0.5.0のソース配布です。** Windows実機でのC#・Cythonのビルド、SOLIDWORKSでの生成は未検証です。以下の成功表示は目標・判定例であり、実機のスクリーンショットや実測結果ではありません。途中でエラーが出たら、そのステップの確認から始めてください。
>
> **会社PCの利用上の注意：** SOLIDWORKSの操作、MCPプログラム、CADファイルの保存先はPC内ですが、通常のCodexはAIの推論にクラウド通信を使用します。指示文やツールの結果などがサービスで処理される可能性があります。承認済みのアカウント、ソフトウェア、通信、練習用データだけを利用してください。完全オフラインが必須なら、Codexでの自然言語操作ではなく、[AIなしのCLI・GUI](02_usage_ja.md#mcpなしで使用するcli)を利用する構成を検討してください。

## 手順の目次

| 段階 | 操作ガイド |
|---|---|
| 事前確認 | [アカウント・料金](#1-アカウントトークン料金を確認する)、[必要なソフト](#2-windowsで必要なものが入っているか確認) |
| プログラムの準備 | [ダウンロード](#3-githubからpcへプログラムを持ってくる)、[ビルド](#4-自作mcpをインストールビルドする)、[CAD接続確認](#5-solidworksを起動しwindows内部の接続を確認) |
| Codexへの登録 | [MCP設定を貼る](#6-codexに自作mcpを登録するまず読み取り専用)、[/mcpの入力場所](#7-codexで接続を見つけるmcp-の意味と入力場所) |
| 箱の作成 | [テンプレート作成](#8-空の部品テンプレートを作る箱を新規作成するため)、[保存許可](#9-練習フォルダへの新規作成を有効にする)、[日本語で依頼](#10-いよいよ日本語で箱を作成する)、[成果物の確認](#11-solidworksの画面と保存ファイルを確認) |
| 困ったとき | [次回使うには](#12-終了時次回起動時)、[エラー対処](#13-困ったときまず何を確認するか) |

## 0. 何を開いて、どこで操作するの？

| 開くもの | 役割 | 入力する例 |
|---|---|---|
| GitHub（Webブラウザー） | プログラムとマニュアルを取得する | リポジトリのURL |
| Windows PowerShell（Windowsのコマンド入力画面） | 初回のインストールと設定 | `git clone ...`、`.\scripts\setup.ps1` |
| メモ帳 | Codexの接続設定ファイルを書き換える | PowerShellで生成した設定を貼り付ける |
| Codex（会社PCのデスクトップアプリ） | AIへの指示・接続確認 | `/mcp`、長方形の箱を作成して |
| SOLIDWORKS | 実際の3Dモデルを作成・表示する | 最初に空の部品テンプレートを用意 |
| エクスプローラー | 保存されたファイルを確認する | `work\demo` フォルダを開く |

以下の流れで、Codexから日本語のお願いがCADの操作に変換されます。

```mermaid
flowchart TD
    A["Codex：長方形の箱を作成して"] --> B["自作MCP：作成する形状・寸法を受け取る"]
    B --> C["C#：SOLIDWORKSに作成を指示"]
    B --> D["Cython / C++：寸法・体積の検証"]
    C --> E["SOLIDWORKS：3D部品を表示"]
    E --> F["PC内にSLDPRTを保存"]
```

MCPはCodexに操作手段を追加する仕組みです。このリポジトリのMCPはインターネット上のCADサーバーではなく、Codexが裏で起動する会社PC内のプログラムです。自分でサーバーを常時起動する必要も、MCP専用のアカウントを作る必要もありません。

## 1. アカウント・トークン・料金を確認する

### 1-1. Codexのログインを確認

1. Windowsスタートメニューからインストール済みのCodex（またはChatGPTデスクトップアプリ）を起動します。
2. ChatGPTのデスクトップアプリ内にある場合は、ChatGPTの切替メニューを開き、**Codex** を選びます。
3. ログインを求められたら、会社で利用が認められたアカウントでChatGPTにサインインします。会社のサインイン方式やワークスペースに従ってください。
4. アカウントメニューで、現在のアカウント・ワークスペースが意図したものか確認します。Codexの入力欄が表示されれば、次に進めます。

既にサインインできているなら、再ログイン不要です。MCP接続用にOpenAIのAPIキーを発行したり、GitHubの個人アクセストークンを発行したりする必要はありません。

### 1-2. 「トークン」は何のこと？

| 用語 | 意味 | 今回はどうする？ |
|---|---|---|
| AIのトークン（token） | AIが文章・指示・操作結果を処理するときのデータの単位 | 自動的に消費される。自分で入力する番号ではない |
| 利用枠・クレジット | 契約プランで使えるAIの利用量・追加利用の単位 | 設定画面で残りを確認する |
| OpenAI APIキー | API利用時に使う秘密の認証情報 | ChatGPTサインインでCodexを使うなら今回のMCP設定には不要 |
| GitHub PAT（Personal Access Token） | GitHubの認証用の秘密情報 | 公開リポジトリのダウンロード・cloneには不要。非公開リポジトリやpushの権限とは別 |
| MCPの認証トークン | 一部の外部MCPへの接続に必要な認証情報 | 本MCPはローカルのSTDIO接続なので不要 |

APIキー方式でCodexにログインした場合の料金はChatGPT契約とは別です。トークンやキーをチャット・設定のサンプル・GitHubへ貼らないでください。

### 1-3. AIの残り利用量はどこで確認する？

**全体の残り利用枠：**

1. ChatGPTのデスクトップアプリ、または許可されたブラウザーでChatGPTを開く。
2. アカウントメニュー → **Settings（設定）** を開く。
3. **Usage（使用状況）**、または **Usage & billing（使用状況と請求）** を選ぶ。
4. 残り利用量（％など）、上限が回復する時刻、利用可能なクレジットを確認する。

**Codexでどのくらい消費したかを詳しく見る：**

1. デスクトップアプリでCodexを選ぶ。
2. 設定 → Usage & billing → **Analytics（分析）** を開く。
3. Usage history（使用履歴）のモデル別表示、またはCredits history（クレジット履歴）を確認する。
4. Top chats（上位のチャット）やチャット上部の View usage（使用状況の表示）がある場合は、個別チャットの利用量も確認できる。

個人向け・企業向けの契約やアプリの版で表示は異なります。会社契約で画面がない場合は管理者に利用上限・請求方式を確認してください。Plus等のプランでも共有利用枠、リセット期間はアカウントの表示を優先してください。

**おすすめ：** 最初の箱の作成前と後に同じ使用状況画面を開き、利用量を比較します。AIが追加確認や再試行を行う場合も利用量に影響します。1個の箱に必要なトークン数や料金は一定ではありません。CADを起動したままにするだけではAIの指示の消費とは別です。

上限に達したら、表示されたリセット時刻を確認して待つか、会社の許可された利用上限変更手続きを行います。MCPを作るだけでCodexの制限が無くなるわけではありません。

公式情報：[ChatGPTプランでCodexを使う](https://help.openai.com/ja-jp/articles/11369540-using-codex-with-your-chatgpt-plan) / [使用状況・分析の見方](https://help.openai.com/en/articles/20001478-reviewing-work-and-codex-usage-and-using-personal-analytics-in-chatgpt-desktop)

## 2. Windowsで必要なものが入っているか確認

### 2-1. PowerShellを開く

1. Windowsキーを押す。
2. 検索欄に「Windows PowerShell」と入力する。
3. **Windows PowerShell** を普通に起動する（管理者として実行する必要はありません）。
4. `PS C:\Users\ユーザー名>` のような行の後ろが入力欄です。

以降、PowerShell用と書かれたコードは、このウィンドウに1行ずつ貼り付けてEnterを押します。先頭の `PS ...>` は入力しません。コードブロックの中身だけコピーします。

### 2-2. インストール済みかチェック

**PowerShell** に以下を入力します。

```powershell
git --version
python --version
python -c "import struct; print(struct.calcsize('P')*8)"
dotnet --list-sdks
$PSVersionTable.PSVersion
```

| 確認項目 | 正常時に探す表示 | なければ |
|---|---|---|
| Git | git version ... | 承認済みGit for Windowsを導入（ZIP配布でも可） |
| Python | Python 3.11〜3.14（3.12推奨） | 64-bit版Pythonを導入 |
| Pythonのビット数 | 64 | 64-bit版Pythonにする |
| .NET SDK | 8.0.x の行 | .NET 10 SDK x64を導入 |
| PowerShell | Majorが5のWindows PowerShell 5.1 | WindowsスタートメニューからWindows PowerShellを選び直す |

C++/Cythonをビルドするため、Visual Studio Build ToolsのC++ツールも必要です。Visual Studio Installerがある場合はインストール済み製品の「変更（Modify）」→「C++によるデスクトップ開発（Desktop development with C++）」を確認し、MSVC C++ x64/x86ビルドツールとWindows SDKを利用できる状態にします。ビルド用ツールの導入には会社の許可が必要です。

配布元（会社の利用が認められた経路から入手）：[Git](https://git-scm.com/download/win)、[Python](https://www.python.org/downloads/windows/)、[.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/8.0)、[Visual Studio Build Tools](https://visualstudio.microsoft.com/downloads/)。

> 会社PCで追加インストール・パッケージ取得が許可されていないときは、勝手に制限を解除しないでください。承認済みビルドPCで用意して配布する手順は [06の配布手順](06_hybrid_ja.md#5-cバイナリとcythonの配布)、依存ライブラリのオフライン導入は [01](01_setup_ja.md#オフラインの依存導入) を参照してください。現時点ではビルド済みexeやpydをリポジトリに同梱していません。

## 3. GitHubからPCへプログラムを持ってくる

**PowerShell** に入力します。以下ではWindowsのユーザーフォルダを利用します。会社指定の作業場所がある場合はそちらへ読み替えてください。

```powershell
Set-Location "$env:USERPROFILE"
git clone https://github.com/kosukechun/kosuke-SOLIDWORKS-codex.git
Set-Location kosuke-SOLIDWORKS-codex
Get-Location
Get-ChildItem
```

成功すると、末尾が `kosuke-SOLIDWORKS-codex` の場所に移動し、README.md、AGENTS.md、scripts、swbridge、coreなどが表示されます。

既にダウンロード済みの場合は再度cloneせず、該当フォルダに移動し、会社が許可する場合は `git pull` で更新します。Gitが使えず承認済みのZIPを利用するなら、[GitHubリポジトリ](https://github.com/kosukechun/kosuke-SOLIDWORKS-codex) の Code → Download ZIPで入手し、展開したscriptsフォルダ等がある場所を開きます。

次のコマンドで、今いるフォルダをエクスプローラーで開けます。

```powershell
explorer .
```

ここが後でCodexに選ばせるフォルダです。GitHubのURLや `scripts` フォルダそのものを選ぶのではありません。

## 4. 自作MCPをインストール・ビルドする

引き続き、ステップ3と同じ **PowerShell** で入力します。

```powershell
.\scripts\setup.ps1
```

これはPythonの専用実行環境（.venv）、必要なライブラリ、CAD用のworkフォルダを作ります。最後に `Installed. Run scripts\mcp-config.ps1 ...` と出れば次に進みます。

```powershell
.\scripts\build-hybrid.ps1
```

これは内部のC#とC++/Cythonをビルドします。途中でダウンロードが必要になる場合があります。成功時は `C++ extension loaded:`、C#のping応答（`"ok":true`）、`Build complete.` を確認します。

**確認用コマンド：**

```powershell
Test-Path .\.venv\Scripts\python.exe
Test-Path .\dist\csharp\SolidWorksBridge.exe
.\.venv\Scripts\python.exe -c "from swbridge import _native; print(_native.profile_volume(0,100,60,0,5,[]))"
Test-Path .\work
```

上から順に `True`、`True`、`30000.0`（または30000）、`True` が目安。赤いエラーやFalseならまだ次へ進まず、[06 ハイブリッド版の構築](06_hybrid_ja.md)を確認します。

スクリプトの実行が禁止されていれば会社の管理者に確認し、許可された実行・配布手段を使用してください。[01の手動導入](01_setup_ja.md#2-依存ライブラリを入れる)、[06の手動ビルド](06_hybrid_ja.md#2-windowsでビルドする)も利用できます。

## 5. SOLIDWORKSを起動し、Windows内部の接続を確認

1. Windowsスタートメニューから **SOLIDWORKS** を起動する。
2. 通常の画面が表示されるまで待ち、ファイルを開くダイアログ等は閉じる。
3. 今回は新規モデルだけを扱うので社内の実設計モデルは開かない。複数のSOLIDWORKSを起動しない。
4. SOLIDWORKSは閉じずにPowerShellへ戻る。

**PowerShell** に入力：

```powershell
.\scripts\test-connection.ps1
```

`Connected: ...`（後ろにはSOLIDWORKSのバージョン番号）が表示されれば、Windowsから起動中のSOLIDWORKSを見つけられています。

`Cannot attach ...` の場合は、SOLIDWORKSとPowerShellが同じWindowsユーザー・セッションで動いているか、SOLIDWORKSの起動が完了しているか、PowerShellがWindows PowerShell 5.1か確認します。PowerShell 7を使っていた場合、同じプロジェクトフォルダで `powershell.exe -File .\scripts\test-connection.ps1` を実行する方法もあります。

この時点ではまだCodexとの接続は完了していません。

## 6. Codexに自作MCPを登録する（まず読み取り専用）

### 6-1. 接続設定を作る

**PowerShell** に入力：

```powershell
.\scripts\mcp-config.ps1 -RequireNative
```

`[mcp_servers.solidworks]` で始まる設定が画面に表示されます。これは文字の設定を表示しただけで、自動登録ではありません。

次の行で設定全文をクリップボード（コピーした文字の一時保存先）に入れます。

```powershell
.\scripts\mcp-config.ps1 -RequireNative | Out-String | Set-Clipboard
```

### 6-2. 設定ファイルを開く

次の5行を **PowerShell** に貼り付け、Enterを押します。

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
New-Item -ItemType Directory -Force $codexHome | Out-Null
$config = Join-Path $codexHome "config.toml"
if (Test-Path $config) { Copy-Item $config "$config.backup-$(Get-Date -Format yyyyMMdd-HHmmss)" }
notepad $config
```

メモ帳が開きます。ファイルが存在しないため新規作成するか聞かれたら「はい」を選びます。通常、場所は `C:\Users\自分のユーザー名\.codex\config.toml` です。PowerShellの `$env:USERPROFILE` は自分のユーザーフォルダを指します。設定先がCODEX_HOMEで変更されていればそちらを使います。

### 6-3. 設定を貼り付けて保存

1. メモ帳に既存の設定がある場合は、他の設定を消さないでください。
2. 初回なら一番下に移動し、空行を作って **Ctrl+V** します。
3. 以前の `[mcp_servers.solidworks]` と `[mcp_servers.solidworks.env]` がすでにある場合は、その2つのセクションだけを新しい内容で置き換えます。他のMCPやモデル設定は残します。同じ名前のセクションを2個作らないでください。
4. Ctrl+Sで保存し、メモ帳を閉じます。ファイル名が `config.toml.txt` にならないようにします。

貼り付けた設定の確認ポイント（実際の絶対パスはPCごとに異なります）：

| 設定名 | 何を設定している？ | この時点での値 |
|---|---|---|
| mcp_servers.solidworks | Codex内でのMCPの名前 | solidworks |
| command / args | Codexが裏で起動するPython | .venvのpython.exe / -m swbridge.server |
| cwd | 起動するフォルダ | GitHubから取得したプロジェクトの絶対パス |
| SWBRIDGE_WORKSPACE | CADの作業範囲 | プロジェクト内のwork |
| SWBRIDGE_BACKEND | 本物のCADか模擬モードか | solidworks |
| SWBRIDGE_CAD_ENGINE | CAD操作のプログラム | csharp |
| SWBRIDGE_NATIVE_MODE | C++/Cythonを必須にする | required |
| SWBRIDGE_ALLOW_WRITE | 書き込みの許可 | 0（まだ作成・保存不可） |

本MCPは外部のサーバーURL、ID、パスワード、APIキー、認証トークンを入力する欄はありません。会社の管理設定がユーザー設定より優先される場合は管理者へ相談してください。

## 7. Codexで接続を見つける：/mcp の意味と入力場所

**ここからはPowerShellではなく、会社PCのCodexアプリを操作します。**

### 7-1. 会社PCのフォルダを開いてCodexチャットを始める

1. Codexアプリを終了します。ChatGPTデスクトップアプリならウィンドウを閉じるだけで常駐する場合があるので、アプリの終了メニューがあれば終了します。
2. もう一度起動します。ChatGPTデスクトップアプリの場合、ChatGPTの切替メニューで **Codex** を選びます。
3. プロジェクトまたはフォルダを選ぶ画面（Projects、Add project、Open folderなど）から、ステップ3で取得した **kosuke-SOLIDWORKS-codex** フォルダを選択します。既存プロジェクトならメニューの **Edit project → Add folder** で対象を設定し、必要なら **Make primary** で主フォルダにします。
4. そのプロジェクトで新しいチャットを開きます。
5. 入力欄付近の **Work in → This computer（このコンピューター）**、または **Local（ローカル）** を選びます。Cloud（クラウド）や別PCを選ばないでください。初回はWorktree（別の作業コピー）も選びません。WSL（Windows上のLinux環境）ではなくWindows側で実行してください。
6. フォルダの信頼・アクセス確認が出たら、取得した承認済みプロジェクトの場所と内容を確認して許可します。無関係なフォルダや全ドライブを許可しないでください。

これが「WindowsローカルプロジェクトのCodexチャット」です。Windowsの設定画面でもブラウザーの普通のChatGPTでもありません。SOLIDWORKSを実行している同じPC上のCodexを使います。

画面のラベルや配置はCodexの版・アカウントによって異なります。公式：[プロジェクト](https://learn.chatgpt.com/docs/projects)、[実行環境の選択](https://learn.chatgpt.com/docs/environments/modes)。

### 7-2. MCPの一覧を確認する

1. Codexチャットの下にある、通常日本語の依頼を打ち込む**メッセージ入力欄**をクリック。
2. 半角のスラッシュから始まる次の文字を入力します。

```text
/mcp
```

3. 候補が表示されたらMCPの項目を選びます。候補が出ない場合は入力後Enter。
4. MCPサーバーの一覧で **solidworks**（またはサーバー名Kosuke SOLIDWORKS）を探します。接続されている状態や、ツール名が表示されていれば登録確認の目安です。

`/mcp` はCodexの画面で使うショートカットコマンドです。Windows PowerShellに打っても動きません。また、チャットに「/mcpを実行して」と日本語でお願いする必要もありません。

**/mcpが使えない・一覧が出ない場合：**

- Codexのアカウントメニュー → Settings（設定）→ **MCP servers（MCPサーバー）** を開き、solidworksが一覧にあり有効になっているか確認します。
- 設定画面にRestart（再起動）がある場合は選び、新しいCodexチャットを開き直します。
- CLIが入っている方は、PowerShellで `codex mcp list` と入力して登録だけを確認することもできます。このコマンドはCodexがPowerShellから起動できる場合のみ利用できます。

本MCPはSTDIO方式なのでOAuth認証やAuthenticate（認証）操作は通常不要です。入力欄・MCP設定の公式手順：[MCP公式マニュアル](https://learn.chatgpt.com/docs/extend/mcp)。

### 7-3. チャットで実際にCADに接続できるか確認

同じ **Codexのメッセージ入力欄** に次を入力し送信します。

```text
solidworks MCPのstatusツールだけを実行して、SOLIDWORKSへの接続結果を教えて。部品の変更や保存はしないで。
```

ツール呼び出しの確認が出たら、対象がsolidworksのstatus（読み取り専用の接続確認）であることを確認して、今回のみ許可します。

**成功時に結果の中で探す項目（説明用の例）：**

```json
{
  "connected": true,
  "backend": "solidworks",
  "engine": "csharp",
  "cad_engine": "csharp",
  "geometry_engine": "cython-cpp",
  "allow_write": false
}
```

実際にはworkspaceのパスやSOLIDWORKSのバージョン（revision）なども表示されます。確認ポイントは以下です。

- connectedがtrue：CADに接続成功。
- backendがsolidworks：模擬ではなく本物のCAD。
- cad_engineがcsharp、geometry_engineがcython-cpp：ハイブリッド版。
- allow_writeがfalse：まだ読み取り専用。今はこれで正常。

一覧にsolidworksがあるだけではSOLIDWORKS接続成功とは限りません。実際のstatusを確認します。AIの文章だけでなく、可能ならツール呼び出し・実行結果を展開して見てください。Codexに「statusの実行結果をそのまま表示して」と聞くこともできます。

この段階では新規部品がないので、active_document（開いている保存済みCADを調べる）を実行する必要はありません。

## 8. 空の部品テンプレートを作る（箱を新規作成するため）

SOLIDWORKSのテンプレート（.prtdot）とは、新しい部品を作るときの白紙のひな型です。CAD部品ファイル（.SLDPRT）とは別です。初回は練習用に空のテンプレートを用意します。

1. PowerShellに戻り、以下でテンプレートの保存予定パスをコピーします。

```powershell
Join-Path (Resolve-Path .\work).Path "blank.prtdot" | Set-Clipboard
```

2. **SOLIDWORKS** に戻る。
3. ファイル → 新規作成 → **部品（Part）** を選択し、まっさらな部品を作る。何もスケッチ・押し出ししない。
4. ファイル → 名前を付けて保存（Save As）を選ぶ（3DEXPERIENCEの場合は必要に応じてPCへの保存を選ぶ）。
5. 「ファイルの種類（Save as type）」から **部品テンプレート（Part Templates、*.prtdot）** を選択する。種類を変えると保存先が既定のテンプレートフォルダへ移る場合があるので注意する。
6. ファイル名欄にCtrl+Vでコピーした完全なパスを貼り付ける。例えば `C:\Users\自分の名前\kosuke-SOLIDWORKS-codex\work\blank.prtdot`。既に存在する場合は上書きせず、そのテンプレートが空であることを確認する。
7. 保存をクリックし、練習用の空部品は閉じてよい（SOLIDWORKS本体は終了しない）。

**PowerShell** で確認：

```powershell
Test-Path .\work\blank.prtdot
```

`True` ならOK。Falseなら保存先・拡張子を確認します。会社の設定上テンプレートの新規作成ができなければ、承認された既存の空の部品テンプレートの実パスを使います（SOLIDWORKSのツール → オプション → システムオプション → ファイルの場所 → ドキュメントテンプレートなどで確認）。

公式：[SOLIDWORKSの部品テンプレートの作成](https://help.solidworks.com/2026/english/SolidWorks/sldworks/t_creating_a_template.htm?id=3.5.2.0)。

## 9. 練習フォルダへの新規作成を有効にする

ステップ6で初期設定は読み取り専用になっています。箱を作るため、練習用のworkフォルダ内で書き込みを有効にします。この設定は実設計モデル用に使用しないでください。

**PowerShell** に入力：

```powershell
$template = (Resolve-Path .\work\blank.prtdot).Path
.\scripts\mcp-config.ps1 -EnableWrite -RequireNative -PartTemplate $template | Out-String | Set-Clipboard
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
notepad (Join-Path $codexHome "config.toml")
```

1. メモ帳の以前のsolidworksの2セクションを置き換え、Ctrl+Vで**新しい設定全体**を貼り付ける。他の設定はそのまま残す。
2. `SWBRIDGE_ALLOW_WRITE = "1"` と `SWBRIDGE_PART_TEMPLATE` のパスが入ったことを確認する。
3. Ctrl+Sで保存、メモ帳を閉じる。
4. Codexアプリを再起動して、ステップ7と同様に同じフォルダ・This computer/Localで新チャットを開く。
5. Codexの入力欄に「solidworks MCPのstatusを実行して」と送信する。
6. 今度は connected=true、backend=solidworks、allow_write=true であることを確認する。

ユーザー設定のため、この書き込み許可は新しいチャットにも引き継がれることがあります。練習が終わったらステップ12で読み取り専用に戻してください。Codex全体の権限を無制限にしたり、会社の承認設定を変更したりする必要はありません。

## 10. いよいよ日本語で箱を作成する

### 10-1. お願いを入力

**会社PCのCodexのメッセージ入力欄**をクリックして、次を送信します。PowerShellには入力しません。

```text
長方形の箱を作成して
```

このリポジトリのAGENTS.md（Codexに作業ルールを伝えるファイル）に初回の練習用寸法・保存先を記載しています。そのため、プロジェクトを正しく選択していれば、次の条件を使う想定です。

| 項目 | 初回の条件 |
|---|---|
| 形状 | 中身の詰まった直方体 |
| 横・縦・高さ（厚さ） | 100 mm × 60 mm × 30 mm |
| 穴 | なし |
| 保存形式 | SOLIDWORKS部品（.SLDPRT） |
| 保存先 | work\demo\first_box.SLDPRT（同名があれば未使用名） |
| 実行方法 | solidworks MCPのcreate_profile |

Codexが寸法や保存の許可を聞いてきた場合は、以下を返信します。AIの応答は毎回完全に同じではありません。

```text
練習用の中身が詰まった直方体で、横100mm、縦60mm、高さ30mm、穴なし。solidworks MCPで新しい部品を作成し、work内のdemo/first_box.SLDPRTに保存することを許可します。同名ファイルがあれば別名で保存して。既存部品は変更しないで。
```

実行の許可ダイアログが出たら、対象が練習用の新規ファイル（create_profile）と確認できるときだけ今回の操作を許可します。既存部品の変更・他の場所への保存や未承認の操作は許可しないでください。

### 10-2. Codexが内部で行うこと（人間がプログラムを書く必要なし）

1. statusで接続や書き込み許可を確認。
2. preview_profileで寸法と体積を確認。
3. create_profileで空のテンプレートを使い、新規部品に矩形スケッチを作り30 mm押し出す。
4. 実際の部品を検証し、.SLDPRTとして新規保存する。
5. 必要な確認を行い、保存先や結果を報告する。

create_profileの引数は次のようになります（参考。通常は入力不要）。

```json
{
  "output": "demo/first_box.SLDPRT",
  "profile": {
    "shape": "rectangle",
    "width_mm": 100,
    "height_mm": 60,
    "depth_mm": 30,
    "holes": []
  }
}
```

**重要：** Codexが作成方法やコードを説明するだけでCADに操作をしていない場合は、「説明ではなく、登録済みのsolidworks MCPのcreate_profileを使って、今起動中のSOLIDWORKSで新規部品を実際に作って」と送信してください。勝手に別のマクロやPythonコードを実行するのではなく、本MCPを使用することを確認します。

## 11. SOLIDWORKSの画面と保存ファイルを確認

Codexの返答だけで完了と判断せず、次の3点を確認します。

1. **SOLIDWORKS：** ウィンドウを前に出す。新しい部品の画面に3D直方体が表示されているか確認する。正面だけで平面に見える場合は、表示方向から等角投影（Isometric）を選ぶ。
2. **ファイル：** PowerShellに次を入力し、work内のdemoフォルダを開く。

```powershell
explorer ".\work\demo"
```

`first_box.SLDPRT`（または別名）が存在するか確認する。ファイルをダブルクリックすればSOLIDWORKSで開けます。または `Get-ChildItem .\work\demo -Filter *.SLDPRT` で確認できます。

3. **数値：** Codexに次を送信する。

```text
作成された練習用の箱について、solidworks MCPで保存先・現在の部品名・実際の体積を確認して。変更や保存はしないで。
```

100 × 60 × 30 mmなら、理論体積は180,000 mm³ = 180 cm³ = 0.00018 m³です。本物のCADから取得した体積と比較します。create_profileの実行結果に `saved: true`、保存パス、`volume_m3` が含まれていることも確認します。

3Dモデルが表示され、保存されたSLDPRTを開けて、体積が意図した寸法に整合すれば、初回の成功です。模擬モードのプレビュー体積だけでは成功と判定しません。

次の応用例：

- 「横200mm、縦100mm、厚さ10mmの板を新規作成して」
- 「外径100mm、内径40mm、厚さ10mmの円形フランジを作成して」
- 「今開いている練習用部品の体積を調べて」

入力可能な形状・操作の詳しい仕様は[02 操作マニュアル](02_usage_ja.md)を参照してください。既存部品・アセンブリを読み込んだり、部品を追加して組み立てたりする場合は[07 アセンブリ操作](07_assembly_ja.md)へ進んでください。中空箱、自由曲面、複雑な拘束などは今回の新規生成ツールだけでは対応できません。

## 12. 終了時・次回起動時

練習が終わったら、ステップ6と同様に以下で読み取り専用の設定をコピーし、config.tomlのsolidworksの2セクションを差し替え、Codexを再起動します。

```powershell
.\scripts\mcp-config.ps1 -RequireNative | Out-String | Set-Clipboard
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
notepad (Join-Path $codexHome "config.toml")
```

`SWBRIDGE_ALLOW_WRITE = "0"` を確認します。MCP自体を止めたい場合はSettings → MCP serversで無効化するか、該当セクションのenabledをfalseにして再起動します。

次回は、PC起動 → SOLIDWORKS起動 → Codexで同じローカルフォルダを開く → status確認 → 日本語で操作、の順です。clone、setup、buildは通常毎回行う必要はありません。コード・依存関係を更新した場合やフォルダを移動した場合は必要に応じて再実施します。新規作成するときだけ書き込み設定を改めて許可します。

## 13. 困ったとき、まず何を確認するか

| 症状 | 確認する場所・対処 |
|---|---|
| gitやpythonが見つからない | PowerShellのステップ2。インストール状況、PATH、PCの承認済み導入方法を確認 |
| setup.ps1が見つからない | PowerShellの `Get-Location`。scriptsがあるプロジェクトのルートにいるか確認 |
| dotnet／C++／Cythonのエラー | ステップ4のビルド確認。SDK、MSVC、Python 64bit、依存の導入を確認 |
| /mcpがPowerShellでエラー | Codexのチャット入力欄へ移動する |
| MCP一覧にsolidworksがない | config.tomlの保存先、重複セクション、アプリの再起動、同じWindowsでThis computer/Localを確認 |
| solidworksが一覧にあるがstatus失敗 | SOLIDWORKSが起動済みか、ステップ5、C#のexeの存在を確認 |
| geometry_engineがpython | ネイティブ拡張がロードできていない。ステップ4・-RequireNativeを再確認 |
| backendがmock | -Mock設定が残っている。ステップ6または9で本物のCAD用設定に戻す |
| Read-only mode / allow_write=false | 新規作成の許可設定が無い。ステップ9に戻る |
| テンプレートがありません | ステップ8のTest-PathでTrueか、.prtdotか、設定にパスがあるか確認 |
| Refusing to overwrite | 同名ファイルが既にある。削除・上書きせず新しいファイル名を指定 |
| Codexは返答したがCADに何も出ない | 実際のsolidworks MCPのcreate_profileが呼び出されたか、実行結果・保存されたSLDPRTを確認 |
| Operation timeout / 作成エラー | CAD画面のダイアログ・途中で作成された未保存部品・保存先を確認。状態が不明なまま連続で再実行しない |
| トークンやクレジットの上限 | ステップ1の使用状況画面。アカウント・残量・リセット時刻を確認 |
| 会社の管理設定で制限される | 会社の管理者へ確認。制限を迂回する設定を使用しない |

詳細な[トラブルシューティング](04_validation_ja.md)もあります。エラーを誰かに相談する場合、会社の情報、ファイルパス、名前、モデルデータ、認証情報は社外に送らないでください。許可された範囲でエラー文、失敗ステップ、ソフトウェアのバージョンを伝えます。

## 付録：CodexがデスクトップアプリではなくCLIの場合

CLIとはコマンド入力形式のCodexです。**既に会社PCでインストール・利用が許可されている場合のみ**以下を使います。インストール済みのデスクトップアプリだけを使う場合、この付録は不要です。

1. PowerShellを開き、ステップ3のプロジェクトフォルダに移動。
2. `codex --version` でCLIが利用できることを確認する。
3. `codex mcp list` でsolidworksの登録を確認する。
4. `codex` と入力してEnterを押す。必要ならChatGPTアカウントでサインインする。
5. PowerShellの中にCodex専用の対話画面が起動する。以降はそのCodex画面の入力欄に `/mcp` を入力してEnter。
6. `/status` を入力するとセッションの設定や利用上限等を確認できる。対応する版なら `/usage` からトークン活動も確認可能。アカウント全体の残量はステップ1の設定画面でも見る。
7. ステップ7〜11と同じ日本語の指示を送る。

CLIの `codex mcp list` は起動前のPowerShellコマンド、`/mcp`・`/status` は起動後のCodex専用コマンドです。前者だけでは実際のSOLIDWORKSへの接続までは確認できないのでstatusツールを呼びます。

公式：[MCP設定](https://learn.chatgpt.com/docs/extend/mcp)・[CLIの開発者コマンド](https://learn.chatgpt.com/docs/developer-commands?surface=cli)。

---

**次のページ：** [操作マニュアル](02_usage_ja.md) / [詳細な導入](01_setup_ja.md) / [設計・解析・COMSOLへの拡張](03_architecture_comsol_ja.md)
