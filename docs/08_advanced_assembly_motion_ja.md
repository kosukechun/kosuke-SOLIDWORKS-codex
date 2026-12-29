# 08. 高度なアセンブリ操作とモーションスタディ（v0.5.0）

対象：会社PCのWindows版SOLIDWORKSとCodexのハイブリッド版（Python MCP + C# CAD worker）。60ツール、C# protocol 4。MCP・CLI・Python API・GUIから同じ操作が利用できます。

**重要：この版はソース実装で、実際のSOLIDWORKS実機・Windows/.NETビルド・AVI再生は未検証です。** 最初は会社の設計データではなく、承認済みの練習用モデルで試してください。MCPはローカルですが、Codexの推論・ツール結果がクラウドへ送られることがあります。会社の規定に従い、公開GitHubにはCAD、BOM、動画、MPH、構成情報、ログ、社内パスを絶対に登録しないでください。

## 1. 既に使っている人の更新方法

1. Codexを閉じます。SOLIDWORKSの練習用モデルで必要なものだけ手動で保存し、操作中の画面がないことを確認。
2. Windowsの「スタート」→「PowerShell」と入力→PowerShellを開きます。
3. 前回取得したリポジトリのフォルダへ移動します。下は一例です。取得場所が異なる場合は、エクスプローラーでフォルダを開き、アドレス欄のパスをコピーして置き換えます。

```powershell
cd "$HOME\kosuke-SOLIDWORKS-codex"
git status
git pull --ff-only origin main
.\scripts\setup.ps1
.\scripts\build-hybrid.ps1
```

ローカルに編集したソースがあってpullが失敗する場合、無理に上書きしないでください。初回導入の人は[00 初めての箱を作る](00_first_box_ja.md)の順番で実施してください。ビルド手順は[06](06_hybrid_ja.md)。会社PCが外部通信・ダウンロード禁止の場合はIT部門の承認済みソースと依存関係を利用します。

4. CodexのMCP登録済み設定が以前のリポジトリを指している場合、通常は設定を作り直す必要がありません。書込有効、作業フォルダ、テンプレートの設定は保持してください。設定の情報が分からなければ[00](00_first_box_ja.md)のMCP設定部分へ戻ってください。
5. SOLIDWORKSを起動し、Codexを起動して、従来のリポジトリのローカルフォルダを開きます。
6. **Codexのチャット欄**（普段、お願いを書いている入力欄）に次を入力して送ります。PowerShellに入力するものではありません。

> solidworks MCPのstatusを実行して。接続できているか、protocol、cad_engine、allow_write、workspaceを教えて。

確認する項目：

| 表示 | 意味 | 正常な例 |
|---|---|---|
| connected | SOLIDWORKSと接続 | true |
| backend | 実CADか練習モードか | solidworks |
| engine / cad_engine | C# CADエンジン | csharp |
| protocol | worker仕様の版 | 4 |
| allow_write | 作業コピーへの編集/出力許可 | 編集する場合 true |
| workspace | CADと出力ファイルを置けるフォルダ | 事前に承認済みの場所 |

protocol=3以下の場合は、古いC# workerを参照しています。C#再ビルドとCodex再起動を確認。mockのときは高度な操作でエラーを返す仕様です。実CADを生成したふりはしません。追加機能用のトークンやSOLIDWORKS APIキーは不要です。Codex自体のログイン/利用枠は[00](00_first_box_ja.md)の説明通りで変わりません。

## 2. 操作対象を準備する

- [07](07_assembly_ja.md)の手順で、2部品を含む練習用アセンブリを用意します。例：workの中のdemo/assembly.SLDASM、plate.SLDPRT、bracket.SLDPRT。
- 既存アセンブリで練習する場合はSOLIDWORKSのPack and Goで参照部品も含め独立したコピーを作ります。元の企業CADは使いません。単独のSLDASMコピーは参照部品を共有するため危険です。
- SOLIDWORKSでそのアセンブリを開く。FeatureManager左側の部品ツリー、構成名を確認。軽量化された部品は必要に応じて右クリックで解決済みへ。実行中は別ファイル、構成、別のウィンドウに切り替えません。
- 「読み取り専用」だと読む操作はできますが、合致・色・動画などは編集可能な作業コピーで実行します。
- 毎回Codexに送る例：

> 今開いている練習用アセンブリのファイル名、構成、参照先、部品一覧を読み取って。まだ変更しないで。

