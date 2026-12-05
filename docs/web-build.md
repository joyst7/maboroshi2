# ブラウザで遊ぶ版

リポジトリ直下の `index.html` は `maboroshi.py` と `maboroshi.pyxres` を丸ごと埋め込んだ
1ファイル完結の HTML。開けばブラウザで遊べる。

## 作り直しかた

ゲーム本体を変更したら、リポジトリの1つ上のフォルダで次を実行する。

```sh
python3 maboroshi/tools/build_web.py
```

これで2つ同時にできる。

- 教室・GitHub Pages 用（日本語だけ）→ このリポジトリの `index.html`
- itch.io 用（タイトルで 日本語 / English を選べる）→ `../maboroshi_itch/horihori_napo_web.zip`

中でやっていること:

1. 必要なファイルだけを一時フォルダに置いて `pyxel package` → `pyxel app2html`
   （リポジトリのフォルダをそのまま渡すと docs/ や .git まで入って大きくなる）
2. 先頭に Pyxel のライセンス表示・文字コード・タイトルを入れる
3. 埋め込まれたファイルが手元と同じか確かめる
4. itch.io 版だけ `LANG_SELECT = True` に書き換えて、`lang_en.py` も一緒に入れる

## 置き場所

GitHub Pages はブランチ直下か `/docs` しか公開フォルダに選べないため、
`index.html` はリポジトリの直下に置いてある。

## 注意

Pyxel 本体を `https://cdn.jsdelivr.net/gh/kitao/pyxel@2.9.8/wasm/pyxel.js`
から読み込むので、オフラインでは動かない。
