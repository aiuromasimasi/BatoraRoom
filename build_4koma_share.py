#!/usr/bin/env python3
"""4コマ劇場の「共有プレビュー」用ファイルを、公開用フォルダの中に作る。
XやDiscordはJavaScriptを動かさずにHTMLだけを読むので、作品ごとにHTMLと画像を用意する。
- 4koma/s/<キー>.html … 作品のタイトルと画像を書いたページ。開いた人は 4koma.html?id=… へ移動する
- 4koma/s/<キー>.jpg  … プレビュー画像（1コマ目＋タイトル。落ちは見せない）
- 4koma/s/theater.jpg … 劇場全体（4koma.html）のプレビュー画像
- 4koma/comics.json   … 各作品に share（上のHTMLの場所）を書き足す
リポジトリには置かず、公開のたびに GitHub Actions（.github/workflows/pages.yml）が作り直す。
使い方: python3 build_4koma_share.py <公開用フォルダ>   （要 Pillow・Noto Sans CJK）
"""
import hashlib, html, json, os, sys
from urllib.parse import quote
from PIL import Image, ImageDraw, ImageFont

BASE_URL = "https://aiuromasimasi.github.io/BatoraRoom/"
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"   # 0番目が日本語
W, H = 1200, 630
INK, CREAM = "#2a1a4a", "#fff6d5"
SITE_NAME = "アイラの4コマ劇場"


def font(size):
    return ImageFont.truetype(FONT, size, index=0)


def share_key(cid):
    """作品を足したり取り下げたりしても、他の作品のURLが変わらないキー"""
    return f"{cid[:12]}-{hashlib.sha1(cid.encode()).hexdigest()[:4]}"


def background():
    """ピンク→紫の斜めグラデーション"""
    small = Image.new("RGB", (120, 63))
    a, b = (255, 94, 168), (155, 92, 255)
    small.putdata([tuple(round(p + (q - p) * (x + y) / 181) for p, q in zip(a, b))
                   for y in range(63) for x in range(120)])
    return small.resize((W, H), Image.BICUBIC)


