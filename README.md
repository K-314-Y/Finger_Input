# Finger_Input

Finger_Inputは、PC内蔵カメラで手や指の動きを認識し、物理キーボードやマウスの代わりにPCを直接操作するソフトウェアです。技育CAMP2026 ハッカソン Vol.8に向けて開発しています。

## 主な機能（開発予定）

- 両手の指の曲げ伸ばしを認識
- 左手で子音、右手で母音を指定する日本語入力
- Enter・Space・Backspaceなどの特殊キーと複数キーの同時入力
- 指の形と手の移動によるカーソル操作、クリック、ドラッグ、スクロール
- 指の形による操作モードの切り替え、F12による緊急停止

## 開発環境

- OS: Windows
- 言語: Python
- 使用機器: PC内蔵カメラ
- 使用予定ライブラリ: MediaPipe、OpenCVなど

## 担当・ブランチ

| ブランチ | 担当 |
| --- | --- |
| `basement` | 共通基盤・手の認識・PC入力・統合 |
| `keyboard` | 文字・キーボード入力 |
| `mouse` | マウス操作 |
| `main` | 統合済みのコード |

共通基盤が認識データとPC入力機能を提供し、キーボード・マウス機能をそれぞれ開発します。変更は担当ブランチで行い、Pull Requestで統合します。

## 開発状況

共通基盤と仮データでキーボード・マウスの開発を開始できます。カメラ認識と操作ジェスチャーは未実装です。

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
