# 06. ハイブリッド版 v0.5.0

> **会社PCにビルド環境がない場合は先に[10 ビルド不要版](10_portable_ja.md)と[最短PDF](quickstart_windows.pdf)を参照。** 以下はソース版の手順です。

> **初回の接続・作成を行う方は [00 初回チュートリアル](00_first_box_ja.md) を先に参照してください。** ビルドからCodexへの登録、最初の日本語チャットによる箱の作成まで具体的に解説しています。このページは技術者向けの構築・配布リファレンスです。

## 目的
人間とのインターフェースはPython、CAD制御はC#、幾何計算はC++、接続はCythonとPython.NETを選べる構成に変更。PythonからCOMを直接扱う旧版は互換用に残しています。SOLIDWORKS/COMSOLソルバー内部の計算時間自体を短縮するものではありません。

| 層 | 実装 |
|---|---|
| MCP / CLI / GUI | Python |
| 共通型検証・ワークフロー・CSV | Python |
| CADコマンド | C# .NET 10 x64 (Windows STA) |
| 接続 | 既定 stdio JSON（持続するchild worker）、任意 Python.NET + 専用STA |
| 形状カーネル | C++17 |
| Python/C++接続 | Cython (.pyx → .pyd) |
| COMSOL | 従来のSTEP/JSON・準備済みMPHのバッチCLI。Java APIの直接制御は今後 |

CythonはC/C++向け、C#はPython.NETまたはローカルIPCが適切です。既定方式ではPythonとC#は別プロセスになり、ローカルポートを開放せず、同一C#プロセスを再利用します。Python.NET方式ではCLRを組み込み、専用STAにリクエストを直列化します。いずれも任意コードの実行は公開していません。

## 1. 構築環境

- 64bit Windows / Python 3.12推奨 / .NET 10 SDK (x64) / Visual Studio Build ToolsのDesktop development with C++（MSVC C++17、Windows SDK）。
- 会社の承認済みツールチェーン・パッケージ取得経路を使用。
- C#のCOMはWindows標準のROTと動的COMインターフェースを使う設計。SOLIDWORKSのインストールされた対象PCで最終確認が必要。
- 開発環境に.NET SDK・Cythonがないため本リリースはソース配布。C# .exe/.dll、Cython .pyd を同梱していません。
- ビルド対象Pythonは会社PCと同じminorバージョン・アーキテクチャを使うこと。

## 2. Windowsでビルドする

PowerShellでリポジトリルートへ移動し、次を実行。

```powershell
.\scripts\setup.ps1
.\scripts\build-hybrid.ps1
```

.NET SDKがない場合は承認済みSDKを導入するか、許可された開発PCでビルドして成果物を移送する。

手動でビルド:

```powershell
dotnet publish .\core\SolidWorksBridge\SolidWorksBridge.csproj -c Release -r win-x64 --self-contained true -o .\dist\csharp
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe setup_native.py build_ext --inplace
```

C#だけ作成する場合は `build-hybrid.ps1 -SkipNative`。その場合、C++計算は自動的にPythonに戻ります。指示に反してこっそりフォールバックするのを防ぎたいときは後述のRequireNativeを指定。

C#を起動できるかを確認（CAD不要）:

```powershell
'{"id":1,"method":"ping","args":{}}' | .\dist\csharp\SolidWorksBridge.exe
```

期待値: id=1, ok=true, result.engine=csharp, result.protocol=4（v0.5.0）。

Cython拡張を確認:

```powershell
.\.venv\Scripts\python.exe -c "from swbridge import _native; print(_native.profile_volume(0,100,60,0,5,[]))"
```

期待値は30000 mm³。速度比較の測定は行いません。

## 3. Codexにつなぐ（標準C#方式）

```powershell
.\scripts\mcp-config.ps1 -RequireNative
```

表示されたTOMLを %USERPROFILE%\.codex\config.toml の既存solidworksブロックと置換し、Codexを再起動。最初は読み取り専用。PC内のこのプロジェクトをCodexで開いてThis computer / Localを選び、新規チャットを開く。Codexの通常のメッセージ入力欄に「solidworks MCPのstatusを実行して」と入力して送信する。PowerShellではなくCodexのチャット。

statusの期待値: backend=solidworks, engine=csharp, cad_engine=csharp, geometry_engine=cython-cpp。Cython未構築でRequireNativeを外した場合は geometry_engine=python と表示する。

新規アセンブリ作成には空の.asmdotを作り、`-AssemblyTemplate` を追加。既存アセンブリ編集には不要です。詳しくは[07](07_assembly_ja.md)。

書込を許可する場合:

```powershell
.\scripts\mcp-config.ps1 -EnableWrite -RequireNative -PartTemplate "C:\PATH\TO\Part.prtdot"
```

承認済みの練習用コピーのみ対象。仕様、ツール名、JSON引数は従来版と同じ。[02_操作手順](02_usage_ja.md)を参照。

## 4. Python.NET接続（任意）

```powershell
.\scripts\build-hybrid.ps1 -WithPythonNet
.\scripts\mcp-config.ps1 -PythonNet -RequireNative
```

TOML差替え後、設定の SWBRIDGE_CSHARP_TRANSPORT=pythonnet によりPythonプロセスがCoreCLRをロードし、発行済みSolidWorksBridge.dllをロードします。C#のBridgeSessionクラスが専用STAスレッドに要求を渡します。Python.NET・.NET 10ランタイム・Pythonはすべてx64でそろえる。CLRを起動済みの別ライブラリと混在する場合は標準stdio方式を使用。Python.NETはCOM処理中の同期呼び出しを中断できないため、長時間処理はCLIで管理する。

