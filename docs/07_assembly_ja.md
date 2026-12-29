# 07. 既存の部品・アセンブリを読み取る、編集する、新しい部品を追加する

**v0.3.0で基本アセンブリ操作を追加し、v0.5.0で高度なアセンブリ・モーション操作を追加しました。**

最新追加機能は[08 高度なアセンブリ・モーション](08_advanced_assembly_motion_ja.md)へ。

会社PCでCodexに日本語でお願いし、SOLIDWORKS上で既存モデルを調べたり、新しい部品を作って組み立てたりするためのマニュアルです。初めて使う場合は、まず[00 初回セットアップ](00_first_box_ja.md)を完了してください。

> このリリースはソース配布です。Python、模擬MCP、IPCのテストを実施しましたが、Windows上のC#ビルド、実際のSOLIDWORKSによるアセンブリ生成・編集は未検証です。成功例は期待する動作であって実機の測定結果ではありません。

## 1. どこまでできる？

| 操作 | 部品（.SLDPRT） | アセンブリ（.SLDASM） |
|---|---|---|
| PCの作業フォルダからファイル名を一覧取得 | 対応 | 対応 |
| 保存済みファイルをSOLIDWORKSで開く | 対応 | 対応 |
| 参照ファイル・不足ファイルの確認 | 対応 | 対応 |
| フィーチャー・取得可能な寸法・構成・質量特性の取得 | 対応 | 対応（構成・解決状態に依存） |
| 構成部品、参照先、構成名、位置・固定・抑制状態の読み取り | — | 対応（取得できない情報はnull） |
| 新規作成 | 矩形・円形の押し出し、貫通穴 | 空の組立ファイルの作成 |
| 既存ファイルの別名コピー | 対応 | 対応（同じ参照ファイルを使う浅いコピー） |
| 既存部品の駆動寸法の編集 | 対応 | 部品を単独で開いて編集・保存し、組立を再構築 |
| 既存ファイルへの部品・サブアセンブリの追加 | — | 対応、最大50個/呼出し |
| 部品の位置変更 | — | 固定・合致されていない解決済みの最上位部品 |
| 部品の抑制・復帰 | — | 外部ファイルを参照する最上位の部品のみ |
| 構成の切替・再構築・明示保存 | 対応 | 対応 |
| STEP/STL出力 | 対応 | 対応 |
| 指定面・軸への合致、干渉検査、部品置換・回転 | C#版で対応（08参照） | 完全拘束や連続衝突の保証なし |

新規追加には実ファイルのパスと、アセンブリ原点からのX・Y・Z位置（mm）を使います。挿入と同時に合致は作成しません。別途08のadd_mateを使用します。既存の合致・拘束があるアセンブリの読み取りは可能ですが、配置変更は自由に動かせる部品に制限します。

## 2. 既に使っている場合：v0.5.0に更新する

**操作する場所は会社PCのWindows PowerShellです。** Codexを終了し、SOLIDWORKSで編集中のファイルがあれば状態を確認して閉じます。承認された作業フォルダ（前回GitHubから取得した場所）に移動します。

例としてユーザーフォルダにcloneした場合：

```powershell
Set-Location "$env:USERPROFILE\kosuke-SOLIDWORKS-codex"
git status
git pull
.\scripts\setup.ps1
.\scripts\build-hybrid.ps1
```

ローカルのコードを自分で編集していた場合は競合に注意し、無理に上書きしないでください。ビルド済みファイルを配布する運用なら、承認済みの新しいC#出力と対応するPython環境に更新します。旧バージョンのC# exeだけ残すと、新しいツールを実行できません。

SOLIDWORKSを起動後、Codexで同じプロジェクトを開き、This computer / Localを選択。通常のメッセージ欄に次を送ります。

> solidworks MCPのstatusを実行して。C#のprotocol、backend、書き込み許可、アセンブリテンプレート設定を確認して。

C#版は `protocol: 4`、`backend: solidworks`、`cad_engine: csharp` を確認。テンプレート設定前は `assembly_template_configured: false` で問題ありません。読み取り・既存アセンブリの編集だけならアセンブリテンプレートは不要です。新規アセンブリを作るときに必要です。

新規ツールが出ないときはCodexを完全に終了して再起動し、入力欄で `/mcp` を確認します（PowerShellではありません）。既存登録を使うため、APIキーやMCP認証トークンを追加発行する必要はありません。

## 3. 既存モデルの準備：元データを守る

### 部品ファイル1個の場合

