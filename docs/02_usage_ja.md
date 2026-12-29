# 02. 操作マニュアル

> **まだ接続していない方は [00 初回チュートリアル](00_first_box_ja.md) から。** インストール、ログイン、トークン、Codexでどこに入力するか、初回の3Dモデルの作成まで説明しています。

> v0.5.0: 標準のC# workerに既存ファイル確認・アセンブリ作成編集を追加。[07 アセンブリ操作](07_assembly_ja.md)に初回手順とチャット例があります。Python.NET方式とC++ Cython拡張の設定、Python GUIの起動は[06](06_hybrid_ja.md)を参照。

## 基本ルール

- status → active_document → 必要な読み取り → 変更する場合は事前に対象・寸法・単位を確認 → 再構築・検証 → 保存や出力は明示的に。
- `expected_document` にworkspaceからの相対ファイル名（例 `demo/plate.SLDPRT`）またはworkspace内の絶対パスを指定。アクティブファイルが一致しない場合はエラー。
- 寸法値は作成用がmm、既存の寸法取得はSI（長さm、角度rad）。set_dimension / sweep_dimensionは mm / deg / si を明示。角度/長さを間違えない。
- 模擬モードでは実ファイルの読み書き・出力不可。実CADの結果を意味しない。
- 実作業中に別の部品やコンフィギュレーションに切り替えない。同じSOLIDWORKSを複数Codexプロセスで同時に操作しない。
- ファイル作成は原則上書き禁止。save_partとsave_assemblyだけ対象の既存作業コピーを明示保存。書き込みモードは各チャットで保存の意図を確認して使う。ツール説明上の確認要求であり、人間承認の強制は別途Codexの承認設定で行う。

## 全MCPツール一覧（60個）

v0.5の追加16ツールは[09](09_engineering_ja.md)参照。

v0.4で追加した16ツールはすべて expected_document と expected_configuration が必要です。詳細は[08 高度なアセンブリ・モーション](08_advanced_assembly_motion_ja.md)。

