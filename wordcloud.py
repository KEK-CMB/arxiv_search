#!/usr/bin/env python3

"""キーワードの出現回数を文字の大きさで表すツール(ワードクラウド)

入力は一時ディレクトリ (tmp dir) に置かれたファイルから読みます。

使い方:
  python wordcloud_tool.py -o out.svg       SVG画像で保存する

標準ライブラリだけで動きます。janome が入っていれば自動で使い、
日本語の単語の区切りがより正確になります (pip install janome)。
"""
import argparse
import csv
import html
import io
import math
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path
from datetime import datetime, timedelta

import arxiv
import tqdm

COLORS = ["#1f4e79", "#b5462f", "#2f6b4f", "#6b4c8a", "#8a5a00"]
STOPWORDS = set(
    "the a an and or but of to in on at for with from by as is are was were be been "
    "it its this that these those i you he she we they not can will has have had do does "
    "こと もの ため よう それ これ あれ ここ そこ さん 的 等 年 月 日".split()
)
# 漢字の連続 / カタカナの連続 / 英単語
TOKEN = re.compile(r"[一-龯々〆]+|[ァ-ヴー]+|[A-Za-z][A-Za-z0-9+#'_-]*")


def prepare_input(path):
    """arXivのcosmology, 高エネ実験から先月頭から今日までのタイトルを取ってくる"""
    tdy = datetime.today()
    start = tdy-timedelta(days=30+tdy.day)
    tdy_str = tdy.strftime('%Y%m%d0000')
    st_str = start.strftime('%Y%m%d0000')
    print(f'get paper info from {st_str} to {tdy_str}')
    query = f'(cat:"astro-ph.CO" OR cat:"hep-ex") AND submittedDate:[{st_str} TO {tdy_str}]'
    client = arxiv.Client()
    search = arxiv.Search(query=query,
                          max_results=3000,
                          sort_by=arxiv.SortCriterion.SubmittedDate,
                          sort_order=arxiv.SortOrder.Descending,
                          )
    results = client.results(search)

    with open(path, 'a', encoding='utf-8') as f:
        for i, r in tqdm.tqdm(enumerate(results)):
            # print(f'{i}: {r.title}, {r.published}')
            f.write(f'{r.title}\n')


def read_text(path):
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp932"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    sys.exit("Could not detect the text encoding. Please save the file as UTF-8.")


def tokenize(text):
    """名詞を取り出す。janome がなければ文字種の切れ目で区切る。"""
    try:
        from janome.tokenizer import Tokenizer
    except ImportError:
        return TOKEN.findall(text)
    words = []
    for t in Tokenizer().tokenize(text):
        pos = t.part_of_speech.split(",")
        if pos[0] == "名詞" and pos[1] not in ("数", "非自立", "代名詞", "接尾"):
            words.append(t.surface)
    return words


def count_words(text, stop, min_length):
    counts = Counter()
    for word in tokenize(unicodedata.normalize("NFKC", text)):
        word = word.lower() if word.isascii() else word
        if len(word) >= min_length and word not in stop and re.search(r"\w", word):
            counts[word] += 1
    return counts


def read_counts(text):
    counts = Counter()
    for row in csv.reader(io.StringIO(text)):
        try:
            word, n = row[0].strip(), float(row[1])
        except (IndexError, ValueError):
            continue  # 見出し行や空行
        if word and math.isfinite(n) and n > 0:
            counts[word] += n
    return counts


def text_width(word, size):
    return size * sum(
        1.0 if unicodedata.east_asian_width(c) in "WFA" else 0.6 for c in word
    )


def layout(items, smallest, largest):
    """回数の多い順に、中心から渦巻き状に空いている場所を探して置く。"""
    low, high = items[-1][1], items[0][1]
    placed = []
    for i, (word, n) in enumerate(items):
        ratio = (n - low) / (high - low) if high > low else 0.5
        size = smallest + (largest - smallest) * ratio
        w, h = text_width(word, size), size * 1.15
        step = 0
        while True:
            angle = 0.15 * step
            x = 3.2 * angle * math.cos(angle)
            y = 1.8 * angle * math.sin(angle)
            if all(
                abs(x - p["x"]) * 2 >= w + p["w"] + 10
                or abs(y - p["y"]) * 2 >= h + p["h"] + 2
                for p in placed
            ):
                break
            step += 1
        placed.append(dict(word=word, n=n, size=size, x=x, y=y, w=w, h=h,
                           color=COLORS[i % len(COLORS)]))
    return placed


def make_svg(placed):
    pad = 20
    left = min(p["x"] - p["w"] / 2 for p in placed) - pad
    right = max(p["x"] + p["w"] / 2 for p in placed) + pad
    top = min(p["y"] - p["h"] / 2 for p in placed) - pad
    bottom = max(p["y"] + p["h"] / 2 for p in placed) + pad
    width, height = right - left, bottom - top
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="{left:.1f} {top:.1f} {width:.1f} {height:.1f}" font-weight="700" '
        'font-family="\'Hiragino Sans\',\'Yu Gothic\',Meiryo,\'Noto Sans CJK JP\',sans-serif">',
        f'<rect x="{left:.1f}" y="{top:.1f}" width="{width:.1f}" height="{height:.1f}" fill="#fff"/>',
    ]
    for p in placed:
        word = html.escape(p["word"])
        out.append(
            f'<text x="{p["x"]:.1f}" y="{p["y"] + p["size"] * 0.36:.1f}" text-anchor="middle" '
            f'font-size="{p["size"]:.1f}" fill="{p["color"]}" textLength="{p["w"]:.1f}" '
            f'lengthAdjust="spacingAndGlyphs"><title>{word}: {p["n"]:g}</title>{word}</text>'
        )
    return "\n".join(out + ["</svg>"])


def main():
    ap = argparse.ArgumentParser(description="Draw a word cloud: the more often a keyword appears, the larger it is.")
    ap.add_argument("-o", "--output", default="wordcloud.html", help="output file, .html or .svg (default: %(default)s)")
    ap.add_argument("-n", "--top", type=int, default=60, help="number of words to show (default: %(default)s)")
    ap.add_argument("--min-size", type=float, default=14, help="smallest font size (default: %(default)s)")
    ap.add_argument("--max-size", type=float, default=90, help="largest font size (default: %(default)s)")
    ap.add_argument("--min-length", type=int, default=2, help="shortest word length to count (default: %(default)s)")
    ap.add_argument("--exclude", default="", help="words to exclude, separated by commas")
    args = ap.parse_args()
    if args.top < 1 or not 0 < args.min_size <= args.max_size:
        ap.error("--top must be at least 1, and sizes must satisfy 0 < min-size <= max-size")

    with tempfile.TemporaryDirectory(prefix="wordcloud_") as tmp_dir:
        path = Path(tmp_dir)/'arxiv_out.txt'
        prepare_input(path)
        if not path.is_file():
            sys.exit(f"Input file not found: {path}")
        text = read_text(path)
        # print(path)
        # input('Enter to close')

    exclude = {w.strip() for w in args.exclude.split(",") if w.strip()}
    counts = count_words(text, STOPWORDS | exclude | {w.lower() for w in exclude},
                         args.min_length)
    items = counts.most_common(args.top)
    if not items:
        sys.exit("No keywords found.")

    svg = make_svg(layout(items, args.min_size, args.max_size))
    if not args.output.lower().endswith(".svg"):
        svg = (
            '<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><title>Word Cloud</title>'
            "<style>body{margin:0;background:#fff;text-align:center}"
            "svg{max-width:100%;height:auto}</style>" + svg + "</html>"
        )
    Path(args.output).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
