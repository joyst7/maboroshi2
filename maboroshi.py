# -*- coding: utf-8 -*-
"""
================================================================================
  ほりほりナポ   採掘クリッカー  (Pyxel)
================================================================================
  操作:
    矢印キー ... 移動
    Z ......... 採掘（押しっぱなしで自動連打。手動連打はそれより速く掘れる）
    X ......... ひと休みメニュー（中断してタイトルへ戻れる）／もどる
    C ......... ショップ
    V ......... 怪しい薬を飲む
    ハシゴ ...... 上に立って Z で降りる（いちばん底だけ確認あり）
    M ......... BGM ON/OFF
    R ......... リスタート（クリア後）
    （キーボードの下の段 Z X C V だけで遊べる。旧キーの S・Enter・ESC も動く）
    ESC ....... 終了（タイトル画面で）

  遊び方:
    鉱石を掘って資源とEXPを稼ぎ、ショップでピッケルと能力を強化する。
    各階層には「幻の鉱床」が現れる。よく見かけるが、誰も壊したことがない。
    その階層の幻を砕くと下へのハシゴが開く。B5Fの幻を砕けばクリア。
================================================================================
"""

import json
import math
import os
import random
import re
import sys

import pyxel

# ==============================================================================
#  スマホ・ゲームパッド対応
#    ブラウザ版は Pyxel が画面に仮想パッド（十字キー＋丸い4ボタン＋START/BACK）を出す。
#    ゲーム側は pyxel.btn(キー) でキーボードしか見ていないので、ここで
#    「そのキーに対応するパッドのボタン」も押されたことにする。ゲーム本体は無改造。
#      十字キー = 矢印    下ボタン = Z(ほる)    右 = X(休む/もどる)
#      左 = C(みせ)       上 = V(くすり)        START = R(休む/もう一度)  BACK = M(BGM)
# ==============================================================================
_PAD = {
    pyxel.KEY_UP: (pyxel.GAMEPAD1_BUTTON_DPAD_UP,),
    pyxel.KEY_DOWN: (pyxel.GAMEPAD1_BUTTON_DPAD_DOWN,),
    pyxel.KEY_LEFT: (pyxel.GAMEPAD1_BUTTON_DPAD_LEFT,),
    pyxel.KEY_RIGHT: (pyxel.GAMEPAD1_BUTTON_DPAD_RIGHT,),
    pyxel.KEY_Z: (pyxel.GAMEPAD1_BUTTON_A,),
    pyxel.KEY_X: (pyxel.GAMEPAD1_BUTTON_B,),
    pyxel.KEY_C: (pyxel.GAMEPAD1_BUTTON_X,),
    pyxel.KEY_V: (pyxel.GAMEPAD1_BUTTON_Y,),
    pyxel.KEY_R: (pyxel.GAMEPAD1_BUTTON_START,),
    pyxel.KEY_M: (pyxel.GAMEPAD1_BUTTON_BACK,),
}
_raw_btn, _raw_btnp, _raw_btnr = pyxel.btn, pyxel.btnp, pyxel.btnr


def _touch_device():
    """ブラウザ版でタッチ操作の端末か。デスクトップ版（js が無い）は False。"""
    try:
        from js import window
        return bool(window.matchMedia("(pointer: coarse)").matches)
    except Exception:
        return False


PAD_UI = _touch_device()    # True の間は、操作の表示を「Z」でなく「▼」などに切り替える


def _pad_hit(raw, key, *extra):
    global PAD_UI
    for b in _PAD.get(key, ()):
        if raw(b, *extra):
            PAD_UI = True
            return True
    return False


def _btn(key):
    return _raw_btn(key) or _pad_hit(_raw_btn, key)


def _btnp(key, hold=None, repeat=None):
    if hold is None:
        return _raw_btnp(key) or _pad_hit(_raw_btnp, key)
    return _raw_btnp(key, hold, repeat) or _pad_hit(_raw_btnp, key, hold, repeat)


def _btnr(key):
    return _raw_btnr(key) or _pad_hit(_raw_btnr, key)


pyxel.btn, pyxel.btnp, pyxel.btnr = _btn, _btnp, _btnr

#   パッドの丸ボタンの並び（上=V 左=C 右=X 下=Z）。画面の操作表示で、押す場所を光らせる
PAD_DOT = {"V": (6, 1), "C": (2, 5), "X": (10, 5), "Z": (6, 9)}   # キャップ内の位置
PAD_NAME = {"Z": "▼", "X": "▶", "C": "◀", "V": "▲", "R": "START", "M": "BACK"}


def kn(key):
    """操作の名前。キーボードなら "Z"、パッドなら "▼" のように返す。"""
    return PAD_NAME.get(key, key) if PAD_UI else key

# ==============================================================================
#  画面レイアウト
#    盤面(FIELD)とUI帯を完全に分離する。鉱石や数字がテロップに重ならないように、
#    盤面の描画はクリップ領域で切り取る。
# ==============================================================================
SCREEN_W = 256
SCREEN_H = 256
FPS = 30

UI_TOP_H = 30                  # 上部の情報帯
FIELD_TOP = UI_TOP_H
FIELD_BOTTOM = 194             # ここから下は下部コマンド帯
UI_BOTTOM_Y = FIELD_BOTTOM

# 下部コマンド帯の各行のY座標
ROW_PH1 = 197                  # 幻の鉱床: 名前とゲージ
ROW_PH2 = 212                  # 幻の鉱床: 残り時間と必要時間
ROW_INFO = 226                 # メッセージ / コンボ / バフ
ROW_HINT = 241                 # 操作ヒント

# ==============================================================================
#  ゲーム定数
# ==============================================================================
MAX_ORE_ON_SCREEN = 7
#   深層の「鉱床ニョキニョキ」で増える分。上限だけ上げても、湧く速さが
#   22フレームに1個のままだと画面が埋まらない（終盤は即座に砕けるため）。
#   1回のスポーンで複数湧かせて、初めて画面が鉱石で埋まる。
VEIN_PER_SPAWN = 3             # 何レベルごとに1回のスポーン数が増えるか
ORE_SPAWN_INTERVAL = 22
ORE_LIFETIME_MIN = 25 * FPS
ORE_LIFETIME_MAX = 50 * FPS

MINE_REACH = 9
OUTLINE_COL = 1                # 図形描画のときの輪郭色

# --- 裏技 ---------------------------------------------------------------------
#   プレイ中に 上 上 下 下 右 左 右 左 B A と入力すると所持金が増える。
#   バランスを見るたびに ORE_TYPES の値を書き換えていると、その値がそのまま
#   コミットされて計測が汚れる（実際に2度やった）。最初から仕込んでおけば
#   コードを触らずに試せるので、事故そのものが起きなくなる。
#   昔のゲームの裏技コマンドと同じノリなので、見つけた人はそのまま使ってよい。
# --- 掘った数の節目 -----------------------------------------------------------
#   店に気づかず、ただ掘り続けるだけで遊ぶ人がいる。実際に木のピッケルのまま
#   レベルアップだけで B1F を抜けた子がいた。そういう遊び方にも飴が届くように、
#   店を通さない伸び方をここに置く。ゴールドだと店を知らない人には意味がないので、
#   攻撃力そのものを伸ばす。
MINED_STEP = 100           # 何個ごとに節目にするか
MINED_STEP_ATK = 6         # 節目1回あたりの攻撃力

# --- ダメージ表示 -------------------------------------------------------------
#   採掘速度が上がると毎秒18回まで振れる。ポップアップの寿命は18フレームなので
#   常時11個が同じ場所に重なり、1発いくらなのかまったく読めなくなる。
#   さらにHPバーとダメージ数字が1px差で重なっていて、バーも見えていなかった。
#   ただし「読めないほど数字が溢れる」爽快感も確かにあるので、正解は一つではない。
#   実機で D キーを押して切り替え、良かったものを既定にする。
TUNING_DMG = False
DMG_MODES = (
    ("全部出す", "all"),        # 従来どおり1発ごと。読めないが勢いはある
    ("まとめて出す", "accum"),   # 鉱石ごとに1つ、殴った分を足していく
    ("会心だけ", "crit"),        # 通常は数字なし。会心だけ跳ねる
    ("出さない", "none"),        # 数字なし。HPバーと粒子だけ
)
DMG_MODE = 0                   # 実機で選んだ結果、全部出すのが一番良かった
DMG_ACC_LIFE = 24              # まとめて表示のときの表示継続フレーム

CHEAT_CODE = "UUDDRLRLBA"
CHEAT_GOLD = 3000000
CHEAT_KEYS = {
    "U": pyxel.KEY_UP, "D": pyxel.KEY_DOWN,
    "L": pyxel.KEY_LEFT, "R": pyxel.KEY_RIGHT,
    "B": pyxel.KEY_B, "A": pyxel.KEY_A,
}

WALK_STRIDE = 14.0             # 何px進むごとに一歩ぶん体が上下するか
                               #   短すぎると毎フレーム跳ねて振動に見える
COMBO_TIMEOUT = 20
COMBO_MAX = 100

PHANTOM_LIFETIME_MIN = 32 * FPS
PHANTOM_LIFETIME_MAX = 78 * FPS
PHANTOM_COOLDOWN = 18 * FPS
PHANTOM_SPAWN_CHANCE = 0.4

# --- 撃破済みの階でのボス再出現（低層ループ対策）-------------------------------
#   ボスは撃破後も湧き、破格の報酬をくれる。そのため階を進まず狩り続けるのが
#   正規ルートを食うほど強かった（B4Fで毎分240万＝通常採掘の約30倍）。
#   ただし完全に潰すのではなく、「基本は進む方が得。ただし運を積めば話は別」にする。
#   周期の大半はクールタイムなので、確率だけでなく待ち時間と報酬も一緒に絞る。
#   運はこの3つ全部に効く。だから運を極めた者だけ低層ループが最高効率に戻る。これは内緒。
PHANTOM_RESPAWN_CHANCE = 0.10
PHANTOM_RESPAWN_LUCK = 0.012          # 運1につき出現率
PHANTOM_RESPAWN_COOLDOWN = 45 * FPS
PHANTOM_RESPAWN_LUCK_COOL = 1.4 * FPS  # 運1につき待ちを短縮
PHANTOM_REPEAT_REWARD = 0.12          # 2体目の報酬の割合
PHANTOM_REPEAT_LUCK = 0.015           # 運1につき割合を戻す
#   同じ階で狩るほど取り分が減る。これが無いと、絞っても無限に回せる蛇口のままになる。
#   減衰0.55だと、居座って得られる合計は「ボス報酬 x 割合 x 1.8」で頭打ちになり、
#   運を極めても最終ピッケル1本ぶんには届かない。ボーナスであって金策にはならない。
PHANTOM_REPEAT_DECAY = 0.55
PHANTOM_WARN_TIME = 10 * FPS

# --- 怪しい薬 -----------------------------------------------------------------
#   旧「強化薬」。5倍20秒は強すぎた。最終ピッケルより安いのに、装備なしで
#   最終ボスを殴り倒せてしまう。バイキルトが2倍であることを思えば、5倍も4倍も狂っている。
#   そこで 1.5〜3.0倍の4段階に刻み、飲むまで効き目が分からないようにする。
#   計算ずくのブースト運用ができなくなり、ボス前の一杯が博打になる。
#   運は「良い段が出る確率」と「効き目の長さ」の両方に効く。
#   倍率の数字は出さない。飲んだときの言葉だけで「これは当たりだ」と分かればいい。
#
#   【設計ルール】薬の最大倍率は、幻のピッケルの伸び(220/75 = 2.93倍)を超えない。
#   薬は積み上げた火力の全部に掛かるので、倍率が大きいとゲーム最高額の買い物を
#   19分の1の値段の消耗品が上回ってしまい、ピッケルを買う意味が消える。
#   ここを超えない限り「薬を飲めばクリア」にはならない。
#
#   最上段は運が一定以上のときだけ抽選に現れる。運を積んだ者だけが引ける絶頂。
#   運が最大に近づくと最下段は抽選から消える（ハズレを引かなくなる）。
POTION_JACKPOT_LUCK = 8
POTION_TIERS = (
    # (倍率, 基本の重み, 運1あたりの重み, この運より下では出ない)
    (1.3, 46, -3.0, 0),
    (1.6, 32, -0.8, 0),
    (1.9, 17, 1.0, 0),
    (2.2, 5, 1.5, 0),
    (2.6, 2, 1.6, POTION_JACKPOT_LUCK),
)
POTION_SEC_MIN = 10
POTION_SEC_MAX = 22
POTION_LUCK_SEC = 0.05     # 運が高いほど長い方に寄る
POTION_PER_FLOOR = 3       # 1フロアで買える上限。まとめ買いは残すが青天井にはしない

# --- 画面の揺れ ---------------------------------------------------------------
#   毎フレーム乱数で座標をずらすと、掘り続けている間ずっと細かいノイズが乗って
#   画面酔いする。当たった向きへ一度だけ弾いて、あとは振幅を減らしながら往復させる。
#   通常ヒットと会心では揺らさない（頻度が高すぎて揺れっぱなしになるため）。
#   手応えは粒子・効果音・ポップアップ側で既に出している。
SHAKE_BREAK = 1.6          # 鉱石を砕いた
SHAKE_PHANTOM = 4.0        # 幻の鉱床を砕いた
SHAKE_HIT = 2.4            # 邪魔者に弾かれた
SHAKE_DECAY = 0.80         # 1フレームごとの減衰率
SHAKE_SPEED = 1.7          # 往復の速さ
SHAKE_MIN = 0.25           # これを下回ったら止める

# --- 邪魔者（坑道のコウモリ）---------------------------------------------------
#   鉱石も金も奪わない。仕事は「プレイヤーを1秒どかすこと」だけ。
#   どかされると COMBO_TIMEOUT の 0.67秒を割ってコンボが切れ、
#   火力が最大2倍から1倍に落ちる。HPよりもそちらが本当の罰。
#   加速を鈍くしてあるので、引きつけて横に避ければ曲がりきれずに通り過ぎる。
#   避けたら報われること。永久に追尾されると「避ける」が「延命」にしかならず、
#   ずっと逃げ続けるだけの作業になる。だから狙うのは一度きりの突進に限る。
#   突進が終われば舵を切らず、そのまま飛び抜けて画面の外へ消える。
#   追尾は「2秒で必ず去る」を守ったまま、その2秒の精度だけを段階で持つ。
#   緩すぎると、幻の鉱床が大きいせいで掘り判定を保ったまま数pxずれるだけで
#   避けられてしまい、避けることにコストが無くなる（＝ネコを買う価値も消える）。
#   狙いは「避けるなら掘り判定の外まで出て、コンボが切れる前に戻る」を強制すること。
#
#   ここの手触りは計算では出せなかった（シミュレーションを2通り書いて2回とも外した）ので、
#   実機で 1〜5 キーで切り替えて選んだ。結果、いちばん強い「鬼」を採用。
#   上手い人には「脳死で掘るな、1フロア3回被弾は駄目」という緩い条件にしかならず、
#   矢印キーに不慣れな人には本物の脅威になる。同じ数字が層ごとに別の意味を持つ。
#   PEST_PRESETS は深層(B6+)で段を上げるための梯子としても使える。
TUNING = False
PEST_PRESETS = (
    #  名前        当たり判定  舵が切れる距離  加速   速度倍率
    ("そのまま",        9,        20,        0.28,   1.00),
    ("少し強い",       11,        15,        0.32,   1.05),
    ("強い",           12,        11,        0.38,   1.12),
    ("かなり強い",      14,         8,        0.45,   1.20),
    ("鬼",             16,         6,        0.55,   1.30),
)
PEST_LEVEL = 4
PEST_CHASE_TIME = 2 * FPS  # これを過ぎたら狙うのをやめて飛び去る


def pest_tuning():
    """(名前, 当たり判定, 舵が切れる距離, 加速, 速度倍率)"""
    return PEST_PRESETS[PEST_LEVEL]
PEST_MAX_LIFE = 9 * FPS    # 何があっても消える保険
PEST_KNOCKBACK = 3.2
PEST_LEAVE_TIME = 3 * FPS  # 当てたあと去るまで

#   運は「出現間隔」と「予告の長さ」に効く。どちらも数値はUIに出さない。
PEST_LUCK_INTERVAL = 0.05  # 運1につき間隔 +5%
PEST_LUCK_WARN = 0.7       # 運1につき予告 +0.7フレーム

PLAYER_MAX_HP = 3
PLAYER_INVULN = 1 * FPS

# --- ほりほりネコ -------------------------------------------------------------
#   掘りは手伝わない。邪魔者を追い払い、たまに落とし物を見つけてくる。
#   ……が、本当の役目はそこではなく、坑道にネコがいるという、それだけのことにある。
#   守りにはクールタイムがあるので、群れには通用しない。万能にはしない。
#   値段は「金のピッケル(45000)を買うのが一段遅れる」ことを狙って置いてある。
#   速攻ビルドには割に合わず、運ビルドには落とし物ですぐ元が取れる。
#   つまりネコを買うかどうか自体が、どっちを目指すかの表明になる。
CAT_PRICE = 30000
CAT_SPEED = 1.9
CAT_FOLLOW_DIST = 17       # これより近ければ座って待つ
CAT_GUARD_R = 26           # この範囲に入った邪魔者に飛びかかる
CAT_GUARD_COOL = 5 * FPS
CAT_POUNCE_TIME = 10
CAT_FIND_INTERVAL = 20 * FPS
CAT_FIND_CHANCE = 0.35     # 落とし物を見つける確率。運1につき +0.03
CAT_FIND_LUCK = 0.03
#   深層限定。群れに囲まれるとネコのクールタイム5秒では捌ききれなくなるので、
#   その答えをネコ自身に持たせる。深層の鞭に対する、深層の飴。
CAT_BELL_PRICE = 1600000
CAT_BELL_COOL = 0.45       # クールタイムをこの割合まで縮める
CAT_STRIDE = 9.0           # 何px進むごとに足を踏みかえるか

ST_TITLE = 0
ST_PLAY = 1
ST_SHOP = 2
ST_CLEAR = 3
ST_INTRO = 4                   # はじめの お話（まじょの たのみごと）

# --- まじょ ------------------------------------------------------------------
#   坑道の入口でお店を開いている まじょ。ナポに幻の鉱石を取ってきてと頼み、
#   掘った鉱石を買い取って、その代わりに道具や薬を売ってくれる。
WITCH_ART = (
    "........000.....",
    ".......02220....",
    "......022220....",
    ".....0222220....",
    "....02222220....",
    "...0aaaaaaaa0...",
    ".00222222222200.",
    "..0hhffffffhh0..",
    "..0hf11ff11fh0..",
    "..0hfppffppfh0..",
    "..0hhff88ffhh0..",
    "..0h00ffff00h0..",
    "...02222222220..",
    "..02222aa22220..",
    "..022222222220..",
    "...0000000000...",
)
WITCH_COLS = {"0": 0, "2": 2, "a": 10, "h": 9, "f": 15, "1": 1, "p": 14, "8": 8}


def draw_pixel_art(art, cols, x, y, scale=1, flip=False):
    """文字で描いた絵を、scale 倍で描く。"""
    w = len(art[0])
    for j, row in enumerate(art):
        for i, ch in enumerate(row):
            c = cols.get(ch)
            if c is None:
                continue
            px = (w - 1 - i) if flip else i
            if scale == 1:
                pyxel.pset(x + px, y + j, c)
            else:
                pyxel.rect(x + px * scale, y + j * scale, scale, scale, c)


def draw_ore_icon(kind, cx, cy, scale=1):
    """鉱石の絵を (cx, cy) を中心に描く（タイトルやお話の飾り用）。"""
    if not HAS_SPRITES:
        t = ORE_TYPES[kind]
        pyxel.circ(cx, cy, 6 * scale, 0)
        pyxel.circ(cx, cy, 5 * scale, t["col"])
        return
    if kind in SPR_ORE:
        u, v = SPR_ORE[kind]
        remap = {}
    else:
        base, remap = SPR_ORE_RECOLOR[kind]
        u, v = SPR_ORE[base]
        pyxel.circ(cx, cy, 9 * scale, 0)
    for a, b in remap.items():
        pyxel.pal(a, b)
    pyxel.blt(cx - 8, cy - 8, 0, u, v, 16, 16, COLKEY, scale=scale)
    pyxel.pal()


#   お話の画面だけで使う、ナポの絵（16x16）。両足とも見えて、右手でピッケルを持つ。
#   ふちは黒。お話の背景（紺）の上でも輪郭が消えないように。
NAPO_INTRO_ART = (
    "......0000......",
    ".....0eeee0.....",
    ".....08ee80.....",
    "...0008888000...",
    "..0eeeeeeeeee0..",
    "..0ee8eeee8ee0..",
    "..0effffffffe0..",
    "..0efkffffkfe0..",
    "..0efkffffkfe0..",
    "..0ef8f88f8fe0..",
    "...0effffffe0...",
    "..0f07744770f0..",
    "...0f777777f0...",
    "....04444440....",
    "....07700770....",
    "....0f0..0f0....",
)
NAPO_INTRO_COLS = {"0": 0, "e": 14, "8": 8, "f": 15, "k": 1, "7": 7, "4": 4}


def draw_outlined_art(art, cols, x, y, scale):
    """文字で描いた絵を、まわりを黒でふちどってから描く。"""
    filled = {(i, j) for j, row in enumerate(art) for i, ch in enumerate(row) if ch in cols}
    for i, j in filled:
        for oi, oj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if (i + oi, j + oj) not in filled:
                pyxel.rect(x + (i + oi) * scale, y + (j + oj) * scale, scale, scale, 0)
    draw_pixel_art(art, cols, x, y, scale)


#   はじめの お話。1画面だけ。
INTRO_LINES = ("地面の いちばん下に、", "まぼろしの石が あるらしい。", "",
               "ナポは ピッケルを持って、", "ほりに 行くことにした。")

# --- 本編の終わり -------------------------------------------------------------
#   B5 をクリアした時点が、大多数のプレイヤーにとっての本編の終わり。
#   FLOORS の末尾＝クリア、にしてしまうと深層を足した瞬間に B5 が
#   ただの通過点になるので、本編の終わりを位置ではなく番号で持つ。
NORMAL_LAST = 4                # B5F

# --- クリア評価 ---------------------------------------------------------------
#   (この秒数未満なら, ランク記号, 称号, 深層へ潜れるか)
#   深層は「おすすめしない」枠。B5 で終える人が本編を遊び切ったことに変わりはない。
RANKS = [
    (8 * 60, "S", "伝説のほりほり名人", True),
    (12 * 60, "A", "熟練のほりほり名人", True),
    (18 * 60, "B", "一人前のほりほりナポ", False),
    (26 * 60, "C", "見習いナポ", False),
    (10 ** 9, "D", "ほりほり修行中のナポ", False),
]
DEEP_GATE_SEC = RANKS[1][0]    # ここを切ると深層へ行ける（Aランク）
CHEAT_RANK = ("-", "うらわざで クリア")   # 裏技を使った回はランクを付けない


# ==============================================================================
#  セーブ
#    中断セーブ: 一時停止メニューから「中断してタイトルへ」を選んだときだけ書く。
#      「つづきから」で読み込んだ瞬間に消すので、保存→薬を飲む→ハズレなら
#      強制終了、で薬を引き直すことはできない。強制終了した回の進行は消える。
#      再開はその階の入口から。画面上の鉱石や邪魔者は保存しない。
#    記録: 最高ランクと最速タイム。ずっと残す。裏技を使った回は記録しない。
#    置き場所: デスクトップ版は pyxel.user_data_dir（Windows なら AppData 配下）、
#      ブラウザ版はブラウザの localStorage。
# ==============================================================================
SAVE_VENDOR = "napodot"
SAVE_APP = "maboroshi"
SAVE_VERSION = 1
IS_WEB = sys.platform == "emscripten"


def _store_path(name):
    return os.path.join(pyxel.user_data_dir(SAVE_VENDOR, SAVE_APP), name + ".json")


def store_load(name):
    try:
        if IS_WEB:
            from js import window
            raw = window.localStorage.getItem(f"{SAVE_APP}.{name}")
            if raw is None:
                return None
        else:
            path = _store_path(name)
            if not os.path.exists(path):
                return None
            with open(path, encoding="utf-8") as fp:
                raw = fp.read()
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("v") != SAVE_VERSION:
        return None
    return data


def store_save(name, data):
    data = dict(data, v=SAVE_VERSION)
    try:
        raw = json.dumps(data, ensure_ascii=False)
        if IS_WEB:
            from js import window
            window.localStorage.setItem(f"{SAVE_APP}.{name}", raw)
        else:
            path = _store_path(name)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                fp.write(raw)
            os.replace(tmp, path)     # 書きかけで落ちても前のファイルが壊れない
        return True
    except Exception:
        return False