| ツール | 主な引数 | 内容 | 書込モード |
|---|---|---|---|
| status | なし | COMバージョン/モック/設定 | 不要 |
| active_document | なし | アクティブモデルの識別 | 不要 |
| open_document | path, read_only=true | ワークスペース内のモデルを開く。C#は参照確認・アクティブ状態確認。 | 編集可の場合のみ |
| list_features | expected_document, limit=200 | 上位フィーチャー名・種類 | 不要 |
| list_dimensions | expected_document, limit=200 | 表示寸法の名前とSI値（取得可能なもの） | 不要 |
| get_dimension | expected_document, name | 指定寸法のSI値 | 不要 |
| list_configurations | expected_document | 構成名・現在構成 | 不要 |
| switch_configuration | expected_document, name | 部品・アセンブリの既存構成へ変更・再構築 | 必要 |
| list_components | expected_document, limit=200, offset=0, top_level_only=false | アセンブリ構成部品・参照・位置・状態（詳細はC#版） | 不要 |
| mass_properties | expected_document | 質量kg、体積m³、面積m²、重心m | 不要 |
| preview_profile | profile | 寸法、貫通穴の検証と形状体積（解析式） | 不要 |
| create_profile | output, profile | 新規押し出し部品、穴、SLDPRT保存 | 必要 |
| create_flange | output, outer_mm, bore_mm, depth_mm, bolt_circle_mm, bolt_diameter_mm, bolt_count | 円形穴付きフランジ | 必要 |
| set_dimension | expected_document, name, value, unit | 現在構成の寸法変更、再構築 | 必要 |
| rebuild | expected_document | 現在の部品またはアセンブリの再構築 | 必要 |
| save_part | expected_document | 現在の部品ファイルを上書き保存 | 必要 |
| export_model | expected_document, output | STEP/STL、図面のPDF出力 | 必要 |
| sweep_dimension | expected_document, name, values, unit, report_csv, step_prefix | 寸法1個を最大50点探索、CSVと任意のSTEP | 必要 |
| plan_grid | parameters, max_cases=100 | 多変数の直積計画（最大1000点、既定100） | 不要 |
| prepare_analysis_case | step_path, manifest_path, parameters, parameter_units, notes | STEPのハッシュ付き解析ケースJSON | 必要 |
| list_cad_files | folder=".", limit=100, recursive=false | 作業範囲内のCADファイル一覧 | 不要 |
| document_dependencies | path | 保存済み参照ファイルと不足・範囲外参照 | 不要 |
| copy_document | source, output | 同フォルダの別名コピー（参照先は共有） | 必要 |
| create_assembly | output | 空の新規アセンブリを作成・保存 | 必要 |
| add_components | expected_document, expected_configuration, components | 外部部品・サブアセンブリを座標指定で追加、保存しない | 必要 |
| move_component | expected_document, expected_configuration, component_name, x_mm, y_mm, z_mm | 自由な最上位部品の絶対位置変更、保存しない | 必要 |
| set_component_suppressed | expected_document, expected_configuration, component_name, suppressed | 外部最上位部品の抑制・復帰、保存しない | 必要 |
| save_assembly | expected_document, expected_configuration | アセンブリ本体の明示保存 | 必要 |
| list_mate_references | component_name, include_faces | 基準面・軸・面ID一覧 | 不要 |
| list_mates | expected_document, expected_configuration | MateGroupの合致フィーチャー名 | 不要 |
| add_mate | first, second, mate_type, alignment, distance_mm, angle_deg | 明示した部品間の合致 | 必要 |
| rotate_component | component_name, axis, angle_deg | 自由な部品の回転 | 必要 |
| replace_component | component_name, replacement_path, replacement_configuration, reattach_mates | 1部品の参照差替 | 必要 |
| check_interference | include_touching | 現在配置の干渉検査・体積mm³ | 不要 |
| check_collision_path | component_name, x_mm, y_mm, z_mm, samples | 離散的な仮想移動経路の衝突検査 | 不要 |
| get_component_color | component_name | インスタンス外観取得 | 不要 |
| set_component_color | component_name, color, transparency | インスタンスRGB・透明度 | 必要 |
| get_bom | scope | 部品数集計 | 不要 |
| export_bom_csv | output, scope | 新規BOM CSV保存 | 必要 |
| insert_bom_table | bom_template, scope, x_mm, y_mm | SOLIDWORKS標準のBOM表挿入 | 必要 |
| list_motion_studies | expected_document, expected_configuration | モーションスタディ名・種類 | 不要 |
| create_motion_animation | study_name, animation, duration_sec, axis, rotations, direction | 新規モーションスタディ・回転/分解/解除 | 必要 |
| calculate_motion_study | study_name | 既存モーションスタディ計算 | 必要 |
| export_motion_video | study_name, output, fps | 既存モーションスタディのAVI保存 | 必要 |
| list_materials | database | 承認済み材料DBの名称・RAW値 | 不要 |
| get_part_material / set_part_material | expected_document, expected_configuration, database, material | 部品構成の物理材料 | 設定時必要 |
| list_part_edges | selected_only, limit | エッジID取得 | 不要 |
| add_fillet / add_chamfer | edge_ids, radius_mm / distance_mm | フィレット・面取り | 必要 |
| add_loft / add_sweep | profiles / profile, sweep_path, merge | 既存スケッチでソリッド生成 | 必要 |
| shape_snapshot / compare_shapes | output / before, after | 形状指標のJSON、差分 | 出力時必要 |
| optimize_dimensions | variables, objective, report_csv, volume_min_m3, volume_max_m3 | 寸法グリッド・復元 | 必要 |
| prepare_comsol_handoff | step_path, case_folder, materials, boundaries, mapping_confirmed | Java/JSON引き渡し | 必要 |
| list_motion_plots / export_motion_plot | study_name, plot_name, output | 解析済みプロット、CSV | 出力時必要 |
| plot_motion_csv | source, output, skip_rows, x_column, y_column, x_label, y_label | SVGグラフ | 必要 |
| convert_motion_mp4 | source, output | FFmpegでAVI→MP4 | 必要 |

### 読み取り

