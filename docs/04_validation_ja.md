# 04. 検証手順・トラブルシューティング

> 初回は[00：初めての箱を作る手順](00_first_box_ja.md)を参照。画面操作、認証・利用量の確認、成功時の表示とエラー別対処を説明しています。

> v0.5.0: C# workerとCython拡張のビルドは開発環境では未実施（SDKなし）。C++カーネル単体はg++でコンパイル・試験済み。PythonのMCP・CLIと模擬worker IPCを試験済み。Windows受入試験の前に[06](06_hybrid_ja.md)に従ってビルドしてください。速度比較は実施していません。

## 自動テスト

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

検証内容: パス制約（トラバーサル・シンボリックリンク・上書き）、読み取り専用、形状・穴の検証、モック体積、アクティブ一致、寸法変更・掃引・途中エラーからの元寸法復元、計画・ケースマニフェスト、COMSOLコマンドの組み立て（モック）、別プロセスの実MCP stdio通信とツール呼出し。開発環境はLinuxのため、実Windows COM・PowerShellスクリプト・SOLIDWORKS・COMSOLの実ソルバーは未検証。

## Windowsでの段階的な受入試験

- [ ] Pythonのバージョンと64bit確認。pip check成功。
- [ ] unittest成功。
- [ ] Windows PowerShell 5.1から test-connection.ps1 の版取得。
- [ ] WindowsのCodexで同じフォルダを開きThis computer / Localを選ぶ。通常のメッセージ入力欄に半角の `/mcp` を入力 → solidworks表示 → 日本語でstatus実行を依頼 → 接続成功（backend=solidworks）。
- [ ] 空の部品テンプレート・書込許可を設定し、Codexに「長方形の箱を作成して」と依頼したときに、100×60×30 mmの直方体が新規表示・SLDPRT保存され、実体積180000 mm³と整合することを確認する（[00](00_first_box_ja.md)）。
- [ ] workspace内練習部品に対して active_document が正しい絶対パスを返す。
- [ ] list_features、list_dimensions、list_configurations、mass_propertiesをUIと照合。
- [ ] 読み取りモードで create_profile / set_dimension / save_part が拒否される。
- [ ] 作業外ドキュメントでactive_documentや書込が拒否される。
- [ ] 書込を許可して、100×60×5mm板＋4穴を生成（体積は (6000 - 4π×3²)×5 = 約29,435 mm³）。SOLIDWORKSの評価→質量特性で一致を確認。
- [ ] フランジを作成し、外径・内径・PCD・穴径、穴数・体積を確認。
- [ ] STEPで保存され、別ビューアまたはSOLIDWORKSで形状を開けることを確認。既存名の出力が拒否される。
- [ ] 既存の拘束された単純な練習部品の駆動寸法を変更、再構築、確認、保存。
- [ ] 構成切替の前後、画面の現在構成が一致する。
- [ ] 寸法を3点掃引し、元の値に戻ること、CSV/STEPを確認。元のファイルが上書き保存されていないことを確認。
- [ ] COMSOLは準備済みMPHで小規模なstudyを試し、ログとモデルをGUIで検証。

不具合はAPIバージョン・SOLIDWORKSサービスパック、実行コマンド、エラー、個人情報や機密情報を除いた最小再現モデルで調査する。

## v0.5.0 アセンブリ受入試験（実SOLIDWORKS未実施）

[07の手順](07_assembly_ja.md)を見ながら、すべて合成モデルのみで次を確認する。

- [ ] C# statusでprotocol=4、設定した.asmdotのassembly_template_configured=true。
- [ ] 参照先が不足しているアセンブリ、作業外を参照するファイルが依存確認で検知/拒否される。実際の参照先をSOLIDWORKSの参照ファイル表示で照合。
- [ ] 練習用の部品/アセンブリを読み取り専用・編集可能の両方で開き、対象パス、実際の読取状態とアクティブ状態を照合。
- [ ] SLDPRT/SLDASM同フォルダ別名コピーで元ファイルのハッシュ不変、参照ファイルが共有のまま。既存名は拒否。
- [ ] 07の例で2つの合成部品を新規生成し、空のSLDASMへ2個挿入。実際の位置・構成・個数が一致。
- [ ] 同じ部品の追加、サブアセンブリの追加、自分自身/循環参照の拒否。失敗時は部分挿入の有無を目視確認。
- [ ] 自由な最上位部品の移動で回転と他部品の位置が維持される。固定・合致・抑制・軽量化状態の部品は移動拒否。
- [ ] 外部最上位部品の抑制・復帰と配置・合致の状態を確認。
- [ ] 構成名の不一致で書込拒否。複数構成を切替・再構築し参照を照合。
- [ ] save_assemblyでSLDASMを実際に保存・再オープンし、部品パス・構成・位置・抑制状態を確認。参照部品のファイルのハッシュと更新時刻が保存前後で変わらないことを確認。
- [ ] 同じ動作をstdio、必要な場合はPython.NETで個別検証。仮想部品、PDM、特殊アドイン、未解決参照は別途評価。

