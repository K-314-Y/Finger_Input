# Finger_Input 共通インターフェース v0

## B・C の開始手順

最初に [README のマージ手順](../README.md#共通基盤を取り込む手順merge) に沿って、共通基盤を自分の担当ブランチに取り込む。

Windows、Python 3.11 以上（複数の解放失敗を ExceptionGroup で報告するため）。リポジトリ直下で実行する。仮データには pip、カメラ、MediaPipe は不要。

```powershell
python -m examples.keyboard_example
python -m examples.mouse_example
python -m unittest discover -s tests -v
```

- B は examples/keyboard_example.py を参考に左右の fingers を読み、判定結果に応じて io.key_* を呼ぶ。必要な手や指が不明なら押下継続を避け、io.release_all() で解放する。
- C は examples/mouse_example.py を参考に palm_position と movement_delta を読み、画面用の整数に変換後に io.mouse_* を呼ぶ。delta が None なら移動しない。
- 上記のサンプルのキーと移動量は API 確認用の固定値。B のカメラ入力には[片手・両手の2配列](keyboard-layout.md)を使う。
- 統合時は A が一つの io とフレームを管理する。毎回 io.update(frame) を一度呼び、True の場合だけ該当モードの担当処理へ渡す。消失時にも空のフレームを渡す。

## 担当別のコード例

下の例はそれぞれ単独で実行できる。リポジトリ直下に Python ファイルとして保存して試す。どちらも PC に操作を送らない。

|変数|何が入っているか|使い方|
|---|---|---|
|`frames`|仮の認識データを順番に作るオブジェクト|ループの外で一度作る。`frames.next(...)` で次の時刻に進む|
|`frame`|1回分の認識結果。左右の手が同じ時刻に入る|`frame.left` が None なら左手は見えていない|
|`io`|現在のモードと押下中のキー・ボタンを管理するオブジェクト|`io.state.mode` で現在のモードを確認できる|
|`log`|テスト用の操作記録|`log.events` を見て意図した押下と解放が対になっているか確認する|

初検出時は `tracking_reset=True` なので、最初の `io.update(frame)` は False になる。例では2回目に進むために新しいフレームを作っている。同じフレームを再送すると重複として拒否される。

### B さん向け：左右の指を読む

以下は両手のフィールドを読む API の例。実際の `examples.keyboard_camera` は `core.keyboard.KeyboardDecoder(hands=1)` が既定。プレビューの 1・2 で `set_hands(1)`・`set_hands(2)` を呼ぶ。配列の変更時は再開の合図が必要で、追跡リセット時も選択した配列を維持する。どちらも共通の操作モードは `keyboard` のまま。

両手モードは旧配列を復元し、両手の5指で行と列を決定する。どちらかの手がなければ入力しない。片手モードは `index`、`middle`、`pinky` とグーの保持時間で文字を選び、右人差し指で補助の行に切り替える。左右とも `thumb` と `ring` は不明でもよい。カメラとの距離による影響を抑えるため、文字の選択に手の位置は使わない。

片手モードの Enter は左手を開いて右のこぶしを振り下ろし、停止したときに1回送る。右手の `movement_delta` を `landmarks` の手首と中指の付け根の画像上の距離で割り、見かけの手の大きさに合わせる。どちらかが不明なら動きの履歴を破棄する。右手の出入りで `update` が False になった場合も候補を破棄し、再開には左手を開く。共通の `HandFrame` と `InputController` の仕様は維持している。

`frame.left.fingers.index` は「この時刻の → 左手の → 指の状態のうち → 人差し指」を表す。手があるか確かめてから指を読む。

|親指|人差し指|中指|薬指|小指|
|---|---|---|---|---|
|`thumb`|`index`|`middle`|`ring`|`pinky`|

```python
from core.hand_state import FingerState, HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames

def read_fingers(frame, io):
    if frame.left is None or frame.right is None:
        io.release_all()
        return
    index = frame.left.fingers.index
    thumb = frame.right.fingers.thumb
    if index is None or thumb is None:
        io.release_all()
        return
    print(index, thumb)  # True False
    # ここで B が文字を決める。確定した瞬間だけ io.key_tap(key) を呼ぶ。

frames = MockFrames()
log = Recorder()
with InputController(log) as io:
    io.set_mode("keyboard")
    for _ in range(2):
        frame = frames.next(
            left=HandState("left", FingerState(index=True)),
            right=HandState("right", FingerState(thumb=False)),
        )
        if io.update(frame):
            read_fingers(frame, io)
```

`thumb=False` は「曲げている」。`thumb=None` に変えると判定を保留し、何も表示しない。`if not thumb` は両方に当てはまるため、曲げだけを調べるときは `thumb is False` を使う。長押しには `key_press` と `key_release` を使う。

### C さん向け：位置と移動量を読む

例では右手を使う。左手を使う場合は仮データの `right=`、`"right"`、読み取り側の `frame.right` をすべて左手に揃える。

```python
from core.hand_state import HandState
from core.input_controller import InputController, Recorder
from core.mock_data import MockFrames

def read_motion(frame, io):
    hand = frame.right
    if hand is None or hand.movement_delta is None:
        io.release_all()
        return
    dx, dy = hand.movement_delta
    print(hand.palm_position, dx, dy)  # (0.75, 0.25) 0.25 -0.25
    # ここで C が移動量を整数の画面 px に変換し、io.mouse_move(px, py) を呼ぶ。

frames = MockFrames()
log = Recorder()
with InputController(log) as io:
    io.set_mode("mouse")
    for point in [(0.5, 0.5), (0.75, 0.25)]:
        frame = frames.next(right=HandState("right", palm_position=point))
        if io.update(frame):
            read_motion(frame, io)
```

この例では画像幅の 25% だけ右へ、高さの 25% だけ上へ動く。2点目も `(0.5, 0.5)` にすると移動量は `(0.0, 0.0)`（静止）になる。移動量が `None` なら比較できない。絶対位置を画面座標に変換して指定するときは `mouse_move_to(x, y)` を使う。

**統合時**は A が `frames.next(...)` に相当する処理と `io.update(frame)` を担当する。B・C は上の `read_fingers` や `read_motion` に相当する関数で、渡された `frame` と `io` をそのまま使う。関数名は例であり、担当側で再度 `update` しない。

### 担当関数の指定方法

[チーム共通のセットアップ](../README.md#チーム共通のセットアップ) 後、上の例から関数部分だけを取り出して試せる。例としてリポジトリ直下の `my_trial.py` に `read_fingers` または `read_motion` の関数定義を保存し、次のうち該当するコマンドを実行する。ファイル名と関数名は任意。

```powershell
.\.venv\Scripts\python.exe -m examples.keyboard_camera --handler my_trial:read_fingers
.\.venv\Scripts\python.exe -m examples.mouse_camera --handler my_trial:read_motion
```

- `--handler モジュール名:関数名` は Python の import を行う。自分で確認したローカルコードだけを指定し、モジュール直下で実機入力や別のループを開始しない。
- テスト側がモードを設定して毎回 `io.update(frame, camera_connected=True)` を呼ぶ。READY のフレームだけが担当関数に届く。片手だけでも READY になるため、必要な手や指は関数内で確認する。関数内では渡された `io` のみを使う。
- 操作の履歴はメモリ上に直近20件を保持する。画面下部に最後の操作が残るので、現在の押下状態とは区別する。手が消失したときや終了時には保持していた入力を解放する。録画、実入力、ジェスチャーによるモード切り替えは行わない。

## 確定する受け渡し規約

core.hand_state のデータ型と以下の公開名を認識エンジン差し替え後も原則維持する。入力側は読み取り専用として扱う。型の ? は None も許すことを示す。判定不能と False、移動不明と静止 (0, 0) を区別する。

|型|フィールド|Python 型|意味|
|---|---|---|---|
|HandFrame|frame_id|int|系列内で増加するフレーム番号|
||timestamp_ms|int|単調時計に基づく取得時刻 ms。系列内で増加、日時ではない|
||left, right|HandState?|本人の左手・右手。未検出ならそれぞれ None|
|HandState|handedness|Literal["left", "right"]|本人の左右。格納先と一致させる|
||fingers|FingerState|未判定時は全指 None のオブジェクト|
||landmarks|tuple[tuple[float, float, float], ...]?|骨格21点の (x,y,z)。点数不足なら全体を None|
||finger_angles|dict[str, tuple[float, ...]]?|指名ごとの関節角度列、度。取得不能な指は省略|
||finger_contacts|FingerContacts|親指の先と他の4指の先の接触推定。既存の位置引数を維持するため末尾に追加。省略時は全組が None|
||contact_distances|dict[str, float]?|接触判定の調整用に末尾へ追加。キーは FingerContacts の各フィールド名。計算できない組は省略、全組不明なら None|
|FingerContacts|thumb_index, thumb_middle, thumb_ring, thumb_pinky|bool?|順に人差し指、中指、薬指、小指。True は接触推定、False は離れ、None は不明|
||palm_position|tuple[float, float]?|フレーム内の掌中心の絶対位置 (x,y)。カメラ認識時は平滑化済み|
||movement_delta|tuple[float, float]?|同じ手の前フレームからの変位 (dx,dy)|
||is_stable|bool?|指の形が安定したか|
||stable_duration_ms|int?|同じ形の継続時間 ms|
||tracking_reset|bool?|初検出・再検出・追跡切断時は True、継続時は False|
|FingerState|thumb, index, middle, ring, pinky|bool?|親指から小指の順。True は伸び、False は曲げ、None は不明。is True / is False で判定|
|SystemState|mode|Literal["standby", "keyboard", "mouse"]|現在の操作モード。初期値 standby|
||running|bool|セッション稼働中。初期値 True、終了・緊急停止で False|
||emergency_stopped|bool|緊急停止済み。初期値 False|
||camera_connected|bool?|接続 True、切断 False、仮データ・不明 None|

## 親指との接触を読む

`frame.right` があるとき、`frame.right.finger_contacts.thumb_index is True` なら右手の親指と人差し指の先が近い。左右とも各組を毎フレーム独立に判定し、同時接触も許す。接触中は True が続く。クリックへの変換、長押し時間や感度は C が決める。手の消失や判定不明を指を離した操作として扱わない。

仮データで試す例

```python
from core.hand_state import FingerContacts, HandState
from core.mock_data import MockFrames

contacts = FingerContacts(thumb_index=True, thumb_middle=False)
frame = MockFrames().next(right=HandState("right", finger_contacts=contacts))
print(frame.right.finger_contacts.thumb_index)  # True
```

接触の見逃しを減らすため、MediaPipe のワールド座標で親指先（4）と各指先（8, 12, 16, 20）に加え、指先から隣の関節へ30%戻った点（掌幅の6%まで）も指の腹の近似として使う。奥行き差だけを0.65倍し、各組の最短距離を掌幅（5と17の距離）で割った値が画面の Dist。小さいほど近く、実寸ではない。

On/Off は暫定で 0.35 以下を接触、0.44 以上を離れ、その間は直前の判定を維持する。組ごとの設定は core/recognition.py の CONTACT_LIMITS。履歴がない中間域や計測できない場合は None。手の消失や500 msを超える追跡の中断で履歴をリセットする。皮膚の接触を直接測るものではなく、指の重なりで誤判定する場合がある。

## 暫定の座標・認識仕様

利用者から見た鏡像を基準とする。左上 (0,0)、右下 (1,1)、右と下が正。x は画像幅、y は高さで正規化する。未反転画像は A が x を 1-x に一度だけ変換し、左右ラベルを本人基準に揃える。B・C は再反転しない。掌の変位は今回の位置から前回の位置を引いた値で、速度でも画面ピクセルでもない。初回・再検出時や比較不能時は None。

### カメラからの受け渡し

[起動方法](../README.md#カメラで手を確認する)。`examples/camera_preview.py` が鏡像にしてから MediaPipe に渡す。鏡像ではモデルの左右分類が逆になるため、`HandTracker.convert(result, timestamp_ms, mirrored=True)` が左右ラベルだけを補正する。座標・変位は再反転しない。既に本人基準のラベルを渡す場合は従来どおり引数を省略する。左右は画面上の位置で決めない。

- 骨格は手首（0）、親指から小指の順に各4点（1～20）。z は手首基準で手前が負、画像幅相当の相対単位。掌中心の測定値は手首と親指以外の付け根（0, 5, 9, 13, 17）の x, y の平均。
- カメラの微小な揺れを抑えるため、左右の掌を別々に、経過時間に応じて指数平滑化する。前回の出力と測定値との距離が大きいほど新しい値を優先し、正規化座標で距離 0.02 以上なら測定値をそのまま使う。小さな動きには追従の遅れが生じる。初回と追跡リセット時は履歴を使わない。
- movement_delta は平滑化後の palm_position 同士の差。指の骨格・角度・接触判定や MockFrames は補正対象外。マウス感度と操作の判定は引き続き C が調整する。
- 左右の分類スコアが 0.6 未満なら採用しない。同じ側に複数の候補があれば最高スコアを採用。初回、消失後、前回から 500 ms 超のときは tracking_reset=True、movement_delta=None。
- finger_angles は各指4点のうち中央2関節の内角を付け根側から順に格納する。MediaPipe の3次元ワールド座標から計算し、小さい方が145度以上なら伸び、130度以下なら曲げ、間は None。ワールド座標がなければ角度も指の状態も不明。閾値は暫定で、親指の向きや指の重なりによって誤判定があり得る。
- is_stable と stable_duration_ms は未実装のため None。実際の操作に使う前に左右判定や安定性の確認が必要。

## 仮データ

core.mock_data.MockFrames() は系列ごとに一度生成する。next(*, left: HandState? = None, right: HandState? = None, step_ms: int = 33) -> HandFrame は番号 0 から始まり、仮時刻を正の step_ms ずつ進める。毎回両手の入力を指定し、省略した手は消失扱い。位置が揃えば差を自動計算し、継続中は明示した movement_delta が優先。初回・再検出・明示的な tracking_reset=True では変位を破棄する。前回の出力をそのまま渡すとリセット指定も引き継ぐため、入力用の HandState を使う。

```python
from core.hand_state import FingerState, HandState
from core.mock_data import MockFrames

frames = MockFrames()
left = HandState("left", FingerState(thumb=False, index=True, ring=None))
right = HandState("right", palm_position=(0.4, 0.5))
first = frames.next(left=left, right=right)
moving = frames.next(left=left, right=HandState("right", movement_delta=(0.1, 0.0)))
lost = frames.next(left=left)
again = frames.next(left=left, right=right)
```

## 入力と安全管理

core.input_controller の Recorder() を作り、with InputController(log) as io で使う（log は Recorder インスタンス）。省略時も記録のみ。log.events は (操作名, 引数...) のリストで、単発・同時押しも押下と解放に展開する。モードと押下履歴の食い違いを避けるため、別の mode_manager は設けず io が一括管理する。io.state は SystemState。

|呼び出し|戻り値・動作|
|---|---|
|set_mode(mode: Mode)|bool。変更時に全解放。停止済みなら False。不正なモードは ValueError|
|update(frame: HandFrame, *, camera_connected: bool? = None)|bool。入力可能なら True。手なし、片方でも消失、追跡リセット、切断時は全解放してそのフレームを禁止|
|key_press(key: str), key_release(key: str)|bool。押下を維持、指定キーを解放|
|key_tap(key: str), key_combo(keys: list[str])|bool。単発、または順に押し逆順に解放。既に保持中のキーを維持|
|mouse_move(dx: int, dy: int), mouse_move_to(x: int, y: int)|bool。相対移動、絶対移動。Windows 画面座標 px、右・下が正|
|mouse_press(button: str), mouse_release(button: str), mouse_click(button: str)|bool。長押し、解放、単発|
|mouse_scroll(dx: int, dy: int)|bool。横・縦のスクロール段数。右・上が正、実際の量は OS 設定依存|
|release_all()|None。管理中の押下を逆順に解放。失敗時も残りを試し、停止して ExceptionGroup を送出。失敗した項目は再試行可能|
|emergency_stop()|None。停止を固定し、待機・全解放。解除 API は設けず明示的な新規起動が必要|

キーは半角小文字 a～z、数字、ctrl / shift / alt / enter / space / backspace / tab / esc / left / right / up / down / delete。ボタンは left / middle / right。F12 は停止専用。操作の True は受付を示し、重複押下・未保持の解放は何もしない。待機中、別モード、停止中、有効フレームなしでは False。OS への到達保証はない。送信例外は停止・解放して伝播する。

### フレームの順序と再接続

- 同じ io では frame_id と timestamp_ms をともに非負で厳密に増加させる。片方でも前回以下なら全解放し、次の有効な update まで操作を拒否する。待機・消失・追跡リセット・切断中も順序を記録し、モード変更では履歴を消さない。再接続時も A が番号と時計を継続する。
- カメラ使用時は最初から camera_connected=True を渡す。切断通知 False は重複フレームでも有効。None は前回の接続状態を維持し、切断後は新しいフレームと明示的な True が揃うまで再開しない。切断中に渡したフレームへの True の付け直しも不可。追跡リセット時は従来どおりその回の入力を見送る。
- Windows 実入力のカメラ使用時は取得時点の time.monotonic_ns() // 1_000_000 を timestamp_ms に使う。番号が新しくても切断通知以前の取得、未来時刻、取得から500 ms超のフレームを拒否する。500 ms は処理遅延の実測前の暫定上限。記録用でも InputController(log, clock_ms=ミリ秒を返す関数) で同じ検証ができる。仮データは従来どおり接続引数を省略し、仮時刻の順序のみを検証する。

取得自体が止まる場合は呼び出し元が例外処理で with を抜けるか emergency_stop() を呼ぶ。時刻判定は update 時のみ行う。通常終了・例外終了では with を抜ける際に解放する。プロセス強制終了、フリーズ、OS が入力を拒否した場合は解放を保証できない。

## Windows 専用の手動確認（未実施）

実入力は core.windows.windows_input() の with 内だけで使用する。pynput はキーボードとマウスの制御と F12 監視を一つの依存で扱えるため採用。監視はこのセッション内だけで、キー内容は記録しない。F12 自体は他アプリにも届き得る。

1. 作業を保存し、他アプリを閉じて通常権限の空の端末にフォーカスする。次のコマンドを順に実行する。
2. SEND を入力して Enter を押すと x を1回送り、ポインターを右に10 px 移動する。端末からフォーカスを移さない。
3. 10秒以内に物理 F12 を押し、停止後のモード変更結果が False であることを確認する。入力欄の x を消し Enter で終了する。タイムアウトは成功扱いにしない。
4. 長押し中の解放、同時押し、ドラッグ、スクロール、DPI・複数画面の挙動はこの確認の対象外。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m examples.manual_windows
```

## Windows 検証記録

Windows 10.0.26300、Python 3.13.14。-S で外部パッケージを読み込まずに確認した。

|実行コマンド|結果|
|---|---|
|python -S -m unittest discover -s tests -v|既存9件とフレーム順序・切断・取得時刻の回帰5件。F12 と Windows デバイスは代替オブジェクトで検証|
|python -S -m examples.keyboard_example|両手の状態と押下・解放4件を記録|
|python -S -m examples.mouse_example|変位と移動・押下・解放3件を記録|
|.\.venv\Scripts\python.exe -m pip check|依存関係の不整合なし|

仮想環境で pynput 1.8.2 の import、両 Controller の生成、F12 と対応キー名を確認。実機送信、実際のフック動作は未検証。

カメラ追加後は `python -S -m unittest discover -s tests` で既存14件と認識変換4件が成功。内蔵カメラで `--frames 300` を実行し、手あり8フレーム、両手0フレーム。手を映していた時間は不明で、検出精度の測定値ではない。左右の同時検出はテスト画像で確認した。
