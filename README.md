# Kosuke SOLIDWORKS Codex Bridge

Windows PC上で Codex と SOLIDWORKS を接続する、ローカルMCPサーバー・CLI・Python自動化基盤です。将来のCOMSOL Multiphysics連携を考慮し、CAD操作と解析工程を分離しています。

**v0.2.0 ハイブリッド版 / Windows実機未検証。** Python MCP・CLI・GUI、C# CADエンジン、C++/Cython数値処理を実装。LinuxでPythonテスト、模擬バックエンド、MCP stdio通信、C++単体テストを実施。開発環境に.NET SDK・Cythonがないため、C#バイナリとCython拡張は未ビルド。速度ベンチマーク、SOLIDWORKS実機、COMSOL実解析も未実施。企業の機密データ利用を想定した製品認証、安全監査や解析妥当性の保証はありません。

## できること

- 20種類のMCPツール：接続状態、ドキュメント情報、フィーチャー、寸法、コンフィギュレーション、アセンブリ部品情報、質量特性、寸法変更・再構築、新規モデル生成、STEP/STL/PDF出力、パラメータ掃引、解析ケース管理。
- 矩形・円形プロファイルの押し出し、複数貫通穴、円形フランジ。新規部品として作成する。
- 既存のパラメトリック部品を利用する寸法掃引。ケース別質量・体積・任意のSTEP出力・CSV。保存せず元の寸法に戻す。
- 同じ機能をMCPなしで使用するローカルCLI、Tkinter GUI、JSONワークフロー、Python API。AIレスでの繰り返し実行が可能。
- SOLIDWORKSを起動せず動作を試せる模擬モード。
- COMSOL向けSTEP＋JSONケースマニフェスト、既存の準備済みMPHを実行するローカルバッチCLI。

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

## すぐ始める（Windows PowerShell）

1. 承認された方法でGit、64-bit Python 3.11〜3.14（3.12推奨）、SOLIDWORKS、Codexを用意。ビルドPCには.NET 8 SDK、Cython・MSVC C++ Build Tools（詳細は06）を用意。会社PCには承認済みビルド成果物を配置する方式でも可。
2. PowerShellを開き、次を実行する。

```powershell
git clone https://github.com/kosukechun/kosuke-SOLIDWORKS-codex.git
Set-Location kosuke-SOLIDWORKS-codex
.\scripts\setup.ps1
.\scripts\build-hybrid.ps1
```

3. SOLIDWORKSを起動。接続チェック（Windows PowerShell 5.1）。

```powershell
.\scripts\test-connection.ps1
```

4. MCP設定を生成。最初は読み取り専用。表示されたTOMLをCodexの `%USERPROFILE%\.codex\config.toml` に追加（同名の設定がある場合は置き換え、重複させない）。

```powershell
.\scripts\mcp-config.ps1 -RequireNative
notepad "$env:USERPROFILE\.codex\config.toml"
```

5. Codexを再起動し、Windowsローカルプロジェクトで `/mcp` を確認。Codexに「solidworks MCPのstatusを実行し、接続状況を教えて。CADファイルは変更しないで」と依頼する。
6. 練習用の独立した部品コピーを `work` 内に保存して開き、active_document → list_features → mass_properties を試す。
7. 書き込みは承認済みのコピーでのみ有効化する。テンプレート指定や詳しい説明は以下。

## ドキュメント（日本語）

| ファイル | 内容 |
|---|---|
| [01_導入・接続手順](docs/01_setup_ja.md) | 会社PCへの導入、オフライン依存導入、Codex設定、モック・実機接続 |
| [02_操作マニュアル](docs/02_usage_ja.md) | 全ツール一覧、チャット指示、CLI、パラメータ掃引、ワークフロー |
| [03_設計・解析拡張](docs/03_architecture_comsol_ja.md) | 内部構造、COMSOL連携、拡張手順、ロードマップ |
| [04_検証・トラブルシュート](docs/04_validation_ja.md) | テスト、実機確認チェックリスト、注意事項、エラー対処 |
| [05_GitHubへの初回push](docs/05_github_push_ja.md) | 手動で公開する場合の初回push手順 |
| [06_ハイブリッド版の構築](docs/06_hybrid_ja.md) | C#・Cython/C++ビルド、Python.NET、配布、GUI、既存版からの移行 |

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

初版では、複雑なフィーチャーの追加（フィレット、ロフト、スイープ、拘束、合致等）、材料の変更、図面の新規作成、SOLIDWORKS Simulationのソルバー操作、COMSOLの物理設定・自動メッシュ・結果の自動取得は未実装です。既存部品の寸法とコンフィギュレーション、エクスポート、ワークフローを使った設計探索を優先しています。生成形状のスケッチは寸法拘束で完全定義される保証はありません。高度な設計は既存の適切にパラメータ化したテンプレート部品で進めてください。

MCPサーバーには任意コード・任意マクロ実行インターフェースを公開していません。追加の自動化は明示的な型付きツールやCLIとして実装できます。付属のVBA例は手動利用向けです。

ソルバーのライセンスは別途必要です。APIはバージョン依存のため、会社PCのSOLIDWORKS/COMSOLのバージョンを確認してください。