Codexが使用する expected_document と expected_configuration は、読み取った実際のパス・構成名です。以下の plate-1、bracket-1、Default は説明用の例です。実際には部品ツリーに表示される名前に置き換えてください。ファイル名と部品インスタンス名は異なり、同一ファイルを複数回追加可能です。

## 3. 部品間の合致（Mate）を作成する

### 3-1. 最初に基準を確認する

Codexのチャットに：

> plate-1 と bracket-1 の基準面、基準軸を一覧表示して。両方の正面基準面がどの名前になっているか確認して。合致はまだ作らないで。

list_mate_referencesが利用されます。SOLIDWORKSの日本語版と英語版ではフィーチャー名が違うことがあります。正面、Front Planeなどを推測で指定せず取得名を使います。円筒面/平面が必要なら「平面と円筒面の参照IDも一覧にして」と依頼できます。面IDは形状変更後に使えなくなる可能性があります。面積だけで面の場所を決めず、画面で確認するか分かる基準面/軸を利用してください。

### 3-2. 合致を依頼する

> plate-1とbracket-1の正面基準面同士を一致合致で合わせて。向きは近い側。合致を追加する前に選択する基準面を提示して。再構築と合致の登録を確認して、保存はまだしないで。

対応種別：

| 合致 | 用途 |
|---|---|
| coincident（一致） | 平面を合わせる |
| concentric（同心） | 同心の軸・円筒面 |
| parallel（平行） | 平行方向へ |
| perpendicular（直角） | 90度の関係 |
| tangent（接線） | 円筒と面など、接触関係 |
| distance（距離） | 指定mmの距離 |
| angle（角度） | 指定度数の角度（0〜180） |

同心合致だけlock_rotationで回転拘束を追加できます。aligned/anti_aligned/closestで向き、flipで距離・角度の方向を明示できます。通常はclosestから開始し、結果を確認。1つの合致だけで完全拘束されるとは限りません。複数の合致を追加すると過拘束になることがあります。2つの部品の正しい面をユーザーと確認してから作成します。

### 3-3. 画面で確認

左側のFeatureManagerツリーで「合致」フォルダを開き、追加されたフィーチャー、赤/黄色のエラー表示、部品位置を確認します。Codexに「合致一覧を読み取って」と依頼できます。status=1はAddMate5 APIの成功コードですが、設計上の拘束が正しいかは別の確認です。保存は最後に別の依頼で。

## 4. 干渉と衝突チェック

### 4-1. 現在の配置を検査

> 今のアセンブリの干渉を検査して。干渉する部品名と干渉体積をmm³で一覧にして。接触だけの場合は含めないで。

check_interferenceはSOLIDWORKSの干渉検出（Interference Detection）を呼びます。非表示の部品やマルチボディも含めるオプションです。抑制部品は対象外。解決できていない部品がある場合は中止します。接触も調べるには「接触も含めて」と依頼してください。ignored/possibleのフラグ付き結果は必ず画面で確認。SOLIDWORKSでも「評価」タブ→「干渉認識/干渉検出」（バージョンによる）→計算で比較します。ゼロは今回対象の現在配置のAPI結果で、動く途中の衝突を保証しません。

### 4-2. 移動経路を試す

> bracket-1 を現在位置からX=200mm、Y=0mm、Z=0mmまで直線移動すると仮定し、41点の衝突チェックをして。実際の部品位置・合致は変更しないで。

check_collision_pathはSOLIDWORKSの変換行列を使った干渉検出を各点で実行します。現状は**最上位の外部部品のみで構成された平坦なアセンブリ、１部品の平行移動、2〜100点**。回転や合致による実機構の経路は計算しません。サブアセンブリを含む場合は静的干渉検査を使用。hit_samples、各サンプル位置、干渉部品、同一部品内干渉フラグを確認します。隣接サンプルの間にある小さな衝突は見逃す可能性があるため、「衝突なし」の安全保証には使えません。実機検証、SOLIDWORKS Motion、必要な安全マージンと別途の設計検証を行ってください。

## 5. 部品を回転・置換する

### 5-1. 回転

> bracket-1 が固定されていない、合致もない、解決済みの部品なら、自分の原点を中心としてアセンブリZ軸回りに右ねじ方向90度回転して。位置はそのまま、保存しないで。