def store_delete(name):
    try:
        if IS_WEB:
            from js import window
            window.localStorage.removeItem(f"{SAVE_APP}.{name}")
        else:
            path = _store_path(name)
            if os.path.exists(path):
                os.remove(path)
    except Exception:
        pass


# --- 実績 -------------------------------------------------------------------
#   (キー, 名前, 条件, ひみつ)。ひみつ の実績は、ボーナスステージに一度入るまで
#   名前も条件も「？？？」にしておく。ボーナスステージの存在そのものが驚きなので。
#   裏技を使った回は、どの実績も解除しない。
ACHIEVEMENTS = [
    ("first_boss", "はじめの一撃", "B1F のボスを砕く", False),
    ("clear", "まぼろしの石", "B5F のまぼろしの岩を砕く（クリア）", False),
    ("rank_c", "見習い卒業", "Cランク以上でクリア", False),
    ("rank_b", "一人前のナポ", "Bランク以上でクリア", False),
    ("rank_a", "熟練のほりほり", "Aランク以上でクリア", False),
    ("rank_s", "伝説のほりほり", "Sランクでクリア", False),
    ("no_potion", "薬いらず", "怪しい薬を飲まずにクリア", False),
    ("no_down", "無傷の採掘", "一度も力尽きずにクリア", False),
    ("cat", "ネコと出会う", "ほりほりネコを連れていく", False),
    ("combo", "100コンボ", "コンボを100までつなぐ", False),
    ("regular", "常連さん", "3回クリアする", False),
    ("jackpot", "頭の芯が灼ける", "怪しい薬で最高の当たりを引く", False),
    ("deep", "その先へ", "ボーナスステージへ潜る", True),
    ("bell", "鈴の音", "ネコに鈴をつける", True),
    ("deep_end", "坑道の底", "B10F の主を砕いて地上へ帰る", True),
    ("bonus_rush", "駆け抜け", "ボーナスステージを8分以内で踏破", True),
    ("badges", "コレクター", "バッジを3つそろえる", True),
    ("maxed", "完全制覇", "レベル上限に到達する", True),
]
ACH_NAME = {k: n for k, n, _, _ in ACHIEVEMENTS}
TOAST_TIME = 80
BONUS_RUSH_SEC = 8 * 60        # 実績「駆け抜け」: ボーナスステージをこの秒数未満で


def rank_order(mark):
    """ランク記号の強さ。小さいほど良い。"""
    marks = [r[1] for r in RANKS]
    return marks.index(mark) if mark in marks else len(marks)


# ==============================================================================
#  日本語フォント
#    Pyxel同梱の12pxフォントを使う。10pxより明らかに読みやすい。
# ==============================================================================
def load_jp_font():
    base = os.path.dirname(os.path.abspath(pyxel.__file__))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base, "examples", "assets", "umplus_j12r.bdf"),
        os.path.join(base, "examples", "assets", "umplus_j10r.bdf"),
        os.path.join(here, "assets", "umplus_j12r.bdf"),
        os.path.join(here, "umplus_j12r.bdf"),
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return pyxel.Font(path)
            except Exception:
                continue
    return None


FONT = None
FONT_H = 12

# ==============================================================================
#  スプライト（maboroshi.pyxres の中の座標）
#    build_assets.py で生成する。Pyxel Editor で直接描き直してもよい。
#      pyxel edit maboroshi.pyxres
# ==============================================================================
RES_FILE = "maboroshi.pyxres"
HAS_SPRITES = False

SPR_MINER = [(0, 0), (16, 0)]          # 立ち / 振り  16x16
SPR_ORE = {                            # 16x16
    "copper": (0, 16), "iron": (16, 16), "silver": (32, 16),
    "gold": (48, 16), "gem": (64, 16),
}
SPR_PHANTOM = [(0, 32), (24, 32)]      # 24x24 明滅の2枚
SPR_FLOOR = [(i * 8, 56) for i in range(4)]   # 8x8
SPR_RUBBLE = [(32 + i * 8, 56) for i in range(3)]
SPR_WALL = (56, 56)
SPR_LADDER = (0, 64)                   # 16x24
COLKEY = 0

#   専用の絵をまだ描いていない鉱石は、既存の絵の色だけを差し替えて使う。
#   図形描画に落とすと輪郭も影も無くなって、明らかに見劣りするため。
#   色が違えば別物として認識されるので、テイストは既存に揃えたままでよい。
#   Pyxel Editor で専用の絵を描いたら SPR_ORE に足すこと。そちらが優先される。
SPR_ORE_RECOLOR = {
    # 種類:      (下敷きにする鉱石, 元の色 -> 差し替える色)
    "bismuth": ("gem", {11: 12, 3: 5}),
    "shard": ("gem", {11: 14, 3: 2}),
    "abyss": ("gem", {11: 3, 3: 1}),
    "molten": ("gem", {11: 8, 3: 4}),
    "void": ("gem", {11: 2, 3: 1}),
    "primeval": ("gem", {11: 7, 3: 6}),
}


def load_resources():
    """スプライトを読み込む。見つからなければ図形描画にそのまま戻る。"""
    global HAS_SPRITES
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, RES_FILE), RES_FILE):
        if os.path.exists(path):
            try:
                pyxel.load(path)
                HAS_SPRITES = True
                return
            except Exception:
                pass
    HAS_SPRITES = False


# ==============================================================================
#  ことば（日本語 / English）
#    英語は lang_en.py にまとめてある。画面に文字を描く直前に、ここで訳す。
#    教室で使う版は日本語だけ。itch.io 版はビルドのときに LANG_SELECT を True にして、
#    タイトルで 日本語 / English を選べるようにする。
# ==============================================================================
LANG_SELECT = False
LANG = "ja"
try:
    import lang_en
except Exception:
    lang_en = None
_JA_RE = re.compile(r"[\u3000-\u30ff\u4e00-\u9fff\uff00-\uffef―]")
_TR_CACHE = {}
TR_MISSING = set()       # 訳が無かった日本語（確認用）


def tr(s):
    """いまの言語での表示。日本語のときや、日本語を含まない文字列はそのまま返す。"""
    if LANG == "ja" or lang_en is None or not s:
        return s
    r = _TR_CACHE.get(s)
    if r is None:
        r = _tr(s)
        if len(_TR_CACHE) > 3000:
            _TR_CACHE.clear()
        _TR_CACHE[s] = r
    return r


def _tr(s):
    if not _JA_RE.search(s):
        return s
    hit = lang_en.EN.get(s)
    if hit is not None:
        return hit
    for pat, tmpl in lang_en.PATTERNS:
        m = pat.match(s)
        if m:
            return tmpl.format(*[tr(g) for g in m.groups()])
    TR_MISSING.add(s)
    return s


def detect_lang():
    """はじめて遊ぶときの言語。ブラウザや PC の言語が日本語なら日本語、それ以外は英語。"""
    try:
        if IS_WEB:
            from js import window
            code = str(window.navigator.language or "")
        else:
            import locale
            code = (locale.getlocale()[0] or os.environ.get("LANG", ""))
        return "ja" if code.lower().startswith(("ja", "japanese")) else "en"
    except Exception:
        return "ja"


def set_lang(lang):
    global LANG
    LANG = lang
    _TR_CACHE.clear()
    _BIG_CACHE.clear()


def text(x, y, s, col):
    pyxel.text(x, y, tr(s), col, FONT)


def text_w(s):
    s = tr(s)
    if FONT is not None:
        return FONT.text_width(s)
    return len(s) * 4


def text_r(right_x, y, s, col):
    """右揃えで描画する。"""
    text(right_x - text_w(s), y, s, col)


def text_center(cx, y, s, col):
    text(cx - text_w(s) // 2, y, s, col)


def text_shadow(x, y, s, col, shadow=0):
    text(x + 1, y + 1, s, shadow)
    text(x, y, s, col)


def text_center_shadow(cx, y, s, col, shadow=0):
    text_shadow(cx - text_w(s) // 2, y, s, col, shadow)


def text_r_shadow(right_x, y, s, col, shadow=0):
    text_shadow(right_x - text_w(s), y, s, col, shadow)


_BIG_CACHE = {}


def text_big(cx, y, s, col, scale=3):
    """オフスクリーンに描いた文字を拡大転送する（内蔵の描画では拡大できないため）。"""
    s = tr(s)
    key = (s, col)
    img = _BIG_CACHE.get(key)
    if img is None:
        w = max(1, text_w(s) + 2)
        h = FONT_H + 3
        img = pyxel.Image(w, h)
        img.cls(0)
        img.text(1, 1, s, col, FONT)
        _BIG_CACHE[key] = img
    # blt の拡大は「元画像の中心」を基準に広がる。中心が cx、上端が y に来るよう置く。
    pyxel.blt(cx - img.width // 2, y + img.height * (scale - 1) // 2,
              img, 0, 0, img.width, img.height, 0, scale=scale)


_OUTLINE_DIRS = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))


def text_o(x, y, s, col, oc=0):
    """影付き文字。12pxフォントは線が1pxと細く、8方向にふちどると画数の多い字の
    すき間が黒で埋まってスマホでつぶれて見えた。下と右に1pxの影だけにする。
    （大きい文字 text_big_o は線が太いので、従来どおりふち付き）"""
    text(x + 1, y + 1, s, oc)
    text(x, y, s, col)


def text_o_r(right_x, y, s, col, oc=0):
    text_o(right_x - text_w(s), y, s, col, oc)