承認された外部参照のない練習用部品をエクスプローラーでコピーし、プロジェクトの `work\practice\` のようなフォルダに入れます。元ファイルは操作対象にしません。

### アセンブリの場合

アセンブリファイルは部品・サブアセンブリを参照するため、**.SLDASMだけをコピーしても独立した設計コピーにはなりません。** 元部品を参照したままの場合があります。

1. SOLIDWORKSで承認された練習用アセンブリを開く。
2. ファイル → **Pack and Go（パック アンド ゴー）** を開く。
3. 参照される部品・サブアセンブリなどの一覧を確認する。コピー対象と保存先を確認する。
4. フォルダ保存を選び、プロジェクトの `work\practice\` などの専用フォルダを指定する。既存の同名ファイルがないことを確認する。
5. 保存し、元の設計を閉じる。コピー先のアセンブリ・参照先を確認する。PDM管理下では会社の正式なコピー手順に従う。

[Pack and Goの公式説明](https://help.solidworks.com/2025/english/SolidWorks/Sldworks/c_pack_and_go.htm)。

MCPは作業範囲外の参照や不足ファイルを検出したら作業を中断する設計です。ただしSOLIDWORKS自身が参照検索・再構築・アドイン動作を行うので、OSレベルの完全な隔離を保証するものではありません。外部参照・仮想部品・PDM・未解決参照が残る場合はSOLIDWORKS上で確認してください。読み取りでも未承認の社内データをAIに渡さないでください。

## 4. Codexで既存モデルを読み取る（まず読み取り専用）

**Codexのメッセージ入力欄（PowerShellではない）に送信します。**

最初にファイル一覧を取得：

> workのpracticeフォルダにあるSOLIDWORKSの部品ファイルとアセンブリファイルを、サブフォルダも含めて一覧表示して。まだファイルは開かず、編集しないで。

Codexは `list_cad_files` を使います。例えば `practice/unit.SLDASM` や `practice/base.SLDPRT` のように表示されます。ここに書いた名前は例です。実際の一覧から対象を選びます。

次に、アセンブリを調べる：

> practice/unit.SLDASM の参照先を確認して。全て作業フォルダ内で不足がないと確認できた場合だけ、読み取り専用で開いて。構成名、構成部品の一覧、どの部品ファイルを参照しているか、位置、固定・抑制状態、質量と体積を教えて。変更・保存はしないで。

Codexが使用するツールと順番：

1. `document_dependencies`：保存済みファイルが参照しているファイルを確認。all_reported_local=true は報告された参照先が全て存在し作業範囲内であるという意味（完全な独立性の保証ではない）。missing / outside_or_linked / unresolved の場合は停止。
2. `open_document`：実ファイルを開く。read_only=true。結果のactual_read_onlyとactiveを確認。既に開いていた場合は読み取り状態を変更できないことがある。
3. `active_document` と `list_configurations`：開いているファイルと構成（コンフィギュレーション）を確認。
4. `list_components`：部品のインスタンス名、参照ファイル、位置などを取得。件数が多ければoffsetを進めて取得。
5. `mass_properties`：SOLIDWORKSから質量特性を取得。未解決・抑制、材料、質量上書き等による制約に注意。

**部品ファイルを読み取りたい場合の例：**

> practice/base.SLDPRT の参照先をチェックして読み取り専用で開き、部品名、フィーチャー、寸法、質量・体積、コンフィギュレーションをわかりやすく教えて。

単純にファイルの中身をAIが解読するのではなく、SOLIDWORKSにファイルを開かせて公式のCOM APIで取得します。スケッチ形状、全寸法、材料・解析条件等を完全に抽出できるわけではありません。

## 5. 新規アセンブリを作るための下準備（初回のみ）

### 5-1. 空のアセンブリテンプレートを作成

**SOLIDWORKSの画面**で操作します。

1. ファイル → 新規作成 → **アセンブリ（Assembly）** を選択する。
2. 部品追加のダイアログが出たらキャンセルして、まだ部品がない空のアセンブリにする。
3. ファイル → 名前を付けて保存。
4. ファイルの種類から **アセンブリテンプレート（Assembly Templates、*.asmdot）** を選択する。
5. プロジェクト内の `work\blank.asmdot` に保存する。既に同名があれば勝手に上書きしない。
6. 空のアセンブリは閉じてよい。SOLIDWORKS本体は起動したままにする。

PowerShellで確認：

```powershell
Test-Path .\work\blank.asmdot
Test-Path .\work\blank.prtdot
```

両方 `True` が目安。前者はアセンブリ用テンプレート、後者は新規部品用テンプレートです。前回の[00のステップ8](00_first_box_ja.md#8-空の部品テンプレートを作る箱を新規作成するため)に従って部品テンプレートも作成してください。

### 5-2. 書き込み許可とテンプレートの設定

**PowerShell**で次を入力（作業フォルダはプロジェクトのルート）。

```powershell
$part = (Resolve-Path .\work\blank.prtdot).Path
$assembly = (Resolve-Path .\work\blank.asmdot).Path
.\scripts\mcp-config.ps1 -EnableWrite -RequireNative -PartTemplate $part -AssemblyTemplate $assembly | Out-String | Set-Clipboard
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
notepad (Join-Path $codexHome "config.toml")
```

メモ帳で、以前の `[mcp_servers.solidworks]` と `[mcp_servers.solidworks.env]` の範囲だけを、クリップボードの新しい設定で置き換えます。**Ctrl+V → Ctrl+S**。ほかの設定は残します。独自の作業範囲を設定していた場合は `-Workspace` の指定も維持してください。

設定内で以下を確認：

- `SWBRIDGE_ALLOW_WRITE = "1"`
- `SWBRIDGE_PART_TEMPLATE` と `SWBRIDGE_ASSEMBLY_TEMPLATE` に実際の絶対パス
- `SWBRIDGE_CAD_ENGINE = "csharp"`

Codexを再起動し、同じローカルプロジェクトのチャット入力欄で「solidworks MCPのstatusを実行して」とお願いします。connected=true、protocol=4、allow_write=true、assembly_template_configured=true なら次に進みます。

**既存アセンブリの読み取りだけなら書き込み設定は不要です。既存の作業コピーを編集するだけなら新しいasmdotの設定も不要です。** 編集を行うときだけ書き込みを許可します。

## 6. 初めてのアセンブリを日本語で作成

まず、**Codexのチャット欄**に次の例文を入れます。

> 練習用として、100mm×60mm×厚さ5mmの板をdemo/base.SLDPRTに新規作成し、40mm×30mm×厚さ10mmの部品をdemo/block.SLDPRTに新規作成して。次にdemo/first_assembly.SLDASMを新規作成し、板を原点に、ブロックをX=120mm、Y=0mm、Z=0mmの位置に追加して。実際のSOLIDWORKSのMCPを使って、保存済み新規ファイルの上書きはしないで。追加後の部品一覧と実際の位置を確認し、アセンブリを新規保存して。

説明用の例では原点とX=120mmへ並べるため、合致・干渉検査を必要としない単純な配置を使います。X/Y/Zは部品原点基準で、部品の外形や接触面ではありません。初回挿入部品はSOLIDWORKSの動作で固定・原点配置されることがあるので原点にします。

内部では以下の順番で実行します。

```mermaid
flowchart TD
  A["新規部品Aを作成して保存"] --> B["新規部品Bを作成して保存"]
  B --> C["空のSLDASMを作成して保存"]
  C --> D["部品を2つ挿入・配置"]
  D --> E["構成・位置・再構築結果を確認"]
  E --> F["ユーザーの許可を得てアセンブリを保存"]
