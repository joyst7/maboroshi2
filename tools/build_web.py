# -*- coding: utf-8 -*-
"""
ブラウザ版を2つ作る。
  1. 教室・GitHub Pages 用（日本語だけ）   → このフォルダの index.html
  2. itch.io 用（日本語 / English を選べる） → ../maboroshi_itch/ に index.html と zip

使いかた（このフォルダの1つ上で）:
  python3 maboroshi/tools/build_web.py

pyxel コマンドが使えること。作業用のフォルダは一時フォルダに作って、終わったら消す。
"""
import base64
import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # maboroshi/
ITCH_DIR = os.path.join(os.path.dirname(HERE), "maboroshi_itch")
LICENSE_LINE = ("<!-- Powered by Pyxel (MIT License) - "
                "https://github.com/kitao/pyxel/blob/main/LICENSE -->")


def build(files, title, patch=None):
    """files: [(元のファイル名, 中に入れる名前)]。patch: maboroshi.py の書き換え。HTML の中身を返す。"""
    work = tempfile.mkdtemp()
    try:
        app = os.path.join(work, "maboroshi")
        os.makedirs(app)
        for name in files:
            shutil.copy(os.path.join(HERE, name), os.path.join(app, name))
        if patch:
            path = os.path.join(app, "maboroshi.py")
            src = open(path, encoding="utf-8").read()
            new = patch(src)
            assert new != src, "書き換えが効いていない"
            open(path, "w", encoding="utf-8").write(new)
        subprocess.run(["pyxel", "package", "maboroshi", "maboroshi/maboroshi.py"],
                       cwd=work, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["pyxel", "app2html", "maboroshi.pyxapp"],
                       cwd=work, check=True, stdout=subprocess.DEVNULL)
        html = open(os.path.join(work, "maboroshi.html"), encoding="utf-8").read()
        # 中に入ったファイルが、手元（と書き換え）のとおりか確かめる
        b64 = re.search(r'base64: "([^"]+)"', html).group(1)
        z = zipfile.ZipFile(io.BytesIO(base64.b64decode(b64)))
        for name in files:
            want = open(os.path.join(app, name), "rb").read()
            assert z.read("maboroshi/" + name) == want, name
        head = f'<!doctype html>\n{LICENSE_LINE}\n<meta charset="utf-8">\n<title>{title}</title>\n'
        assert html.startswith("<!doctype html>\n")
        return html.replace("<!doctype html>\n", head, 1)
    finally:
        shutil.rmtree(work)


def main():
    # 1. 教室・GitHub Pages 用（いままでどおり、日本語だけ）
    html = build(["maboroshi.py", "maboroshi.pyxres"], "ほりほりナポ")
    open(os.path.join(HERE, "index.html"), "w", encoding="utf-8").write(html)
    print("pages:", os.path.join(HERE, "index.html"))

    # 2. itch.io 用（タイトルで 日本語 / English を選べる。最初はブラウザの言語に合わせる）
    html = build(["maboroshi.py", "maboroshi.pyxres", "lang_en.py"], "HoriHori Napo",
                 patch=lambda s: s.replace("\nLANG_SELECT = False\n", "\nLANG_SELECT = True\n", 1))
    os.makedirs(ITCH_DIR, exist_ok=True)
    index = os.path.join(ITCH_DIR, "index.html")
    open(index, "w", encoding="utf-8").write(html)
    zpath = os.path.join(ITCH_DIR, "horihori_napo_web.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(index, "index.html")
        z.write(os.path.join(HERE, "THIRD_PARTY_LICENSES.md"), "THIRD_PARTY_LICENSES.md")
    print("itch :", zpath)


if __name__ == "__main__":
    main()