def text_o_center(cx, y, s, col, oc=0):
    text_o(cx - text_w(s) // 2, y, s, col, oc)


def text_big_o(cx, y, s, col, scale=3, oc=0, shadow=None):
    """ふち付きの大きな文字。shadow を渡すと真下に影の色を1段足す。"""
    d = max(1, scale // 2)
    if shadow is not None:
        for dx, dy in _OUTLINE_DIRS:
            text_big(cx + dx * d, y + d + dy * d, s, oc, scale)
        text_big(cx, y + d, s, shadow, scale)
    for dx, dy in _OUTLINE_DIRS:
        text_big(cx + dx * d, y + dy * d, s, oc, scale)
    text_big(cx, y, s, col, scale)


def panel(x, y, w, h, fill=1, edge=0, hi=5):
    """ナポ風のパネル。濃紺の箱＋1pxのふち＋上辺の明るい1px。"""
    pyxel.rect(x, y, w, h, fill)
    pyxel.rectb(x, y, w, h, edge)
    pyxel.line(x + 1, y + 1, x + w - 2, y + 1, hi)


def key_cap_w(key):
    if PAD_UI and (key in PAD_DOT or key in ("↑↓", "↑↓←→")):
        return 15
    return text_w(key) + 7


def key_cap(x, y, key, col=10, lit=7):
    """キーの絵柄。金色の四角に濃紺の文字。押せるキーだと一目で分かる。
    パッドで遊んでいるときは、丸ボタン4つの並びを描いて、押す場所だけ金色に光らせる。"""
    w = key_cap_w(key)
    if PAD_UI and (key in PAD_DOT or key in ("↑↓", "↑↓←→")):
        pyxel.rect(x, y, w, 13, 1)
        pyxel.rectb(x, y, w, 13, 5)
        if key in ("↑↓", "↑↓←→"):
            pyxel.rect(x + 6, y + 2, 3, 9, 10)       # 十字キー
            pyxel.rect(x + 3, y + 5, 9, 3, 10)
            return w
        for k, (dx, dy) in PAD_DOT.items():
            pyxel.rect(x + dx, y + dy, 3, 3, 10 if k == key else 5)
        return w
    pyxel.rect(x, y, w, 13, col)
    pyxel.rectb(x, y, w, 13, 0)
    pyxel.line(x + 1, y + 1, x + w - 2, y + 1, lit)
    text(x + 3, y + 1, key, 1)
    return w


def sprite_scaled(u, v, size, cx, top, scale, flip=1):
    """スプライトを整数倍で拡大して、横を中央揃えで描く。"""
    # 拡大は画像の中心基準なので、上端が top に来るよう下へずらして置く
    pyxel.blt(cx - size // 2, top + size * (scale - 1) // 2, 0, u, v, size * flip, size,
              COLKEY, scale=scale)


#   ピッケルの構え。swing の残りフレーム -> 柄の角度（0=前、マイナス=上）
#   ふだんは肩にかついで、振るたびに 振り上げ→振り下ろし。
PICK_POSE = {0: -1.15, 4: -1.65, 3: -0.5, 2: 0.5, 1: 0.5}


def draw_bang(x, y):
    """赤い丸に白い「！」の小さな印（買えるものがある、の合図）。"""
    pyxel.circ(x, y, 4, 8)
    pyxel.circb(x, y, 4, 0)
    pyxel.line(x, y - 2, x, y + 1, 7)
    pyxel.pset(x, y + 3, 7)


PICK_BANK = 2          # 拡大表示のピッケルを描いておく画像バンク（リソースでは未使用）
PICK_KEY = 11          # その透明色。ピッケルには使っていない色


def _pickaxe_pixels(pset, hx, hy, tier, ang, face):
    """ピッケルを1倍のドットで描く。pset(x, y, 色) に描き先を渡す。"""
    pk = PICKAXES[tier]
    dx, dy = math.cos(ang) * face, math.sin(ang)
    ex, ey = hx + dx * 9, hy + dy * 9
    px, py = -dy, dx                         # 柄に直角な向き（頭の向き）
    half = 2 + min(tier, 6) // 2             # 頭の長さ: 木2 … まぼろし以降5
    thick = 2 if tier >= 3 else 1
    # 頭の両端は少し手もと側に曲げて、ツルハシらしい弧にする
    a = (ex + px * half - dx, ey + py * half - dy)
    b = (ex - px * half - dx, ey - py * half - dy)
    head_col = 9 if pk["col"] == 4 else pk["col"]   # 木の頭は柄より明るく

    def line_px(x0, y0, x1, y1):
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) + 0.5))
        return {(round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n))
                for i in range(n + 1)}

    handle = line_px(hx, hy, ex, ey)
    head = line_px(*a, ex, ey) | line_px(*b, ex, ey)
    if thick > 1:
        # 太くするときは、柄の側へ1ドット（縦か横）ずらして重ねる。斜めにずらすと穴があく
        sx, sy = ((-1 if dx > 0 else 1), 0) if abs(dx) >= abs(dy) else (0, (-1 if dy > 0 else 1))
        head |= {(x + sx, y + sy) for x, y in head}
    # 頭のまわりだけ黒くふちどる（どの床の上でも形が見えるように）
    outline = {(x + ox, y + oy) for x, y in head
               for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1))} - head - handle
    for x, y in outline:
        pset(x, y, 0)
    for x, y in handle - head:
        pset(x, y, 15)                       # 柄（明るい木の色）
    for x, y in head:
        pset(x, y, head_col)
    if tier >= 2:
        pset(round(a[0]), round(a[1]), 7)    # 刃先のハイライト
    if tier >= 4 and (pyxel.frame_count // 6) % 5 == 0:
        # ダイヤ以上は、ときどき刃先がきらっと光る
        for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            pset(round(a[0]) + ox, round(a[1]) + oy, 7)


def draw_pickaxe(hx, hy, tier, ang, face, scale=1):
    """手もと (hx, hy) から ang の向きにピッケルを描く。
    買い替えるほど 頭が大きく、太く、色も強くなる。
    拡大するときは、1倍で画像バンクに描いてから拡大して貼る（線がぎざぎざにならない）。"""
    if scale == 1:
        _pickaxe_pixels(pyxel.pset, hx, hy, tier, ang, face)
        return
    img = pyxel.images[PICK_BANK]
    img.rect(0, 0, 32, 32, PICK_KEY)
    _pickaxe_pixels(img.pset, 16, 16, tier, ang, face)
    # blt の拡大は貼り付け先の中心が基準。手もと(16,16)が (hx, hy) に来るよう置く
    pyxel.blt(hx - 16, hy - 16, PICK_BANK, 0, 0, 32, 32, PICK_KEY, scale=scale)


def _fmt_scaled(n, div):
    """深層の終盤は兆の桁にも届く。長い数字はテロップに収まらないので桁ごとに丸める。
    div は丸め方向（floor か ceil）を渡す。"""
    n = int(n)
    if LANG == "en":
        return _fmt_scaled_en(n, div)
    if n >= 1000000000000:
        v = div(n, 10000000000)          # 兆の百分の一単位
        return f"{v // 100}.{v % 100:02d}兆"
    if n >= 10000000000:
        return f"{div(n, 100000000):,}億"
    if n >= 100000000:
        v = div(n, 10000000)             # 億の十分の一単位
        return f"{v // 10}.{v % 10}億"
    if n >= 10000000:
        return f"{div(n, 10000):,}万"
    if n >= 10000:
        v = div(n, 1000)                 # 万の十分の一単位
        return f"{v // 10}.{v % 10}万"
    return f"{n:,}"


def _fmt_scaled_en(n, div):
    """英語は K / M / B / T で丸める（3桁ごと）。"""
    for unit, mark in ((10 ** 12, "T"), (10 ** 9, "B"), (10 ** 6, "M"), (10 ** 3, "K")):
        if n >= unit and (mark != "K" or n >= 10000):
            if n >= unit * 100:
                return f"{div(n, unit):,}{mark}"
            if n >= unit * 10:
                v = div(n, unit // 10)
                return f"{v // 10}.{v % 10}{mark}"
            v = div(n, unit // 100)
            return f"{v // 100}.{v % 100:02d}{mark}"
    return f"{n:,}"


def _ceildiv(a, b):
    return -(-a // b)


def fmt(n):
    """いま持っている量（所持金・獲得量）の表示。切り捨てる＝実際より多くは見せない。"""
    return _fmt_scaled(n, lambda a, b: a // b)


def fmt_ceil(n):
    """これだけ要る量（値段）の表示。切り上げる＝実際より安くは見せない。
    fmt(所持金) と fmt_ceil(値段) が同じ数字に見えたら、必ず本当に買える額に達している。
    以前は両方 fmt() の四捨五入で表示していたため、「所持金も値段も画面では
    同じ4.0億なのに買えない」という事故が起きていた（実際の値段が
    4億100万などで、四捨五入だけ同じ表示になっていたため）。"""
    return _fmt_scaled(n, _ceildiv)


def mmss(frames):
    sec = frames // FPS
    if LANG == "en":
        return f"{sec // 60}:{sec % 60:02d}"
    return f"{sec // 60}分{sec % 60:02d}秒"


# ==============================================================================
#  データ定義（バランス調整はここだけ触ればよい）
# ==============================================================================
ORE_TYPES = {
    "copper": {"name": "銅鉱石", "hp": 40, "exp": 6, "gold": 10, "col": 9, "dark": 4, "r": 6},
    "iron": {"name": "鉄鉱石", "hp": 220, "exp": 26, "gold": 38, "col": 13, "dark": 5, "r": 7},
    "silver": {"name": "銀鉱石", "hp": 1100, "exp": 95, "gold": 150, "col": 7, "dark": 13, "r": 8},
    "gold": {"name": "金鉱石", "hp": 5200, "exp": 340, "gold": 620, "col": 10, "dark": 9, "r": 9},
    "gem": {"name": "宝石鉱脈", "hp": 18000, "exp": 950, "gold": 2200, "col": 11, "dark": 3, "r": 10},
    # 深層用。終盤のDPSは毎秒300万に達するので、HPを桁で上げないと
    # 「掘っている」感触が出ず、通り過ぎるだけで砕けてしまう。
    "bismuth": {"name": "蒼鉛鉱", "hp": 1500000, "exp": 2500, "gold": 6000,
                "col": 12, "dark": 5, "r": 11},
    # 幻の鉱床のかけら。運を積むほど見つかる。最深部だけ。
    "shard": {"name": "まぼろしのかけら", "hp": 6000000, "exp": 8000, "gold": 28000,
              "col": 14, "dark": 2, "r": 11},
    # B6以降。本編クリア後の装備を前提にした硬さと実入りにする。
    "abyss": {"name": "深層鉱", "hp": 20000000, "exp": 26000, "gold": 230000,
              "col": 3, "dark": 1, "r": 12},
    "molten": {"name": "煉鉱", "hp": 55000000, "exp": 62000, "gold": 630000,
               "col": 8, "dark": 4, "r": 12},
    "void": {"name": "虚鉱", "hp": 140000000, "exp": 150000, "gold": 1800000,
             "col": 2, "dark": 1, "r": 12},
    "primeval": {"name": "原鉱", "hp": 380000000, "exp": 380000, "gold": 4800000,
                 "col": 7, "dark": 6, "r": 12},
}
PHANTOM_R = 12

FLOORS = [
    {
        "name": "B1F 銅のおさんぽ道", "bg": 1, "rock": 4, "pal": {4: 4, 13: 13, 9: 9},
        "spawn": {"copper": 72, "iron": 24, "silver": 4},
        "boss": "がんこ岩のゴロン", "witch": "あら、いらっしゃい。ナポちゃん。",
        "ph_hp": 20000, "ph_gold": 2500, "ph_exp": 600, "potion": 3000,
        "pest": {"every": 20, "speed": 1.50, "warn": 24, "max": 1, "linger": False},
        "cat_find": 600,
    },
    {
        "name": "B2F 鉄のがっちり道", "bg": 1, "rock": 5, "pal": {4: 5, 13: 13, 9: 6},
        "spawn": {"copper": 32, "iron": 46, "silver": 20, "gold": 2},
        "boss": "さびさびテツ丸", "witch": "ふふ、なかなかやるじゃない。",
        "ph_hp": 210000, "ph_gold": 26000, "ph_exp": 3500, "potion": 12000,
        "pest": {"every": 18, "speed": 1.65, "warn": 22, "max": 1, "linger": False},
        "cat_find": 1800,
    },
    {
        "name": "B3F 銀のきらり道", "bg": 5, "rock": 1, "pal": {4: 5, 13: 6, 9: 7},
        "spawn": {"copper": 10, "iron": 30, "silver": 42, "gold": 16, "gem": 2},
        "boss": "ぎん霧のモヤ姫", "witch": "深いと物入りよ。ちょっと高いわよ。",
        "ph_hp": 2200000, "ph_gold": 210000, "ph_exp": 14000, "potion": 60000,
        "pest": {"every": 16, "speed": 1.80, "warn": 20, "max": 1, "linger": False},
        "cat_find": 6000,
    },
    {
        "name": "B4F 金のぴかぴか道", "bg": 4, "rock": 2, "pal": {4: 4, 13: 9, 9: 10},
        "spawn": {"iron": 10, "silver": 30, "gold": 38, "gem": 18, "bismuth": 4},
        "boss": "こがねの大岩ドン", "witch": "ここまで来たのね。おどろいたわ。",
        "ph_hp": 18000000, "ph_gold": 1600000, "ph_exp": 45000, "potion": 300000,
        "pest": {"every": 14, "speed": 1.90, "warn": 18, "max": 1, "linger": False},
        "cat_find": 20000,
    },
    {
        "name": "B5F まぼろしの道", "bg": 2, "rock": 1, "pal": {4: 2, 13: 14, 9: 14},
        "spawn": {"silver": 14, "gold": 32, "gem": 34, "bismuth": 16},
        # 幻片は運を積むほど見つかる。運0では滅多に出ない。
        "spawn_luck": {"shard": 0.55},
        "boss": "まぼろしの岩", "witch": "最果てよ。……ナポちゃん、本気ね。",
        "ph_hp": 160000000, "ph_gold": 7000000, "ph_exp": 60000, "potion": 900000,
        "pest": {"every": 13, "speed": 2.00, "warn": 16, "max": 1, "linger": False},
        "cat_find": 50000,
    },
    # ------------------------------------------------------------------ 深層
    {
        "name": "B6F 深層のとびら", "bg": 1, "rock": 1, "pal": {4: 1, 13: 5, 9: 12},
        "spawn": {"gem": 12, "bismuth": 20, "shard": 20, "abyss": 48},
        "spawn_luck": {"abyss": 0.5},
        "boss": "ふかぶかの主", "witch": "……まだ行くの？ もう驚かないわよ。",
        "ph_hp": 1400000000, "ph_gold": 95000000, "ph_exp": 120000, "potion": 15000000,
        # 当てても去らずに狙い直す。ネコのクールタイム5秒では捌ききれなくなる。
        "pest": {"every": 11, "speed": 2.10, "warn": 16, "max": 2, "linger": True},
        "cat_find": 130000,
    },
    {
        "name": "B7F ぐつぐつ溶鉄郷", "bg": 4, "rock": 2, "pal": {4: 4, 13: 9, 9: 8},
        "spawn": {"bismuth": 12, "shard": 16, "abyss": 24, "molten": 48},
        "spawn_luck": {"molten": 0.5},
        "boss": "ぐつぐつ巨腕", "witch": "この深さにお店があるのは、ひみつよ。",
        "ph_hp": 5000000000, "ph_gold": 400000000, "ph_exp": 260000, "potion": 60000000,
        "pest": {"every": 11, "speed": 2.15, "warn": 15, "max": 2, "linger": True},
        "cat_find": 210000,
    },
    {
        "name": "B8F 虚無の淵", "bg": 2, "rock": 1, "pal": {4: 2, 13: 1, 9: 13},
        "spawn": {"shard": 12, "abyss": 16, "molten": 24, "void": 48},
        "spawn_luck": {"void": 0.5},
        "boss": "すきまのヌシ", "witch": "何を探してるのか、もう聞かないわ。",
        "ph_hp": 19000000000, "ph_gold": 1100000000, "ph_exp": 560000, "potion": 150000000,
        "pest": {"every": 10, "speed": 2.20, "warn": 15, "max": 2, "linger": True},
        "cat_find": 320000,
    },
    {
        "name": "B9F 原初の坑", "bg": 1, "rock": 1, "pal": {4: 1, 13: 13, 9: 6},
        "spawn": {"abyss": 12, "molten": 16, "void": 24, "primeval": 48},
        "spawn_luck": {"primeval": 0.5},
        "boss": "ドクンの原初", "witch": "ここまで来たら、戻るほうが遠いわね。",
        "ph_hp": 70000000000, "ph_gold": 350000000, "ph_exp": 1200000, "potion": 300000000,
        "pest": {"every": 10, "speed": 2.25, "warn": 14, "max": 2, "linger": True},
        "cat_find": 500000,
    },
    {
        "name": "B10F いちばん底", "bg": 0, "rock": 5, "pal": {4: 0, 13: 5, 9: 7},
        "spawn": {"molten": 14, "void": 26, "primeval": 60},
        "spawn_luck": {"primeval": 0.5},
        "boss": "まぼろしの大岩", "witch": "……いってらっしゃい。ここで待ってるわ。",
        "ph_hp": 130000000000, "ph_gold": 600000000, "ph_exp": 3000000, "potion": 600000000,
        "pest": {"every": 9, "speed": 2.30, "warn": 14, "max": 2, "linger": True},
        "cat_find": 800000,
    },
]

# ピッケルは「順番に買う」必要がない。石で妥協するか鉄まで我慢するかを選べる。
PICKAXES = [
    {"name": "木のピッケル", "mult": 1, "price": 0, "col": 4},
    {"name": "石のピッケル", "mult": 3, "price": 400, "col": 13},
    {"name": "鉄のピッケル", "mult": 9, "price": 4000, "col": 6},
    {"name": "金のピッケル", "mult": 26, "price": 45000, "col": 10},
    {"name": "ダイヤのピッケル", "mult": 75, "price": 400000, "col": 12},
    # 値段は「ボス初回撃破の合計(1,838,500) + 深層での採掘」で届く額に置く。
    # 低層ループは裏技であって基本ルートではないので、それを当てにした値付けはしない。
    {"name": "まぼろしのピッケル", "mult": 220, "price": 1800000, "col": 8},
    # ここから深層。B6以降でしか売られないので、本編だけ遊ぶ人の目には触れない。
    # 倍率は全体と同じ x2.9 の梯子。値段は「一つ前の階のボス報酬で6〜7割まで賄える」
    # ように置く（本編と同じ「あと一歩」の設計ルール）。
    {"name": "深淵のピッケル", "mult": 640, "price": 32000000, "col": 3, "deep": True},
    {"name": "煉獄のピッケル", "mult": 1850, "price": 440000000, "col": 8, "deep": True},
    {"name": "虚無のピッケル", "mult": 5400, "price": 1900000000, "col": 2, "deep": True},
    {"name": "原初のピッケル", "mult": 15700, "price": 5200000000, "col": 7, "deep": True},
]

#   max は本編での上限、deep_max は深層で解放される上限。
#   腕力以外は合計85万でカンストしてしまい、本編クリアまでに全部買い終わる。
#   そのままだと深層の買い物が腕力とピッケルだけになって単調なので、
#   深層に着いて初めて上が開く。値段は指数カーブなので、解放分がそのまま
#   「あと少しで届く」の対象になる。
UPGRADES = [
    # 腕力だけは解放しない。伸び率1.17がLv60を超えると1レベル1億を超え、
    # 「貯める気力が起きない額」になってしまう。Lv60が実質の天井。
    {"key": "power", "name": "腕力", "desc": "基礎の攻撃力 +4",
     "base": 150, "rate": 1.17, "max": 60},
    {"key": "speed", "name": "採掘速度", "desc": "自動で振る速さ +2回/秒",
     "base": 800, "rate": 1.9, "max": 6, "deep_max": 9},
    {"key": "crit", "name": "会心率", "desc": "会心の一撃が出やすくなる",
     "base": 600, "rate": 1.32, "max": 18, "deep_max": 28},
    {"key": "critdmg", "name": "会心ダメージ", "desc": "会心の一撃が強くなる",
     "base": 1200, "rate": 1.36, "max": 14, "deep_max": 24},
    {"key": "move", "name": "あしの速さ", "desc": "歩きが楽になる",
     "base": 350, "rate": 1.5, "max": 6, "deep_max": 9},
    {"key": "luck", "name": "うんの良さ", "desc": "実入りが増え、なにかと運が向く",
     "base": 900, "rate": 1.34, "max": 16, "deep_max": 26},
    # 深層でだけ売られる呪文。本編を遊ぶ人の目には触れない。
    # 実測すると収入は1.3倍程度にしかならない（ボトルネックは鉱石の量ではなく硬さ）。
    # これは効率を買う品ではなく、画面が鉱石で埋まる爽快さを買う品。
    # だから値段も投資として見合う額ではなく、気軽に伸ばせる額に置く。
    {"key": "vein", "name": "鉱床ニョキニョキ", "desc": "鉱石がたくさん湧いて実入りも増える",
     "base": 1500000, "rate": 1.235, "max": 0, "deep_max": 20, "deep": True},
    # ニョキニョキで画面が鉱石だらけになると、密着方式では刈り取りが追いつかない。
    # 掘る判定を円状に広げる。最大まで伸ばすと画面の半分ほどに届き、
    # 中央で少し動くだけで束で掘れる。深層の最後の爽快枠。
    # AoEの収入倍率が大きいので、値段はずっと高くする。
    # 序盤の効率投資ではなく、金が余った終盤の贅沢枠として置く。
    {"key": "reach", "name": "採掘範囲", "desc": "はなれた鉱石も まとめて掘れる",
     "base": 8000000, "rate": 1.40, "max": 0, "deep_max": 15, "deep": True},
]

BASE_MINING_RATE = 6.0     # 押しっぱなしのときの毎秒の振り回数
RATE_PER_SPEED_LV = 2.0

# --- やりこみのご褒美 ---------------------------------------------------------
#   バッジを3つ揃えると経験値10倍。そこからレベル上限まで一気に駆け上がれる。
#   B10で最大装備なら、850個ほど砕けば Lv999 に届く（2〜3分）。
#   「もう買うものがない」状態に、最後の目標をもう一段だけ足すための仕掛け。
MAX_LEVEL = 999
COMPLETE_EXP_MULT = 10
FANFARE_TIME = 4 * FPS     # お祝いの表示時間

# 深層の最果て。全部買ってもまだ金が余るコレクター向け。効果は一切ない。
# 画面には出ず、下部帯にバッジとして並ぶだけ。3つ揃えるとコンプリート称号。
TRINKETS = [
    ("sai", "採バッチ", "金メッキ。ただの飾り", 6_000_000_000),
    ("kutsu", "掘バッチ", "同上。並ぶと少し嬉しい", 6_000_000_000),
    ("maboroshi", "まぼろしバッチ", "本物のまぼろしの石（らしい）", 6_000_000_000),
]


# ==============================================================================
#  演出
# ==============================================================================
class Particle:
    def __init__(self, x, y, col, speed=2.0, life=18, gravity=0.12, size=1):
        ang = random.uniform(0, math.tau)
        spd = random.uniform(speed * 0.3, speed)
        self.x, self.y = x, y
        self.vx = math.cos(ang) * spd
        self.vy = math.sin(ang) * spd - 0.6
        self.col = col
        self.life = self.max_life = life
        self.gravity = gravity
        self.size = size

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vy += self.gravity
        self.vx *= 0.96
        self.life -= 1
        return self.life > 0

    def draw(self):
        col = self.col if self.life > self.max_life * 0.3 else 5
        if self.size <= 1:
            pyxel.pset(self.x, self.y, col)
        else:
            pyxel.rect(self.x, self.y, self.size, self.size, col)


class Popup:
    """飛び出す数字。

    通常ダメージは同じ位置に出すと、速掘り中に十数個が積み重なって
    まったく読めなくなる。散らして出し、さらに左右へ流すことで、
    数字が溢れる勢いはそのままに、一発いくらかは読み取れるようにする。
    """

    def __init__(self, x, y, s, col, crit=False, exact=False):
        # exact=True のときは呼び出し側が位置を決めきっている
        self.x = x if exact else x + random.uniform(-4, 4)
        self.y = y
        self.s = s
        self.col = col
        self.life = 26 if crit else 18
        # 動きは真上だけ。左右に流すと鉱石から離れすぎて、どの鉱石を
        # 殴った数字なのか分からなくなる。散らすのは出現位置だけにする。
        # 上昇の速さをばらけさせて数字どうしを引き離す。移動が縦だけなので
        # ここが唯一の分離手段だが、伸ばしすぎると鉱石から浮くので上限は抑える。
        self.vy = -random.uniform(0.5, 2.0) if exact else (-1.4 if crit else -1.0)
        self.decay = 0.90

    def update(self):
        self.y += self.vy
        self.vy *= self.decay
        self.life -= 1
        return self.life > 0

    def draw(self):
        text_center_shadow(self.x, self.y, self.s, self.col)


# ==============================================================================
#  鉱石
# ==============================================================================
class Ore:
    def __init__(self, x, y, kind, floor_index, phantom=False):
        self.x, self.y = x, y
        self.kind = kind
        self.phantom = phantom
        self.floor_index = floor_index

        if phantom:
            fl = FLOORS[floor_index]
            self.name = fl["boss"]
            self.max_hp = fl["ph_hp"]
            self.exp = fl["ph_exp"]
            self.gold = fl["ph_gold"]
            self.col, self.dark, self.r = 8, 2, PHANTOM_R
            self.lifetime = random.randint(PHANTOM_LIFETIME_MIN, PHANTOM_LIFETIME_MAX)
            # 最深部の主だけは、長期戦になるので居座り時間を延ばす。
            if floor_index == len(FLOORS) - 1:
                self.lifetime = int(self.lifetime * 2.2)
        else:
            t = ORE_TYPES[kind]
            self.name = t["name"]
            self.max_hp = t["hp"]
            self.exp = t["exp"]
            self.gold = t["gold"]
            self.col, self.dark, self.r = t["col"], t["dark"], t["r"]
            self.lifetime = random.randint(ORE_LIFETIME_MIN, ORE_LIFETIME_MAX)

        self.hp = self.max_hp
        self.age = 0
        self.hit_shake = 0
        self.hit_once = False
        self.acc_dmg = 0          # まとめて表示のときの累計
        self.acc_life = 0
        self.acc_crit = False

        rng = random.Random(random.getrandbits(32))
        self.speckles = [(math.cos(a) * d, math.sin(a) * d) for a, d in
                         ((rng.uniform(0, math.tau), rng.uniform(0, self.r * 0.65))
                          for _ in range(self.r))]
        self.cracks = [(rng.uniform(0, math.tau), rng.uniform(-0.9, 0.9)) for _ in range(3)]

    @property
    def hp_ratio(self):
        return max(0.0, self.hp / self.max_hp)

    @property
    def remain_frames(self):
        return max(0, self.lifetime - self.age)

    def is_expired(self):
        return self.age > self.lifetime

    def update(self):
        self.age += 1
        if self.hit_shake > 0:
            self.hit_shake -= 1
        if self.acc_life > 0:
            self.acc_life -= 1
            if self.acc_life == 0:
                self.acc_dmg = 0
                self.acc_crit = False

    def draw_sparkle(self, x, y):
        """その階でいちばん高価な鉱石だけ、ときどき十字にきらっと光らせる。
        色だけでは価値の順番が分かりにくい深層でも、光っていれば当たりだと分かる。"""
        sx, sy = x + 7, y - 7
        t = (pyxel.frame_count + int(self.x * 7 + self.y * 3)) % 30
        if t >= 16:
            pyxel.pset(sx, sy, 10)          # 光っていない間も、小さな粒だけ残す
            return
        size = (1, 2, 3, 4, 4, 3, 2, 1)[t // 2]
        pyxel.line(sx - size, sy, sx + size, sy, 7)
        pyxel.line(sx, sy - size, sx, sy + size, 7)
        pyxel.pset(sx, sy, 10)

    def draw_shape(self, x, y):
        """スプライトが無いときの図形描画。新しい鉱石はまず これで出る。"""
        col, dark = self.col, self.dark
        if self.phantom:
            period = 6 if self.remain_frames < PHANTOM_WARN_TIME else 14
            col, dark = ((8, 2) if (pyxel.frame_count // period) % 2 == 0 else (14, 1))
        pyxel.circ(x, y, self.r, OUTLINE_COL)     # 輪郭。背景と同化させない
        pyxel.circ(x, y, self.r - 1, dark)
        pyxel.circ(x, y, self.r - 2, col)
        for sx, sy in self.speckles:
            pyxel.pset(x + sx, y + sy, dark)
        pyxel.pset(x - self.r * 0.4, y - self.r * 0.45, 7)
        pyxel.pset(x - self.r * 0.4 + 1, y - self.r * 0.45, 7)

    def draw(self, targeted=False, best=False):
        ox = oy = 0
        if self.hit_shake > 0:
            ox, oy = random.randint(-1, 1), random.randint(-1, 1)
        x, y = self.x + ox, self.y + oy

        if HAS_SPRITES:
            if self.phantom:
                period = 6 if self.remain_frames < PHANTOM_WARN_TIME else 14
                u, v = SPR_PHANTOM[(pyxel.frame_count // period) % 2]
                # 床の色に埋もれないよう、暗い縁を敷いてから描く
                pyxel.circ(x, y, 13, 0)
                pyxel.blt(x - 12, y - 12, 0, u, v, 24, 24, COLKEY)
            elif self.kind in SPR_ORE:
                u, v = SPR_ORE[self.kind]
                pyxel.blt(x - 8, y - 8, 0, u, v, 16, 16, COLKEY)
            elif self.kind in SPR_ORE_RECOLOR:
                # 専用の絵がまだ無い種類。既存の絵を色だけ差し替えて描く。
                # 深層は床の色と鉱石の色が近い階がある（B8 の紫の床に紫の虚鉱など）。
                # 黒い縁を敷いて、どの床の上でも形が浮くようにする。
                pyxel.circ(x, y, 9, 0)
                base, remap = SPR_ORE_RECOLOR[self.kind]
                u, v = SPR_ORE[base]
                for src, dst in remap.items():
                    pyxel.pal(src, dst)
                pyxel.blt(x - 8, y - 8, 0, u, v, 16, 16, COLKEY)
                pyxel.pal()
            else:
                self.draw_shape(x, y)
        else:
            self.draw_shape(x, y)
            pyxel.pset(x - self.r * 0.4 + 1, y - self.r * 0.45, 7)

        shown = int((1.0 - self.hp_ratio) * 3.99)
        for i in range(min(shown, len(self.cracks))):
            a, bend = self.cracks[i]
            pyxel.line(x + math.cos(a) * self.r * 0.15, y + math.sin(a) * self.r * 0.15,
                       x + math.cos(a + bend * 0.3) * self.r * 0.9,
                       y + math.sin(a + bend * 0.3) * self.r * 0.9, 0)

        if targeted:
            pyxel.circb(x, y, self.r + 2, 7 if (pyxel.frame_count // 4) % 2 == 0 else 10)

        if best and not self.phantom:
            self.draw_sparkle(x, y)

        if not self.phantom:
            # HPバーは鉱石の下に置く。ダメージの数字は上へ飛んでいくので、
            # 数字がいくら出てもバーは隠れない。
            bw, bx = self.r * 2, x - self.r
            by = y + (9 if HAS_SPRITES else self.r + 2)
            pyxel.rect(bx - 1, by - 1, bw + 2, 4, 0)
            pyxel.rect(bx, by, bw, 2, 1)
            pyxel.rect(bx, by, max(0, int(bw * self.hp_ratio)), 2, 11)

        # まとめて表示。鉱石ごとに1つだけ、殴った分を足して出す。
        # HPバーより上に置くので、バーが数字に隠れない。
        if self.acc_life > 0 and self.acc_dmg > 0:
            col = 10 if self.acc_crit else 7
            text_center_shadow(x, y - self.r - 16, fmt(self.acc_dmg), col)


# ==============================================================================
#  プレイヤー
# ==============================================================================
BAT_COLS = {".": None, "1": 1, "7": 7, "g": 13, "r": 8, "p": 14}
BAT_FRAMES = (
    (
        ".......................",
        "..1.................1..",
        ".1g1...............1g1.",
        ".1gg1...11...11...1gg1.",
        ".1ggg1.1771.1771.1gg1..",
        "..1ggg117p111p711ggg1..",
        "..1gggg117777711gggg1..",
        "...11ggg7777777ggg11...",
        "....1ggg7r777r7gg1.....",
        ".....1gg7777777gg1.....",
        "......11p77r77p11......",
        ".......177777771.......",
        "........1777771........",
        ".........11111.........",
        ".......................",
        ".......................",
        ".......................",
    ),
    (
        ".......................",
        ".......................",
        ".......................",
        "........11...11........",
        ".......1771.1771.......",
        ".......17p111p71.......",
        "........1777771........",
        ".....111777777711......",
        "...11ggg7r777r7gg111...",
        "..1ggggg7777777ggggg1..",
        ".1ggggggp77r77pgggggg1.",
        ".1gggggg7777777gggggg1.",
        "..1g1gg11777771ggggg1..",
        "...1.11..11111.1g11g1..",
        "................1..1...",
        ".......................",
        ".......................",
    ),
)


class Pest:
    """坑道のコウモリ。一度きりの突進を仕掛けて、外したら飛び去る。

    永久に追尾させると「避ける」が「延命」にしかならず、逃げ続けるだけの作業になる。
    だから狙う時間に上限を置き、さらに近づくほど舵が効かないようにしてある。
    引きつけて横へ抜ければ曲がりきれずに通り過ぎ、そのまま画面の外へ消える。
    つまり避けきればちゃんと報われる。
    当てても鉱石は壊さないし金も奪わない。奪うのはコンボと、避けるための数秒だけ。
    """

    def __init__(self, x, y, speed, warn, linger):
        self.x, self.y = float(x), float(y)
        self.vx = self.vy = 0.0
        self.speed = speed
        self.warn = warn              # 予告の残りフレーム
        self.linger = linger          # 外しても狙い直すか（深層用）
        self.chase = PEST_CHASE_TIME  # 狙っていられる残り時間
        self.age = 0
        self.leave = 0                # 0より大きい間はプレイヤーから離れる
        self.gone = False
        self.dead = False
        self.flap = random.randrange(8)

    def update(self, px, py):
        self.flap += 1
        if self.warn > 0:
            self.warn -= 1
            return

        self.age += 1
        if self.age > PEST_MAX_LIFE:
            self.dead = True
            return

        if self.leave > 0:
            self.leave -= 1
            if self.leave == 0:
                if self.gone:
                    self.dead = True
                    return
                self.chase = PEST_CHASE_TIME    # 居座る個体だけ狙い直す

        if self.chase > 0:
            self.chase -= 1
            dx, dy = px - self.x, py - self.y
            d = math.hypot(dx, dy) or 1.0
            # 近いほど舵を弱める。突進に入ったら曲げられない＝直前の横抜けが通る。
            _, _, lock, accel, _ = pest_tuning()
            steer = accel * min(1.0, d / lock)
            sign = -1.0 if self.leave > 0 else 1.0
            self.vx += dx / d * steer * sign
            self.vy += dy / d * steer * sign
            v = math.hypot(self.vx, self.vy)
            if v > self.speed:
                self.vx = self.vx / v * self.speed
                self.vy = self.vy / v * self.speed
        elif self.vx == 0.0 and self.vy == 0.0:
            self.dead = True
            return

        self.x += self.vx
        self.y += self.vy

        if not (-24 < self.x < SCREEN_W + 24 and FIELD_TOP - 24 < self.y < FIELD_BOTTOM + 24):
            self.dead = True

    @property
    def can_hit(self):
        return self.warn <= 0 and self.leave <= 0

    def on_hit_player(self):
        self.leave = PEST_LEAVE_TIME // 3 if self.linger else PEST_LEAVE_TIME
        self.gone = not self.linger
        self.chase = 0

    def driven_off(self, fx, fy):
        """ネコに追い払われた。もう狙わず、弾かれた向きへ逃げていく。"""
        ang = math.atan2(self.y - fy, self.x - fx)
        self.vx = math.cos(ang) * self.speed * 1.8
        self.vy = math.sin(ang) * self.speed * 1.8
        self.chase = 0
        self.leave = PEST_LEAVE_TIME
        self.gone = True

    def draw(self):
        x, y = int(self.x), int(self.y)
        if self.warn > 0:
            # 予告。「ここから来るぞ」だけを見せる。姿はまだ出さない。
            if (self.warn // 3) % 2 == 0:
                r = pest_tuning()[1]
                pyxel.circb(x, y, r // 2, 8)
                pyxel.circb(x, y, 2, 8)
            return

        # 白いまるいコウモリ。羽ばたきで2枚を交互に出す（見た目の幅は当たり判定に近い）。
        rows = BAT_FRAMES[(self.flap // 4) % 2]
        ox, oy = x - len(rows[0]) // 2, y - len(rows) // 2
        for ry, row in enumerate(rows):
            for rx, ch in enumerate(row):
                c = BAT_COLS.get(ch)
                if c is not None:
                    pyxel.pset(ox + rx, oy + ry, c)


#   ネコのドット絵（ナポ風: 紺のふち＋丸い塗り）。1 = ふち、o = 体、y = しま、
#   7 = おなか、p = 耳の内がわ・鼻。正面むきで左右対称なので、向きによる反転は不要。
#   全フレームを同じ行数にそろえておくこと。行数で位置が動くと足元がぶれる。
CAT_W = 15
CAT_COLS = {".": None, "1": 1, "o": 10, "y": 9, "7": 7, "p": 14}
CAT_SIT = (
    "...............",
    "..1.........1..",
    ".1o11.....11o1.",
    ".1opo11111opo1.",
    ".1oooooyooooo1.",
    ".1ooooyoyoooo1.",
    ".1oo1ooooo1oo1.",
    ".1oo1ooooo1oo1.",
    ".1ooooopooooo1.",
    ".1ooo77777ooo1.",
    ".1oo7777777oo1.",
    "..1oo77777oo1..",
    "..1ooooooooo1..",
    "...111111111...",
)
CAT_BLINK = (
    "...............",
    "..1.........1..",
    ".1o11.....11o1.",
    ".1opo11111opo1.",
    ".1oooooyooooo1.",
    ".1ooooyoyoooo1.",
    ".1ooooooooooo1.",
    ".1oo11ooo11oo1.",
    ".1ooooopooooo1.",
    ".1ooo77777ooo1.",
    ".1oo7777777oo1.",
    "..1oo77777oo1..",
    "..1ooooooooo1..",
    "...111111111...",
)
CAT_WALK = (
    (
        "...............",
        "..1.........1..",
        ".1o11.....11o1.",
        ".1opo11111opo1.",
        ".1oooooyooooo1.",
        ".1ooooyoyoooo1.",
        ".1oo1ooooo1oo1.",
        ".1oo1ooooo1oo1.",
        ".1ooooopooooo1.",
        ".1ooo77777ooo1.",
        ".1oo7777777oo1.",
        "..1oo77777oo1..",
        ".1oo1ooooo1oo1.",
        "..11.11111.11..",
    ),
    (
        "...............",
        "..1.........1..",
        ".1o11.....11o1.",
        ".1opo11111opo1.",
        ".1oooooyooooo1.",
        ".1ooooyoyoooo1.",
        ".1oo1ooooo1oo1.",
        ".1oo1ooooo1oo1.",
        ".1ooooopooooo1.",
        ".1ooo77777ooo1.",
        ".1oo7777777oo1.",
        "..1oo77777oo1..",
        "...1ooooooo1...",
        "....1111111....",
    ),
)
CAT_LEAP = (
    "..1.........1..",
    ".1o11.....11o1.",
    ".1opo1.1.1opo1.",
    ".1ooo11y11ooo1.",
    ".1o11oyoyo11o1.",
    ".1oo1ooooo1oo1.",
    ".1oo1ooooo1oo1.",
    "1oooo77p77oooo1",
    ".1oo7777777oo1.",
    "1oooo77777ooo1.",
    "1oo11ooooo1oo1.",
    "1o1..11111.1o1.",
    ".1..........1..",
    "...............",
)


class Cat:
    """ほりほりネコ。

    掘りは手伝わない。邪魔者に飛びかかって追い払い、たまに落とし物を見つけてくる。
    どちらもクールタイムと確率がついていて、万能にはしていない。
    そもそもこのネコの本当の役目は、坑道にネコがいるという、それだけのことにある。
    """

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.face = 1
        self.guard_cool = 0
        self.find_timer = CAT_FIND_INTERVAL
        self.pounce = 0             # 飛びかかりの残りフレーム
        self.tx = self.ty = 0.0     # 飛びかかる先
        self.walk = 0.0             # 歩いた距離。足を交互に出すのに使う
        self.moving = False

    def update(self, owner):
        if self.guard_cool > 0:
            self.guard_cool -= 1
        if self.pounce > 0:
            self.pounce -= 1
            self.x += (self.tx - self.x) * 0.34
            self.y += (self.ty - self.y) * 0.34
            return

        dx, dy = owner.x - self.x, owner.y - self.y
        d = math.hypot(dx, dy)
        self.moving = d > CAT_FOLLOW_DIST
        if self.moving:
            # 離されたら小走りになる。追いつけば座って待つ。
            sp = CAT_SPEED * (1.7 if d > 56 else 1.0)
            step = min(sp, d)
            self.x += dx / d * step
            self.y += dy / d * step
            self.walk += step / CAT_STRIDE
            if abs(dx) > 1.0:
                self.face = 1 if dx > 0 else -1
        else:
            self.walk = 0.0

    @property
    def can_guard(self):
        return self.guard_cool <= 0 and self.pounce <= 0

    def guard_cooldown(self, belled):
        return int(CAT_GUARD_COOL * (CAT_BELL_COOL if belled else 1.0))

    def leap(self, tx, ty, belled=False):
        self.pounce = CAT_POUNCE_TIME
        self.tx, self.ty = tx, ty
        self.guard_cool = self.guard_cooldown(belled)
        if abs(tx - self.x) > 1.0:
            self.face = 1 if tx > self.x else -1

    def draw(self):
        x, y = int(self.x), int(self.y)
        f = self.face
        bob = 0
        if self.pounce > 0:
            rows = CAT_LEAP
        elif self.moving:
            # 歩いている間は足を交互に。踏みかえるたび1px浮く。
            # まばたきは座っているときだけ。
            step = int(self.walk) % 2
            rows = CAT_WALK[step]
            bob = -step
        else:
            rows = CAT_SIT if (pyxel.frame_count // 20) % 8 else CAT_BLINK
        ox = x - (CAT_W // 2)
        oy = y - (len(rows) - 3) + bob
        # しっぽを先に描く（体の後ろに回る）。細いと糸に見えるので2pxで、紺のふち付き。
        # 座っているときはゆっくり振り、歩いているときは立てたまま運ぶ。
        if self.pounce <= 0:
            bx = ox + (3 if f > 0 else CAT_W - 4)
            by = oy + len(rows) - 4
            sway = 0 if self.moving else int(math.sin(pyxel.frame_count * 0.10) * 2)
            ty = by - 3 + sway
            for ddx, ddy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                pyxel.line(bx + ddx, by + ddy, bx - f * 4 + ddx, ty + ddy, 1)
                pyxel.line(bx + ddx, by + 1 + ddy, bx - f * 4 + ddx, ty + 1 + ddy, 1)
            pyxel.line(bx, by, bx - f * 4, ty, 10)
            pyxel.line(bx, by + 1, bx - f * 4, ty + 1, 10)
        for ry, row in enumerate(rows):
            for rx, ch in enumerate(row):
                c = CAT_COLS.get(ch)
                if c is not None:
                    # 左を向くときは左右反転して描く
                    pyxel.pset(ox + (rx if f > 0 else CAT_W - 1 - rx), oy + ry, c)


class Player:
    def __init__(self):
        self.x = SCREEN_W / 2
        self.y = (FIELD_TOP + FIELD_BOTTOM) / 2
        self.level = 1
        self.exp = 0
        self.gold = 0
        self.owned = {0}          # 所持しているピッケルの番号
        self.potions = 0
        self.potions_bought = 0    # 今いるフロアで買った数
        self.buff_left = 0         # 残りフレーム。盤面が動いている間だけ減る
        self.buff_mult = 1.0       # 飲んだときに決まる
        self.combo = 0
        self.last_hit_frame = -999
        self.upgrades = {u["key"]: 0 for u in UPGRADES}
        self.total_mined = 0
        self.swing = 0
        self.face = 1
        self.mine_charge = 0.0
        self.walk = 0.0            # 歩いた距離。歩幅ごとに上下させる
        self.max_hp = PLAYER_MAX_HP
        self.hp = PLAYER_MAX_HP
        self.invuln = 0
        self.kbx = self.kby = 0.0   # 弾かれた勢い

    @property
    def step_bob(self):
        """歩いている間だけ、一歩ごとに1px浮く。止まれば0。"""
        return -1 if (self.walk % 1.0) < 0.5 and self.walk > 0.0 else 0

    @property
    def pickaxe(self):
        """所持している中で最も強いピッケルを自動的に使う。"""
        return max(self.owned)

    @property
    def exp_to_next(self):
        return int(22 * (self.level ** 1.85))

    @property
    def mined_steps(self):
        """掘った数の節目を何回越えたか。"""
        return self.total_mined // MINED_STEP

    @property
    def base_attack(self):
        return (8 + (self.level - 1) * 3 + self.upgrades["power"] * 4
                + self.mined_steps * MINED_STEP_ATK)

    @property
    def crit_rate(self):
        # 幸運はここにもわずかに効く（説明には書いていない）
        return min(0.9, 0.03 + self.upgrades["crit"] * 0.03 + self.upgrades["luck"] * 0.005)

    @property
    def crit_mult(self):
        return 2.0 + self.upgrades["critdmg"] * 0.4

    @property
    def combo_mult(self):
        return 1.0 + min(self.combo, COMBO_MAX) * 0.01

    @property
    def buff_active(self):
        return self.buff_left > 0

    @property
    def mining_rate(self):
        """押しっぱなしのときの毎秒の振り回数。手動連打はこれを超えられる。"""
        return BASE_MINING_RATE + self.upgrades["speed"] * RATE_PER_SPEED_LV

    @property
    def move_speed(self):
        # 上げすぎると鉱石を殴りきる前に通り過ぎてしまうので、伸びは控えめにする
        return 2.2 + self.upgrades["move"] * 0.22

    @property
    def gold_mult(self):
        # 鉱床ニョキニョキは深層でしか買えない。鉱石が増える＝実入りも増える。
        return 1.0 + self.upgrades["luck"] * 0.08 + self.upgrades["vein"] * 0.02

    def attack_damage(self, crit):
        dmg = self.base_attack * PICKAXES[self.pickaxe]["mult"] * self.combo_mult
        if self.buff_active:
            dmg *= self.buff_mult
        if crit:
            dmg *= self.crit_mult
        return int(dmg)

    @property
    def average_dps(self):
        """幻に挑めるかの判定用。押しっぱなしを基準に、会心の期待値を込みで概算する。"""
        dmg = self.base_attack * PICKAXES[self.pickaxe]["mult"]
        dmg *= 1.0 + min(COMBO_MAX, 60) * 0.01
        dmg *= 1.0 + self.crit_rate * (self.crit_mult - 1.0)
        if self.buff_active:
            dmg *= self.buff_mult
        return dmg * self.mining_rate

    def gain_exp(self, amount):
        if self.level >= MAX_LEVEL:
            self.exp = 0
            return 0
        self.exp += amount
        levels = 0
        while self.exp >= self.exp_to_next:
            self.exp -= self.exp_to_next
            self.level += 1
            levels += 1
            if self.level >= MAX_LEVEL:
                self.exp = 0
                break
        return levels

    def move(self):
        vx = vy = 0
        if pyxel.btn(pyxel.KEY_LEFT):
            vx -= 1
        if pyxel.btn(pyxel.KEY_RIGHT):
            vx += 1
        if pyxel.btn(pyxel.KEY_UP):
            vy -= 1
        if pyxel.btn(pyxel.KEY_DOWN):
            vy += 1
        if vx or vy:
            d = math.hypot(vx, vy)
            self.x += vx / d * self.move_speed
            self.y += vy / d * self.move_speed
            if vx:
                self.face = 1 if vx > 0 else -1
            # 坑夫のスプライトは「立ち」と「振り」の2枚しかなく歩行の絵が無い。
            # 絵を足さずに歩いて見せるため、歩幅ごとに体を1px持ち上げる。
            # これだけで氷の上を滑っているようには見えなくなる。
            self.walk += self.move_speed / WALK_STRIDE
        else:
            self.walk = 0.0
        # ノックバックは入力とは別に乗せる。操作不能にはせず、押し戻されるだけ。
        if abs(self.kbx) > 0.05 or abs(self.kby) > 0.05:
            self.x += self.kbx
            self.y += self.kby
            self.kbx *= 0.80
            self.kby *= 0.80
        else:
            self.kbx = self.kby = 0.0
        self.x = max(5, min(SCREEN_W - 5, self.x))
        self.x = max(12, min(SCREEN_W - 12, self.x))
        self.y = max(FIELD_TOP + 14, min(FIELD_BOTTOM - 14, self.y))

    def update_combo(self):
        if pyxel.frame_count - self.last_hit_frame > COMBO_TIMEOUT:
            self.combo = 0
        if self.swing > 0:
            self.swing -= 1
        if self.invuln > 0:
            self.invuln -= 1
        # ショップを開いている間は盤面が止まるので、薬の効き目も止める。
        # pyxel.frame_count で管理すると買い物中に薬が焼けてしまう。
        if self.buff_left > 0:
            self.buff_left -= 1

    def draw(self):
        # 無敵の間は点滅させる。何が起きたかを一目で分からせる。
        if self.invuln > 0 and (pyxel.frame_count // 2) % 2 == 0:
            return
        x, y = int(self.x), int(self.y) + self.step_bob
        if HAS_SPRITES:
            u, v = SPR_MINER[1 if self.swing > 0 else 0]
            # 幅を負にすると左右反転して描ける
            pyxel.blt(x - 8, y - 9, 0, u, v, 16 * self.face, 16, COLKEY)
        else:
            pyxel.rect(x - 3, y - 4, 6, 8, 12)
            pyxel.rect(x - 4, y - 6, 8, 3, 10)
            pyxel.pset(x + self.face, y - 6, 7)
            pyxel.rect(x - 3, y + 4, 2, 2, 1)
            pyxel.rect(x + 1, y + 4, 2, 2, 1)
        # 手に持ったピッケル。向いている側に出して、振るたびに上下させる
        draw_pickaxe(x + self.face * 5, y + 1, self.pickaxe,
                     PICK_POSE.get(self.swing, PICK_POSE[0]), self.face)


# ==============================================================================
#  本体
# ==============================================================================
class App:
    def __init__(self):
        global FONT
        # ESC はプレイ中の一時停止に使うので、Pyxel の「ESCで即終了」は切る。
        pyxel.init(SCREEN_W, SCREEN_H, title="ほりほりナポ", fps=FPS,
                   quit_key=pyxel.KEY_NONE)
        FONT = load_jp_font()
        load_resources()
        self.setup_sounds()
        self.bgm_on = True
        self.state = ST_TITLE
        self.title_cursor = 0
        if LANG_SELECT:
            pref = store_load("lang") or {}
            set_lang(pref.get("lang") if pref.get("lang") in ("ja", "en") else detect_lang())
        self.load_title_saves()
        self.reset()
        pyxel.run(self.update, self.draw)

    def reset(self):
        self.player = Player()
        self.floor_index = 0
        self.ores = []
        self.pests = []
        self.pest_timer = 0
        self.cat = None
        self.cat_bell = False
        self.trinkets = set()       # 買ったバッジ
        self.completed = False      # バッジ3種そろえた（以降 経験値10倍）
        self.finale = 0             # 最深部ボス撃破の演出カウンタ
        self.finale_pos = (0.0, 0.0)
        self.maxed = False          # レベル上限に到達した
        self.fanfare = 0            # お祝い表示の残りフレーム
        self.fanfare_lines = ()
        self.fanfare_col = 10
        self.particles = []
        self.popups = []
        self.ladder = None
        self.shake = 0.0
        self.shake_ang = 0.0
        self.message = ""
        self.message_col = 7
        self.message_timer = 0
        self.phantom_cooldown = 0
        self.phantom_kills = {}      # 階 -> その階で砕いたボスの数
        self.shop_cursor = 0
        self.shop_scroll = 0
        self.shop_tab = 0
        self.shop_seen = set()      # お店を閉じたときに買えた品物の種類
        self._shop_new = False
        self.cheat_pos = 0
        self.cheated = False        # この回で裏技を使った
        self.potion_used = False    # この回で薬を飲んだ（実績「薬いらず」用）
        self.downed = False         # この回で力尽きた（実績「無傷の採掘」用）
        self.toasts = []            # 実績解除の知らせ。[キー, 残りフレーム]
        self.new_best = False       # クリア画面で「新記録」を出すか
        self.paused = False
        self.pause_cursor = 0
        self.ladder_ask = False      # ハシゴに触って「そのまま / おりる」を聞いている
        self.ladder_cursor = 0
        self.ladder_snooze = False   # 足もとにハシゴが出たときは、離れるまで反応しない
        self.play_frames = 0
        self.clear_page = 0
        self.clear_frames = 0
        self.rank = None
        self.clear_time = 0        # 本編クリア時のタイム。深層に潜っても動かさない
        self.deep_end = False      # 深層の最深部を砕いたか
        self.build_background()

    def build_background(self):
        """洞窟の床を8x8タイルで敷き詰め、ふちを岩壁で囲む。階層ごとの配置は固定。"""
        fl = FLOORS[self.floor_index]
        rng = random.Random(self.floor_index * 7919)
        self.tiles = []       # (x, y, スプライト番号)
        self.rubble = []      # (x, y, スプライト番号)
        for ty in range(FIELD_TOP, FIELD_BOTTOM, 8):
            for tx in range(0, SCREEN_W, 8):
                self.tiles.append((tx, ty, rng.randrange(len(SPR_FLOOR))))
        for _ in range(22):
            # グリッドに乗せると模様に見えるので、わざと半端な位置に置く
            x = rng.randint(10, SCREEN_W - 18)
            y = rng.randint(FIELD_TOP + 10, FIELD_BOTTOM - 18)
            self.rubble.append((x, y, rng.randrange(len(SPR_RUBBLE))))
        # 図形描画に落ちたときのための予備
        self.bg_dots = [(rng.randint(0, SCREEN_W - 1), rng.randint(FIELD_TOP, FIELD_BOTTOM - 1),
                         13 if rng.random() < 0.08 else fl["rock"]) for _ in range(130)]

    # --- 音 -----------------------------------------------------------------
    #   Pyxelの発音チャンネルは0〜3の4本しかない。
    #   効果音を ch0/ch1、BGMを ch2/ch3 に分けないと、採掘のたびにBGMが止まる。
    def setup_sounds(self):
        s = pyxel.sounds
        # 採掘ヒットは一番よく鳴る音。小さすぎると、他の効果音が増えたときに
        # 埋もれて「掘っている手応え」が消える。他とつり合う音量にする。
        s[0].set("a3", "p", "4", "f", 5)                        # 採掘ヒット
        s[1].set("c4f4", "s", "43", "f", 5)                     # 会心の一撃
        s[2].set("f2c2", "n", "65", "f", 8)                     # 鉱石を壊した
        s[3].set("c3e3g3c4", "t", "6666", "n", 7)               # レベルアップ
        s[4].set("e3b3e4", "s", "544", "n", 8)                  # 購入・入手
        s[5].set("c2g1c1", "t", "777", "v", 22)                 # 幻が現れた
        s[6].set("c3g2e2c2", "t", "6543", "f", 16)              # 幻が消えた
        s[7].set("g2c3e3g3c4e4g4c4", "t", "77777777", "n", 9)   # 階層移動・クリア
        s[8].set("a3", "n", "3", "f", 12)                       # コウモリの気配
        s[9].set("c2g1", "n", "76", "f", 10)                    # 弾かれた
        s[10].set("e4a4", "s", "43", "n", 7)                    # ネコが飛びかかった
        s[11].set("g3c4e4g4c4", "s", "45666", "n", 6)            # 実績解除

        s[20].set("c1rrrg1rrra1rrrf1rrr", "t", "6", "n", 26)    # BGM ベース
        s[21].set("rrc2rrg2rrra2rrf2rr", "p", "5", "f", 26)     # BGM 上モノ
        pyxel.musics[0].set([], [], [20], [21])

        # エンディング。坑道のBGMより遅く、明るく解決させる。
        s[22].set("f1rrrc2rrrd2rrrc2rrr", "t", "4", "n", 22)    # ED ベース
        s[23].set("f2rc3ra2rf2rg2ra2rf2rc2r", "s", "3", "n", 22)  # ED メロディ
        pyxel.musics[1].set([], [], [22], [23])

    def start_bgm(self):
        if self.bgm_on:
            pyxel.playm(0, loop=True)

    def toggle_bgm(self):
        self.bgm_on = not self.bgm_on
        if self.bgm_on:
            # クリア画面で点け直したときに坑道のBGMに戻らないようにする
            pyxel.playm(1 if self.state == ST_CLEAR else 0, loop=True)
        else:
            pyxel.stop()

    # ==========================================================================
    #  更新
    # ==========================================================================
    def update(self):
        if pyxel.btnp(pyxel.KEY_M):
            self.toggle_bgm()

        if self.state == ST_TITLE:
            self.update_title()
        elif self.state == ST_PLAY:
            self.update_play()
        elif self.state == ST_SHOP:
            self.update_shop()
        elif self.state == ST_CLEAR:
            self.update_clear()
        elif self.state == ST_INTRO:
            self.update_intro()

        if self.fanfare > 0:
            self.fanfare -= 1
        if self.finale > 0:
            self.finale -= 1
            # 一発で終わらせず、間を置いて2回追い打ちの爆発を重ねる。
            # 「まだ続く」→「これで本当に終わり」の間ができる。
            if self.finale in (48, 24):
                x, y = self.finale_pos
                self.add_shake(SHAKE_PHANTOM * 1.4)
                pyxel.play(1, 6 if self.finale == 48 else 5)
                for i in range(70):
                    self.particles.append(
                        Particle(x, y, (7, 10, 14, 11)[i % 4],
                                 speed=4.5, life=42, size=2))
        self.particles = [p for p in self.particles if p.update()]
        self.popups = [p for p in self.popups if p.update()]
        if self.shake > 0.0:
            self.shake *= SHAKE_DECAY
            if self.shake < SHAKE_MIN:
                self.shake = 0.0
        if self.message_timer > 0:
            self.message_timer -= 1
        self.update_toasts()

    def load_title_saves(self):
        self.suspend_data = store_load("suspend")
        self.record = store_load("record") or {}
        self.ach = set(self.record.get("ach", []))
        self.migrate_record()
        self.title_cursor = 0
        self.title_view = None      # "ach" のとき実績一覧、"erase1"/"erase2" のときデータ消去の確認
        self.ach_cursor = 0
        self.erase_cursor = 0

    def migrate_record(self):
        """実績ができる前の記録から、取れていたはずの実績を黙って埋める。"""
        rec = self.record
        got = set()
        if rec.get("best_rank"):
            got.add("clear")
            order = rank_order(rec["best_rank"])
            for mark, key in (("C", "rank_c"), ("B", "rank_b"), ("A", "rank_a"), ("S", "rank_s")):
                if order <= rank_order(mark):
                    got.add(key)
            if order <= rank_order("A"):
                got.add("deep")         # Aランク以上ならボーナスステージに入れていた
            got.add("first_boss")
        if rec.get("deep_end"):
            got |= {"deep", "deep_end"}
        if int(rec.get("clears", 0)) >= 3:
            got.add("regular")
        if not got <= self.ach:
            self.ach |= got
            self.record = dict(rec, ach=sorted(self.ach))
            store_save("record", self.record)

    def title_options(self):
        opts = ("resume", "new", "ach") if self.suspend_data else ("new", "ach")
        if LANG_SELECT:
            opts += ("lang",)        # itch.io 版だけ。日本語 / English
        if self.suspend_data or self.record:
            opts += ("erase",)       # 教室のPCで「最初から」遊びたい子のため。消すものがあるときだけ
        return opts

    def update_erase(self):
        """データ消去の確認。2回「けす」を選んだときだけ消す。最初のカーソルは「やめる」。"""
        if pyxel.btnp(pyxel.KEY_DOWN) or pyxel.btnp(pyxel.KEY_UP):
            self.erase_cursor ^= 1
            pyxel.play(1, 0)
        if pyxel.btnp(pyxel.KEY_X) or pyxel.btnp(pyxel.KEY_ESCAPE):
            self.title_view = None
            return
        if pyxel.btnp(pyxel.KEY_Z) or pyxel.btnp(pyxel.KEY_RETURN):
            if self.erase_cursor == 0:
                self.title_view = None
            elif self.title_view == "erase1":
                self.title_view = "erase2"
                self.erase_cursor = 0
                pyxel.play(1, 0)
            else:
                store_delete("suspend")
                store_delete("record")
                self.load_title_saves()
                self.title_msg = 120
                pyxel.play(1, 4)

    def draw_erase(self):
        pyxel.dither(0.6)
        pyxel.rect(0, 0, SCREEN_W, SCREEN_H, 0)
        pyxel.dither(1.0)
        w, h = 216, 124
        x, y = (SCREEN_W - w) // 2, 64
        first = self.title_view == "erase1"
        panel(x, y, w, h, 1, 8, 5)
        if first:
            lines = ("すべてのデータを けして、", "はじめの状態に もどしますか？")
        else:
            lines = ("ほんとうに けしていい？", "記録・じっせき・中断セーブが", "ぜんぶ きえて もどせません。")
        for i, ln in enumerate(lines):
            text_o_center(SCREEN_W // 2, y + 10 + i * 14, ln, 7 if i == 0 else 6)
        opts = ("やめる", "けす" if first else "ぜんぶ けす")
        for i, label in enumerate(opts):
            ly = y + 62 + i * 18
            sel = i == self.erase_cursor
            if sel:
                pyxel.rect(x + 40, ly - 3, w - 80, FONT_H + 5, 5)
                text_o(x + 48, ly, "▶", 10)
            text_o(x + 64, ly, label, (8 if i == 1 else 10) if sel else 7)
        cmds = (("↑↓", "えらぶ"), ("Z", "けってい"))
        total = sum(self.cmd_box_w(k, a) for k, a in cmds) + 8
        cx = SCREEN_W // 2 - total // 2
        for k, a in cmds:
            self.draw_cmd_box(cx, y + h + 6, k, a)
            cx += self.cmd_box_w(k, a) + 8

    def update_title(self):
        if getattr(self, "title_msg", 0) > 0:
            self.title_msg -= 1
        if self.title_view in ("erase1", "erase2"):
            self.update_erase()
            return
        if self.title_view == "ach":
            n = len(ACHIEVEMENTS)
            c = self.ach_cursor
            if pyxel.btnp(pyxel.KEY_RIGHT) or pyxel.btnp(pyxel.KEY_LEFT):
                c ^= 1
            if pyxel.btnp(pyxel.KEY_DOWN):
                c = (c + 2) % n
            if pyxel.btnp(pyxel.KEY_UP):
                c = (c - 2) % n
            self.ach_cursor = min(c, n - 1)
            if any(pyxel.btnp(k) for k in (pyxel.KEY_Z, pyxel.KEY_X, pyxel.KEY_S,
                                           pyxel.KEY_RETURN, pyxel.KEY_ESCAPE)):
                self.title_view = None
            return
        opts = self.title_options()
        if pyxel.btnp(pyxel.KEY_DOWN):
            self.title_cursor = (self.title_cursor + 1) % len(opts)
        if pyxel.btnp(pyxel.KEY_UP):
            self.title_cursor = (self.title_cursor - 1) % len(opts)
        self.title_cursor = min(self.title_cursor, len(opts) - 1)
        if pyxel.btnp(pyxel.KEY_Z) or pyxel.btnp(pyxel.KEY_RETURN) or pyxel.btnp(pyxel.KEY_SPACE):
            if opts[self.title_cursor] == "ach":
                self.title_view = "ach"
                pyxel.play(1, 4)
                return
            if opts[self.title_cursor] == "lang":
                set_lang("en" if LANG == "ja" else "ja")
                store_save("lang", {"lang": LANG})
                pyxel.play(1, 0)
                return
            if opts[self.title_cursor] == "erase":
                self.title_view = "erase1"
                self.erase_cursor = 0
                pyxel.play(1, 0)
                return
            if opts[self.title_cursor] == "resume" and self.resume(self.suspend_data):
                return
            self.reset()
            self.state = ST_INTRO
            pyxel.play(1, 4)
            return
        if pyxel.btnp(pyxel.KEY_ESCAPE) and not IS_WEB:
            pyxel.quit()

    # --- はじめの お話 -----------------------------------------------------
    def update_intro(self):
        if any(pyxel.btnp(k) for k in (pyxel.KEY_Z, pyxel.KEY_RETURN, pyxel.KEY_SPACE,
                                       pyxel.KEY_X, pyxel.KEY_ESCAPE)):
            pyxel.play(1, 0)
            self.start_play()

    def start_play(self):
        """お話のあと、坑道に入る。タイムはここから数える。"""
        self.state = ST_PLAY
        self.start_bgm()

    def draw_intro(self):
        t = pyxel.frame_count
        pyxel.cls(1)
        for i in range(40):
            x, y = (i * 83 + 11) % SCREEN_W, (i * 47 + 9) % 120
            if (t // 10 + i) % 6 == 0:
                pyxel.pset(x, y, 7)
            elif (t // 10 + i) % 6 < 3:
                pyxel.pset(x, y, 5)
        # 地面
        pyxel.rect(0, 112, SCREEN_W, 12, 4)
        pyxel.line(0, 112, SCREEN_W, 112, 9)
        self.draw_mine_entrance(t)
        # ナポ（右の坑道の方を向いて、ピッケルを持つ）
        nb = int(math.sin(t * 0.2) * 1.5)
        nx, ny = 34, 64 + nb
        # ピッケルは本編と同じ絵（はじめの木のピッケル）を、手もとから上へ立てて持つ
        draw_pickaxe(nx + 13 * 3 + 1, ny + 11 * 3 + 1, 0, -1.4, 1, scale=3)
        draw_pixel_art(NAPO_INTRO_ART, NAPO_INTRO_COLS, nx, ny, 3)
        draw_outlined_art(("ff",), {"f": 15}, nx + 13 * 3, ny + 11 * 3, 3)   # 柄をにぎる手

        bx, by, bw, bh = 8, 132, SCREEN_W - 16, 90
        panel(bx, by, bw, bh, 0, 10, 1)
        y = by + 12
        for line in INTRO_LINES:
            if line:
                text_o(bx + 14, y, line, 7)
            y += 14
        if (t // 15) % 2 == 0:
            text_o_center(SCREEN_W // 2, SCREEN_H - 22, f"[{kn('Z')}] スタート", 10)

    @staticmethod
    def draw_mine_entrance(t):
        """お話の右側。岩山に木の枠の坑道があって、中で鉱石が光っている。"""
        # 岩山（地面より上だけ）
        pyxel.clip(0, 0, SCREEN_W, 112)
        pyxel.elli(118, 30, 150, 170, 13)
        pyxel.ellib(118, 30, 150, 170, 0)
        for i in range(30):
            rx, ry = 128 + (i * 37) % 120, 40 + (i * 23) % 70
            if pyxel.pget(rx, ry) == 13 and pyxel.pget(rx + 4, ry) == 13:
                pyxel.line(rx, ry, rx + 4, ry, 5)
                pyxel.line(rx + 1, ry - 1, rx + 3, ry - 1, 7)
        pyxel.clip()
        # 坑道の口（中は真っ暗）
        x0, x1, top = 166, 222, 68
        pyxel.rect(x0, top, x1 - x0, 112 - top, 0)
        # 中の鉱石。かわるがわる光る
        for i, (kind, ox, oy) in enumerate((("gold", 180, 86), ("gem", 207, 80),
                                            ("silver", 194, 100), ("shard", 210, 102))):
            draw_ore_icon(kind, ox, oy, 1)
            if (t // 6 + i * 5) % 20 == 0:
                pyxel.line(ox + 5, oy - 9, ox + 5, oy - 3, 7)
                pyxel.line(ox + 2, oy - 6, ox + 8, oy - 6, 7)
        # 線路が奥へ続く
        pyxel.line(178, 123, 184, 112, 13)
        pyxel.line(210, 123, 204, 112, 13)
        for y in (115, 119, 123):
            k = (123 - y) * 6 // 11
            pyxel.line(178 + k - 1, y, 210 - k + 1, y, 4)
        # 木の枠（柱2本と梁）
        for px in (x0 - 6, x1):
            pyxel.rect(px, top - 2, 6, 112 - top + 2, 4)
            pyxel.rectb(px, top - 2, 6, 112 - top + 2, 0)
            pyxel.line(px + 1, top - 1, px + 1, 110, 9)
        pyxel.rect(x0 - 10, top - 9, x1 - x0 + 20, 8, 4)
        pyxel.rectb(x0 - 10, top - 9, x1 - x0 + 20, 8, 0)
        pyxel.line(x0 - 9, top - 8, x1 + 8, top - 8, 9)

    # --- 中断セーブ ---------------------------------------------------------
    def suspend_snapshot(self):
        p = self.player
        return {
            "floor": self.floor_index,
            "level": p.level, "exp": p.exp, "gold": p.gold,
            "owned": sorted(p.owned),
            "potions": p.potions, "potions_bought": p.potions_bought,
            "buff_left": p.buff_left, "buff_mult": p.buff_mult,
            "upgrades": dict(p.upgrades),
            "total_mined": p.total_mined, "hp": p.hp,
            "cat": self.cat is not None, "cat_bell": self.cat_bell,
            "trinkets": sorted(self.trinkets),
            "completed": self.completed, "maxed": self.maxed,
            "phantom_kills": {str(k): v for k, v in self.phantom_kills.items()},
            "phantom_cooldown": self.phantom_cooldown,
            "play_frames": self.play_frames,
            "rank": list(self.rank) if self.rank else None,
            "clear_time": self.clear_time,
            "cheated": self.cheated,
            "potion_used": self.potion_used,
            "downed": self.downed,
        }

    def suspend(self):
        if store_save("suspend", self.suspend_snapshot()):
            self.paused = False
            pyxel.stop()
            self.state = ST_TITLE
            self.load_title_saves()
        else:
            self.set_message("セーブできなかった…", 8)
            self.paused = False

    def resume(self, d):
        """中断セーブから再開する。読めたらその場でセーブを消す。"""
        store_delete("suspend")
        self.suspend_data = None
        self.reset()
        p = self.player
        try:
            floor = int(d["floor"])
            if not 0 <= floor < len(FLOORS):
                raise ValueError(floor)
            self.floor_index = floor
            p.level, p.exp, p.gold = int(d["level"]), d["exp"], d["gold"]
            p.owned = {int(i) for i in d["owned"]} or {0}
            p.potions, p.potions_bought = int(d["potions"]), int(d["potions_bought"])
            p.buff_left, p.buff_mult = int(d["buff_left"]), float(d["buff_mult"])
            for k in p.upgrades:
                p.upgrades[k] = int(d["upgrades"].get(k, 0))
            p.total_mined = int(d["total_mined"])
            p.hp = max(1, min(p.max_hp, int(d["hp"])))
            self.cat_bell = bool(d["cat_bell"])
            self.trinkets = set(d["trinkets"])
            self.completed, self.maxed = bool(d["completed"]), bool(d["maxed"])
            self.phantom_kills = {int(k): int(v) for k, v in d["phantom_kills"].items()}
            self.play_frames = int(d["play_frames"])
            self.rank = tuple(d["rank"]) if d["rank"] else None
            self.clear_time = int(d["clear_time"])
            self.cheated = bool(d["cheated"])
            self.potion_used = bool(d.get("potion_used", False))
            self.downed = bool(d.get("downed", False))
            cooldown = int(d["phantom_cooldown"])
            has_cat = bool(d["cat"])
        except Exception:
            self.reset()
            self.set_message("セーブが読めなかった… はじめからになります", 8)
            self.state = ST_PLAY
            self.start_bgm()
            return True

        # その階の入口から。鉱石や邪魔者は降りてきたときと同じく作り直す。
        p.x = SCREEN_W / 2
        p.y = (FIELD_TOP + FIELD_BOTTOM) / 2
        if has_cat:
            self.cat = Cat(p.x - 15, p.y + 4)
        self.build_background()
        # 中断で幻の待ち時間を縮められないよう、残りはそのまま引き継ぐ
        self.phantom_cooldown = max(cooldown, PHANTOM_COOLDOWN // 2)
        self.pest_timer = self.pest_interval(FLOORS[self.floor_index]["pest"])
        if self.floor_cleared:
            # ボスを倒した後に中断した階。もう一度倒さないと降りられないのは理不尽なので
            self.spawn_ladder(p.x, p.y)
        self.state = ST_PLAY
        self.start_bgm()
        self.set_message("つづきから ―― " + FLOORS[self.floor_index]["name"], 11)
        return True

    # --- 一時停止 -----------------------------------------------------------
    PAUSE_OPTIONS = ("つづける", "中断してタイトルへ")

    def update_pause(self):
        n = len(self.PAUSE_OPTIONS)
        if pyxel.btnp(pyxel.KEY_DOWN):
            self.pause_cursor = (self.pause_cursor + 1) % n
        if pyxel.btnp(pyxel.KEY_UP):
            self.pause_cursor = (self.pause_cursor - 1) % n
        if pyxel.btnp(pyxel.KEY_Z) or pyxel.btnp(pyxel.KEY_RETURN):
            if self.pause_cursor == 0:
                self.paused = False
            else:
                self.suspend()
            return
        if (pyxel.btnp(pyxel.KEY_ESCAPE) or pyxel.btnp(pyxel.KEY_R)
                or pyxel.btnp(pyxel.KEY_X)):
            self.paused = False

    # --- ハシゴ -------------------------------------------------------------
    def near_ladder(self, r=14):
        return (self.ladder is not None and
                math.hypot(self.player.x - self.ladder[0], self.player.y - self.ladder[1]) <= r)

    def ladder_options(self):
        last = self.floor_index == len(FLOORS) - 1
        return ("そのまま", "坑道を出る" if last else "おりる")

    def ladder_ready(self):
        return self.near_ladder() and not self.ladder_snooze

    def check_ladder(self):
        """足もとに出たハシゴは、一度離れるまで反応させない（ボスを砕く連打でうっかり降りない）。"""
        if self.ladder_snooze and not self.near_ladder(22):
            self.ladder_snooze = False

    def use_ladder(self):
        """ふつうの階はすぐ降りる。いちばん底のハシゴはゲームが終わるので、聞いてから。"""
        if self.floor_index == len(FLOORS) - 1:
            self.ladder_ask = True
            self.ladder_cursor = 0
            pyxel.play(1, 0)
        else:
            self.try_descend()

    def update_ladder_ask(self):
        self.play_frames += 1      # 聞いている間もタイムは進む（休むとは別）
        if pyxel.btnp(pyxel.KEY_DOWN) or pyxel.btnp(pyxel.KEY_UP):
            self.ladder_cursor ^= 1
            pyxel.play(1, 0)
        if pyxel.btnp(pyxel.KEY_Z) or pyxel.btnp(pyxel.KEY_RETURN):
            self.ladder_ask = False
            if self.ladder_cursor == 1:
                self.try_descend()
            return
        if pyxel.btnp(pyxel.KEY_X) or pyxel.btnp(pyxel.KEY_ESCAPE):
            self.ladder_ask = False

    def draw_ladder_ask(self):
        opts = self.ladder_options()
        w, h = 120, 62
        lx, ly = self.ladder
        x = max(4, min(SCREEN_W - w - 4, int(lx) - w // 2))
        y = int(ly) - 14 - h if ly - 14 - h >= FIELD_TOP + 2 else int(ly) + 16
        panel(x, y, w, h, 1, 10, 5)
        for i, label in enumerate(opts):
            oy = y + 8 + i * 17
            if i == self.ladder_cursor:
                pyxel.rect(x + 6, oy - 3, w - 12, FONT_H + 5, 5)
                text_o(x + 12, oy, "▶", 10)
            text_o(x + 26, oy, label, 10 if i == self.ladder_cursor else 7)
        self.draw_cmd_box(x + w // 2 - self.cmd_box_w("Z", "けってい") // 2, y + h - 19,
                          "Z", "けってい", h=15, hl=True)

    # --- 実績 ---------------------------------------------------------------
    def unlock(self, key):
        if self.cheated or key in self.ach:
            return
        self.ach.add(key)
        self.record = dict(self.record, ach=sorted(self.ach))
        store_save("record", self.record)
        self.toasts.append([key, TOAST_TIME])
        pyxel.play(1, 11)       # ch2,3 は BGM が使うので、効果音の ch1 で鳴らす

    def unlock_clear(self):
        """本編クリアで解ける実績をまとめて見る。"""
        self.unlock("clear")
        order = rank_order(self.rank[0])
        for mark, key in (("C", "rank_c"), ("B", "rank_b"), ("A", "rank_a"), ("S", "rank_s")):
            if order <= rank_order(mark):
                self.unlock(key)
        if not self.potion_used:
            self.unlock("no_potion")
        if not self.downed:
            self.unlock("no_down")

    def update_toasts(self):
        if self.toasts:
            # 一度にたくさん取ったとき（初クリアなど）は、待たせすぎないよう早送り
            self.toasts[0][1] -= 2 if len(self.toasts) > 2 else 1
            if self.toasts[0][1] <= 0:
                self.toasts.pop(0)

    def record_clear(self):
        """本編クリアの記録を残す。裏技を使った回は残さない。"""
        if self.cheated:
            return
        rec = dict(self.record)
        mark = self.rank[0]
        if "best_rank" not in rec or rank_order(mark) < rank_order(rec["best_rank"]):
            rec["best_rank"] = mark
        if "best_time" not in rec or self.clear_time < rec["best_time"]:
            rec["best_time"] = self.clear_time
            self.new_best = "best_time" in self.record   # 初回は「新記録」と言わない
        rec["clears"] = int(rec.get("clears", 0)) + 1
        self.record = rec
        store_save("record", rec)
        if rec["clears"] >= 3:
            self.unlock("regular")

    @property
    def bonus_time(self):
        """ボーナスステージ（B6〜B10）にかかった時間。"""
        return max(0, self.play_frames - self.clear_time)

    def record_deep_end(self):
        if self.cheated:
            return
        rec = dict(self.record, deep_end=True)
        if "best_bonus" not in rec or self.bonus_time < rec["best_bonus"]:
            self.new_best = "best_bonus" in rec
            rec["best_bonus"] = self.bonus_time
        self.record = rec
        store_save("record", rec)
        if self.bonus_time < BONUS_RUSH_SEC * FPS:
            self.unlock("bonus_rush")

    def update_play(self):
        if self.paused:
            self.update_pause()
            return
        if self.ladder_ask:
            self.update_ladder_ask()
            return
        if any(pyxel.btnp(k) for k in (pyxel.KEY_X, pyxel.KEY_RETURN, pyxel.KEY_ESCAPE,
                                       pyxel.KEY_R)):
            # 一時停止。X（キーボード下の段）が正式。Enter・ESC・START でも開ける。
            # 止めている間はタイムも薬の残り時間も進まない。
            self.paused = True
            self.pause_cursor = 0
            return
        self.play_frames += 1
        p = self.player
        p.move()
        p.update_combo()

        for o in self.ores:
            o.update()
        self.expire_ores()

        if pyxel.frame_count % ORE_SPAWN_INTERVAL == 0:
            self.try_spawn()
        if self.phantom_cooldown > 0:
            self.phantom_cooldown -= 1

        if self.ladder_ready() and pyxel.btnp(pyxel.KEY_Z):
            self.use_ladder()       # ハシゴの上で Z を押し直したら降りる（その回は掘らない）
        else:
            self.handle_mining()
        self.update_pests()
        self.update_cat()
        self.check_cheat()

        if TUNING_DMG and pyxel.btnp(pyxel.KEY_D):
            globals()["DMG_MODE"] = (DMG_MODE + 1) % len(DMG_MODES)
            for o in self.ores:
                o.acc_dmg, o.acc_life = 0, 0
            self.popups = []
            self.set_message(f"ダメージ表示: {DMG_MODES[DMG_MODE][0]}", 14)
        if TUNING:
            for i in range(len(PEST_PRESETS)):
                if pyxel.btnp(pyxel.KEY_1 + i):
                    globals()["PEST_LEVEL"] = i
                    self.set_message(f"コウモリ: {PEST_PRESETS[i][0]}", 14)
        if pyxel.btnp(pyxel.KEY_V):
            self.use_potion()
        if pyxel.btnp(pyxel.KEY_C) or pyxel.btnp(pyxel.KEY_S):
            self.state = ST_SHOP
            self.shop_cursor = 0
            self.shop_scroll = 0
            # 新しく買えるものがある売り場から開く
            new = self.affordable_kinds() - self.shop_seen
            for i, (_, its) in enumerate(self.shop_tabs()):
                if any(self.item_kind(it) in new for it in its):
                    self.shop_tab = i
                    break
        self.check_ladder()

    def handle_mining(self):
        """押した瞬間は必ず1回振る。押しっぱなしの間は毎秒 mining_rate 回まで自動で振る。
        つまり手動連打は自動連打より速くできるので、連打がそのまま腕前になる。"""
        p = self.player
        targets = self.find_targets()

        if pyxel.btnp(pyxel.KEY_Z):
            p.mine_charge = 0.0
            for o in targets:
                self.mine(o)
        elif pyxel.btn(pyxel.KEY_Z):
            p.mine_charge += p.mining_rate / FPS
            while p.mine_charge >= 1.0:
                p.mine_charge -= 1.0
                if not targets:
                    break
                for o in targets:
                    if o in self.ores:
                        self.mine(o)
        else:
            p.mine_charge = 0.0

    def check_cheat(self):
        """上 上 下 下 右 左 右 左 B A で所持金が増える。
        矢印は移動にも使うが、こちらは押した瞬間だけを見るので操作の邪魔にならない。"""
        pressed = next((c for c, k in CHEAT_KEYS.items() if pyxel.btnp(k)), None)
        if pressed is None:
            return
        if pressed == CHEAT_CODE[self.cheat_pos]:
            self.cheat_pos += 1
            if self.cheat_pos >= len(CHEAT_CODE):
                self.cheat_pos = 0
                self.cheated = True
                self.player.gold += CHEAT_GOLD
                self.set_message(f"↑↑↓↓→←→← B A      +{fmt(CHEAT_GOLD)}", 14)
                pyxel.play(1, 3)
                self.add_shake(SHAKE_PHANTOM)
                for _ in range(30):
                    self.particles.append(
                        Particle(self.player.x, self.player.y, 14, speed=3.0, life=28))
        else:
            # 押し間違えたら最初から。ただし1文字目と同じキーなら、そこから数え直す。
            self.cheat_pos = 1 if pressed == CHEAT_CODE[0] else 0

    # --- 邪魔者 -------------------------------------------------------------
    def update_pests(self):
        p = self.player
        cfg = FLOORS[self.floor_index]["pest"]

        self.pest_timer -= 1
        if self.pest_timer <= 0:
            self.spawn_pest(cfg)
            self.pest_timer = self.pest_interval(cfg)

        for q in self.pests:
            q.update(p.x, p.y)
            if (q.can_hit and p.invuln <= 0
                    and math.hypot(q.x - p.x, q.y - p.y) < pest_tuning()[1]):
                self.hit_player(q)
        self.pests = [q for q in self.pests if not q.dead]

    def pest_interval(self, cfg):
        """運が高いほど間隔が空く。説明はしない。"""
        lv = self.player.upgrades["luck"]
        return int(cfg["every"] * FPS * (1.0 + lv * PEST_LUCK_INTERVAL))

    def spawn_pest(self, cfg):
        """盤面のふちから湧かせる。プレイヤーの真横には出さない。"""
        if len(self.pests) >= cfg["max"]:
            return
        pos = None
        for _ in range(20):
            if random.random() < 0.5:
                x = random.choice([12, SCREEN_W - 12])
                y = random.randint(FIELD_TOP + 14, FIELD_BOTTOM - 14)
            else:
                x = random.randint(14, SCREEN_W - 14)
                y = random.choice([FIELD_TOP + 12, FIELD_BOTTOM - 12])
            if math.hypot(x - self.player.x, y - self.player.y) > 44:
                pos = (x, y)
                break
        if pos is None:
            return
        lv = self.player.upgrades["luck"]
        warn = int(cfg["warn"] + lv * PEST_LUCK_WARN)
        self.pests.append(Pest(pos[0], pos[1], cfg["speed"] * pest_tuning()[4],
                               warn, cfg["linger"]))
        pyxel.play(1, 8)

    # --- ほりほりネコ -------------------------------------------------------
    def update_cat(self):
        if self.cat is None:
            return
        p = self.player
        cat = self.cat
        cat.update(p)

        # 邪魔者に飛びかかる。クールタイムがあるので、群れは捌けない。
        if cat.can_guard:
            for q in self.pests:
                if not q.can_hit:
                    continue
                if math.hypot(q.x - cat.x, q.y - cat.y) < CAT_GUARD_R:
                    cat.leap(q.x, q.y, self.cat_bell)
                    q.driven_off(cat.x, cat.y)
                    for _ in range(6):
                        self.particles.append(Particle(q.x, q.y, 10, speed=2.2, life=14))
                    pyxel.play(0, 10)
                    break

        # 落とし物。運が高いほど見つけるし、見つける額も増える（gold_multが乗る）。
        cat.find_timer -= 1
        if cat.find_timer <= 0:
            cat.find_timer = CAT_FIND_INTERVAL
            lv = p.upgrades["luck"]
            if random.random() < CAT_FIND_CHANCE + lv * CAT_FIND_LUCK:
                base = FLOORS[self.floor_index]["cat_find"]
                gold = int(base * random.uniform(0.7, 1.6) * p.gold_mult)
                p.gold += gold
                self.popups.append(Popup(cat.x, cat.y - 10, f"+{fmt(gold)}", 10))
                self.set_message(f"ラッキー！ ネコが {fmt(gold)} を見つけた", 10)
                pyxel.play(1, 4)

    def hit_player(self, pest):
        """本体の罰はHPではなくコンボ。0.67秒で切れるので、弾かれた時点で確定で飛ぶ。"""
        p = self.player
        p.hp -= 1
        p.invuln = PLAYER_INVULN
        p.combo = 0
        p.last_hit_frame = -999
        p.mine_charge = 0.0

        ang = math.atan2(p.y - pest.y, p.x - pest.x)
        p.kbx = math.cos(ang) * PEST_KNOCKBACK
        p.kby = math.sin(ang) * PEST_KNOCKBACK
        pest.on_hit_player()

        for _ in range(6):
            self.particles.append(Particle(p.x, p.y, 8, speed=2.0, life=14))
        self.add_shake(SHAKE_HIT)
        pyxel.play(1, 9)

        if p.hp <= 0:
            self.on_player_down()
        else:
            self.set_message("邪魔された！ コンボが切れた", 8)

    def on_player_down(self):
        """HPが尽きた。B1〜B5では1階層戻されるだけで、装備も金も強化もそのまま残る。
        失うのは時間だけ。タイムで評価されるこのゲームでは、それで十分に重い。"""
        p = self.player
        if self.rank is None:
            self.downed = True      # 本編中だけ数える。ボーナスステージは別腹
        p.hp = p.max_hp
        p.invuln = PLAYER_INVULN * 2
        p.kbx = p.kby = 0.0
        p.combo = 0
        self.pests = []
        self.ores = []
        self.add_shake(SHAKE_PHANTOM)
        pyxel.play(1, 6)

        if self.floor_index > 0:
            self.floor_index -= 1
            self.build_background()
            # 一度抜けた階なので、ハシゴは見つかったままにしておく
            self.ladder = None
            self.spawn_ladder(SCREEN_W / 2, (FIELD_TOP + FIELD_BOTTOM) / 2)
            self.set_message("力尽きた… " + FLOORS[self.floor_index]["name"] + " まで戻された", 8)
        else:
            self.set_message("力尽きた… 掘りかけの鉱石が崩れた", 8)

        # 戻された先の階を基準に引き直す
        self.phantom_cooldown = self.phantom_wait()
        self.pest_timer = self.pest_interval(FLOORS[self.floor_index]["pest"])
        p.x = SCREEN_W / 2
        p.y = (FIELD_TOP + FIELD_BOTTOM) / 2

    def expire_ores(self):
        alive = []
        for o in self.ores:
            if o.is_expired():
                if o.phantom:
                    self.on_phantom_escape(o)
                else:
                    for _ in range(4):
                        self.particles.append(Particle(o.x, o.y, 5, speed=1.0, life=12))
            else:
                alive.append(o)
        self.ores = alive

    # --- スポーン -----------------------------------------------------------
    @property
    def floor_cleared(self):
        return self.phantom_kills.get(self.floor_index, 0) > 0

    def phantom_wait(self):
        """次のボスまでの待ち。撃破済みの階では長い。運がそれを取り戻す。"""
        if not self.floor_cleared:
            return PHANTOM_COOLDOWN
        lv = self.player.upgrades["luck"]
        return max(PHANTOM_COOLDOWN,
                   int(PHANTOM_RESPAWN_COOLDOWN - lv * PHANTOM_RESPAWN_LUCK_COOL))

    def phantom_chance(self):
        if not self.floor_cleared:
            return PHANTOM_SPAWN_CHANCE
        lv = self.player.upgrades["luck"]
        return min(PHANTOM_SPAWN_CHANCE,
                   PHANTOM_RESPAWN_CHANCE + lv * PHANTOM_RESPAWN_LUCK)

    @property
    def ore_cap(self):
        return MAX_ORE_ON_SCREEN + self.player.upgrades["vein"]

    @property
    def ore_per_spawn(self):
        return 1 + self.player.upgrades["vein"] // VEIN_PER_SPAWN

    def phantom_reward_rate(self):
        """2体目以降は取り分が減り、狩るほどさらに減る。運がその全体を押し上げる。"""
        n = self.phantom_kills.get(self.floor_index, 0)
        if n == 0:
            return 1.0
        lv = self.player.upgrades["luck"]
        base = min(1.0, PHANTOM_REPEAT_REWARD + lv * PHANTOM_REPEAT_LUCK)
        return base * (PHANTOM_REPEAT_DECAY ** (n - 1))

    def try_spawn(self):
        fl = FLOORS[self.floor_index]
        has_phantom = any(o.phantom for o in self.ores)

        if (not has_phantom and self.phantom_cooldown <= 0
                and random.random() < self.phantom_chance()):
            pos = self.find_spawn_pos(PHANTOM_R)
            if pos:
                boss = Ore(pos[0], pos[1], None, self.floor_index, phantom=True)
                # 幸運は主が留まる時間も伸ばす。運を鍛える道にも勝ち筋がある。
                boss.lifetime = int(boss.lifetime * (1.0 + self.player.upgrades["luck"] * 0.02))
                self.ores.append(boss)
                pyxel.play(1, 5)
                self.set_message("ボスが現れた…！", 8)
                return

        cap = self.ore_cap
        for _ in range(self.ore_per_spawn):
            if len([o for o in self.ores if not o.phantom]) >= cap:
                return
            self.spawn_one_ore(fl)

    def spawn_one_ore(self, fl):
        kind = self.weighted_kind(self.spawn_table(fl))
        pos = self.find_spawn_pos(ORE_TYPES[kind]["r"])
        if pos:
            self.ores.append(Ore(pos[0], pos[1], kind, self.floor_index))

    def spawn_table(self, fl):
        """その階のスポーン表。運で増える枠があれば足して返す。"""
        table = dict(fl["spawn"])
        lv = self.player.upgrades["luck"]
        for kind, per in fl.get("spawn_luck", {}).items():
            table[kind] = table.get(kind, 0) + per * lv
        return table

    @staticmethod
    def weighted_kind(table):
        r = random.uniform(0, sum(table.values()))
        upto = 0
        for kind, w in table.items():
            upto += w
            if r <= upto:
                return kind
        return list(table)[-1]

    def find_spawn_pos(self, radius):
        for _ in range(30):
            x = random.randint(radius + 10, SCREEN_W - radius - 10)
            y = random.randint(FIELD_TOP + radius + 10, FIELD_BOTTOM - radius - 10)
            if math.hypot(x - self.player.x, y - self.player.y) < 32:
                continue
            if self.ladder and math.hypot(x - self.ladder[0], y - self.ladder[1]) < radius + 14:
                continue
            if any(math.hypot(x - o.x, y - o.y) < radius + o.r + 3 for o in self.ores):
                continue
            return (x, y)
        return None

    # --- 採掘 ---------------------------------------------------------------
    @property
    def mine_reach(self):
        # 採掘範囲 Lv0（本編）は 9px のまま。深層で伸ばすと円が広がるが、
        # 最大でも画面の 1/4 を囲むくらい（半径 ~63px）で止める。
        # それ以上だと画面外にサークルが出て「掘ってる感」が消える。
        return MINE_REACH + int(self.player.upgrades["reach"] * 1.8)

    def find_target(self):
        best, best_d = None, 1e9
        r = self.mine_reach
        for o in self.ores:
            d = math.hypot(o.x - self.player.x, o.y - self.player.y) - o.r
            if d <= r and d < best_d:
                best, best_d = o, d
        return best

    def find_targets(self):
        """掘る判定の円に入っている鉱石を全部返す。採掘範囲が0なら実質いつも1個以下。"""
        r = self.mine_reach
        return [o for o in self.ores
                if math.hypot(o.x - self.player.x, o.y - self.player.y) - o.r <= r]

    def mine(self, ore):
        p = self.player
        p.swing = 4
        p.combo += 1
        if p.combo >= 100:
            self.unlock("combo")
        p.last_hit_frame = pyxel.frame_count
        p.face = 1 if ore.x >= p.x else -1

        crit = random.random() < p.crit_rate
        dmg = p.attack_damage(crit)
        first_hit = not ore.hit_once
        ore.hit_once = True
        ore.hp -= dmg
        ore.hit_shake = 3

        ang = math.atan2(p.y - ore.y, p.x - ore.x)
        hx, hy = ore.x + math.cos(ang) * ore.r, ore.y + math.sin(ang) * ore.r
        for _ in range(6 if crit else 3):
            self.particles.append(Particle(hx, hy, 10 if crit else ore.col, speed=2.2, life=12))

        mode = DMG_MODES[DMG_MODE][1]
        if crit:
            pyxel.play(0, 1)
            if mode in ("all", "crit"):
                px, py = self.damage_pos(ore)
                self.popups.append(Popup(px, py, fmt(dmg), 10, crit=True, exact=True))
        else:
            pyxel.play(0, 0)
            if mode == "all":
                px, py = self.damage_pos(ore)
                self.popups.append(Popup(px, py, fmt(dmg), 7, exact=True))
        if mode == "accum":
            ore.acc_dmg += dmg
            ore.acc_life = DMG_ACC_LIFE
            ore.acc_crit = ore.acc_crit or crit

        if ore.phantom and first_hit:
            self.judge_phantom(ore)
        if ore.hp <= 0:
            self.break_ore(ore)

    @staticmethod
    def damage_pos(ore):
        """ダメージ数字を出す位置。鉱石の上半分の輪郭に沿って散らす。
        真上に固定すると積み重なって読めず、遠くに散らすと鉱石から浮く。
        左上〜真上〜右上の弧に、輪郭のすぐ外側という置き方で両方を避ける。"""
        a = random.uniform(math.pi * 1.12, math.pi * 1.88)
        d = ore.r + random.uniform(3, 11)
        return ore.x + math.cos(a) * d, ore.y + math.sin(a) * d

    def judge_phantom(self, ore):
        """勝てるかどうかは教えない。ゲージが動くかどうかという、見れば分かる情報だけ返す。"""
        five_sec = self.player.average_dps * 5
        if five_sec < ore.max_hp * 0.02:
            self.set_message("ビクともしない…！", 8)
        else:
            self.set_message("硬い…！だが、確かに削れている", 10)

    def break_ore(self, ore):
        p = self.player
        if ore in self.ores:
            self.ores.remove(ore)

        for _ in range(20 if ore.phantom else 10):
            self.particles.append(
                Particle(ore.x, ore.y, ore.col, speed=3.4, life=26, size=2 if ore.phantom else 1))
        self.add_shake(SHAKE_PHANTOM if ore.phantom else SHAKE_BREAK)

        if ore.phantom:
            self.on_phantom_break(ore)
            return

        pyxel.play(1, 2)
        gold = int(ore.gold * p.gold_mult)
        p.gold += gold
        before_steps = p.mined_steps
        p.total_mined += 1
        levels = p.gain_exp(ore.exp * self.exp_mult)
        self.popups.append(Popup(ore.x, ore.y - 10, f"+{fmt(gold)}", 10))

        if p.mined_steps > before_steps:
            pyxel.play(1, 3)
            self.set_message(f"{p.total_mined}個！  腕が上がった  攻撃力 +{MINED_STEP_ATK}", 10)
            self.add_shake(SHAKE_BREAK)
            for _ in range(20):
                self.particles.append(Particle(p.x, p.y, 10, speed=2.8, life=26))

        if levels:
            pyxel.play(1, 3)
            self.set_message(f"レベルアップ！  Lv.{p.level}", 11)
            for _ in range(14):
                self.particles.append(Particle(p.x, p.y, 11, speed=2.6, life=24))
            self.check_max_level()

    def on_phantom_break(self, ore):
        p = self.player

        if self.floor_index == NORMAL_LAST and self.rank is None:
            # 本編クリア。ランクとタイムをここで確定させ、以後は動かさない。
            # ボーナスステージで力尽きて B5 に戻されたあと、もう一度ボスを砕いても
            # クリアをやり直さない（rank が決まっていれば、ふつうのボス扱い）。
            p.gold += int(ore.gold * p.gold_mult)
            p.gain_exp(ore.exp * self.exp_mult)
            self.enter_clear(deep=False)
            return

        pyxel.play(1, 7)
        if self.floor_index == 0:
            self.unlock("first_boss")
        first = not self.floor_cleared
        rate = self.phantom_reward_rate()
        self.phantom_kills[self.floor_index] = self.phantom_kills.get(self.floor_index, 0) + 1
        self.phantom_cooldown = self.phantom_wait()
        gold = int(ore.gold * p.gold_mult * rate)
        p.gold += gold
        p.gain_exp(int(ore.exp * rate) * self.exp_mult)
        self.popups.append(Popup(ore.x, ore.y - 14, f"+{fmt(gold)}", 10, crit=True))

        last = self.floor_index == len(FLOORS) - 1
        if last and first:
            # 最深部の主。一発の爆発で終わらせず、連鎖する衝撃波にして
            # 「これで最後を砕いた」と分かる間を作る（update/draw_finaleが続きを担う）。
            self.finale = 70
            self.finale_pos = (ore.x, ore.y)
            self.add_shake(SHAKE_PHANTOM * 2)
            pyxel.play(1, 7)
            for i in range(90):
                self.particles.append(
                    Particle(ore.x, ore.y, (7, 10, 14, 12)[i % 4],
                             speed=5.5, life=50, size=3 if i % 3 else 2))
        if first:
            self.spawn_ladder(ore.x, ore.y)
            if last:
                self.set_message(f"{ore.name}を砕いた！  坑道の底が見えた", 10)
            else:
                self.set_message(f"{ore.name}を砕いた！ 下への道が開けた", 11)
        else:
            self.set_message(f"{ore.name}を砕いた！  +{fmt(gold)}", 11)

    def on_phantom_escape(self, ore):
        self.phantom_cooldown = self.phantom_wait()
        pyxel.play(1, 6)
        if ore.hp_ratio >= 0.999:
            self.set_message(f"{ore.name}は岩壁の奥へ消えた…", 13)
        else:
            self.set_message(f"あと{int(ore.hp_ratio * 100)}%だった…消えてしまった", 13)
        for _ in range(16):
            self.particles.append(Particle(ore.x, ore.y, 2, speed=1.6, life=24))

    def enter_clear(self, deep):
        pyxel.stop()
        pyxel.play(1, 7)
        pyxel.play(2, 4)              # 追加のきらめき
        self.new_best = False
        if not deep:
            self.rank = self.judge_rank()
            self.clear_time = self.play_frames
            # B5 は撃破済みとして扱う。戻されたときのハシゴや、再撃破の取り分がそろう
            self.phantom_kills[NORMAL_LAST] = max(1, self.phantom_kills.get(NORMAL_LAST, 0))
            self.record_clear()
            self.unlock_clear()
        else:
            self.record_deep_end()
            self.unlock("deep_end")
        self.deep_end = deep
        self.clear_page = 0
        self.clear_frames = 0
        self.state = ST_CLEAR
        if self.bgm_on:
            pyxel.playm(1, loop=True)

    def judge_rank(self):
        sec = self.play_frames // FPS
        rank = next((r[1:] for r in RANKS if sec < r[0]), RANKS[-1][1:])
        if self.cheated:
            # ランクは付けない。ボーナスステージへ行けるかはタイムどおり。
            return CHEAT_RANK + (rank[2],)
        return rank

    # --- 階層移動 -----------------------------------------------------------
    def spawn_ladder(self, near_x, near_y):
        """ハシゴの上に出す「そのまま / おりる」の枠が盤面の上端で切れないよう、出現位置を下寄りに限定する。"""
        if self.ladder is not None:
            return
        top = FIELD_TOP + 42
        pos = None
        for _ in range(40):
            cand = self.find_spawn_pos(10)
            if cand and cand[1] >= top:
                pos = cand
                break
        if pos is None:
            pos = (max(20, min(SCREEN_W - 20, int(near_x))),
                   random.randint(top, FIELD_BOTTOM - 20))
        self.ladder = pos
        # 足もとに出たときは、いったん離れるまで「おりる？」を聞かない
        self.ladder_snooze = self.near_ladder(22)
        pyxel.play(1, 4)

    def try_descend(self):
        if self.ladder is None:
            return
        if math.hypot(self.player.x - self.ladder[0], self.player.y - self.ladder[1]) > 14:
            return
        if self.floor_index == len(FLOORS) - 1:
            # B10 の主を砕いたあとのハシゴ。登る＝坑道を出る＝エンディング。
            # 撃破後もそのまま居残って稼げるので、コンプ狙いはハシゴを無視して掘り続ける。
            self.enter_clear(deep=True)
            return
        self.floor_index += 1
        self.ladder = None
        self.ores = []
        self.pests = []
        self.phantom_cooldown = PHANTOM_COOLDOWN // 2
        if self.floor_cleared:
            # 力尽きて1階層戻された後、また上ってきた場合。この階のボスは
            # 既に倒し済みなので、on_player_down と同じくハシゴは出したままにする。
            # ここで出さないと、まだ手つかずの階と違って「撃破済みなのに
            # ボスの低確率な再出現を待つしかない」という詰みに近い状態になる。
            self.spawn_ladder(SCREEN_W / 2, (FIELD_TOP + FIELD_BOTTOM) / 2)
        # 降りた直後は必ず一息つける。降りた瞬間に殴られるのは理不尽なので。
        self.pest_timer = self.pest_interval(FLOORS[self.floor_index]["pest"])
        self.player.hp = self.player.max_hp
        self.player.potions_bought = 0
        self.player.kbx = self.player.kby = 0.0
        self.player.x = SCREEN_W / 2
        self.player.y = (FIELD_TOP + FIELD_BOTTOM) / 2
        if self.cat is not None:
            self.cat.x = self.player.x - 15
            self.cat.y = self.player.y + 4
            self.cat.pounce = 0
        self.build_background()
        pyxel.play(1, 7)
        self.set_message(FLOORS[self.floor_index]["name"] + " へ降りた", 11)
        for _ in range(24):
            self.particles.append(Particle(self.player.x, self.player.y, 13, speed=2.4, life=26))

    def use_potion(self):
        p = self.player
        if p.potions <= 0:
            self.set_message("怪しい薬を持っていない", 13)
            return
        p.potions -= 1
        self.potion_used = True
        mult, sec = self.roll_potion()
        p.buff_mult = mult
        p.buff_left = int(sec * FPS)
        pyxel.play(1, 4)

        # 何が出たかは言葉だけで返す。倍率は見せない。
        # 「これは当たりだ」が言い回しで伝わればよく、数字は要らない。
        top = POTION_TIERS[-1][0]
        if mult >= top:
            msg, col = "頭の芯が灼ける！ 何でも砕ける", 10
        elif mult >= 2.2:
            msg, col = "全身が沸き立つ！", 10
        elif mult >= 1.9:
            msg, col = "力がみなぎる！", 10
        elif mult >= 1.6:
            msg, col = "じんわり効いてきた", 11
        else:
            msg, col = "……気のせいか？", 13
        self.set_message(msg, col)
        if mult >= top:
            self.add_shake(SHAKE_PHANTOM)
            self.unlock("jackpot")
        for _ in range(40 if mult >= top else (18 if mult >= 1.9 else 8)):
            self.particles.append(
                Particle(p.x, p.y, 7 if mult >= top else 10, speed=3.0, life=26))

    def roll_potion(self):
        """効き目を引く。運は良い段の出やすさと、効いている長さの両方に効く。"""
        lv = self.player.upgrades["luck"]
        weights = [0.0 if lv < need else max(0.0, base + (lv - need) * per)
                   for _, base, per, need in POTION_TIERS]
        r = random.uniform(0, sum(weights))
        mult = POTION_TIERS[0][0]
        for (m, _, _, _), w in zip(POTION_TIERS, weights):
            if r < w:
                mult = m
                break
            r -= w
        # 運が高いほど長い方へ寄せる
        t = random.random() ** (1.0 / (1.0 + lv * POTION_LUCK_SEC))
        sec = POTION_SEC_MIN + (POTION_SEC_MAX - POTION_SEC_MIN) * t
        return mult, round(sec)

    # --- ショップ -----------------------------------------------------------
    def potion_price(self):
        return FLOORS[self.floor_index]["potion"]

    @property
    def in_deep(self):
        return self.floor_index > NORMAL_LAST

    def upgrade_max(self, u):
        """深層では上限が解放される。"""
        return u.get("deep_max", u["max"]) if self.in_deep else u["max"]

    def shop_items(self):
        """ピッケルは全種を並べる。石で妥協するか鉄まで貯めるかを自分で選べる。"""
        p = self.player
        items = []
        for i, pk in enumerate(PICKAXES):
            if i == 0:
                continue
            # 深層の品は、深層に来るまで並べない。本編だけ遊ぶ人の目には触れない。
            if pk.get("deep") and self.floor_index <= NORMAL_LAST:
                continue
            if i in p.owned:
                items.append({"type": "pickaxe", "idx": i, "label": pk["name"],
                              "sub": "しょゆう済み", "price": None, "col": pk["col"]})
            else:
                items.append({"type": "pickaxe", "idx": i, "label": pk["name"],
                              "sub": f"攻撃力 x{pk['mult']}", "price": pk["price"],
                              "col": pk["col"]})
        for u in UPGRADES:
            if u.get("deep") and not self.in_deep:
                continue
            lv = p.upgrades[u["key"]]
            umax = self.upgrade_max(u)
            if lv >= umax:
                items.append({"type": "upgrade", "key": u["key"], "label": f"{u['name']}（最大）",
                              "sub": "", "price": None, "col": 6})
            else:
                items.append({"type": "upgrade", "key": u["key"],
                              "label": f"{u['name']}  Lv.{lv}/{umax}",
                              "sub": "", "price": int(u["base"] * (u["rate"] ** lv)),
                              "col": 6})
        if self.cat is None:
            items.append({"type": "cat", "label": "ほりほりネコ",
                          "sub": "ついてくる。邪魔者を追い払う", "price": CAT_PRICE, "col": 10})
        elif self.in_deep and not self.cat_bell:
            items.append({"type": "bell", "label": "ネコの鈴",
                          "sub": "ネコの動きが少し軽くなる",
                          "price": CAT_BELL_PRICE, "col": 10})
        left = POTION_PER_FLOOR - p.potions_bought
        items.append({"type": "potion",
                      "label": f"怪しい薬（所持 {p.potions}）",
                      "sub": ("飲むまで効き目はわからない"
                              if left > 0 else "この階ではもう売ってくれない"),
                      "price": self.potion_price() if left > 0 else None, "col": 10})
        # コレクション。深層で、他に買うものがなくなった金持ち向け。
        if self.in_deep:
            for key, name, sub, price in TRINKETS:
                bought = key in self.trinkets
                items.append({"type": "trinket", "key": key,
                              "label": name if not bought else f"{name}（所持）",
                              "sub": sub, "price": None if bought else price, "col": 14})
        return items

    SHOP_ROWS = 6                # 説明つきの売り場で、一度に見える数
    SHOP_LIST_H = 6 * 27         # 品物リストの高さ

    def shop_layout(self, items):
        """(一度に見える数, 1行の高さ)。説明のない売り場は1行を低くして、たくさん並べる。"""
        if any(it["sub"] for it in items):
            return self.SHOP_ROWS, 27
        return self.SHOP_LIST_H // 19, 19
    #   お店の売り場。左右で切り替える。売り場が見えていれば、
    #   ピッケルのほかにも買えるものがあると、低学年でも気づける。
    SHOP_TABS = (("ピッケル", ("pickaxe",)), ("つよさ", ("upgrade",)),
                 ("なかま", ("cat", "bell")), ("くすり", ("potion",)),
                 ("バッジ", ("trinket",)))

    def shop_tabs(self):
        """[(売り場の名前, 品物のリスト)]。品物のない売り場は出さない。"""
        items = self.shop_items()
        tabs = []
        for name, types in self.SHOP_TABS:
            its = [it for it in items if it["type"] in types]
            if its:
                tabs.append((name, its))
        return tabs

    def affordable(self, it):
        return it["price"] is not None and self.player.gold >= it["price"]

    @staticmethod
    def item_kind(it):
        return (it["type"], it.get("key"), it.get("idx"))

    def affordable_kinds(self):
        return {self.item_kind(it) for it in self.shop_items() if self.affordable(it)}

    def shop_has_new(self):
        """前にお店を閉じたときには買えなかった品物が、いま買えるか。
        10フレームに1回だけ調べる（毎フレーム品物を並べ直すのは無駄なので）。"""
        if pyxel.frame_count % 10 == 0 or not hasattr(self, "_shop_new"):
            self._shop_new = bool(self.affordable_kinds() - self.shop_seen)
        return self._shop_new

    def update_shop(self):
        tabs = self.shop_tabs()
        self.shop_tab %= len(tabs)
        if pyxel.btnp(pyxel.KEY_RIGHT, 12, 6) or pyxel.btnp(pyxel.KEY_LEFT, 12, 6):
            step = 1 if pyxel.btnp(pyxel.KEY_RIGHT, 12, 6) else -1
            self.shop_tab = (self.shop_tab + step) % len(tabs)
            self.shop_cursor = self.shop_scroll = 0
            pyxel.play(1, 0)
        items = tabs[self.shop_tab][1]
        n = len(items)
        self.shop_cursor = max(0, min(self.shop_cursor, n - 1))
        if pyxel.btnp(pyxel.KEY_DOWN, 12, 4):
            self.shop_cursor = (self.shop_cursor + 1) % n
        if pyxel.btnp(pyxel.KEY_UP, 12, 4):
            self.shop_cursor = (self.shop_cursor - 1) % n
        # カーソルが見える位置までリストをスクロールする
        rows, _ = self.shop_layout(items)
        self.shop_scroll = max(min(self.shop_scroll, self.shop_cursor),
                               self.shop_cursor - rows + 1)
        self.shop_scroll = max(0, min(self.shop_scroll, max(0, n - rows)))
        if pyxel.btnp(pyxel.KEY_Z) or pyxel.btnp(pyxel.KEY_RETURN):
            self.buy(items[self.shop_cursor])
        if any(pyxel.btnp(k) for k in (pyxel.KEY_X, pyxel.KEY_C, pyxel.KEY_S, pyxel.KEY_ESCAPE)):
            self.close_shop()

    def close_shop(self):
        self.state = ST_PLAY
        # いま買えるものは「見た」ことにする。次に新しく買えるものが出たら、みせを光らせる
        self.shop_seen = self.affordable_kinds()
        self._shop_new = False

    def buy(self, item):
        p = self.player
        price = item["price"]
        if price is None:
            self.set_message("これ以上は買えない", 13)
            return
        if p.gold < price:
            self.set_message("お金が足りない…", 8)
            return

        p.gold -= price
        pyxel.play(1, 4)
        if item["type"] == "pickaxe":
            before = p.pickaxe
            p.owned.add(item["idx"])
            if p.pickaxe != before:
                self.set_message(f"{PICKAXES[p.pickaxe]['name']} を手に入れた！", 11)
            else:
                self.set_message(f"{PICKAXES[item['idx']]['name']} を手に入れた", 11)
        elif item["type"] == "upgrade":
            p.upgrades[item["key"]] += 1
            if item["key"] == "vein":
                self.set_message(f"鉱床がざわめいた…！  同時に {self.ore_cap} 個まで湧く", 11)
            else:
                self.set_message(f"{item['label'].split()[0]} を強化した！", 11)
        elif item["type"] == "bell":
            self.cat_bell = True
            self.set_message("ネコが鈴をつけた！  身のこなしが軽くなった", 11)
            self.unlock("bell")
        elif item["type"] == "cat":
            self.cat = Cat(p.x - p.face * 15, p.y + 4)
            self.set_message("ほりほりネコが ついてきた！", 11)
            self.unlock("cat")
        elif item["type"] == "trinket":
            self.trinkets.add(item["key"])
            self.set_message(f"{item['label']} を買った。……で、なんの意味が？", 14)
            self.check_completion()
        else:
            p.potions += 1
            p.potions_bought += 1
            left = POTION_PER_FLOOR - p.potions_bought
            self.set_message(f"怪しい薬を買った（この階であと{left}本）", 11)

    def celebrate(self, lines, col=10, burst=90):
        """画面いっぱいのお祝い。バッジ達成とレベル上限で共用する。"""
        self.fanfare = FANFARE_TIME
        self.fanfare_lines = lines
        self.fanfare_col = col
        self.add_shake(SHAKE_PHANTOM)
        pyxel.play(1, 3)
        p = self.player
        for i in range(burst):
            self.particles.append(
                Particle(p.x, p.y, (10, 7, 14, 11)[i % 4], speed=4.2, life=40, size=2))

    @property
    def exp_mult(self):
        """バッジを揃えたあとは経験値10倍。レベル上限までの最後の追い込み。"""
        return COMPLETE_EXP_MULT if self.completed else 1

    def check_completion(self):
        """バッジを3つそろえたか。UIの「バッジ棚」とバナーの文言どおり、
        判定もバッジだけを見る。以前はピッケル・強化・ネコ・鈴まで全部
        買い切ることを条件にしていて、バッジを3つ持っていても他が未購入だと
        発動しないズレたバグになっていた。"""
        if self.completed:
            return
        if len(self.trinkets) >= len(TRINKETS):
            self.completed = True
            self.unlock("badges")
            self.celebrate(("バッジ ３つ そろった！",
                            f"ここから 経験値 {COMPLETE_EXP_MULT}倍！",
                            f"めざせ レベル {MAX_LEVEL}"), col=10)

    def check_max_level(self):
        if self.maxed or self.player.level < MAX_LEVEL:
            return
        self.maxed = True
        self.unlock("maxed")
        self.celebrate((f"レベル {MAX_LEVEL} 到達！",
                        "もう これ以上 強くなれない",
                        "完全制覇！"), col=7, burst=140)

    def update_clear(self):
        self.clear_frames += 1
        mark, title, can_deep = self.rank
        push = pyxel.btnp(pyxel.KEY_Z) or pyxel.btnp(pyxel.KEY_RETURN)

        if not self.deep_end and can_deep and self.floor_index == NORMAL_LAST:
            # Aランク以上なら、結果 -> 坑道の続きの話 -> 実際に潜る、と進める
            if self.clear_page == 0 and push:
                self.clear_page = 1
                return
            if self.clear_page == 1 and push:
                self.descend_to_deep()
                return
        if self.deep_end and self.clear_page == 0 and push:
            # 深層を踏破した。結果 -> 締めの一枚 へ
            self.clear_page = 1
            return
        if pyxel.btnp(pyxel.KEY_R):
            self.reset()
            self.state = ST_PLAY
            self.start_bgm()
            return
        # 掘る最中の連打がそのまま入って、結果も見ずにタイトルへ戻らないよう、
        # 「もう一度」の案内が出てからだけ受け付ける。
        if (self.clear_frames >= self.CLEAR_CUE["prompt"]
                and (pyxel.btnp(pyxel.KEY_ESCAPE) or pyxel.btnp(pyxel.KEY_X))):
            pyxel.stop()
            self.state = ST_TITLE
            self.load_title_saves()

    def descend_to_deep(self):
        """本編クリア後、さらに下へ潜る。ランクとタイムは確定済みなので触らない。"""
        self.floor_index = NORMAL_LAST + 1
        self.unlock("deep")
        self.state = ST_PLAY
        self.ladder = None
        self.ores = []
        self.pests = []
        self.popups = []
        self.phantom_cooldown = PHANTOM_COOLDOWN
        self.pest_timer = self.pest_interval(FLOORS[self.floor_index]["pest"])
        p = self.player
        p.hp = p.max_hp
        p.potions_bought = 0
        p.kbx = p.kby = 0.0
        p.x, p.y = SCREEN_W / 2, (FIELD_TOP + FIELD_BOTTOM) / 2
        if self.cat is not None:
            self.cat.x, self.cat.y = p.x - 15, p.y + 4
            self.cat.pounce = 0
        self.build_background()
        self.start_bgm()
        pyxel.play(1, 7)
        self.set_message(FLOORS[self.floor_index]["name"] + " へ降りた", 11)
        for _ in range(24):
            self.particles.append(Particle(p.x, p.y, 13, speed=2.4, life=26))

    def set_message(self, s, col=7):
        self.message = s
        self.message_col = col
        self.message_timer = 80

    def add_shake(self, amount):
        """画面を揺らす。強い揺れが来たときだけ向きを引き直す。
        頻度の高い出来事（通常ヒット・会心）からは呼ばないこと。"""
        if amount > self.shake:
            self.shake = amount
            self.shake_ang = random.uniform(0, math.tau)

    # ==========================================================================
    #  描画
    # ==========================================================================
    def draw(self):
        if self.state == ST_TITLE:
            self.draw_title()
            return
        if self.state == ST_INTRO:
            self.draw_intro()
            return
        if self.state == ST_CLEAR:
            self.draw_clear()
            self.draw_toast()
            return

        pyxel.cls(0)
        self.draw_field()
        self.draw_top_bar()
        self.draw_bottom_bar()
        if self.state == ST_SHOP:
            self.draw_shop()
        if self.ladder_ask and self.ladder is not None:
            self.draw_ladder_ask()
        elif self.state == ST_PLAY and self.ladder is not None and getattr(self, "_ladder_hint", None):
            x, y = self._ladder_hint
            act = "坑道を出る" if self.floor_index == len(FLOORS) - 1 else "おりる"
            w = self.cmd_box_w("Z", act)
            self.draw_cmd_box(int(x) - w // 2, int(y) - 32, "Z", act, h=15, hl=True)
        if self.paused:
            self.draw_pause()
        if self.finale > 0:
            self.draw_finale_banner()
        if self.fanfare > 0:
            self.draw_fanfare()
        self.draw_toast()

    def draw_toast(self):
        """実績解除の知らせ。上の帯の上にかぶせて、上からすべり込ませる。"""
        if not self.toasts:
            return
        key, left = self.toasts[0]
        slide = min(TOAST_TIME - left, left, 6)
        y = -18 + slide * 3
        pyxel.rect(0, y, SCREEN_W, 18, 1)
        pyxel.rect(0, y + 17, SCREEN_W, 1, 10)
        self.draw_ach_icon(6, y + 4, True)
        text_o(20, y + 3, "じっせき解除！", 10)
        text_o(20 + text_w("じっせき解除！") + 8, y + 3, ACH_NAME[key], 7)

    @staticmethod
    def draw_ach_icon(x, y, got):
        """10x10 の実績マーク。取ったら金の星、まだなら空の枠。"""
        if got:
            pyxel.rect(x, y, 10, 10, 9)
            pyxel.rectb(x, y, 10, 10, 0)
            cx, cy = x + 5, y + 5
            pyxel.tri(cx, cy - 4, cx - 3, cy + 3, cx + 3, cy + 3, 10)
            pyxel.tri(cx - 4, cy - 1, cx + 4, cy - 1, cx, cy + 2, 10)
            pyxel.pset(cx, cy - 2, 7)
        else:
            pyxel.rect(x, y, 10, 10, 1)
            pyxel.rectb(x, y, 10, 10, 5)

    # --- 盤面 ---------------------------------------------------------------
    def draw_field(self):
        fl = FLOORS[self.floor_index]
        # 盤面の外に絵がはみ出さないよう切り取る。これでテロップと鉱石が重ならない。
        pyxel.clip(0, FIELD_TOP, SCREEN_W, FIELD_BOTTOM - FIELD_TOP)
        pyxel.rect(0, FIELD_TOP, SCREEN_W, FIELD_BOTTOM - FIELD_TOP, fl["bg"])

        if self.shake > 0.0:
            w = math.cos(pyxel.frame_count * SHAKE_SPEED) * self.shake
            pyxel.camera(int(math.cos(self.shake_ang) * w),
                         int(math.sin(self.shake_ang) * w))

        if HAS_SPRITES:
            # 階層ごとに岩の色を差し替えてから床を敷く
            for src, dst in fl["pal"].items():
                pyxel.pal(src, dst)
            for x, y, i in self.tiles:
                u, v = SPR_FLOOR[i]
                pyxel.blt(x, y, 0, u, v, 8, 8)
            for x, y, i in self.rubble:
                u, v = SPR_RUBBLE[i]
                pyxel.blt(x, y, 0, u, v, 8, 8, COLKEY)
            # 盤面のふちを岩壁で囲む
            wu, wv = SPR_WALL
            for x in range(0, SCREEN_W, 8):
                pyxel.blt(x, FIELD_TOP, 0, wu, wv, 8, 8)
                pyxel.blt(x, FIELD_BOTTOM - 8, 0, wu, wv, 8, 8)
            for y in range(FIELD_TOP, FIELD_BOTTOM, 8):
                pyxel.blt(0, y, 0, wu, wv, 8, 8)
                pyxel.blt(SCREEN_W - 8, y, 0, wu, wv, 8, 8)
            pyxel.pal()
        else:
            for x, y, c in self.bg_dots:
                pyxel.pset(x, y, c)

        if self.ladder:
            self.draw_ladder(*self.ladder)

        # 採掘範囲（伸ばしているときだけ）
        if self.player.upgrades["reach"] > 0:
            self.draw_reach()

        if self.finale > 0:
            self.draw_finale_rings()

        target = self.find_target()
        best = self.best_kind()
        for o in sorted(self.ores, key=lambda o: o.y):
            o.draw(targeted=(o is target), best=(o.kind == best))
        if self.cat is not None:
            self.cat.draw()
        self.player.draw()
        for q in self.pests:
            q.draw()
        for p in self.particles:
            p.draw()
        for p in self.popups:
            p.draw()

        pyxel.camera()
        pyxel.clip()
        self.draw_badges()
        pyxel.line(0, FIELD_TOP - 1, SCREEN_W, FIELD_TOP - 1, 5)
        pyxel.line(0, FIELD_BOTTOM, SCREEN_W, FIELD_BOTTOM, 5)

    def best_kind(self):
        """この階に出る鉱石のうち、いちばん高く売れる種類。"""
        fl = FLOORS[self.floor_index]
        kinds = list(fl["spawn"]) + list(fl.get("spawn_luck", {}))
        return max(kinds, key=lambda k: ORE_TYPES[k]["gold"])

    def draw_reach(self):
        """採掘範囲。円の線を引くのではなく、
        ・ふだんは足もとに点線の輪をゆっくり回して「ここまで届く」とだけ見せる
        ・振るたびに、ピッケルの衝撃が地面を伝わる波を輪まで走らせる
        で、離れた鉱石が砕けるのは「衝撃波が届くから」に見えるようにする。"""
        p = self.player
        rr = self.mine_reach
        cx, cy = p.x, p.y
        # 点線の輪。長さ2pxの点を等間隔に並べて回す
        n = max(16, int(rr * 0.9))
        rot = pyxel.frame_count * 0.015
        # どの階の床の上でも見えるよう、白を半分だけ（ディザ）で置く
        pyxel.dither(0.85 if pyxel.btn(pyxel.KEY_Z) else 0.5)
        step = 2.4 / max(rr, 1)
        for i in range(n):
            a = rot + i * math.tau / n
            pyxel.line(cx + math.cos(a) * rr, cy + math.sin(a) * rr,
                       cx + math.cos(a + step) * rr, cy + math.sin(a + step) * rr, 7)
        pyxel.dither(1.0)
        # 衝撃波。振った直後の数フレームだけ、内側から輪まで広がる
        if p.swing > 0:
            k = (4 - p.swing) / 3.0           # 0 → 1
            r = rr * (0.3 + 0.7 * k)
            pyxel.dither(1.0 - 0.6 * k)
            pyxel.circb(cx, cy, r, 7 if k < 0.5 else 6)
            if k < 0.7:
                pyxel.circb(cx, cy, r * 0.75, 13)
            pyxel.dither(1.0)

    def draw_badges(self):
        """バッジ棚を盤面の右上に出す。空き枠も見せて、あと何個かを分からせる。
        深層に入って初めて現れる。3つ揃うと枠が金色に脈打つ。"""
        if not self.in_deep:
            return
        cols = {"sai": 10, "kutsu": 12, "maboroshi": 14}
        n = len(TRINKETS)
        w, gap = 15, 3
        total = n * w + (n - 1) * gap
        x0 = SCREEN_W - 5 - total
        y0 = FIELD_TOP + 4
        glow = self.completed and (pyxel.frame_count // 6) % 2 == 0
        pyxel.rect(x0 - 3, y0 - 3, total + 6, w + 6, 0)
        pyxel.rectb(x0 - 3, y0 - 3, total + 6, w + 6, 10 if glow else 5)
        for i, spec in enumerate(TRINKETS):
            bx = x0 + i * (w + gap)
            cy = y0 + w // 2
            got = spec[0] in self.trinkets
            pyxel.rectb(bx, y0, w, w, 10 if got else 5)
            if got:
                c = cols[spec[0]]
                pyxel.circ(bx + w // 2, cy, 4, 1)
                pyxel.circ(bx + w // 2, cy, 3, c)
                pyxel.pset(bx + w // 2 - 1, cy - 1, 7)
                pyxel.pset(bx + w // 2, cy - 2, 7)
            else:
                pyxel.pset(bx + w // 2, cy, 5)

    def draw_fanfare(self):
        """やりこみ達成のお祝い。画面の真ん中に大きく出して数秒で消える。"""
        t = FANFARE_TIME - self.fanfare
        h = len(self.fanfare_lines) * 20 + 22
        top = (SCREEN_H - h) // 2
        pyxel.rect(0, top, SCREEN_W, h, 0)
        c = self.fanfare_col if (pyxel.frame_count // 4) % 2 == 0 else 7
        pyxel.rectb(2, top + 2, SCREEN_W - 4, h - 4, c)
        for i, line in enumerate(self.fanfare_lines):
            if t < 6 + i * 8:            # 一行ずつ立ち上げる
                break
            col = c if i == 0 else 7
            text_center_shadow(SCREEN_W // 2, top + 14 + i * 20, line, col)

    def draw_finale_rings(self):
        """最深部ボスの撃破。爆心地から輪が広がる衝撃波。全画面を塗らないので
        フラッシュと違ってバグには見えない。盤面のクリップ内だけに描く。"""
        x, y = self.finale_pos
        t = 70 - self.finale
        for k, start in enumerate((0, 22, 44)):
            age = t - start
            if 0 <= age < 26:
                r = age * 4
                col = (10, 7, 14)[k]
                pyxel.circb(int(x), int(y), r, col)
                if age < 20:
                    pyxel.circb(int(x), int(y), max(0, r - 3), col)

    def draw_finale_banner(self):
        """「最後のボスを砕いた」と分かる大きな見出し。盤面の上に少し遅れて出る。"""
        t = 70 - self.finale
        if t < 16:
            return
        rise = min(1.0, (t - 16) / 10)
        y = int(70 + (1 - rise) * 16)
        h = 24
        col = 10 if (pyxel.frame_count // 4) % 2 == 0 else 7
        pyxel.rect(0, y, SCREEN_W, h, 1)
        pyxel.rectb(0, y, SCREEN_W, h, col)
        text_center_shadow(SCREEN_W // 2, y + 7, "最深部の主を撃破！！", col)

    def draw_ladder(self, x, y):
        self._ladder_hint = None
        if self.ladder_ready() and not self.ladder_ask:
            self._ladder_hint = (x, y)          # 「Z おりる」は盤面の上に重ねて、あとで描く
        pyxel.rect(x - 8, y - 13, 16, 26, 0)
        if HAS_SPRITES:
            u, v = SPR_LADDER
            pyxel.blt(x - 8, y - 12, 0, u, v, 16, 24, COLKEY)
            if (pyxel.frame_count // 8) % 2 == 0:
                pyxel.rectb(x - 8, y - 13, 16, 26, 10)
        else:
            glow = 10 if (pyxel.frame_count // 8) % 2 == 0 else 9
            pyxel.rect(x - 6, y - 10, 2, 20, glow)
            pyxel.rect(x + 4, y - 10, 2, 20, glow)
            for i in range(5):
                pyxel.rect(x - 6, y - 9 + i * 4, 12, 1, glow)

    # --- 上部の情報帯 -------------------------------------------------------
    def draw_top_bar(self):
        p = self.player
        fl = FLOORS[self.floor_index]
        pyxel.rect(0, 0, SCREEN_W, UI_TOP_H, 1)
        pyxel.line(0, 0, SCREEN_W, 0, 5)

        # 1段目: 階層名 / 状況 / 資源
        text_o(3, 2, fl["name"], 11)
        gold_s = fmt(p.gold)
        text_o_r(SCREEN_W - 3, 2, gold_s, 10)
        # お金の前に金貨の絵柄を置く（「お金」の文字より一目で分かる）
        cx = SCREEN_W - 3 - text_w(gold_s) - 11
        pyxel.circ(cx + 4, 8, 4, 0)
        pyxel.circ(cx + 4, 8, 3, 10)
        pyxel.pset(cx + 3, 6, 7)
        pyxel.pset(cx + 4, 6, 7)

        # 体力。レベルや攻撃力と同じく自分の状態なので、上の帯にまとめる
        hx = cx - 6 - p.max_hp * 10
        for i in range(p.max_hp):
            self.draw_heart(hx + i * 10, 5, i < p.hp)

        left_end = 3 + text_w(fl["name"])
        # 状況: ハシゴが見つかったら「ハシゴ!」、深層なら「最深部」。
        # 名前とハートのあいだに入りきらないときは、ハシゴだけ小さな絵で出す。
        if self.ladder is not None:
            status, scol = "ハシゴ!", 10
        elif self.floor_index >= NORMAL_LAST:
            status, scol = "最深部", 14
        else:
            status, scol = "", 0
        if status and text_w(status) + 6 < hx - left_end:
            if self.ladder is None or (pyxel.frame_count // 10) % 3 != 0:
                text_o((left_end + hx) // 2 - text_w(status) // 2, 2, status, scol)
        elif self.ladder is not None and (pyxel.frame_count // 10) % 3 != 0:
            lx = left_end + 5
            pyxel.rect(lx - 1, 1, 10, 14, 0)
            pyxel.line(lx + 1, 2, lx + 1, 13, 9)
            pyxel.line(lx + 6, 2, lx + 6, 13, 9)
            for ry in (4, 7, 10):
                pyxel.line(lx + 2, ry, lx + 5, ry, 10)

        # 2段目: レベル+EXP / 攻撃力 / ピッケル
        maxed = p.level >= MAX_LEVEL
        lv_s = f"Lv.{p.level}" + (" MAX" if maxed else "")
        text_o(3, 16, lv_s, 10 if maxed else 7)
        bx = 6 + text_w(lv_s)
        # 経験値ゲージ: 黒いふち＋青い土台＋明るいふち。伸びていくのが見やすい
        pyxel.rect(bx - 1, 19, 32, 6, 0)
        pyxel.rect(bx, 20, 30, 4, 5)
        if maxed:
            fillw, fcol = 30, 10
        else:
            fillw, fcol = int(30 * (p.exp / p.exp_to_next)), 11
        if fillw > 0:
            pyxel.rect(bx, 20, fillw, 4, fcol)
            pyxel.line(bx, 20, bx + fillw - 1, 20, 7)
        atk_x = bx + 36
        if self.completed and not maxed:
            # 経験値10倍が効いているあいだの目印
            mark = f"x{COMPLETE_EXP_MULT}"
            text_o(bx + 33, 16, mark, 10 if (pyxel.frame_count // 8) % 2 == 0 else 14)
            atk_x = bx + 36 + text_w(mark)
        text_o(atk_x, 16, f"攻撃 {fmt(p.attack_damage(False))}", 7)
        pick = PICKAXES[p.pickaxe]
        # 色の暗いピッケル（木・原初など）が紺の帯に沈まないよう、明るい下地をはさむ
        text_o_r(SCREEN_W - 3, 16, pick["name"], 7 if pick["col"] in (1, 2, 4, 5) else pick["col"])

    # --- 下部のコマンド帯 ---------------------------------------------------
    def draw_bottom_bar(self):
        p = self.player
        pyxel.rect(0, UI_BOTTOM_Y + 1, SCREEN_W, SCREEN_H - UI_BOTTOM_Y, 1)

        ph = next((o for o in self.ores if o.phantom), None)
        if ph:
            self.draw_phantom_rows(ph)

        # メッセージがあるときはそちらを優先し、なければコンボやバフを出す
        if self.message_timer > 0:
            mw = text_w(self.message) + 14
            panel(SCREEN_W // 2 - mw // 2, ROW_INFO - 2, mw, 14, 0, self.message_col, 1)
            text_center(SCREEN_W // 2, ROW_INFO, self.message, self.message_col)
        else:
            left = []
            if p.combo >= 3:
                left.append(f"{p.combo}コンボ x{p.combo_mult:.2f}")
            if p.buff_active:
                left.append(f"怪しい薬 残り{p.buff_left // FPS + 1}秒")
            s = "   ".join(left)
            if s:
                text_o(4, ROW_INFO, s, 10 if p.buff_active else 7)
            # 右の所持数は、左と重なるときだけ引っ込める
            held = f"怪しい薬 x{p.potions}"
            if p.potions > 0 and 4 + text_w(s) + 8 <= SCREEN_W - 4 - text_w(held):
                text_o_r(SCREEN_W - 4, ROW_INFO, held, 10)

        # コマンドは「キー＋ことば」を1つの枠でくくる。どのキーがどの言葉か迷わない
        cmds = (("Z", "ほる"), ("X", "休む"), ("C", "みせ"), ("V", "くすり"))
        ws = [self.cmd_box_w(k, a) for k, a in cmds]
        gap = (SCREEN_W - 8 - sum(ws)) // (len(cmds) - 1)
        x = 4
        glow = self.shop_has_new()
        for (k, a), w in zip(cmds, ws):
            hl = glow and k == "C"
            self.draw_cmd_box(x, ROW_HINT - 3, k, a, hl=hl)
            if hl and (pyxel.frame_count // 8) % 2 == 0:
                draw_bang(x + w - 1, ROW_HINT - 3)    # 新しく買えるものがある
            x += w + gap
        if TUNING:
            text_r(SCREEN_W - 4 - p.max_hp * 7 - 6, ROW_HINT,
                   f"[1-5]コウモリ:{PEST_PRESETS[PEST_LEVEL][0]}", 14)
        elif TUNING_DMG:
            text_r(SCREEN_W - 4 - p.max_hp * 7 - 6, ROW_HINT,
                   f"[D]ダメージ:{DMG_MODES[DMG_MODE][0]}", 14)


    @staticmethod
    def cmd_box_w(key, action):
        return 2 + key_cap_w(key) + 3 + text_w(action) + 4

    @staticmethod
    def draw_cmd_box(x, y, key, action, h=17, hl=False):
        """[キー ことば] を1つの枠で囲んで描く。hl=True なら金色の枠で目立たせる。"""
        w = App.cmd_box_w(key, action)
        pyxel.rect(x, y, w, h, 5 if hl else 0)
        pyxel.rectb(x, y, w, h, 10 if hl and (pyxel.frame_count // 8) % 2 == 0 else 5)
        top = y + (h - 13) // 2
        kx = x + 2 + key_cap(x + 2, top, key) + 3
        text_o(kx, top + 1, action, 7)

    @staticmethod
    def key_hints_w(pairs):
        gap = 4 if PAD_UI else 8
        return sum(key_cap_w(k) + 3 + text_w(a) + gap for k, a in pairs) - gap

    @staticmethod
    def draw_key_hints(x, y, pairs):
        """[Z] ほる のように、キーを金色のキャップで描いて、そのあとにことばを置く。
        キャップなら「押すキー」と「何が起きるか」が見た目で分かれる。"""
        for key, action in pairs:
            x += key_cap(x, y, key) + 3
            text_o(x, y + 1, action, 7)
            x += text_w(action) + (4 if PAD_UI else 8)

    # 7x6 のハート。1 のところを塗る。まわりは黒でふちどる
    _HEART = ("0110110", "1111111", "1111111", "0111110", "0011100", "0001000")

    @staticmethod
    def draw_heart(x, y, filled):
        c = 8 if filled else 5
        for dy, row in enumerate(App._HEART):
            for dx, ch in enumerate(row):
                if ch == "1":
                    for ox, oy in _OUTLINE_DIRS:
                        pyxel.pset(x + dx + ox, y + dy + oy, 0)
        for dy, row in enumerate(App._HEART):
            for dx, ch in enumerate(row):
                if ch == "1":
                    pyxel.pset(x + dx, y + dy, c)
        if filled:
            pyxel.pset(x + 1, y + 1, 14)
            pyxel.pset(x + 2, y + 1, 14)

    def draw_phantom_rows(self, ph):
        name = "ボス"
        text_o(4, ROW_PH1, name, 14 if (pyxel.frame_count // 8) % 2 == 0 else 7)
        bx = 4 + text_w(name) + 6
        bw = SCREEN_W - bx - 52
        pyxel.rect(bx - 1, ROW_PH1 + 2, bw + 2, 9, 0)
        pyxel.rect(bx, ROW_PH1 + 3, bw, 7, 5)
        hw = max(0, int(bw * ph.hp_ratio))
        if hw > 0:
            pyxel.rect(bx, ROW_PH1 + 3, hw, 7, 8)
            pyxel.line(bx, ROW_PH1 + 3, bx + hw - 1, ROW_PH1 + 3, 14)
        text_o_r(SCREEN_W - 4, ROW_PH1, f"{ph.hp_ratio * 100:.1f}%", 7)

        # 残り時間は数字で出さない。消える直前だけ警告し、あとは勘に任せる。
        if ph.remain_frames < PHANTOM_WARN_TIME and (pyxel.frame_count // 5) % 2 == 0:
            text_o_center(SCREEN_W // 2, ROW_PH2, "気配が薄れてきた…！", 14)

    # --- ショップ -----------------------------------------------------------
    def draw_shop(self):
        p = self.player
        tabs = self.shop_tabs()
        self.shop_tab %= len(tabs)
        items = tabs[self.shop_tab][1]
        n = len(items)
        self.shop_cursor = max(0, min(self.shop_cursor, n - 1))
        blink = (pyxel.frame_count // 12) % 2 == 0

        x0, y0 = 4, 4
        w, h = SCREEN_W - 8, SCREEN_H - 8
        pyxel.rect(x0 + 2, y0 + 3, w, h, 0)          # 影
        panel(x0, y0, w, h, 1, 0, 5)
        pyxel.rect(x0 + 1, y0 + 1, w - 2, 15, 8)
        pyxel.line(x0 + 1, y0 + 1, x0 + w - 2, y0 + 1, 14)
        text_o(x0 + 6, y0 + 3, "まじょのおみせ", 7, 1)
        gs = fmt(p.gold)
        text_o_r(x0 + w - 6, y0 + 3, gs, 10, 1)
        coin_x = x0 + w - 6 - text_w(gs) - 10
        pyxel.circ(coin_x + 4, y0 + 8, 4, 0)
        pyxel.circ(coin_x + 4, y0 + 8, 3, 10)
        pyxel.pset(coin_x + 3, y0 + 6, 7)

        # まじょの顔と、この階でのひとこと
        draw_pixel_art(WITCH_ART, WITCH_COLS, x0 + 5, y0 + 17)
        line = tr(FLOORS[self.floor_index]["witch"])
        while text_w(line) > w - 30 and len(line) > 4:   # 長すぎる台詞は詰める
            line = line[:-2] + "…"
        text_o(x0 + 25, y0 + 20, line, 14)

        # 売り場のタブ。買えるものがある売り場には「！」
        ty = y0 + 36
        tws = [text_w(name) + 8 for name, _ in tabs]
        gap = 3
        tx = SCREEN_W // 2 - (sum(tws) + gap * (len(tabs) - 1)) // 2
        if len(tabs) > 1 and blink:
            pyxel.tri(tx - 10, ty + 7, tx - 5, ty + 3, tx - 5, ty + 11, 10)
            ex = tx + sum(tws) + gap * (len(tabs) - 1)
            pyxel.tri(ex + 9, ty + 7, ex + 4, ty + 3, ex + 4, ty + 11, 10)
        for i, ((name, its), tw) in enumerate(zip(tabs, tws)):
            sel = i == self.shop_tab
            pyxel.rect(tx, ty, tw, 15, 10 if sel else 0)
            pyxel.rectb(tx, ty, tw, 15, 10 if sel else 5)
            text(tx + 4, ty + 2, name, 1 if sel else 7)
            if any(self.affordable(it) for it in its):
                draw_bang(tx + tw - 1, ty)
            tx += tw + gap

        rows, row_h = self.shop_layout(items)
        tall = row_h > 20
        y = y0 + 58
        visible = items[self.shop_scroll:self.shop_scroll + rows]
        for i, it in enumerate(visible):
            idx = self.shop_scroll + i
            sel = (idx == self.shop_cursor)
            # 品物ごとに枠で囲む。名前と説明がどの品物のものか、ひと目で分かるように
            bx, by, bw, bh = x0 + 4, y - 3, w - 8, row_h - 2
            if sel:
                pyxel.rect(bx, by, bw, bh, 5)
                pyxel.rectb(bx - 1, by - 1, bw + 2, bh + 2, 10)
                pyxel.rectb(bx, by, bw, bh, 10)
                # 選んでいる行を指す、はねる三角
                ax = x0 + 6 + (pyxel.frame_count // 8) % 2
                ay = y if tall else y + 1
                pyxel.tri(ax, ay + 1, ax, ay + 9, ax + 5, ay + 5, 10)
            else:
                pyxel.rect(bx, by, bw, bh, 0)
                pyxel.rectb(bx, by, bw, bh, 5)

            sold = it["price"] is None
            afford = (not sold) and p.gold >= it["price"]
            name_col = 13 if sold else (it["col"] if sel else 7)
            if sel and not sold:
                name_col = 10         # 選択中は青地に映える金色にそろえる
            ly = y - 2 if tall else y + 1
            text_o(x0 + 15, ly, it["label"], name_col, 1 if sel else 0)
            if it["sub"]:
                text(x0 + 15, y + 10, it["sub"], 13 if sold else (7 if sel else 6))
            if sold:
                text_o_r(x0 + w - 8, ly, "売り切れ", 13)
            else:
                text_o_r(x0 + w - 8, ly, fmt_ceil(it["price"]), 10 if afford else 14)
            y += row_h

        # リストの外に品物が残っているときは、その数を点滅で知らせる（リストには重ねない）
        above = self.shop_scroll
        below = max(0, n - self.shop_scroll - rows)
        my = y0 + 58 + self.SHOP_LIST_H - 1
        if (above or below) and blink:
            parts = []
            if above:
                parts.append(f"▲ うえに あと{above}こ")
            if below:
                parts.append(f"▼ したに あと{below}こ")
            text_o_center(SCREEN_W // 2, my, "   ".join(parts), 10)

        cmds = (("↑↓←→", "えらぶ"), ("Z", "かう"), ("X", "とじる"))
        gap = 6
        total = sum(self.cmd_box_w(k, a) for k, a in cmds) + gap * (len(cmds) - 1)
        x = SCREEN_W // 2 - total // 2
        for k, a in cmds:
            self.draw_cmd_box(x, y0 + h - 16, k, a, h=15)
            x += self.cmd_box_w(k, a) + gap

    # --- タイトル -----------------------------------------------------------
    def draw_pause(self):
        pyxel.dither(0.6)
        pyxel.rect(0, 0, SCREEN_W, SCREEN_H, 0)
        pyxel.dither(1.0)
        w, h = 184, 108
        x, y = (SCREEN_W - w) // 2, 66
        panel(x, y, w, h, 1, 10, 5)
        text_o_center(SCREEN_W // 2, y + 8, "ひと休み", 10)
        text_o_center(SCREEN_W // 2, y + 24, f"タイム {mmss(self.play_frames)}（停止中）", 6)
        for i, label in enumerate(self.PAUSE_OPTIONS):
            ly = y + 46 + i * 18
            sel = i == self.pause_cursor
            if sel:
                pyxel.rect(x + 10, ly - 3, w - 20, FONT_H + 5, 5)
                text_o(x + 18, ly, "▶", 10)
            text_o(x + 32, ly, label, 10 if sel else 7)
        text_o_center(SCREEN_W // 2, y + h - 18, "つづきは その階の入口から", 6)
        cmds = (("↑↓", "えらぶ"), ("Z", "けってい"), ("M", "おんがく"))
        gap = 6
        total = sum(self.cmd_box_w(k, a) for k, a in cmds) + gap * (len(cmds) - 1)
        cx = SCREEN_W // 2 - total // 2
        for k, a in cmds:
            self.draw_cmd_box(cx, y + h + 6, k, a, hl=(k == "Z"))
            cx += self.cmd_box_w(k, a) + gap

    def draw_achievements(self):
        """実績の一覧。2列に並べて、取ったものは金色に塗りつぶす。
        条件は、カーソルを合わせた実績のぶんだけ下の枠に出す。"""
        pyxel.cls(1)
        text_o_center(SCREEN_W // 2, 4, f"じっせき   {len(self.ach)} / {len(ACHIEVEMENTS)}", 10)
        revealed = "deep" in self.ach
        col_w, row_h, top = 122, 19, 20
        for i, (key, name, cond, secret) in enumerate(ACHIEVEMENTS):
            cx = 5 + (i % 2) * (col_w + 2)
            cy = top + (i // 2) * row_h
            got = key in self.ach
            hide = secret and not revealed and not got
            sel = i == self.ach_cursor
            pyxel.rect(cx, cy, col_w, row_h - 2, 5 if got else 0)
            pyxel.rectb(cx, cy, col_w, row_h - 2, 7 if sel else (10 if got else 5))
            if sel:
                pyxel.rectb(cx - 1, cy - 1, col_w + 2, row_h, 7)
            self.draw_ach_icon(cx + 3, cy + 3, got)
            text_o(cx + 17, cy + 2, "？？？" if hide else name, 10 if got else 6)
        key, name, cond, secret = ACHIEVEMENTS[self.ach_cursor]
        got = key in self.ach
        hide = secret and not revealed and not got
        py = top + (len(ACHIEVEMENTS) + 1) // 2 * row_h + 1
        panel(5, py, SCREEN_W - 10, 34, 0, 10 if got else 5, 1)
        text_o(12, py + 4, "達成！" if got else "まだ", 10 if got else 13)
        text_o(12, py + 18, "ボーナスステージで わかる" if hide else cond, 7)
        text_o_center(SCREEN_W // 2, 243, f"十字/矢印:えらぶ  [{kn('X')}] もどる", 6)

    def draw_title(self):
        t = pyxel.frame_count
        cx = SCREEN_W // 2
        # 夜空。上ほど濃く、下へ行くほど青くなる
        pyxel.cls(1)
        pyxel.dither(0.5)
        pyxel.rect(0, 70, SCREEN_W, 50, 5)
        pyxel.dither(1.0)
        pyxel.rect(0, 120, SCREEN_W, 110, 5)
        pyxel.dither(0.5)
        pyxel.rect(0, 120, SCREEN_W, 40, 12)
        pyxel.dither(1.0)
        # きらきらの星（十字）
        for i in range(26):
            x, y = (i * 83 + 11) % SCREEN_W, (i * 47 + 9) % 150
            on = (t // 10 + i) % 6
            if on == 0:
                pyxel.pset(x, y, 7)
                pyxel.pset(x - 1, y, 6); pyxel.pset(x + 1, y, 6)
                pyxel.pset(x, y - 1, 6); pyxel.pset(x, y + 1, 6)
            elif on < 4:
                pyxel.pset(x, y, 6)
        # 木の床
        pyxel.rect(0, 218, SCREEN_W, SCREEN_H - 218, 4)
        for i, y in enumerate(range(218, SCREEN_H, 10)):
            pyxel.line(0, y, SCREEN_W, y, 2)
            for x in range(-(i % 2) * 20, SCREEN_W, 40):
                pyxel.line(x, y, x, y + 9, 2)
        pyxel.line(0, 218, SCREEN_W, 218, 9)

        # 鉱石を全種類、安いものから高いものへ、弧を描くように並べる。ときどききらっと光る
        kinds = sorted(ORE_TYPES, key=lambda k: ORE_TYPES[k]["gold"])
        n = len(kinds)
        for i, kind in enumerate(kinds):
            a = math.pi + math.pi * (i + 0.5) / n
            ox = cx + math.cos(a) * 108
            oy = 150 + math.sin(a) * 82 + math.sin((t + i * 9) * 0.1) * 2
            draw_ore_icon(kind, int(ox), int(oy), 1)
            if (t // 5 + i * 7) % 23 == 0:
                sx, sy = int(ox) + 7, int(oy) - 7
                pyxel.line(sx - 3, sy, sx + 3, sy, 7)
                pyxel.line(sx, sy - 3, sx, sy + 3, 7)
                pyxel.pset(sx, sy, 10)

        # まじょ（左下）。おみせの人
        draw_pixel_art(WITCH_ART, WITCH_COLS, 10, 170 + int(math.sin(t * 0.09) * 2), 3)

        # ナポ（4倍）。ピッケルを持って、ときどき振り下ろす
        bob = int(math.sin(t * 0.12) * 3)
        pyxel.elli(cx - 22, 181, 44, 9, 1)
        phase = t % 60
        swing = {48: 4, 49: 4, 50: 3, 51: 3, 52: 2, 53: 2, 54: 2, 55: 1}.get(phase, 0)
        top = 114 + bob
        sprite_scaled(*SPR_MINER[1 if swing else 0], 16, cx, top, 4)
        draw_pickaxe(cx + 20, top + 40, 5, PICK_POSE[swing], 1, scale=4)   # 背景に負けない、まぼろしのピッケル

        # タイトル。金とピンクのふち取り、波うつ
        wave = int(math.sin(t * 0.08) * 2)
        text_big_o(cx, 16 + wave, "ほりほりナポ", 10, scale=3, oc=0, shadow=8)

        # スタートボタン（金色＝選んでいる、灰色＝選べる）
        if self.title_view == "ach":
            self.draw_achievements()
            return
        opts = self.title_options()
        big = [k for k in opts if k not in ("erase", "lang")]
        labels = {"resume": "つづきから",
                  "new": "はじめから" if "resume" in opts else "スタート",
                  "ach": f"じっせき {len(self.ach)}/{len(ACHIEVEMENTS)}"}
        bw = 132
        bh = 17 if len(big) == 2 else 15
        top = 186 if len(big) == 2 else 178
        for i, key in enumerate(big):
            bx, by = cx - bw // 2, top + i * (bh + 3)
            sel = i == self.title_cursor
            press = 1 if sel and (t // 15) % 2 == 0 else 0
            pyxel.rect(bx, by + 2, bw, bh, 0)
            pyxel.rect(bx, by + press, bw, bh, 10 if sel else (6 if key == "ach" else 13))
            pyxel.rectb(bx, by + press, bw, bh, 0)
            pyxel.line(bx + 1, by + 1 + press, bx + bw - 2, by + 1 + press, 7)
            label = labels[key] + (f"  [{kn('Z')}]" if sel else "")
            text_center(cx, by + (bh - FONT_H) // 2 + press, label, 1)

        # ことばの切り替え。左下に小さく。いまの言語を明るく出す
        if "lang" in opts:
            sel = self.title_cursor == opts.index("lang")
            parts = (("日本語", LANG == "ja"), (" / ", False), ("English", LANG == "en"))
            lw = sum(text_w(t) for t, _ in parts) + 8
            lx, ly = 4, SCREEN_H - 17
            pyxel.rect(lx, ly, lw, 13, 5 if sel else 1)
            pyxel.rectb(lx, ly, lw, 13, 10 if sel else 5)
            tx = lx + 4
            for t_, on in parts:
                text(tx, ly + 1, t_, 10 if on else 13)
                tx += text_w(t_)
        # データを消すボタン。目立たないよう、右下に小さく
        if "erase" in opts:
            sel = self.title_cursor == opts.index("erase")
            lab = "データをけす" + (f" [{kn('Z')}]" if sel else "")
            ew = text_w(lab) + 8
            ex, ey = SCREEN_W - 4 - ew, SCREEN_H - 17
            pyxel.rect(ex, ey, ew, 13, 5 if sel else 1)
            pyxel.rectb(ex, ey, ew, 13, 10 if sel else 5)
            text(ex + 4, ey + 1, lab, 10 if sel else 6)
        if getattr(self, "title_msg", 0) > 0:
            text_o_center(cx, SCREEN_H - 15, "データを けしました", 10)
        if self.title_view in ("erase1", "erase2"):
            self.draw_erase()

        rec = self.record
        if rec.get("best_rank"):
            text_o(4, 4, f"ベスト {rec['best_rank']}  {mmss(rec['best_time'])}", 6)
            if rec.get("best_bonus") is not None:
                text_o_r(SCREEN_W - 4, 4, f"ボーナス {mmss(rec['best_bonus'])}", 6)


    # --- クリア -------------------------------------------------------------
    # クリア画面は上から順に立ち上げる。全部が同時に出ると結果表であって
    # エンディングにならない。何フレーム目で何を出すかをここにまとめる。
    CLEAR_CUE = {"title1": 8, "title2": 26, "sub": 48, "box": 70,
                 "rows": 92, "hint": 140, "prompt": 156}

    def draw_clear(self):
        if self.clear_page == 1:
            self.draw_true_end()
            return

        t = self.clear_frames
        cue = self.CLEAR_CUE
        pyxel.cls(1)
        for i in range(80):
            a = i * 0.7 + pyxel.frame_count * 0.04
            d = (pyxel.frame_count * 1.6 + i * 13) % 200
            pyxel.pset(SCREEN_W // 2 + math.cos(a) * d, SCREEN_H // 2 + math.sin(a) * d,
                       10 if i % 3 else 11)

        p = self.player
        mark, title, can_deep = self.rank
        col = 10 if (pyxel.frame_count // 8) % 2 == 0 else 7
        big_h = (FONT_H + 3) * 2

        head1, head2, sub = "ナポは まぼろしの石を", "見つけた！", "やったね！ おめでとう！"
        if self.deep_end:
            head1, head2 = "いちばん下まで", "ほりきった！"
            sub = "お金持ちすぎて ポケットがパンパン！"
        if self.completed:
            sub = "バッジ３つ ―― コンプリート！"
        if self.maxed:
            mark, title = "★", "完全制覇"
            sub = f"Lv{MAX_LEVEL} ＆ バッジ３つ ―― 完全制覇！"

        if t >= cue["title1"]:
            text_big_o(SCREEN_W // 2, 6, head1, col, scale=2, oc=0, shadow=8)
        if t >= cue["title2"]:
            text_big_o(SCREEN_W // 2, 6 + big_h, head2, col, scale=2, oc=0, shadow=8)
        if t >= cue["sub"]:
            text_o_center(SCREEN_W // 2, 70, sub, 7)

        box_y, box_h = 84, big_h + 4
        if t >= cue["box"]:
            pyxel.rect(28, box_y, SCREEN_W - 56, box_h, 5)
            pyxel.rectb(28, box_y, SCREEN_W - 56, box_h, 10)
            pyxel.line(29, box_y + 1, SCREEN_W - 30, box_y + 1, 12)
            text_big_o(52, box_y + 4, mark, 10, scale=2, oc=0)
            text_o_center(SCREEN_W // 2 + 14, box_y + (box_h - FONT_H) // 2, title, 10)

        rows = [
            ("クリアタイム" if not self.deep_end else "ボーナスタイム",
             mmss(self.bonus_time if self.deep_end else (self.clear_time or self.play_frames))),
            *([("総プレイ時間", mmss(self.play_frames))] if self.deep_end else []),
            ("最終レベル", f"Lv.{p.level}" + (" / MAX" if self.maxed else "")),
            *([] if self.deep_end else [("最終ピッケル", PICKAXES[p.pickaxe]["name"])]),
            ("掘った鉱石", f"{p.total_mined} 個"),
        ]
        if self.deep_end:
            rows.append(("集めたバッジ", f"{len(self.trinkets)} / {len(TRINKETS)} 個"))
        rows_top = box_y + box_h + 8
        for i, (k, v) in enumerate(rows):
            if t < cue["rows"] + i * 10:
                break
            y = rows_top + i * 13
            text_o(34, y, k, 6)
            text_o(140, y, v, 7)
            if i == 0 and self.new_best and (pyxel.frame_count // 8) % 2 == 0:
                text_o(140 + text_w(v) + 6, y, "新記録！", 8)
        hy = rows_top + len(rows) * 13 + 4

        if t >= cue["hint"]:
            blink = (pyxel.frame_count // 15) % 2 == 0
            if self.deep_end and not self.completed:
                text_o_center(SCREEN_W // 2, hy, "バッジ３つで やりこみ解放", 13)
                if blink:
                    text_o_center(SCREEN_W // 2, hy + 13, f"[{kn('Z')}] さいごまで見る", 11)
            elif self.deep_end:
                if blink:
                    text_o_center(SCREEN_W // 2, hy + 4, f"[{kn('Z')}] さいごまで見る", 11)
            elif can_deep:
                text_o_center(SCREEN_W // 2, hy, "Aランク！ ボーナスステージ解放", 10)
                if blink:
                    text_o_center(SCREEN_W // 2, hy + 13, f"[{kn('Z')}] さらに下へ潜る", 11)
            else:
                text_o_center(SCREEN_W // 2, hy, f"{DEEP_GATE_SEC // 60}分以内でボーナス解放", 13)

        if t >= cue["prompt"]:
            text_o_center(SCREEN_W // 2, 234, f"[{kn('R')}] もう一度掘る  [{kn('X')}] タイトルへ", 6)
            # ナポがよろこんで跳ねる
            hop = abs(int(math.sin(pyxel.frame_count * 0.2) * 5))
            sprite_scaled(*SPR_MINER[1], 16, 226, 196 - hop, 2)

    def draw_true_end(self):
        pyxel.cls(1)
        # 下へ落ちていく光の粒
        for i in range(70):
            x = (i * 53 + 17) % SCREEN_W
            y = (i * 91 + pyxel.frame_count * 2) % SCREEN_H
            pyxel.pset(x, y, 1 if i % 3 else 5)

        if self.deep_end:
            text_o_center(SCREEN_W // 2, 22, "―― おしまい ――", 14)
            lines = [
                "いちばん下は、",
                "まぼろしの石で いっぱいだった。",
                "",
                "ナポは ふくろに つめこんで、",
                "地上へ かえった。",
                "",
                "まじょは 目を まんまるにした。",
                "「ほんとうに ほってきたの！？」",
            ]
            if self.completed:
                lines += ["", "バッジ３つ、ちゃんと持って帰った。"]
            if self.maxed:
                lines += [f"Lv{MAX_LEVEL}。もう ほるものが ない。"]
        else:
            text_o_center(SCREEN_W // 2, 22, "―― ボーナスステージ ――", 10)
            lines = [
                "かえろうとしたら、",
                "足もとが 青く光っている。",
                "",
                "ほってみると、",
                "まだまだ 下がある！",
                "",
                "B6F から B10F は",
                "ボーナスステージ。",
                "",
                "すきなだけ ほりほりしよう！",
            ]
        # 行が多いとき（バッジ・レベル上限の行が足される）は、詰めて絵と重ならないようにする
        top, step = (50, 15) if len(lines) <= 8 else (40, 13)
        for i, s in enumerate(lines):
            if s:
                text_o(22, top + i * step, s, 10 if i == len(lines) - 1 else 7)

        hop = abs(int(math.sin(pyxel.frame_count * 0.2) * 5))
        cy = 176 if len(lines) <= 8 else 192
        if self.deep_end:
            # おどろく まじょ（ナポのとなり）
            draw_pixel_art(WITCH_ART, WITCH_COLS, 172, cy, 2)
        sprite_scaled(*SPR_MINER[1], 16, 226, cy - hop, 2)
        if (pyxel.frame_count // 15) % 2 == 0:
            if self.deep_end:
                text_o_center(SCREEN_W // 2, 232, f"[{kn('R')}] もう一度掘る  [{kn('X')}] タイトルへ", 11)
            else:
                text_o_center(SCREEN_W // 2, 232, f"[{kn('Z')}] さらに潜る    [{kn('R')}] もう一度掘る", 11)


if __name__ == "__main__":
    App()
