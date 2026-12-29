# Kosuke SOLIDWORKS Codex Bridge

Windows PC上で Codex と SOLIDWORKS を接続する、ローカルMCPサーバー・CLI・Python自動化基盤です。将来のCOMSOL Multiphysics連携を考慮し、CAD操作と解析工程を分離しています。

**v0.5.0 ハイブリッド版・アセンブリ対応 / Windows実機未検証。** Python MCP・CLI・GUI、C# CADエンジン、C++/Cython数値処理を実装。LinuxでPythonテスト、模擬バックエンド、MCP stdio通信、C++単体テストを実施。この開発環境では.NET SDKがないためC#ビルド不可。Windows向けビルド・凍結MCP試験はActionsを参照。速度ベンチマーク、SOLIDWORKS実機、COMSOL実解析も未実施。企業の機密データ利用を想定した製品認証、安全監査や解析妥当性の保証はありません。

## 最短：会社PCに開発環境を入れない

**[手順だけのPDF](docs/quickstart_windows.pdf) ｜ [ビルド不要手順](docs/10_portable_ja.md) ｜ [Windows配布ビルド (Actions)](https://github.com/kosukechun/kosuke-SOLIDWORKS-codex/actions)**

Windows x64向け self-contained C# (.NET 10 LTS) とPython実行ファイル、C++拡張をパッケージ化するCIを追加。緑チェックの成功した最新ビルドからZIPを取得し、展開して START_SETUP.cmd を実行。会社PC側でPython・SDK・Visual Studio・Gitを入れずに使う構成です。CIが成功し配布物が存在することを確認してください。

## 初めて使う方へ

**[最初の1冊：Codexに「長方形の箱を作成して」とお願いするまで](docs/00_first_box_ja.md)**

会社PCの設定・PowerShellの開き方・GitHubからの取得・Codexのアカウントや利用量（トークン）の確認・MCPの登録・チャットの入力場所・SOLIDWORKSの部品テンプレート・実際の作成結果の確認まで、操作順に解説します。

準備が済んだら、会社PCのCodexのチャット欄に次のように入力します。

> 長方形の箱を作成して

初回の例は横100 mm × 縦60 mm × 高さ30 mmの中身が詰まった直方体です。実機の成功判定・確認方法は上記マニュアルを参照してください。

## できること

- 60種類のMCPツール：接続状態、ドキュメント情報、フィーチャー、寸法、コンフィギュレーション、アセンブリ部品情報、質量特性、寸法変更・再構築、新規モデル生成、STEP/STL/PDF出力、パラメータ掃引、解析ケース管理。
- 矩形・円形プロファイルの押し出し、複数貫通穴、円形フランジ。新規部品として作成する。
- 保存済みSLDPRT/SLDASMのファイル一覧、参照先確認、読み取り・編集可能オープン、同フォルダへの別名コピー（参照は共有）。
- 新規アセンブリ(.SLDASM)生成、外部部品/サブアセンブリ追加、自由な部品の配置変更、外部最上位部品の抑制・復帰、構成切替、再構築、明示保存。明示した基準面・軸・面への自動合致、静的干渉検査、離散経路衝突チェック、回転・参照差替、部品別外観、BOM CSV・ネイティブ部品表、実モーションスタディの作成・計算・AVI出力を追加。
- 既存のパラメトリック部品を利用する寸法掃引。ケース別質量・体積・任意のSTEP出力・CSV。保存せず元の寸法に戻す。
- 同じ機能をMCPなしで使用するローカルCLI、Tkinter GUI、JSONワークフロー、Python API。AIレスでの繰り返し実行が可能。
- SOLIDWORKSを起動せず動作を試せる模擬モード。
- COMSOL向けSTEP＋JSONケースマニフェスト、既存の準備済みMPHを実行するローカルバッチCLI。

## アセンブリ・既存ファイルを使う

**[07. 既存の部品・アセンブリの読み取り、編集、新規作成・追加](docs/07_assembly_ja.md)**

Codexへの依頼例（承認済みの作業コピーのみ）：

> 既存のunit.SLDASMの参照先と構成部品を読み取って。新しい板を作成して、unit.SLDASMに追加して。アセンブリはまだ保存しないで。

旧版から更新するときはソース取得後に `.\scripts\setup.ps1` と `.\scripts\build-hybrid.ps1` を再実行し、Codex再起動。新規アセンブリ作成には空の `.asmdot` テンプレートを設定します。手順は07参照。

## 高度なアセンブリ・モーションスタディ

**[08. 合致・干渉・回転・置換・色・BOM・動画保存：日本語の詳細マニュアル](docs/08_advanced_assembly_motion_ja.md)**

- 部品の面/軸を指定して合致。部品ごとに色・透明度を変える。
- SOLIDWORKSの干渉検出を実行。離散経路チェックは連続衝突や拘束運動の保証ではない。
- BOMを部品ファイル・構成別に集計してCSVを保存。標準のBOM表も挿入可能。
- アセンブリ画面下部の実際のモーションスタディを列挙・作成（ビュー回転、既存分解表示、解除）・計算・AVI保存。モーター・接触・力等は既存スタディで手動設定し利用する。MP4変換と結果CSV/グラフは09参照。物理結果の保証は対象外。
- 追加機能はC# protocol 4のみ。模擬では成功を返さない。実機受入試験は未実施。

## 高度な設計と解析連携（v0.5）
**[09. 材料・フィレット・面取り・ロフト・スイープ・設計探索・COMSOL・Motion結果・MP4・形状比較](docs/09_engineering_ja.md)**

実CADの物理材料、指定エッジ/既存スケッチのフィーチャー、寸法グリッド探索、形状指標比較、COMSOL Javaセットアップ生成、Motion Analysisの既存プロットCSV、SVG、ローカルFFmpeg MP4を追加。熱構造連成の自動解析や幾何Boolean差分を保証する機能ではありません。

## 仕組み

```mermaid
flowchart TD
    A[Codex チャット] -->|stdio / MCP| B[MCP server]
    C[PowerShell / Python / JSON workflow] --> D[Local CLI]
    B --> E[共通操作層 Service]
    D --> E
    E -->|persistent stdio or Python.NET| F[C# COM engine / STA]
    E --> N[Cython / C++ geometry kernel]
    E --> G[Mock adapter]
    E --> P[Optional legacy Python COM]
    F --> H[SOLIDWORKS desktop]
    P --> H
    H --> I[STEP / mass properties]
    I --> J[Case manifest / CSV]
    J --> K[COMSOL prepared MPH]
    D --> L[COMSOL batch runner]
    L --> K
```

**CAD操作・ファイル保存・CLIは会社PC内で実行されます。Codexの推論やツール結果の取り扱いは利用中のサービスの設定に依存し、通常はクラウド通信を伴います。** 公開GitHubに社内のCAD、解析モデル、社内パス、データ、ログ、設定をpushしないでください。会社で承認されたパッケージ・利用形態・データだけを使用してください。MCPはネットワークポートを開きません。

## 初回セットアップの流れ

| 順番 | 操作するアプリ | すること |
|---|---|---|
| 1 | Codex / ChatGPT | 承認済みアカウント・利用枠の確認 |
| 2 | PowerShell | 必要なプログラムを確認・GitHubから取得・ビルド |
| 3 | SOLIDWORKS / PowerShell | SOLIDWORKSを起動し、Windows内部の接続確認 |
| 4 | PowerShell / メモ帳 | MCP設定を生成・Codexの設定ファイルへ保存 |
| 5 | Codex | 取得したPC内フォルダをプロジェクトに選び、接続を確認 |
| 6 | SOLIDWORKS / メモ帳 | 空の部品テンプレートを用意し、練習用の書き込みを許可 |
| 7 | Codex / SOLIDWORKS | 日本語で依頼し、実際のモデルと保存ファイルを確認 |

すべての具体的なコマンド、押すボタン、成功表示、エラー時の対処は[初回マニュアル](docs/00_first_box_ja.md)に記載しています。最初の導入はこの1ページを上から読み進めてください。

## ドキュメント（日本語）

| ファイル | 内容 |
|---|---|
| **[00_初めての箱を作る（最初に読む）](docs/00_first_box_ja.md)** | Windows初回導入から日本語で作成・確認。ログイン、トークン、料金、MCPの入力場所も解説 |
| [01_導入・接続手順](docs/01_setup_ja.md) | 会社PCへの導入、オフライン依存導入、Codex設定、モック・実機接続 |
| [02_操作マニュアル](docs/02_usage_ja.md) | 全ツール一覧、チャット指示、CLI、パラメータ掃引、ワークフロー |
| [03_設計・解析拡張](docs/03_architecture_comsol_ja.md) | 内部構造、COMSOL連携、拡張手順、ロードマップ |
| [04_検証・トラブルシュート](docs/04_validation_ja.md) | テスト、実機確認チェックリスト、注意事項、エラー対処 |
| [05_GitHubへの初回push](docs/05_github_push_ja.md) | 手動で公開する場合の初回push手順 |
| [06_ハイブリッド版の構築](docs/06_hybrid_ja.md) | C#・Cython/C++ビルド、Python.NET、配布、GUI、既存版からの移行 |
| **[07_アセンブリ・既存ファイル操作](docs/07_assembly_ja.md)** | 既存モデルの読み取り、別名コピー、アセンブリ新規作成、部品追加・移動・抑制・保存 |
| **[08_高度なアセンブリ・モーション](docs/08_advanced_assembly_motion_ja.md)** | 合致・干渉・衝突・部品回転/置換・色・BOM・モーションスタディ動画保存 |
| [09_高度な設計・解析連携](docs/09_engineering_ja.md) | 材料、フィーチャー、COMSOL、設計探索、Motion結果とMP4、比較 |
| [10_ビルド不要](docs/10_portable_ja.md) | Windows向け配布パッケージと更新 |

## ハイブリッド版の選択
- 標準: Python → 常駐C# worker（ローカルstdio JSON）→ Windows COM。C#はSTAでCAD操作し、プロセス起動を毎回繰り返さない。
- オプション: Python.NET → C# DLLのBridgeSession → 専用STAスレッド。C#を同じPythonプロセス内で使用できる。
- Python → Cython → C++: 形状・穴検証、体積、ボルト穴位置計算。拡張が無ければ既定ではPythonへフォールバック。強制使用は `-RequireNative`。
- 比較用に旧pywin32版を維持: `-LegacyPython`。実行速度の比較は未実施。
- GUIは `.\.venv\Scripts\python.exe -m swbridge.gui`。GUIとCLIは現在のPowerShell環境変数で動作し、Codex TOMLのenvは自動的に引き継がない。
詳細は[06](docs/06_hybrid_ja.md)を必ず参照。

## ローカルテスト

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:SWBRIDGE_BACKEND = "mock"
$env:SWBRIDGE_ALLOW_WRITE = "1"
.\.venv\Scripts\python.exe -m swbridge.cli workflow examples/mock_workflow.json
```

モックの計算は幾何形状の解析式に限られ、実際のCADファイルや解析結果を生成しません。

## 実装範囲と制約

現バージョンでは、複雑なフィーチャーの追加（ガイド曲線・薄肉・スケッチ拘束等）、図面の新規作成、SOLIDWORKS Simulationのソルバー操作、COMSOLの任意物理設定・自動メッシュ・結果の自動取得は未実装です。既存部品の寸法とコンフィギュレーション、エクスポート、ワークフローを使った設計探索を優先しています。生成形状のスケッチは寸法拘束で完全定義される保証はありません。高度な設計は既存の適切にパラメータ化したテンプレート部品で進めてください。アセンブリの新規挿入は座標配置であり、合致・干渉・完全拘束を保証しません。既存アセンブリの独立コピーにはPack and Goを使用してください。

MCPサーバーには任意コード・任意マクロ実行インターフェースを公開していません。追加の自動化は明示的な型付きツールやCLIとして実装できます。付属のVBA例は手動利用向けです。

ソルバーのライセンスは別途必要です。APIはバージョン依存のため、会社PCのSOLIDWORKS/COMSOLのバージョンを確認してください。