## 5. C#バイナリとCythonの配布

会社PCでビルドできない場合、正式な承認済みビルドPCでビルドする。

- C#出力: dist/csharp フォルダ全体（exe、dll、runtimeconfig.json、deps.jsonなど）。
- .NET 10 runtime x64を実行PCに正規の方法で導入。標準stdioだけの場合、利用ポリシーに従うならself-contained発行も別途検討可能。Python.NETはself-containedを使用。
- Cython出力: swbridge/_native*.pyd。Python minor/ABI/x64に依存する。対応するMSVCランタイムも必要な場合あり。
- Python実行依存: requirements.txt。Python.NETの場合は requirements-pythonnet.txt も。
- ソースとビルド結果、依存のバージョンを社内の承認済み保管先へ保存する。成果物は.gitignore対象にしている。
- オフラインwheel取得:
```powershell
python -m pip download --only-binary=:all: -r requirements.txt -r requirements-build.txt -r requirements-pythonnet.txt -d wheelhouse
.\scripts\setup.ps1 -OfflineWheelhouse .\wheelhouse
.\scripts\build-hybrid.ps1 -OfflineWheelhouse .\wheelhouse -WithPythonNet
```
dotnet publishには.NET SDKと対象Windows runtime packが必要。オフラインビルドする場合は .NET の必要パックを承認済みソースから準備する。ビルド済み成果物の配布を選べば会社PCにC++コンパイラは不要。

## 6. GUI（MCPなし）

GUIとCLIはCodexの設定ファイルを自動読込しない。PowerShellで環境変数を指定して起動。

```powershell
$env:SWBRIDGE_WORKSPACE=(Resolve-Path .\work).Path
$env:SWBRIDGE_BACKEND="solidworks"
$env:SWBRIDGE_CAD_ENGINE="csharp"
$env:SWBRIDGE_CSHARP_TRANSPORT="stdio"
$env:SWBRIDGE_NATIVE_MODE="required"
$env:SWBRIDGE_ALLOW_WRITE="0"
.\.venv\Scripts\python.exe -m swbridge.gui
```

操作を選択し、JSONを編集してRunをクリック。書込時はGUIで確認を表示します。結果はテキスト欄に表示。Codexを使う必要はありません。

## 7. 旧Python版を使う場合

```powershell
.\scripts\mcp-config.ps1 -LegacyPython
```

Pythonのpywin32がCOMを扱う以前の版への互換モード。v0.5.0の新しい依存確認・コピー・アセンブリ生成/編集（追加・移動・抑制・明示保存等）はC#標準版のみ。C#・Cythonコンパイラ不要。MCPとCLIの仕様は同じ。ただしこのモードではCADエンジンはC#ではありません。

## 8. 実装しているC++数値処理

native/kernel.cpp: 矩形/円の押し出し体積、穴の内包・重複検証、ボルト円座標計算。bindings/kernel.pyxがPythonの入力を連続なdouble配列へ変換し、C++関数呼び出し時にGILを解放。既存Profileの入力検証と計算のために実際に呼ばれる。CAD自身の形状計算とは別。今後、有限要素の前処理・行列演算・最適化のカーネルを追加できる設計（未実装）。

native/test_kernel.cppはC++のみの回帰テスト（速度ベンチマークではない）。

## 9. パラメータ設定

| 環境変数 | 意味 |
|---|---|
| SWBRIDGE_BACKEND | solidworks / mock |
| SWBRIDGE_CAD_ENGINE | csharp（既定）/ python（旧版） |
| SWBRIDGE_CSHARP_TRANSPORT | stdio（既定）/ pythonnet |
| SWBRIDGE_CSHARP_WORKER | exe または dll の絶対パス（未指定時 dist/csharp/SolidWorksBridge.exe） |
| SWBRIDGE_WORKER_TIMEOUT_SEC | stdioタイムアウト、既定180秒。実行中のCOM操作のキャンセルを保証しない |
| SWBRIDGE_NATIVE_MODE | auto / required / python |
| SWBRIDGE_WORKSPACE | 作業範囲 |
| SWBRIDGE_ALLOW_WRITE | 0 / 1 |
| SWBRIDGE_PART_TEMPLATE | 空の.prtdot |
| SWBRIDGE_ASSEMBLY_TEMPLATE | 空の.asmdot（新規アセンブリ用） |
| SWBRIDGE_COMSOL_EXE | comsolbatch.exeの絶対パス |

## 10. 開発・検証

- Python: unittest discover -s tests -v。
- C++: g++ -std=c++17 native/kernel.cpp native/test_kernel.cpp -o kernel-test を実行、またはMSVCで同等のテストをビルド。
- C#: build-hybrid.ps1、ping、続けてSOLIDWORKSの実機statusと既存操作マニュアル。
- Cython: build-hybrid.ps1のimportチェック、上記簡単な体積入力。
- C#、Python.NET、Cythonの実機未検証。コードの正確な速度は未測定。動作確認を行ってから利用する。
- stdioエラー・タイムアウトでCAD処理が完了したか不明な場合、再試行や強制終了をせずSOLIDWORKS上の状態を確認。
- 公開GitHubに会社のモデル、解析条件、ログ等をコミットしない。