rotate_componentは回転行列を変更・再構築し、実際の行列を照合します。角度は度（-360〜360）。平行移動は保ちます。固定中・合致中の部品は無理に回転しません。部品原点ではなく任意の回転中心・特定の配管軸などは未対応。機構の回転は既存合致/モーター設定を使用してください。

### 5-2. 参照差し替え

まず、新しいファイルを作業フォルダ内に置き、構成名をSOLIDWORKSで確認します。例：demo/bracket_v2.SLDPRT、構成Default。旧部品と同一拡張子で、違うファイル名が必要です。元の参照を変更するのであって、元のファイルを削除・上書きするわけではありません。

> bracket-1 だけ demo/bracket_v2.SLDPRT のDefault構成を参照するよう置き換えて。他のbracketインスタンスは変更しないで。合致がある場合はその内容を先に教えて。再接続は私が了解してから。アセンブリは保存しないで。

replace_componentは1件の最上位部品を対象にします。reattach_mates=trueでSOLIDWORKSへ既存合致の再接続を指示しますが、元の面IDと新しい部品の形状が違うと再接続に失敗する場合があります。置換後のインスタンス名や合致の警告・動作を画面で確認。汚れた未保存部品、外部参照、構成違い、循環参照などは拒否します。API失敗後は部分的に置換された可能性があり、連続再試行しないでください。

## 6. 部品ごとの色と透明度

> plate-1 は青、bracket-1 は赤にして。plate-1だけ透明度0.3に変更。アセンブリの見た目だけ変更し、材料（密度）は変えないで。まだ保存しないで。

set_component_colorを各部品について呼びます。

| 色の例 | 色コード |
|---|---|
| 赤 | #FF0000 |
| 青 | #0066FF |
| 緑 | #00AA55 |
| 黄 | #FFCC00 |
| 灰色 | #808080 |

透明度は0が不透明、1が完全透明。0.3は30%透明。get_component_colorで現在のインスタンス外観を取得できます。同じ部品ファイルの別インスタンスでも別の色を指定できます。面に指定された外観、表示状態、レンダリング設定によりインスタンス色が画面上では隠れることがあります。これは解析で使う物理材料（密度、ヤング率等）ではありません。部品レベルの材料設定は別です。

## 7. BOM（部品表）の作成

### 7-1. 表にして見る・Excel用CSVに保存する

> このアセンブリに含まれる部品を構成別に集計し、ファイル名と数量が分かる部品表を表示して。

get_bomは同じ外部部品ファイルと同じ参照コンフィギュレーションのインスタンス数を集計します。top_levelは直下の部品/サブアセンブリ、parts_onlyは下位の部品まで集計。抑制・BOMから除外された枝は除外します。カスタム部品番号、子部品昇格表示、溶接カットリスト等のネイティブBOM独自仕様とは異なります。

> その部品表を demo/bom.csv に新規保存して。既存ファイルは上書きしないで。

Excelで開くにはエクスプローラー→接続確認で表示されたworkspace→demo→bom.csvをダブルクリックします。UTF-8 BOM付きCSVで、file_name、path、configuration、quantityです。機密パスが含まれるため社外送付やGitHub登録は禁止。

### 7-2. SOLIDWORKS標準のBOMテーブルを挿入

1. SOLIDWORKSのインストールフォルダのlang（言語別）フォルダに標準の部品表テンプレート（.sldbomtbt）がある場合があります。利用可能なテンプレートをIT/管理者に確認。承認済みテンプレートをworkspaceのdemoへコピー（例：bom-standard.sldbomtbt）。実在するテンプレートを使用してください。
2. SOLIDWORKSで対象SLDASMを開きます。
3. Codexのチャット欄：

> demo/bom-standard.sldbomtbtを使い、現在のアセンブリに部品のみのSOLIDWORKS標準BOM表を新規挿入して。まだアセンブリを保存しないで。

insert_bom_tableはSOLIDWORKSの標準API（IModelDocExtension.InsertBomTable3）を使います。parts_only（部品のみ）、top_level（トップレベル）、indented（インデント）を指定可能。x_mm/y_mmは表の挿入位置（初期値0,0）。画面上で位置や列を調整できます。図面への挿入ではなくアセンブリ内の表です。ツリーのBOMフィーチャーと表を確認。ネイティブ表の数量・品番・構成とCSVは別の集計規則の場合があるため照合します。

## 8. モーションスタディ（アセンブリ画面下部）と動画保存

### 8-1. どこを操作するか

