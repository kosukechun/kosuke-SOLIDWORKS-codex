# 03. アーキテクチャ・解析連携・ロードマップ

> v0.5.0では実CADバックエンドとしてC#が標準。旧Python版は互換・比較用に残した。新構成の詳細は[06](06_hybrid_ja.md)。

## フォルダ構造

| パス | 役割 |
|---|---|
| swbridge/config.py | 環境・作業範囲・書込権限 |
| swbridge/geometry.py | 型付き形状仕様、単位、幾何入力検証 |
| swbridge/backend.py | CADBackend ProtocolとMock |
| swbridge/solidworks.py | 旧Python COM接続（互換用） |
| core/SolidWorksBridge | C#によるSTA COM操作・JSONプロトコル・Python.NET entry point |
| swbridge/csharp_backend.py | PythonからC#への連携（stdio/Python.NET） |
| native/kernel.cpp, bindings/kernel.pyx | C++数値処理、Cython接続 |
| swbridge/gui.py | ローカルGUI |
| swbridge/service.py | 共通の型付き操作・直列化、寸法掃引 |
| swbridge/server.py | MCP stdio、ツール公開 |
| swbridge/cli.py | ローカルCLI、JSON連続処理 |
| swbridge/analysis.py | パラメータ表、ケースマニフェスト、COMSOLバッチ |
| scripts/ | Windows導入・接続・MCP設定生成 |
| examples/ | JSONレシピ・VBAの見本 |
| tests/ | 層別テストと実際のMCPプロトコル試験 |

### 通信・状態管理

CodexがPythonを子プロセス起動し、MCPを標準入出力で通信。標準出力はMCPプロトコル専用で、診断は標準エラー出力に分離。HTTPサーバー、APIキー、追加のWebサーバーは使わない。

データの操作はService層で型検証し、操作をロックで直列化。標準C# workerは常駐し同じSTAで各要求を処理する。Python.NETの場合は専用STAスレッドを使う。各呼び出し時に起動済みSOLIDWORKSへ接続し、COMポインタを渡さない。旧Python COMも残す。MCPとCLIは別プロセスになり得るので、両方から同時に操作しない。COMSOLバッチは重い計算を伴うのでCLIから明示的に実行する方式にした。

## COMSOLへの連携

初版は実際のCAD→STEP→ケース台帳と、準備済みMPHをバッチ起動する機能を実装。COMSOLの物理・材料・境界条件・メッシュを自動計算で設定する機能や、温度・応力・電位等の定量結果を自動抽出する機能は未実装。

```mermaid
flowchart TD
    A[寸法・形状パラメータ] --> B[SOLIDWORKSモデル]
    B --> C[STEPエクスポート]
    B --> D[質量・体積CSV]
    C --> E[ケースJSON: ハッシュ・単位・条件]
    E --> F[COMSOLでSTEPを読み込み]
    F --> G[物理・材料・境界条件・メッシュを設定]
    G --> H[準備済みMPH]
    H --> I[ローカルcomsolbatch.exe]
    I --> J[計算後MPH・ログ]
    J --> K[結果取得・妥当性確認]
    K --> L[設計比較・最適化]
    L --> A
```

### STEPとケースマニフェスト

`export_model` でSTEP形式に出力。STEPはCAD形状の受け渡し用で、SOLIDWORKSの設計履歴・材料・解析設定・物理条件は原則として別途確認する。

`prepare_analysis_case` に以下を渡す:

```json
{
  "step_path":"demo/flange.step",
  "manifest_path":"demo/flange-case.json",
  "parameters":{"thickness":10,"outer_diameter":100},
  "parameter_units":{"thickness":"mm","outer_diameter":"mm"},
  "notes":"練習用形状。材料・固定・荷重・メッシュは解析時に設定する。"
}
```

ケースJSONはsolver_status=not_run、元STEPのSHA-256、単位、設計変数、確認項目を持ち、形状ファイルと解析条件の対応を追跡できる。JSONだけでSolverは動かない。

### COMSOLの準備

1. COMSOL Multiphysics Desktopと必要なモジュール・ライセンスがあるか確認。
2. Geometry→ImportでSTEPを読み込む（対応ライセンスが必要な場合がある）。
3. 形状単位とスケール、面・領域番号、必要な修復を確認する。
4. 伝熱・構造・電気など対象の物理を設定する。
5. 材料特性、境界条件、荷重、初期条件、メッシュ、スタディを設定。
6. 一度GUIで検証し、作業用workspaceへ `demo\prepared.mph` として保存する。
7. インストール済み `comsolbatch.exe` の絶対パスを確認。ライセンスやバージョンによって実行の可否が異なる。

### CLIバッチ実行