> statusからSOLIDWORKSに接続できたか確認。今開いているwork内の練習用部品の名前、フィーチャー、コンフィギュレーション、寸法、質量と体積を教えて。値をmm、kgで分かりやすく表示して。部品は変更・保存しないで。

寸法の正確な名前はSOLIDWORKSで確認する。例: `D1@Sketch1`。取得されたFullNameにドキュメント名が付く場合がある。Parameterで見つからない場合は部品の画面に表示される正確な寸法名でget_dimensionを試す。表示寸法一覧はすべてを網羅する保証はない。

### 初回の練習：長方形の箱

Codexのチャット入力欄にそのまま送信します（PowerShellではありません）。

> 長方形の箱を作成して

初回は100 × 60 × 30 mmの中身が詰まった直方体をwork内のdemo/first_box.SLDPRTとして作る想定です。確認を求められたら寸法と新規保存の許可を返信してください。書き込み許可、空の部品テンプレートが必要です。詳細と実機成功の判定は[00のステップ8〜11](00_first_box_ja.md#8-空の部品テンプレートを作る箱を新規作成するため)。

### アセンブリ・既存ファイルの操作

> practice/unit.SLDASMの参照先と構成部品を調べて。外部参照がない承認済みコピーであれば、practice/extra.SLDPRTに新しい部品を生成して保存し、unit.SLDASMを編集可能に開き直して、部品を追加して。保存はまだしないで。

実際には現在の構成名、参照先、開いているファイル、挿入位置を確認します。アセンブリの追加・移動・抑制・保存はC#版のみ。手順、テンプレート設定、Pack and Go、失敗時の確認は[07](07_assembly_ja.md)参照。

### 新規プレート

> 100mm×60mm、厚さ5mmの板を新規作成したい。中心を原点に、(±40mm, ±20mm)へ直径6mmの貫通穴を4個配置。preview_profileで検証後 demo/plate.SLDPRT に新規作成。質量特性と体積を確認して、demo/plate.stepへ出力して。

外形は中心矩形または円、穴は円形貫通穴のみ。穴の接触や重なり、外にはみ出す配置は入力検証で拒否。新規モデル作成後に実測体積と解析式を比較する。材料はテンプレート依存、穴の個別機能履歴や完全拘束を保証しない。新規部品の向きは最初の基準平面（一般的に正面）に基づく。

### フランジ

> 外径100mm、内径40mm、厚さ10mm、PCD75mm、直径8mmのボルト穴6個のフランジをdemo/flange.SLDPRT に新規作成。STEPも出力して。

作成結果例の幾何体積は約62,958 mm³。実機にて体積を照合。材料密度が設定されていなければ質量を設計値として使用しない。

### 既存の高度なパラメトリック設計

SOLIDWORKSで以下を手動で準備してからMCPを使う。

1. スケッチ、拘束、フィレット、ロフト、リブ、穴ウィザード等を使用したテンプレート部品を作る。
2. 探索対象の寸法名をわかりやすくする。例 `Length@BaseSketch`。駆動寸法であること、意図したコンフィギュレーションであることを確認。
3. 独立コピーをworkspace内に保存し開く。編集を許可したモードにする。
4. チャット例:

> practice.SLDPRT のコンフィギュレーション一覧と現在の構成を取得して。Length@BaseSketch の現在値を確認。長さ50mmに変更して現在構成を再構築し、体積を比較して。保存はまだ行わないで。

既存構成に切り替える場合はswitch_configuration。寸法変更が失敗すると元の寸法への復元を試みるが、復元不能時や追加の依存寸法が変わる場合があるため、CAD上で確認する。保存する場合のみ save_part を別途指示する。

### 寸法掃引（設計探索）

操作前に基準モデルをコピーして保存。単一の駆動寸法を変更する。コードは成功ケースの実測質量・体積と任意のSTEPをケース番号別に出力し、最後に基準寸法に戻す。モデルを保存しない。寸法以外の依存状態やdirtyフラグ、選択状態を完全に復帰させる保証はない。失敗時は処理を中止し、完了分CSVやSTEPが残る。復元失敗時は保存せず実機確認する。

> practice.SLDPRT の正しい寸法名を確認し、その駆動長さを20, 25, 30, 35, 40mmで掃引して。各質量・体積を results/sweep01.csv に、STEPを results/case01_001.step から連番で出力して。標準寸法に戻して、パーツは保存しないで。

step_prefix は `results/case01` と設定すると連番 .step になる。多数ケースは約定のMCPタイムアウトを超えうるため、CLIで実行・監視する方が確実。COMメソッドがダイアログ等でブロックすると、MCP timeoutは呼び出し停止を保証しない。

### 多変数グリッド計画

`plan_grid` に `{"length_mm":[30,40,50],"height_mm":[10,20]}` を渡すと6ケースを返す。計画のみでモデル変更や解析は実行しない。多変数を実行する場合、個別ケースごとに寸法変更、再構築、出力、基準復元を設計したJSONワークフローを用意して確認する。初版の専用掃引は単一寸法。

## MCPなしで使用する（CLI）

Codexを起動しなくても同じ操作層で自動化できる。Windows PowerShellでリポジトリルートへ移動して実行。

```powershell
$env:SWBRIDGE_WORKSPACE = (Resolve-Path .\work).Path
$env:SWBRIDGE_BACKEND = "solidworks"
$env:SWBRIDGE_ALLOW_WRITE = "0"
$env:PYTHONUTF8 = "1"

.\.venv\Scripts\python.exe -m swbridge.cli call status
.\.venv\Scripts\python.exe -m swbridge.cli call active_document
```

入力JSONはPowerShell 5.1の引用符問題を避けるためファイル指定が確実。例:

```powershell
@'
{"expected_document":"practice.SLDPRT","limit":100}
'@ | Set-Content -Encoding UTF8 .\work\query.json
.\.venv\Scripts\python.exe -m swbridge.cli call list_features --file .\work\query.json
```

新規作成の許可・テンプレートを設定:

```powershell
$env:SWBRIDGE_ALLOW_WRITE = "1"
$env:SWBRIDGE_PART_TEMPLATE = "C:\PATH\TO\Part.prtdot"

.\.venv\Scripts\python.exe -m swbridge.cli call create_profile --file examples/plate.json
.\.venv\Scripts\python.exe -m swbridge.cli call create_flange --file examples/flange.json
```

出力パスはworkspaceからの相対パス。ファイルがある場合は新しい出力名を指定する。

### JSONワークフロー

`examples/cad_workflow.json` は接続 → フランジ新規作成 → 質量取得 → STEP出力 → 解析マニフェスト生成の順。既に同名の出力がある場合はファイル名を変更したコピーで実行。

```powershell
.\.venv\Scripts\python.exe -m swbridge.cli workflow examples/cad_workflow.json
```

処理は順番に実行し、失敗した箇所で停止。トランザクションではない（完了済みのファイルやモデル変更は自動で消えない）。任意のPython実行やシェルコマンドはワークフロー仕様にない。

### 模擬モード（CAD不要）

```powershell
$env:SWBRIDGE_BACKEND = "mock"
$env:SWBRIDGE_ALLOW_WRITE = "1"
.\.venv\Scripts\python.exe -m swbridge.cli workflow examples/mock_workflow.json
```

このモードは解析式の体積のみで、質量は不明（null）、実CADファイルは作らない。次回実行で状態は初期化される。終了後は `SWBRIDGE_BACKEND=solidworks` へ変更し、不要な書込設定は0に戻す。

### Pythonから直接呼び出す

リポジトリルートの仮想環境から:

```python
from swbridge.config import Settings
from swbridge.service import Service

svc = Service(Settings.from_env())
print(svc.status())
print(svc.active_document())
```

API名はMCP名と一致。データはdictで戻るので、社内で承認されたCSV/Excel出力や独自の最適化・比較アルゴリズムに利用できる。

### VBAマクロ併用（Python不要）

SOLIDWORKSのツール→マクロ→新規作成でVBAマクロを作成し、付属の `examples/inspect.vba` を貼り付けて実行。VBA編集・マクロ実行が承認されている場合のみ。これは開いている部品名の確認例で、MCPとは独立。実際の操作をマクロ記録し、APIの呼び出しを見ながら拡張することもできる。