今回の機能は独自の3D動画アプリではありません。**SOLIDWORKSの画面下部「モーションスタディ」タブ（Motion Study / MotionManager）** を実際のAPIで操作します。

1. SOLIDWORKSで練習用アセンブリを開く。
2. 画面下に「モデル」「モーションスタディ1」等のタブがある場合は確認。表示されていない場合はSOLIDWORKSの表示設定でMotionManagerを表示（バージョンで名称や位置が異なる）。
3. Codexに「現在のアセンブリのモーションスタディ一覧、種類、長さを教えて」と依頼して実際の名前を確認します。

### 8-2. まず10秒の回転アニメーションを作る

Codexのチャット欄で：

> 今のアセンブリに「Preview2026」という新しいモーションスタディを作成して。アニメーション種類にして、Y軸回りに10秒かけて時計回りに1回転する外観紹介動画を作る準備をして。既存のスタディは変更せず、アセンブリはまだ保存しないで。

create_motion_animationのturntableはIMotionStudy.CreateByRotateModelを使用します。モーションスタディのタブが増え、タイムラインのアニメーションになる想定です。これは**カメラ・ビューからモデル全体を見回す表現**で、部品自体のモーター回転を意味しません。既に設定した分解表示があればexplode（分解）やcollapse（解除）モードで新規スタディにアニメーションを作ることもできます。該当する分解表示を現在の構成に作っておいてください。タブ名重複禁止、1〜120秒、1〜10回転。

画面下部の作ったタブを開き、タイムラインを確認して再生ボタンで内容を確認。問題あれば保存しないで手動で修正。

### 8-3. 実在する動作アニメーション・解析を扱う

| 種類 | 意味 |
|---|---|
| アニメーション（Animation） | キーフレームや合致を利用した見せ方。物理計算ではない。 |
| 基本モーション（Basic Motion） | 概略物理動作。精度には制約。 |
| モーション解析（Motion Analysis） | 物理動作解析。SOLIDWORKS Motionアドイン・対応ライセンスが必要。 |

機構の部品回転・移動、モーター、接触、重力、力、ばね、キーフレームは、まずSOLIDWORKSのモーションスタディ画面で設定します（現版はモーターや力の新規自動設定、キーフレーム直接編集、結果プロット自動取得は未実装）。

既存スタディを計算する場合：

> 「MechanismTest」という既存モーションスタディの種類と長さを確認し、現在の設定のまま計算して。解析結果が正しいかは別途確認するので、自動でアセンブリを保存しないで。

calculate_motion_studyは実際のCalculate APIを使います。解析条件・質量・接触・摩擦・時間刻み・収束・精度は必ず専門者が検証してください。

### 8-4. 動画をファイル保存

> 「Preview2026」のモーションスタディを動画として demo/Preview2026.avi に保存して。24fps、SOLIDWORKS画面のレンダラー。既存ファイルを上書きしないで。アセンブリはまだ保存しないで。