```

- `create_profile` で新しいSLDPRTを作る。
- `create_assembly` で空のSLDASMを作る。
- `active_document` と `list_configurations` で対象と現在構成名を確認。
- `add_components` に対象・現在構成名・部品パス・座標を渡す。追加内容はまだ未保存。
- `list_components` で部品が2つあること、パス、位置が意図と一致することを確認。
- `save_assembly` でアセンブリだけを保存する。既存参照部品の保存は要求しない。

同名ファイルがある場合は新しいファイル名で作るように指示してください。作成エラーで空のアセンブリや追加途中のモデルが残る場合があります。状態不明のまま同じ指示を連続送信しないでください。

成功確認：SOLIDWORKSで2つの部品が表示され、`work\demo\first_assembly.SLDASM` が保存されていることをエクスプローラーで確認します。閉じて再度開き、参照ファイル・部品数・位置を確認してください。

## 7. 既存アセンブリに新規作成した部品を追加する

ステップ3で作った独立した練習用コピーを使ってください。既存のアセンブリの編集が許可されている場合のチャット例です。パスは自身の対象ファイルに置き換えます。

> practice/unit.SLDASM の参照先と現在の構成を確認して。50mm×30mm×厚さ8mmの新しい板をpractice/extra_plate.SLDPRTに新規作成して保存。その後unit.SLDASMを編集可能な状態で開き直し、元の部品は変更せず、新しい板をX=200mm、Y=0mm、Z=0mmに追加して。再構築・部品一覧・配置を確認して、アセンブリの保存はまだ行わないで。

**ポイント：** 部品を新規作成すると、SOLIDWORKSのアクティブ（操作中の）ドキュメントがその部品に切り替わります。必ずアセンブリをもう一度開いて選び直し、対象のパスと構成名が合っていることを確認してから追加します。

新しく追加するファイルは既存ファイルを使うことも可能です。

> practice/unit.SLDASM に、work内にあるpractice/bracket.SLDPRTを1個、X=150mm、Y=0mm、Z=20mmに追加して。元データは変更せず、保存はまだしないで。

サブアセンブリの .SLDASM も追加できます。ただし参照ファイルが全てworkspace内にある必要があります。自分自身・循環参照は拒否します。挿入されるのは外部参照のインスタンスであって部品形状の複製ではありません。参照する部品のコンフィギュレーションはSOLIDWORKSの挿入時の状態に従います。追加後に実際の参照構成名を確認し、意図と異なる場合は保存せずSOLIDWORKSで確認してください。

## 8. 既存部品や配置を編集する

### 8-1. アセンブリを構成する既存部品を編集

Codexに依頼：

> practice/base.SLDPRT を単独で編集可能な状態で開き、現在の構成と駆動寸法一覧を調べて。変更したい長さ寸法の正確な名前を教えて。まだ変更しないで。

結果を確認してから別途：

> 確認した長さの駆動寸法を100mmから120mmに変更し、再構築して実際の値を確認して。保存はまだしないで。

部品の保存を明示してから、アセンブリを開き直して再構築すると、その参照先部品の変更が反映される想定です。**同じ部品ファイルを参照する全てのインスタンスに影響し得ます。** 1個だけ変えたい場合は別部品ファイル・独立コピー・参照の差し替えをSOLIDWORKSで設計してください。アセンブリ文脈内のスケッチ編集はまだMCP未対応ですが、参照差し替えは08のreplace_componentを使用できます。

### 8-2. 部品の配置変更

> practice/unit.SLDASM の最上位部品一覧と構成を確認して。extra_plate-1（実際に返ったインスタンス名に置き換える）が固定されておらず、合致もない解決済みの部品なら、原点からX=250mm、Y=0mm、Z=0mmに移動して。元の回転方向を維持し、再構築結果と実際の座標を報告。保存はしないで。

固定中・合致中・軽量化された部品は自動で移動しません。SOLIDWORKS上で適切な状態に変更するか、合致の編集を手動で行います。MCPの移動ツールは回転を変更しません。

### 8-3. 部品の抑制・復帰

> practice/unit.SLDASM の現在構成でextra_plate-1を抑制して。部品ファイルは削除せず、再構築と状態を確認。保存はまだしないで。

復帰は「extra_plate-1の抑制を解除して」と依頼します。最上位の外部部品ファイルへの操作に限定しています。下位部品やサブアセンブリ全体の抑制、物理ファイル削除は行いません。抑制によって合致や依存フィーチャーに影響することがあるので、画面上の状態を確認し、問題があれば保存せず手動で復元してください。

### 8-4. 既存部品・アセンブリを別名コピーしたい場合

> practice/base.SLDPRT のディスク上の保存済みファイルを同じフォルダのpractice/base_trial.SLDPRTへ新しい名前でコピーして。元ファイルは変更しないで。

> practice/unit.SLDASM を同じフォルダのpractice/unit_trial.SLDASMへ別名コピーして。参照部品は共有することを明示して、元を上書きしないで。

`copy_document` は元ファイルの保存済みバイトをコピーするだけです。編集中の未保存変更は含まれません。別のフォルダへのコピー、参照先自動差し替え、参照部品全体のコピーは行いません。全体を独立させたいときはPack and Goを使用します。

### 8-5. 編集したアセンブリを保存する

画面と部品一覧を確認した後、対象ファイル名を指定して明示的に依頼します。

> practice/unit.SLDASMの現在の構成と追加・移動した部品を確認し、問題がなければその練習用アセンブリだけを保存して。参照される部品ファイルは変更・保存しないで。

参照先部品に未保存変更が検出されれば中断します。MCPは参照部品を一括保存するオプションを指定しませんが、SOLIDWORKSやアドインの外部動作を完全に隔離する機能ではありません。

## 9. 新機能のツール引数（CLI/Pythonや高度な自動化用）

通常のCodexチャットであればJSONを書く必要はありません。CLI・GUI・Python APIも同じツールを使用します。

| ツール | 主要引数 | 結果 |
|---|---|---|
| list_cad_files | folder=".", limit=100, recursive=false | ファイルパス一覧、truncated |
| document_dependencies | path | 保存済み参照先・状態、不足・範囲外の有無 |
| copy_document | source, output | 同フォルダの別名コピー |
| create_assembly | output | 新規SLDASM保存、構成名 |
| add_components | expected_document, expected_configuration, components | 外部部品/サブアセンブリ追加（1〜50個）、検証済み配置 |
| list_components | expected_document, limit=200, offset=0, top_level_only=false | 構成部品一覧・現在構成・ページ情報・配置等 |
| move_component | expected_document, expected_configuration, component_name, x_mm, y_mm, z_mm | 自由な部品の絶対位置変更 |
| set_component_suppressed | expected_document, expected_configuration, component_name, suppressed | 外部最上位部品の抑制/復帰 |
| save_assembly | expected_document, expected_configuration | アセンブリだけ保存 |

components引数の例：

```json
{
  "expected_document": "demo/first_assembly.SLDASM",
  "expected_configuration": "Default",
  "components": [
    {"path": "demo/base.SLDPRT", "x_mm": 0, "y_mm": 0, "z_mm": 0},
    {"path": "demo/block.SLDPRT", "x_mm": 120, "y_mm": 0, "z_mm": 0}
  ]
}
```

Defaultは例です。実際にstatus、active_document、list_configurationsで取得した構成名を使います。位置はmm（±1,000,000 mmまで）、挿入回転は単位行列。C#がAPI用のm単位へ変換し、取得した実際の変換行列と照合します。同一部品ファイルを複数回追加できます。位置固定や合致はSOLIDWORKSの状態によります。

### 9-1. AIなしで模擬テストを行う

SOLIDWORKSの実ファイルを作らないモードです。PowerShellのプロジェクトフォルダで：

```powershell
$env:SWBRIDGE_BACKEND = "mock"
$env:SWBRIDGE_ALLOW_WRITE = "1"
.\.venv\Scripts\python.exe -m swbridge.cli workflow examples/assembly_mock_workflow.json
Remove-Item Env:SWBRIDGE_BACKEND
Remove-Item Env:SWBRIDGE_ALLOW_WRITE
```

同一プロセス内の模擬部品・模擬アセンブリだけを扱うので、実際のSLDPRT/SLDASMは生成されません。CLIの環境変数はCodexのconfig.tomlと別です。

### 9-2. APIの実装情報

C#標準エンジンはSOLIDWORKSの `OpenDoc6`、`GetDocumentDependencies2`、`GetComponents`、`AddComponents3`、`Transform2`、`SetSuppression2`、`Save3` 等を使用します。

- [AddComponents3](https://help.solidworks.com/2025/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IAssemblyDoc~AddComponents3.html)
- [GetDocumentDependencies2](https://help.solidworks.com/2024/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISldWorks~GetDocumentDependencies2.html)
- [Transform2](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.interop.sldworks~SolidWorks.interop.sldworks.IComponent2~Transform2.html)
- [SetSuppression2](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IComponent2~SetSuppression2.html)

## 10. エラーが出たら

| エラーや状態 | 確認すること |
|---|---|
| Unknown operation | v0.5.0のソースとC#の再ビルド、Codex再起動、protocol=4 |
| assembly_template_configured=false | 新規作成用の.asmdotを保存し、config.tomlに反映 |
| Read-only mode / Document opened read-only | 承認済みコピーのみ書込許可、SOLIDWORKS上で読み取り専用を閉じて開き直す |
| Active assembly configuration differs | 現在の実際の構成名を取得して指定 |
| Active document differs | 操作対象のSLDASMをアクティブにする（部品作成後は特に注意） |
| Missing / outside-workspace / unresolved references | Pack and Goで参照ごとコピーし、参照先を確認 |
| Refusing to overwrite | 新規作成・コピーでは未使用名を選ぶ |
| Requested transform not achieved / Inserted component path or transform does not match | 固定・合致・実際の位置をSOLIDWORKS上で確認。初回は原点に置く。部分挿入されている可能性あり |
| Mated / Fixed component | 自由に移動できる状態でのみ操作する。合致を確認（追加は08参照） |
| Source has unsaved changes | 承認済みの部品を先に個別保存するか、未保存変更を手動で確認 |
| Suppression failed | 対象部品・依存合致・再構築エラーを確認。復元できたと表示されても依存状態を確認 |
| save_assembly failed | 未保存参照部品、PDM権限、ファイル状態、警告を確認 |
| 実行タイムアウト | 自動再試行しない。SOLIDWORKS画面・途中の部品・イベントを確認してから再開 |

作業が終わったら、[00の終了手順](00_first_box_ja.md#12-終了時次回起動時)に従って読み取り専用へ戻してください。会社の実設計データ、パス、設定、ログ、CADモデルは公開GitHubにpushしないでください。
