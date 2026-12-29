# 09. 高度な設計・解析連携（v0.5.0）

この版はC# protocol 4、MCP 60ツール。実CAD操作はWindows版SOLIDWORKSでのみ可能です。新規導入は[ビルド不要の手順](10_portable_ja.md)か[簡易PDF](quickstart_windows.pdf)。従来のソース版は[06](06_hybrid_ja.md)。

## 共通の手順

1. 会社で承認された練習用の部品/アセンブリを開く。既存設計の独立コピーはSOLIDWORKS Pack and Goで作成。公開GitにはCADや結果を載せない。
2. Codexのチャット欄で「solidworks MCP の status を実行して。protocol=4 と connected=true を確認して」と依頼。
3. 「現在のファイル名と構成、参照先を確認して」。操作対象は明確にする。
4. 変更内容を確認し、実行。画面のFeatureManagerツリー・エラー・寸法・外観を確認する。
5. 明示的に保存するまではツールはアセンブリ/部品を保存しません。新規CSV/JSON/STEP/AVI/MP4等の出力は別。

## 1. 物理材料（熱・構造）

SOLIDWORKSの承認済み材料データベース .sldmat をwork/demoへコピーします。日本語名は実際の登録名を使用。

> demo/material.sldmatの材料名を一覧にして。現在の部品の物理材料を確認して。

> 「SUS304」という実際に登録されている材料を現在の部品の現在の構成に設定して。材料と質量の再取得・再構築を確認して。まだ保存しないで。

list_materials / get_part_material / set_part_material。色の設定とは異なり、部品構成の材料を変更します。データベース内の熱伝導率・比熱・密度・弾性率などはRAW値のまま返す場合があります。温度依存性、単位、ボディ別材料、SOLIDWORKS Simulationの解析用材料オーバーライドは必ず実画面で確認してください。材料変更だけで構造強度や温度分布は計算されません。

## 2. フィレット・面取り

1. SOLIDWORKSで部品を開きます。スケッチ編集中なら終了します。
2. 丸めるエッジをCtrlを押しながら画面で選択。
3. チャット欄：

> 選択したエッジのIDを取得して、R2mmの一定半径フィレットを追加して。再構築とエラーを確認して、保存はしないで。

面取りは「選択したエッジに2mmの等距離面取りを追加して」に置き換えます。list_part_edges(selected_only=true) → add_fillet / add_chamfer。全エッジの一覧取得も可能ですが似た形状を推測で選ばないでください。フィーチャーを変更したらIDを再取得します。失敗後は生成済みフィーチャーが残っていないか画面確認。自動削除・再試行なし。

## 3. ロフト・スイープ

SOLIDWORKSで閉じた断面スケッチを2つ以上作り、編集を終了します。ロフト：

> 既存の「断面A」「断面B」「断面C」をこの順番でソリッドロフトにして。名前とフィーチャーエラー、再構築を確認して。

スイープ：

> 既存の閉じたスケッチ「断面A」を、別の「経路」スケッチに沿ってソリッドスイープして。保存しないで。

add_loft / add_sweep。既存スケッチの実名・断面順序を確認。ガイド曲線、薄肉、複雑なねじれ、断面や経路の自動作成は当版の対象外。

## 4. パラメトリック設計・グリッド探索

> この部品の寸法一覧を読み取って。幅D1@Sketch1を20,30,40mm、奥行D2@Sketch1を10,20mmで評価し、体積が0.00001m³以上の中で最小質量のケースを比較して、demo/grid.csvに出力。元の寸法へ戻して、保存しないで。

optimize_dimensions：最大6変数・100ケース、質量最小/体積最小/体積最大、体積上下限。min_massは設定済み物理材料を要求します。全ケースを再構築し、寸法読戻し・元寸法と形状指標の復元を確認します。寸法間依存や復元失敗時は停止、設計を保存しない。最適ケースを勝手に適用しません。この機能は離散グリッドで、応力・温度・疲労等の制約最適化や大域最適保証ではありません。

## 5. COMSOLへの形状・物性・境界条件の引き渡し

必要：COMSOLの対応ライセンス（STEP取込みにはCAD Import等）、Heat Transfer/Solid Mechanics利用可否を確認。SOLIDWORKSとCOMSOLで面番号が一致するとは限りません。

1. Codexに「現在の練習用モデルをdemo/model.stepに新規出力して」と依頼。
2. COMSOLでSTEPを読み込み、実際のドメイン番号・境界番号・単位・形状を確認。番号を推測してはいけません。
3. Codexに物性・境界条件を明示：

> demo/model.stepについて、COMSOLで確認したドメイン1に材料Aを設定する。密度7800 kg/m³、熱伝導率45 W/(m K)、比熱480 J/(kg K)、ヤング率200 GPa、ポアソン比0.30。確認済み境界2を300K、境界1を固定。demo/comsol_caseにCOMSOL引き渡しファイルを生成して。境界番号は確認済み。まだ計算しないで。