Linux上では入力検証、書込ガード、ディレクトリ列挙、リンク・範囲外の拒否、IPC引数、MCP模擬アセンブリの作成/追加/移動/抑制を回帰テスト。実CAD API呼出し成功を保証するテストではない。

## トラブル対処

| 症状 | 対処 |
|---|---|
| Pythonが見つからない | 会社で許可された64bit Pythonを導入。setup.ps1 -PythonExeで指定。 |
| pipが失敗 | 承認された社内パッケージミラーまたはオフラインwheelhouseを利用。 |
| スクリプト実行禁止 | 会社の許可された運用または手動コマンド。制御を無効化しない。 |
| MCPが一覧に出ない | config.tomlのパス・同名ブロック重複・cwd・python.exe絶対パス確認。再起動。ローカルホストを選択。 |
| ModuleNotFoundError | 仮想環境内でpip install、cwdをプロジェクトルートに。 |
| COM接続エラー | SOLIDWORKSを先に同一ユーザーのWindowsデスクトップで起動、ダイアログを閉じる。WSLやcloudのvenvは使わない。 |
| Active document differs | 対象部品をSOLIDWORKSでアクティブ化し、active_documentのパスを確認。 |
| No active document / save a copy | workspace内の保存済みの部品を開く。 |
| Path must be inside workspace | SWBRIDGE_WORKSPACE と対象絶対パスを確認し、許可された作業コピーを使用。 |
| Read-only mode | 許可された作業コピーでのみ SWBRIDGE_ALLOW_WRITE=1、Codex再起動。 |
| Part opened read-only | 既存練習用コピーを手動で閉じ、編集可能として開き直す。 |
| Dimension not found / read-only | 正確な寸法名、現在構成、駆動寸法か確認。式・被駆動・凍結状態も確認。 |
| 新規部品作成失敗 | 空の.prtdot、SOLIDWORKS版、画面のスケッチ選択・再構築状態を確認。初版のCOM APIは実機未検証。 |
| SaveAsエラー | 拡張子、出力名、ディスク権限、参照・変換オプション確認。部分ファイルは内容を査定し、新名で再試行。 |
| タイムアウト | ダイアログ、SOLIDWORKS処理中、ライセンスなどを確認。連続再試行せず、処理の実行状態を確認。掃引はCLIがおすすめ。 |
| COMSOLでソルバー失敗 | ライセンス、入力MPHとStudyタグ、ログ、メッシュ・物理設定を確認。 |
| モックでSTEPが出ない | 仕様。実STEPやMPHを生成しない。 |

## セキュリティ・設計上の制約

- サーバーは外部APIを呼ばずlocalhostのポート公開も行わない。Codex本体は別サービスであるため、MCPから返る情報がAI処理に送られる可能性がある。
- パスの確認はアプリ内制約でありOSレベルの隔離ではない。外部参照付きCAD、ジャンクション変更、別のアドイン、別プロセスからの編集等の完全な遮断は保証しない。
- SOLIDWORKSは同一ファイル内でも外部参照、PDM、アセンブリ文脈、コンフィギュレーション、保存イベントが影響する場合がある。初回は外部参照のない自己完結部品のみ。
- MCPを通さずCLIを使っても、SOLIDWORKSやCOMSOL自身のライセンス・更新・ネットワーク動作は各製品の設定に従う。完全ネットワーク遮断を保証するものではない。
- Gitのignoreは機密データ流出防止の補助に過ぎない。コミット対象を毎回確認し、会社データは管理された場所で運用する。
- 解析の結論は責任ある技術者が検証する。初版の機能・出力を安全規格適合や製品性能の保証に使わない。

## v0.4 高度なアセンブリ・モーション

[08の受入試験](08_advanced_assembly_motion_ja.md#11-実windows受入試験未実施)を参照。追加のPythonテストはMCP登録・型検証・書込権限・経路制限・C# wire形式・BOM CSV実ファイル生成と上書き拒否・モック拒否を確認します。実SOLIDWORKSの計算、C#ビルド、AVI再生を確認するものではありません。