export_motion_videoはMotion StudyのSaveToAVI APIで全区間を書き出します。24fpsなら10秒で概ね240フレーム。1〜60fps、最大18000フレーム。SOLIDWORKSのネイティブ出力はAVI。ヘッダーとファイルサイズを確認しますが、再生内容はエクスプローラーで該当フォルダを開き、AVIを動画プレイヤーで再生して確認してください。AVIコーデックの設定・ダイアログが表示された場合はSOLIDWORKSの指示を確認します。MP4変換は[09](09_engineering_ja.md#7-mp4動画)のconvert_motion_mp4を利用（承認済みFFmpegが必要）。

長い処理が180秒で切れる場合、**処理が既に止まったか確認してから**タイムアウトを伸ばします。古いconfig.tomlの同じセクションにtool_timeout_sec=1230、[mcp_servers.solidworks.env]にSWBRIDGE_WORKER_TIMEOUT_SEC="1200"を設定（既存の行を置き換え、重複させない）。既定の設定を生成し直す場合は既存テンプレート等の指定を維持し、mcp-config.ps1の-WorkerTimeoutSec 1200を追加。Codexを再起動します。タイムアウト後に動画の一部が作成されていることがあるため即座に再試行しないでください。

## 9. 保存と終了

変更後のアセンブリを画面で確認したら、Codexに「承認済み作業コピーのアセンブリだけ保存して。参照先部品は保存しないで。」と送るか、SOLIDWORKSで内容を確認して保存します。save_assemblyは参照部品の未保存変更などをチェックして保存します。CSVと動画はそれぞれ出力済みですが、モーションスタディや色などのCAD変更は明示的なアセンブリ保存が必要です。

## 10. 各ツール対応一覧（16個追加）

| 操作 | MCP/CLI名 |
|---|---|
| 合致参照、合致一覧、追加 | list_mate_references / list_mates / add_mate |
| 回転・部品置換 | rotate_component / replace_component |
| 干渉・経路サンプル | check_interference / check_collision_path |
| 外観取得・変更 | get_component_color / set_component_color |
| 数量集計・CSV・標準BOM | get_bom / export_bom_csv / insert_bom_table |
| スタディ一覧・新規アニメーション・計算・動画 | list_motion_studies / create_motion_animation / calculate_motion_study / export_motion_video |

各ツールの引数は[02](02_usage_ja.md)と `python -m swbridge.cli call --help` またはMCPツール一覧で確認できます。すべての高度な操作にexpected_document、expected_configurationを渡します。CLI、GUIの環境変数はCodexのTOMLと別なので[06](06_hybrid_ja.md)に従って設定。CSV、AVI、テンプレート、CAD、解析ファイルはwork内に置きます。

## 11. 実Windows受入試験（未実施）

- [ ] status protocol=4、正しいworkspaceを確認。書込禁止ならすべての変更操作が拒否される。
- [ ] 練習用部品2個で面・軸を列挙し、一致/同心/距離合致を別々のテストで挿入。手動でソルバーと方向を比較。
- [ ] 同じ部品を離して干渉0、重ねて干渉あり、接触のみオプション、抑制/軽量化時の挙動を確認。
- [ ] 仮想移動の始点と終点を手動モデルで比較。中間で衝突する例を検出し、実際のTransform2が変わらないことを確認。APIの変換・干渉結果が想定と異なる場合は使用中止。
- [ ] 自由部品の90度回転、原点位置不変、固定/合致部品の拒否、置換で変更されるのが1インスタンスのみであることと再接続状態を確認。
- [ ] 部品インスタンス色、透明度が実際に表示され、参照ファイルの物理材料が変わらないことを確認。
- [ ] 同じ部品2個、別構成、抑制、除外、サブアセンブリのBOM。CSVの数量・文字化け、二重保存拒否、標準BOM画面との違いを確認。
- [ ] Motion Studyのタブを確認。10秒の回転スタディと既存分解/解除動作、既存スタディのCalculate、AVI保存・再生を確認する。異なるタブの上書きやアセンブリの暗黙保存がないことを確認。
- [ ] 既存出力ファイルを上書きしない、違う文書/構成、ワークスペース外参照を拒否することを確認。
- [ ] タイムアウト/失敗時は途中の状態を画面で確認。機密データ、生成動画、CSV、ログをGitに入れない。

## 12. 公式API資料

- [AddMate5](https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAssemblyDoc~AddMate5.html)
- [Interference Detection Manager](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IInterferenceDetectionMgr_members.html)
- [SetComponentsAndTransforms（絶対変換行列）](https://help.solidworks.com/2016/English/Api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IInterferenceDetectionMgr~SetComponentsAndTransforms.html)
- [ReplaceComponents2](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAssemblyDoc~ReplaceComponents2.html)
- [SetMaterialPropertyValues2](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IComponent2~SetMaterialPropertyValues2.html)
- [InsertBomTable3](https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~InsertBomTable3.html)（後継APIも存在。現在はこの確認済みシグネチャを採用）
- [MotionStudyメンバー](https://help.solidworks.com/2026/English/api/swmotionstudyapi/SolidWorks.Interop.swmotionstudy~SolidWorks.Interop.swmotionstudy.IMotionStudy_members.html)
- [CreateByRotateModel](https://help.solidworks.com/2026/English/api/swmotionstudyapi/SolidWorks.Interop.swmotionstudy~SolidWorks.Interop.swmotionstudy.IMotionStudy~CreateByRotateModel.html)
- [SaveToAVI](https://help.solidworks.com/2025/english/api/swmotionstudyapi/SolidWorks.Interop.swmotionstudy~SolidWorks.Interop.swmotionstudy.IMotionStudy~SaveToAVI.html)

APIが実機バージョン・ライセンス・COMの種類により使えない場合、エラーを確認し、実際のSOLIDWORKSバージョンに合わせて修正してください。
