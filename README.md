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

## カメラなしで試す

Python 3.11 以上でリポジトリ直下から実行してください。追加パッケージは不要です。サンプルは操作を記録するだけです。

```powershell
python -m examples.keyboard_example
python -m examples.mouse_example
python -m unittest discover -s tests -v
```

[共有仕様・安全機能・検証手順](docs/interface.md) を参照してください。
