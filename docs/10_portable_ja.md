# 10. Windows版：開発環境なしで導入

**会社PCにはSOLIDWORKSとCodexがインストール済みであることが前提。Python、.NET SDK、Visual Studio、C++コンパイラ、Gitは不要。** 会社のセキュリティ規程・実行許可を確認し、未知の警告を無理に回避しないでください。Codexのクラウド送信が許可されない社内データは扱わないでください。

## 最短手順

1. [GitHub Actions](https://github.com/kosukechun/kosuke-SOLIDWORKS-codex/actions) を開き「Windows portable build and verification」の最新版（mainで成功の緑チェック）を開く。
2. Artifactsから `kosuke-solidworks-windows-x64` をダウンロード。GitHubログインが必要な場合があります。Artifacts内の `kosuke-solidworks-windows-x64.zip` と `.sha256` を取り出す。
3. ZIPをWindowsエクスプローラーで右クリック→「すべて展開」。フォルダを任意の承認済みローカル位置へ置く。中身を分離しない。**緑チェックの成功した最新版が存在しない場合は、まだ配布物が完成していません。** 下のビルドPC手順か管理者に準備を依頼。
4. SOLIDWORKSを起動、Codexを完全に閉じる。展開先で `START_SETUP.cmd` をダブルクリック。
5. `YES` → 接続確認 → 未設定テンプレートがあれば指定 → FFmpegは任意（空欄でスキップ） → 練習用の書込み許可に `YES`。設定済みSOLIDWORKSの既定テンプレートを自動取得します。テンプレートが見つからない場合、SOLIDWORKSオプションで空の既定部品テンプレートを設定するか .prtdot のパスを入力。
6. 「設定完了」が表示される。設定変更はユーザーのCODEX_HOME（既定 ~/.codex）内のconfig.tomlのsolidworksセクションのみ。既存設定のバックアップを作成。他の設定が変わる場合は中止。複雑な独自TOML形式で失敗する場合は[00](00_first_box_ja.md)の手動登録に従う。
7. Codexを起動し、展開したフォルダをローカルプロジェクトとして開く。チャットに「solidworks MCPのstatusを実行して。protocolとconnectedとallow_writeを教えて」と入力。
8. protocol=4、connected=true、allow_write=true を確認。「長方形の箱を作成して」と入力。承認表示が出たら出力先を確認し、練習用モデルであることを確認のうえ承認。work/demo/first_box.SLDPRTと体積180000 mm³を確認。
9. `CHECK_CONNECTION.cmd` は実CAD接続チェック。Codex自体の接続は手順7のチャットで確認。

### チェックサム確認（任意だが推奨）

PowerShellでダウンロードフォルダを開いて：
```powershell
Get-FileHash .\kosuke-solidworks-windows-x64.zip -Algorithm SHA256
Get-Content .\kosuke-solidworks-windows-x64.zip.sha256
```
表示される64文字のSHA256が一致するか確認。配布元と結果が不明なら実行しない。

### 更新
Codexを終了。新しい緑チェックの配布パッケージを展開し、古いフォルダを置き換えず別のフォルダでSTART_SETUP.cmdを実行。必要な練習用CADを独立コピーで新workに移す。既存の設定はバックアップされ、古いプロトコルは起動時に拒否されます。古いランタイムDLLと新しいEXEを混ぜない。

## 配布パッケージがまだない場合（ビルドPC）

会社PCではなく承認済みビルドPCで準備する。Windows x64、Python 3.14 最新パッチ（またはサポート中の3.13）、.NET 10 LTS SDK 最新パッチ、MSVC/C++ビルドツール、ネット接続可能な承認済み依存関係。

```powershell
git clone https://github.com/kosukechun/kosuke-SOLIDWORKS-codex.git
cd kosuke-SOLIDWORKS-codex
.\scripts\build-portable.ps1
```

dist/kosuke-solidworks-windows-x64.zip を会社の承認済み手段で持ち込み。C++ビルドツールがないビルドPCでは `-SkipNative` を指定するとC++ではなくPythonフォールバックですが、C#はself-containedで配布可能。Python/.NETを利用PCへインストールしない。配布ファイルの依存ライセンス・セキュリティはIT部門の確認を受ける。

GitHub ActionsではWindows実行環境でPythonテスト・C++拡張ビルド・.NET 10 self-contained publish・実行ファイルのprotocol ping・凍結済みMCP stdioと全ツール一覧・モックの幾何プレビュー・モック拒否を検証する。SOLIDWORKS/COMSOLライセンスはCIにないため実CAD・実解析は別途受入試験が必要。

## オプション：MP4とCOMSOL
FFmpegは承認済みffmpeg.exeを別途用意（ソフトのビルド不要）。COMSOL本体と対応ライセンスは別途必要。詳しくは[09](09_engineering_ja.md)。

## CLI
展開先で `swbridge.exe cli call status` のように実行できます。CLIはCodexのenvを自動取得しないので、PowerShellに SWBRIDGE_WORKSPACE, SWBRIDGE_CSHARP_WORKER, SWBRIDGE_ALLOW_WRITE 等を設定します。通常はCodexを使う場合不要。UIが止まった場合はSOLIDWORKSのエラー/ダイアログ、実行結果を確認してから再試行。