def first_panel(im, rows):
    """1コマ目だけを切り出す（落ちを見せない）。rows は縦に並ぶコマの数。
    余白の数値は、これまでの作品の作り（幅800の縦長／見出し無しの縦長／2×2の正方形）に合わせたもの"""
    w, h = im.size
    if h < w * 1.5:   # 2×2
        return im.crop((0, 0, w // 2, h // 2))
    if w < 800:       # 上に作品名の帯が無い
        top, foot = 12, 26
    elif (h - 112) / rows > 560:   # コマごとに見出しがある
        top, foot = 80, 30
    else:
        top, foot = 70, 42
    pitch = (h - top - foot) / rows
    return im.crop((14, top, w - 14, round(top + pitch - 10)))


def paste_framed(card, im, box):
    """box(x, y, 幅, 高さ) に収まる大きさで、角丸の枠を付けて中央に貼る"""
    x, y, bw, bh = box
    k = min(bw / im.width, bh / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = x + (bw - im.width) // 2, y + (bh - im.height) // 2
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), 18, fill=255)
    card.paste(im, (x, y), mask)
    ImageDraw.Draw(card).rounded_rectangle((x - 3, y - 3, x + im.width + 2, y + im.height + 2), 20, outline=INK, width=6)


def wrap(text, f, width):
    lines = [""]
    for ch in text:
        if lines[-1] and f.getlength(lines[-1] + ch) > width and ch not in "、。！？!?）」』…ー":
            lines.append("")
        lines[-1] += ch
    return lines


def fit_title(text, width):
    """なるべく少ない行数で、読める大きさに収める。折り返すときは各行の長さをそろえる"""
    for rows, smallest in ((1, 40), (2, 36), (3, 28)):
        for size in range(54, smallest - 1, -2):
            f = font(size)
            even = max(f.getlength(text) / rows + size, size * 2)
            lines = wrap(text, f, min(width, even))
            if len(lines) <= rows and max(map(f.getlength, lines)) <= width + 20:
                return f, lines
    return f, lines[:3]


def printable(text):
    """フォントに無い絵文字は、画像の中では省く（ページのタイトルには残る）"""
    return "".join(c for c in text if ord(c) < 0x1F000 and c not in "\ufe0f\u200d").strip()


def work_card(bg, c, src):
    card = bg.copy()
    with Image.open(src) as im:
        paste_framed(card, first_panel(im.convert("RGB"), len(c["panels"])), (36, 36, 730, 558))
    d = ImageDraw.Draw(card)
    x, width = 802, W - 802 - 36
    f, lines = fit_title(printable(c.get("title") or "") or "無題", width)
    step = round(f.size * 1.35)
    style = printable(c.get("style") or "")
    y = (H - (60 + step * len(lines) + (70 if style else 0))) // 2
    d.text((x, y), SITE_NAME, font=font(26), fill="white")
    y += 60
    for line in lines:
        d.text((x, y), line, font=f, fill="white")
        y += step
    if style:
        size = 23
        while font(size).getlength(style) > width - 36 and size > 12:
            size -= 1
        sf = font(size)
        d.rounded_rectangle((x, y + 22, x + sf.getlength(style) + 36, y + 66), 22, fill=CREAM)
        d.text((x + 18, y + 44), style, font=sf, fill=INK, anchor="lm")
    return card


def theater_card(bg, sources):
    card = bg.copy()
    for i, (src, rows) in enumerate(sources):
        with Image.open(src) as im:
            paste_framed(card, first_panel(im.convert("RGB"), rows), (36 + i * 382, 40, 364, 300))
    d = ImageDraw.Draw(card)
    d.text((W // 2, 430), SITE_NAME, font=font(76), fill="white", anchor="mm")
    d.text((W // 2, 530), "音声ルームのおしゃべりから生まれた4コマ漫画", font=font(32), fill="white", anchor="mm")
    return card


def page(c, key):
    e = lambda s: html.escape(str(s), quote=True)
    title = c.get("title") or "無題"
    desc = " ／ ".join(x for x in (c.get("style"), "音声ルームのおしゃべりから、アイラが描いた4コマ漫画") if x)
    url = f"{BASE_URL}4koma/s/{key}"
    to = f"../../4koma.html?id={quote(c['id'], safe='')}"
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{e(title)} ✦ {SITE_NAME}</title>
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}.html">
<meta property="og:image" content="{url}.jpg">
<meta property="og:image:width" content="{W}">
<meta property="og:image:height" content="{H}">
<meta property="og:image:alt" content="4コマ漫画『{e(title)}』の1コマ目">
<meta name="twitter:card" content="summary_large_image">
<script>location.replace("{to}");</script>
</head>
<body><p><a href="{to}">4コマ漫画『{e(title)}』を読む</a></p></body>
</html>
"""


def main(site):
    path = os.path.join(site, "4koma", "comics.json")
    with open(path, encoding="utf-8") as fp:
        comics = json.load(fp)
    out = os.path.join(site, "4koma", "s")
    os.makedirs(out, exist_ok=True)
    font(20)   # フォントが無ければ、ここで止める
    bg, made, sources = background(), 0, []
    for c in comics:
        # 1作品の不備でサイト全体の公開を止めない。その作品は今までどおり ?id= のURLで共有される
        try:
            src = os.path.join(site, c["file"])
            key = share_key(c["id"])
            work_card(bg, c, src).save(os.path.join(out, key + ".jpg"), quality=85)
            with open(os.path.join(out, key + ".html"), "w", encoding="utf-8") as fp:
                fp.write(page(c, key))
        except (OSError, KeyError, TypeError, ValueError, ZeroDivisionError) as err:
            print(f"::warning::共有プレビューを作れませんでした: {c.get('id')}: {err!r}")
            continue
        c["share"] = f"4koma/s/{key}.html"
        made += 1
        if len(sources) < 3:
            sources.append((src, len(c["panels"])))
    theater_card(bg, sources).save(os.path.join(out, "theater.jpg"), quality=85)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(comics, fp, ensure_ascii=False)
    print(f"{made}/{len(comics)}本の共有プレビューを作成")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
