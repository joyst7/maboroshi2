# ほりほりナポ

採掘クリッカー。主人公はピンク髪のナポ。前作 v5 をもとに、B6F〜B10F のボーナスステージとやりこみ要素を足した完成版。

地面のいちばん下にあるという「まぼろしの石」を目指して、ナポがほりほり掘り進む。
掘った鉱石で まじょ のお店からピッケルや道具を買い、どんどん強くなって下へ進む。
（旧題「ナポの幻鉱 -MABOROSHI-」）

## ブラウザで遊ぶ

https://joyst7.github.io/maboroshi2/

`index.html` はゲーム本体とリソースを埋め込んだ1ファイル完結のビルド。
作り直しかたは [docs/web-build.md](docs/web-build.md) を参照。

## 操作

| キー | |
|---|---|
| 矢印 | 移動 |
| Z | 採掘・決定 |
| X | ひと休み（プレイ中）・もどる。ひと休みから中断してタイトルへ戻れる |
| C | みせ（←→ で売り場を切り替え） |
| V | 怪しい薬を飲む |
| M | BGM の切り替え |
| R | もう一度（クリア後） |

キーボードの下の段 Z・X・C・V だけで遊べます。ハシゴは、上に立って Z で降ります。

中断すると、タイトルの「つづきから」でその階の入口から再開できる（再開したらセーブは消える）。
最高ランクと最速タイムはタイトルに残る。
タイトルの「じっせき」で、実績（18個）の一覧が見られる。裏技を使った回は実績にならない。

スマホのブラウザでは、画面に出る仮想パッドで遊べる。
十字キー=移動、下ボタン=ほる(Z)、上=みせ(S)、左=くすり(C)、右=はしご(X)、START=ひと休み／もう一度(R)、BACK=BGM(M)。

## ファイル

| ファイル | 役割 |
|---|---|
| `maboroshi.py` | ゲーム本体。`python3 maboroshi.py` で起動 |
| `build_assets.py` | スプライト生成。実行すると `maboroshi_seed.pyxres` を書き出す（種。本物は下記） |
| `maboroshi.pyxres` | スプライトリソース。`pyxel edit maboroshi.pyxres` で編集可 |
| `lang_en.py` | 英語のテキスト。itch.io 版でタイトルから 日本語 / English を切り替えられる |
| `tools/build_web.py` | ブラウザ版を作る。教室用（日本語だけ）の `index.html` と、itch.io 用の zip を一度に作る |
| `docs/design_v2.md` | 設計メモ。やりたいこと整理から数値バランスの検証まで |
| `docs/web-build.md` | ブラウザ版の作り直しかた |

## 動かす

```sh
pip install pyxel
python3 maboroshi.py
```

## アセットを作り直す

```sh
python3 build_assets.py       # maboroshi_seed.pyxres を再生成（種）
pyxel edit maboroshi.pyxres   # 本物を手で描き直す
```

## 配布ビルド

```sh
pyxel package . maboroshi.py   # maboroshi.pyxapp
pyxel app2html maboroshi.pyxapp   # maboroshi.html
```

## ライセンス

本作は [Pyxel](https://github.com/kitao/pyxel)（MIT License）で作られています。
著作権表示とライセンス全文は [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) を参照。