```powershell
$env:SWBRIDGE_WORKSPACE = (Resolve-Path .\work).Path
$env:SWBRIDGE_ALLOW_WRITE = "1"
$env:SWBRIDGE_COMSOL_EXE = "C:\Program Files\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolbatch.exe"

.\.venv\Scripts\python.exe -m swbridge.cli comsol-run demo/prepared.mph demo/solved.mph --study std1 --timeout 3600
```

上記パスは例。実際のインストール先を指定。std1は準備済みMPHのStudyタグ。モデルのタグ表示で確認し、特定Studyを指定しない場合は --study を省略する。

固定された引数でCOMSOL batchを起動する。shell=False、入力/出力はworkspace内、既存出力への上書き禁止。標準出力・エラーは `solved.mph.log` に保存。終了コードと出力存在を確認する。タイムアウトやエラー時には途中ファイルや子プロセスが残る場合があるため、プロセス・ライセンスを確認する。

終了コード0は解析の工学的な正しさを示さない。解の収束、メッシュ独立性、材料・条件、結果の単位を必ず確認。既存studyが適切に計算されているかGUIで検証する。

### 将来の高度な解析

- COMSOL Java APIを使って、準備したモデルにSTEPを再インポート、パラメータ更新、geometry.build、mesh、study.run、結果テーブル出力を行うAdapterを追加する。実際のメソッドや選択はバージョン・モデルごとに公式APIで確認する。
- COMSOL GUIのモデルをJavaファイルとして保存する機能を利用し、モデルに合ったAPIの呼び出しを確認する。
- 伝熱: 熱源、熱伝導率、温度境界、対流、放射などの条件を確定してから計算。
- 熱電連成: 電気・熱伝導、熱電物性、接触抵抗、電極条件をモデル化。解析結果で初めて性能比較を行う。
- 構造: 拘束・荷重・接触・材料特性・許容値を確定して評価。
- 解析用MCPツールを追加する際は長時間の計算をバックグラウンドjobとして管理し、状態取得・中止・ログ・結果取得を分離する。現段階のバッチCLIは同期処理。
- データ構造として設計ID、バージョン、形状ハッシュ、単位、解析ソフト版、物理条件、メッシュ、評価指標、エラー、収束ステータスを保持する。
- 最適化ではCADとソルバーの失敗ケースを排除し、目的関数（例: 質量、最高温度）と制約（例: 寸法、許容温度）を定義した上で、グリッド探索→必要に応じた実験計画法や最適化へ進む。

## SOLIDWORKS側の追加開発方法

1. 公式 API Help またはマクロ記録で必要なメソッドと引数、エラーコードを確認。
2. swbridge/backend.py の Protocol にメソッド追加。
3. 標準実CAD処理は core/SolidWorksBridge/Program.cs と swbridge/csharp_backend.py に追加。必要に応じて旧swbridge/solidworks.pyにも互換実装。
4. モックに実装または「未対応」の明示的エラーを追加。
5. swbridge/service.py で入力の型・単位、workspace、対象doc、権限、戻り値検証を実装。
6. TOOLSタプルに追加。MCPとCLIへ同時に反映される。
7. unittest、実機テスト、ツール一覧と手順を更新。任意コード実行をMCPへ公開しない。

### ロードマップ（初版への追加候補）

| 段階 | 機能 | 状態 |
|---|---|---|
| 1 | 接続、読み取り、形状生成、CLI | 初版実装・模擬検証 |
| 2 | テンプレートの寸法変更、構成切替、質量・STEP掃引 | 初版実装・実機未検証 |
| 3 | フィレット、面取り、パターン、回転、ロフト、スイープ、寸法拘束の追加 | 未実装 |
| 4 | アセンブリ作成・外部部品挿入・配置・抑制・保存（07）、合致・干渉・BOM・色・モーション（08）、図面・公差 | 07/08ソース実装済み・実機未検証。図面と公差は未実装 |
| 5 | SOLIDWORKS Simulation API・COMSOL batch | COMSOL prepared MPH runnerのみ初版実装 |
| 6 | COMSOL Java API・自動スタディ/結果抽出・設計最適化 | 未実装 |

### 参考資料

- MCP Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Codex MCP: https://developers.openai.com/codex/mcp
- SOLIDWORKS API Help: https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISldWorks.html
- SOLIDWORKS NewDocument: https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISldWorks~NewDocument.html
- SOLIDWORKS FeatureExtrusion2: https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFeatureManager~FeatureExtrusion2.html
- SOLIDWORKS SetSystemValue3: https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDimension~SetSystemValue3.html
- SOLIDWORKS SaveAs: https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~SaveAs.html
- COMSOL batch (6.4): https://doc.comsol.com/6.4/doc/com.comsol.help.comsol/comsol_installation.02.043.html