値は例。実際の材料値・単位・温度範囲に置換してください。生成するのはcase.json（STEP SHA256、SI物性、境界条件、Java SHA256）とBridgeSetup.java（COMSOL Java APIの固定テンプレート）。Javaはモデル生成用で、MPHや解を生成したとは表示しません。温度境界と固定拘束に限定。材料グループ、STEPのトポロジー、設定の妥当性は実機で確認。

4. COMSOLのインストールに含まれるcomsolcompile.exeを利用して、生成Javaファイルをコンパイル。例（COMSOL実際のインストールパスに置換）：

```powershell
cd 'C:\path\to\work\demo\comsol_case'
& 'C:\Program Files\COMSOL\COMSOL64\Multiphysics\bin\win64\comsolcompile.exe' BridgeSetup.java
```

5. COMSOL Desktopで生成されたclassファイルを開く（Java Model File/Class Fileの選択。バージョン・ライセンスにより異なる）。形状、材料、境界、Physicsノードを確認し、必要な結合、熱源、荷重、メッシュ、studyを手動で追加して保存・解析。
6. 既存の準備済みMPHをバッチ実行する機能は[03](03_architecture_comsol_ja.md)。COMSOLランタイムやライセンスを本プロジェクトで配布するものではありません。

**注意：COMSOL Javaコードは公式APIに基づく生成をテストしたものの、COMSOL実機コンパイル・モデル生成・解析は未確認。** heat/solidが別々に設定され、熱膨張連成は自動追加されません。境界番号の整合は新しい取込みで変わる可能性があるため必ず再確認。

## 6. Motion Analysis結果のCSV・グラフ

1. アセンブリのモーションスタディでMotion Analysisを設定、計算し、結果とプロットから変位/速度/力などのプロットを作る。
2. チャット欄：

> 「機構解析」の既存モーション解析プロット一覧を取得して。「速度」のプロットを demo/speed.csv に出力して。時間と速度の列・単位を確認後、demo/speed.svgにグラフを作成して。

list_motion_plots / export_motion_plot / plot_motion_csv。CSVはSOLIDWORKSの公式結果エクスポート。SVGはローカルで数値から作る折れ線。CSVのヘッダー行数と0ベースの列番号を指定する。単位は実プロットの設定から確認。計算済みデータと対応ライセンスが必要。未計算スタディやAnimationでは値を捏造しない。SVGはブラウザで開ける。

## 7. MP4動画

SOLIDWORKSのネイティブAVI保存を実行してから、承認済みffmpeg.exeを使いMP4へ変換する。

> 「Preview」のモーションスタディを demo/preview.avi に保存してから MP4へ変換。AVIを残して、demo/preview.mp4へ新規保存して。

起動時の設定でFFmpegの実行ファイルを指定するか、config.tomlの[mcp_servers.solidworks.env]に SWBRIDGE_FFMPEG_EXE を追加しCodexを再起動。FFmpegは別途承認済みバイナリが必要（ビルドは不要）。MP4はH.264、映像のみ、ファイルヘッダーと全フレームのデコードを確認。AVI、MP4とも実際に再生して内容を確認。既存出力は上書きしない。

## 8. 設計変更前後の比較

> 現在の部品形状をdemo/before.jsonに記録して。フィレット追加後にdemo/after.jsonへ記録し、変更前後の質量、体積、面積、ボディ/面/エッジ数、フィーチャー追加・削除の差を比較して。

shape_snapshot / compare_shapes。近似外接箱は参考表示のみ。体積・面積・トポロジー・フィーチャー名を比較する機能であり、等しい数値でも形状が同一とは限りません。形状のBoolean差分や公差評価は今後の課題。

## 9. 受入試験

- [ ] 部品材料の設定と再取得、質量確認、材料値のSOLIDWORKS画面との照合。
- [ ] 手で選んだ1エッジのフィレット・面取り、閉じた2断面ロフト、閉断面と経路のスイープ。
- [ ] 2変数グリッドで手計算と比較し、全元寸法・体積復元を確認。
- [ ] 形状の前後JSONと実機の面数・体積比較。
- [ ] STEP読込み、COMSOLで番号を確認し生成Javaをコンパイル。材料・境界・物理ノードを確認。解析は独立に検証。
- [ ] Motion Analysisで実プロットを生成しCSVの数値とSVGを比較。AVIとMP4を実再生。
- [ ] 既存機能は[07](07_assembly_ja.md)と[08](08_advanced_assembly_motion_ja.md)の試験も実施。

## API資料

- [ISimpleFilletFeatureData2](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISimpleFilletFeatureData2.html)
- [SweepFeatureData](https://help.solidworks.com/2023/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISweepFeatureData.html)
- [SetMaterialPropertyName2](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IPartDoc~SetMaterialPropertyName2.html)
- [COMSOL 6.4 Windowsコマンド](https://doc.comsol.com/6.4/doc/com.comsol.help.comsol/comsol_ref_running.38.31.html)
- [COMSOL 6.4 material API](https://doc.comsol.com/6.4/doc/com.comsol.help.comsol/comsol_api_general.47.40.html)
