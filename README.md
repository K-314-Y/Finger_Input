# Finger_Input

Finger_Inputは、PC内蔵カメラで手や指の動きを認識し、物理キーボードやマウスの代わりにPCを直接操作するソフトウェアです。技育CAMP2026 ハッカソン Vol.8に向けて開発しています。

## 主な機能（開発予定）

- 両手の指の曲げ伸ばしを認識
- 左手中心のローマ字入力と、両手の組み合わせによる英字入力の切り替え
- Enter・Space・Backspaceなどの特殊キーと複数キーの同時入力
- 指の形と手の移動によるカーソル操作、クリック、ドラッグ、スクロール
- 指の形による操作モードの切り替え、F12による緊急停止

## 開発環境

- OS: Windows
- チーム推奨環境: Python 3.13（Windows x64、3.13.14 で検証）
- 使用機器: PC内蔵カメラ
- カメラ認識: MediaPipe Hand Landmarker、OpenCV

## 担当・ブランチ

| ブランチ | 担当 |
| --- | --- |
| `basement` | 共通基盤・手の認識・PC入力・統合 |
| `keyboard` | 文字・キーボード入力 |
| `mouse` | マウス操作 |
| `main` | 統合済みのコード |

共通基盤が認識データとPC入力機能を提供し、キーボード・マウス機能をそれぞれ開発します。変更は担当ブランチで行い、Pull Requestで統合します。

## 開発状況

カメラで手の骨格と指の状態を確認できます。キーボード・マウスの操作ジェスチャーは開発中です。

## チーム共通のセットアップ

Windows の PowerShell でリポジトリ直下から実行します。既に Python 3.13 の `.venv` がある場合は1行目を省略してください。別バージョンの環境は上書きせず、新しい仮想環境名に読み替えてください。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

`requirements-dev.txt` は実入力用の `requirements.txt` と認識用の `requirements-camera.txt` を読み込み、間接依存も固定します。仮データだけなら追加インストール不要です。

## 担当別のカメラテスト

自分の担当のコマンドを1つだけ実行します。終了はプレビュー上で Q または Esc です。

|担当|PowerShell での起動コマンド|画面下部の読み方|
|---|---|---|
|B| `.\.venv\Scripts\python.exe -m examples.keyboard_camera` |プレビューで **1 が片手、2 が両手**。右下に選択中の配列を表示。[配列と練習手順](docs/keyboard-layout.md)|
|C| `.\.venv\Scripts\python.exe -m examples.mouse_camera` |左右の掌の変位 dx,dy。右・下が正。単位は画像の幅と高さに対する比率。n/a は比較不能|

表の両コマンドとも `Recorder` だけを使います。B は初期設定が片手モードです。両手モードで起動するには `--hands 2` を付けます。切り替え後は選んだモードの開始合図を出してください。

- **1 片手**　左手を開いて0.5秒で開始。左手の人差し指・中指・小指とグーの保持時間で16文字と Space・Backspace を選びます。右人差し指で b・z・p・f、左パーと右こぶしの振り下ろしで Enter を入力します。
- **2 両手**　両手の人差し指を立てるか両手を開いて0.5秒で開始。以前の6×6配列で、左手で行、右手で列を選んで英字26文字を入力します。

動作確認用に、手の追跡中にプレビュー上で **T** を押すと、B は a の押下・解放、C は (10, -10) の移動を記録します。追跡が途切れたときはテスト操作も受け付けません。

自分の処理を試す場合は [担当関数の指定方法](docs/interface.md#担当関数の指定方法) を参照してください。

## 右手のピースでカーソル移動・クリック（C）

まずは Recorder で動作を確認します。画面下の Last recorded に移動やボタン解放が表示されます。
静止中も最後の記録が残ります。

```powershell
.\.venv\Scripts\python.exe -m examples.mouse_camera --handler mouse.handler:handle_mouse
```

| 右手の形 | 操作 |
|---|---|
| 人差し指と中指を伸ばし、薬指と小指を曲げる（ピース） | 手の移動に合わせてカーソル移動 |
| ピースから親指と人差し指を合わせて離す | 左クリック |
| 親指と人差し指を合わせたまま手を動かし、離す | ドラッグ＆ドロップ |
| ピースから親指と中指を合わせる | 右クリック |
| パーにする、または右手を画面外に出す | 操作を休止 |

クリック後は指を離してピースに戻します。最後のピースから 500 ms 以内に親指と片方の指だけが接触すると操作を開始します。
両方に同時に触れた場合や、もう一方の接触が不明な場合は開始しません。指を曲げるだけではクリックしません。
左ボタンは接触時に押し、手の移動量が映像の幅・高さに対する比率で 0.8% に達するとドラッグを開始します。
接触が途切れた場合や判定が不明になった場合、手を見失った場合、設定を開いた場合はボタンを解放します。
ピースに入った瞬間の移動は無視します。指の判定が一時的に不明でも、確認できた指がピースの形と一致していれば、
最後にピースを確認してから最大 150 ms は移動を続けます。右手を見失うとすぐ停止します。

同じ方向への移動が続くと、直近の速度から最大 16 ms 先を予測し、プレビュー描画後に中間の移動を 1 回送ります。
次の実測値から予測で動かした分を差し引きます。予測には移動量と時刻をメモリ上で使い、カメラ映像は保存しません。

**実際に Windows で移動とクリックを行う場合のみ**、次のコマンドを使います。
F12 で緊急停止、プレビュー上の Q または Esc で終了します。
このモードでは T と独自の `--handler` は使えません。

```powershell
.\.venv\Scripts\python.exe -m examples.mouse_camera --live
```

右・下が正です。初期設定では映像の幅・高さの 10% の移動が横 192 px・縦 108 px に相当します。
各軸で 1 フレームあたり 0.1% 以下の動きは手ブレ対策で無視します。

### カーソル感度

プレビュー右上の **設定** をクリックするか **S** を押すと、ジェスチャー操作を一時停止して設定画面を開きます。
通常の記録モードと `--live` で共通です。独自のハンドラーを指定した場合は表示されません。

1. スライダーをドラッグするか、＋／− で 0.1 倍ずつ調整します（0.1〜10 倍）。
2. **標準に戻す**（R）で 1 倍に戻せます。
3. **保存**（Enter）で反映し、次回も同じ感度で起動します。**キャンセル**（Esc）で変更を破棄します。

設定はリポジトリ直下の `.mouse-sensitivity` に保存され、Git の管理対象外です。
起動時に `--sensitivity` を指定すると保存値より優先されます。設定画面で保存するまでファイルは変わりません。
0.5 で半分、1.5 で 1.5 倍になります。クリック判定や手ブレ対策の範囲は変わりません。

```powershell
# Recorder で 1.5 倍の移動量を確認
.\.venv\Scripts\python.exe -m examples.mouse_camera --sensitivity 1.5

# Windows のカーソルを 1.5 倍の感度で操作
.\.venv\Scripts\python.exe -m examples.mouse_camera --live --sensitivity 1.5
```

## カメラで手を確認する

通常・B・C の全プレビューで `--device auto` が既定です。GPU 初期化に失敗した場合は CPU に戻ります。動作が不安定な場合は起動コマンドの末尾に `--device cpu` を付けてください。明示的に GPU を試すには `--device gpu` を使います。NPU には未対応です。

カメラ取得は別スレッドで進み、未処理の画像は最新1枚だけを保持します。認識中に次々と画像が届くと、短い接触を見逃す場合があります。終了時の FPS はプレビュー処理速度、detect は平均認識時間、dropped は未処理のまま上書きされた枚数です。カメラ内部の待ち時間や実際の操作遅延は含めて測定していません。

骨格表示だけを試す場合は次を実行します。モデル取得、カメラ番号、終了方法は担当別テストでも共通です。

```powershell
.\.venv\Scripts\python.exe -m examples.camera_preview
```

初回は [Google のモデル](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) を取得し、SHA-256 を確認して `.models` に保存します。カメラ映像は PC 内で処理し、録画や外部送信は行いません。キーやマウスの自動入力もありません。

1. 明るい場所で、手首から指先まで画面に入れてください。鏡像に骨格21点と左右のラベルが重なります。
2. 右欄の「曲がっている指」に、LEFT（本人の左手）と RIGHT（右手）ごとに指名が出ます。曲げと判定した指は赤いカードで示し、映像の指先にも赤い輪が付きます。緑は伸び、灰色は判定不明です。全指が伸びていれば「なし」、曲げがなく不明な指があれば「判定保留」と表示します。数値は掌の位置です。日本語フォントがない環境では英語表示になります。
3. 親指と人差し指の先を合わせ、次に離します。「親指と」の行で人差し指の列が黄色の「接触」から「離れ」に変わるか確認してください。映像では接触中の指先を黄色で結びます。中指・薬指・小指でも試せます。「不明」は判定保留です。[接触の推定方法と仮データ](docs/interface.md#親指との接触を読む)も参照してください。クリックは発生しません。
4. 両手を離して映し、片方を画面外に出すと、その手の表示が消えるか確認してください。
5. プレビューを選択して Q または Esc で終了します。端末には総フレーム数、手を検出したフレーム数、両手を検出したフレーム数が出ます。

カメラが開かない場合は、他のカメラアプリを閉じ、Windows のカメラ設定でデスクトップアプリのアクセスを確認します。別のカメラを試す場合は起動コマンドの末尾に `--camera 1` を付けます。短時間の確認には `--frames 300` を指定できます。

## B・C 担当の開発ガイド

共通基盤のマージで、両手の認識結果を表す `HandFrame`、仮データを作る `MockFrames`、PC に送る予定の操作を記録する `Recorder` が使えるようになります。まず [変数の読み方と担当別のコード例](docs/interface.md#担当別のコード例) を確認してください。

| 担当 | 最初に読む変数 | 動かすサンプル |
| --- | --- | --- |
| B（keyboard） | `frame.left.fingers` と `frame.right.fingers` で左右の指の状態を読む | [keyboard_example.py](examples/keyboard_example.py) |
| C（mouse） | `frame.right.palm_position` で位置、`frame.right.movement_delta` で前回からの移動量を読む | [mouse_example.py](examples/mouse_example.py) |

### 共通基盤を取り込む手順（Merge）

`git merge origin/main` は、取得済みの `main` の変更を**現在選択しているブランチ**に取り込みます。ローカルの `main` を切り替え先にする必要はありません。

1. A が `basement` → `main` の Pull Request（PR）で共通基盤を統合します。
2. B・C はリポジトリ直下で次を実行します。未コミットの変更があれば、先に作業を保存してから進めてください。

```powershell
git status -sb
git fetch origin
git ls-tree --name-only origin/main -- core examples
```

`core` と `examples` が表示されたら、**自分の担当のコマンドだけ**を実行します。初回でローカルブランチがない場合は、下の `git switch` を B は `git switch -c keyboard --track origin/keyboard`、C は `git switch -c mouse --track origin/mouse` に置き換えます。

**B さん（keyboard）**

```powershell
git switch keyboard
if ((git branch --show-current) -eq 'keyboard') { git merge origin/main }
```

**C さん（mouse）**

```powershell
git switch mouse
if ((git branch --show-current) -eq 'mouse') { git merge origin/main }
```

競合した場合は `git status` で対象を確認し、両方の変更を残す方法を担当者と相談してください。マージ中に取り込みを中止する場合は `git merge --abort` を使います。

**まだ main に入っていない場合**は、作業ツリーがクリーンな状態で `git switch --detach origin/basement` を実行し、下のサンプルだけを試せます。確認後は `git switch -` で元のブランチに戻ります。この確認中に実装やコミットは行いません。

### カメラなしで試す

Python 3.11 以上でリポジトリ直下から実行してください。追加パッケージは不要です。サンプルは操作を記録するだけです。

```powershell
python -m examples.keyboard_example
python -m examples.mouse_example
python -m unittest discover -s tests -v
```

担当機能の実装後は、テスト結果を添えて B は `keyboard` → `main`、C は `mouse` → `main` の PR を作成します。GitHub では統合先の **base** を `main`、変更元の **compare** を自分の担当ブランチにします。レビュー後に A が統合します。

詳細は [共有仕様・安全機能・検証手順](docs/interface.md) を参照してください。
