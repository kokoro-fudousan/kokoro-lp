# -*- coding: utf-8 -*-
"""
1物件ごとのページ（p/S-xxxx.html）とサイトマップを、一覧ページ（house/mansion/pet/shueki）から作り直す。
- 一覧に載っている物件だけページを作り、載っていない（取り下げた）物件のページは削除する（おとり広告防止）
- 一覧の各カードに「詳しく見る」リンクを入れる
- sitemap.xml を掲載中の物件で作り直す
GitHub Actions（.github/workflows/pages.yml）が、一覧が更新されるたびに自動で実行する。
"""
import re, os, json, html, glob, datetime

BASE = "https://kokoro-fudousan.github.io/kokoro-lp/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTS = [("house.html", "一戸建て"), ("mansion.html", "マンション"), ("shueki.html", "収益物件"), ("pet.html", "ペット可")]
OUT = os.path.join(ROOT, "p")


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def wr(p, s):
    full = os.path.join(ROOT, p)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    old = None
    if os.path.exists(full):
        with open(full, encoding="utf-8") as f:
            old = f.read()
    if old != s:
        with open(full, "w", encoding="utf-8") as f:
            f.write(s)


def txt(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def first(pat, s, flags=re.S):
    m = re.search(pat, s, flags)
    return m.group(1) if m else ""


def spec(art):
    d = {}
    for th, td in re.findall(r"<tr><th>(.*?)</th><td>(.*?)</td></tr>", art, re.S):
        d[txt(th)] = txt(td)
    return d


def relink(s):
    """p/ の下に置くので相対パスを1つ上にする"""
    s = re.sub(r'(src|href)="(img/[^"]+)"', r'\1="../\2"', s)
    s = re.sub(r'href="((?:index|mansion|house|pet|shueki|tochi)\.html(?:#[^"]*)?)"', r'href="../\1"', s)
    s = re.sub(r"url\((img/[^)]+)\)", r"url(../\1)", s)
    return s


def build():
    props = {}  # sno -> dict
    order = []
    list_src = {}
    for fn, label in LISTS:
        path = os.path.join(ROOT, fn)
        if not os.path.exists(path):
            continue
        h = rd(fn)
        list_src[fn] = h
        for art in re.findall(r'<article class="card".*?</article>', h, re.S):
            sno = first(r"物件番号：(S-\d+)", art)
            if not sno or sno in props:
                continue
            props[sno] = {"art": art, "list": fn, "label": label}
            order.append(sno)

    os.makedirs(OUT, exist_ok=True)
    tpl_src = list_src.get("house.html") or next(iter(list_src.values()))
    head = tpl_src[: tpl_src.find("</head>")]
    head = re.sub(r'<script type="application/ld\+json">.*?</script>', "", head, flags=re.S)
    head = re.sub(r"<title>.*?</title>", "", head, flags=re.S)
    head = re.sub(r'<meta (name="description"|property="og:[^"]+")[^>]*>', "", head)
    head = relink(head)
    body_start = tpl_src.find("<body")
    header = tpl_src[body_start: tpl_src.find("<!--PAGE_START-->")]
    header = re.sub(r'class="pcnav on"', 'class="pcnav "', header)
    header = relink(header)
    tail = tpl_src[tpl_src.find("<!--PAGE_END-->") + len("<!--PAGE_END-->"):]
    tail = relink(tail)
    upd = first(r'(<div class="upd">.*?</div>)', tpl_src)

    today = first(r"情報更新日：(\d{4}-\d{2}-\d{2})", tpl_src) or datetime.date.today().isoformat()
    made = set()
    for sno in order:
        p = props[sno]
        art = p["art"]
        name = txt(first(r'<div class="name">(.*?)</div>', art))
        loc = txt(first(r'<div class="loc">(.*?)</div>', art))
        price_txt = txt(first(r'<div class="price">(.*?)</div>', art))
        man = first(r'data-price="(\d+)"', art)
        typ = txt(first(r'<span class="type">(.*?)</span>', art))
        sp = spec(art)
        rooms = sp.get("間取り", "")
        traffic = sp.get("交通", "").split("/")[0]
        area_land = sp.get("土地面積", "")
        area_bld = sp.get("建物面積", "") or sp.get("専有面積", "")
        built = sp.get("築年月", "")
        nimg = len(re.findall(r"<img ", first(r'<div class="strip">(.*?)</div>', art)))
        price_str = price_txt.replace(" ", "")
        city = loc.replace("千葉県", "").replace("東京都", "").replace("埼玉県", "")
        kind = name.split(" ")[0] if name else typ
        title = f"{city}の{kind}" + (f" {rooms}" if rooms else "") + f" {price_str}｜こころ不動産"
        bits = [f"{loc}の{kind}（{price_str}）。"]
        if rooms:
            bits.append(f"間取り{rooms}")
        if area_land:
            bits.append(f"土地{area_land}")
        if area_bld:
            bits.append(("建物" if sp.get("建物面積") else "専有面積") + area_bld)
        if built:
            bits.append(f"築年月{built}")
        desc = "、".join(bits[1:])
        desc = bits[0] + (desc + "。" if desc else "") + (f"{traffic}。" if traffic else "") + f"写真{nimg}枚と間取り図・物件概要を掲載しています。お問い合わせは公式LINEで。"
        url = f"{BASE}p/{sno}.html"
        ld = {
            "@context": "https://schema.org",
            "@type": "RealEstateListing",
            "name": name,
            "url": url,
            "description": desc,
            "dateModified": today,
            "offers": {"@type": "Offer", "price": int(man) * 10000 if man else None, "priceCurrency": "JPY",
                       "seller": {"@type": "RealEstateAgent", "name": "こころ不動産株式会社", "url": "https://kokoro-fudousan.com/"}},
            "about": {"@type": "Accommodation", "address": {"@type": "PostalAddress", "addressLocality": loc, "addressCountry": "JP"}},
        }
        if not man:
            ld["offers"].pop("price")
        crumb = (f'<div class="crumb"><div class="wrap"><a href="../index.html">トップ</a> ＞ '
                 f'<a href="../{p["list"]}">{p["label"]}</a> ＞ {html.escape(name)}</div></div>')
        art2 = relink(art)
        art2 = re.sub(r'<details class="spec">', '<details class="spec" open>', art2)
        page = (head
                + f"<title>{html.escape(title)}</title>\n"
                + f'<meta name="description" content="{html.escape(desc)}">\n'
                + f'<link rel="canonical" href="{url}">\n'
                + f'<meta property="og:type" content="article">\n<meta property="og:title" content="{html.escape(title)}">\n'
                + f'<meta property="og:description" content="{html.escape(desc)}">\n<meta property="og:url" content="{url}">\n'
                + '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n"
                + "</head>\n" + header
                + '<!--PAGE_START--><div class="pg">\n' + crumb + "\n"
                + '<section class="list"><div class="wrap">\n'
                + f'<h1 style="font-size:22px;line-height:1.5;margin:18px 0 6px;">{html.escape(name)}</h1>\n'
                + (upd + "\n" if upd else "")
                + '<div class="grid3" style="display:block;max-width:760px;margin:0 auto;">' + art2 + "</div>\n"
                + f'<p style="text-align:center;margin:26px 0 0;"><a href="../{p["list"]}" style="display:inline-block;padding:14px 26px;border:1px solid #5B5445;color:#5B5445;font-weight:bold;text-decoration:none;">{p["label"]}の物件一覧へ戻る</a></p>\n'
                + "</div></section>\n</div><!--PAGE_END-->" + tail)
        wr(f"p/{sno}.html", page)
        made.add(f"{sno}.html")

    # 取り下げた物件のページを消す
    removed = 0
    for f in glob.glob(os.path.join(OUT, "S-*.html")):
        if os.path.basename(f) not in made:
            os.remove(f)
            removed += 1

    # 一覧のカードに「詳しく見る」を入れる
    for fn, h in list_src.items():
        def add(m):
            art = m.group(0)
            if 'class="c-detail"' in art:
                return art
            sno = first(r"物件番号：(S-\d+)", art)
            if not sno:
                return art
            link = (f'<a class="c-detail" href="p/{sno}.html" style="display:block;text-align:center;padding:12px;'
                    f'margin:0 0 8px;border:1px solid #5B5445;color:#5B5445;font-weight:bold;text-decoration:none;">'
                    f'この物件の詳細ページを見る</a>')
            return art.replace('<div class="card-cta">', '<div class="card-cta">' + link, 1)
        h2 = re.sub(r'<article class="card".*?</article>', add, h, flags=re.S)
        wr(fn, h2)

    # サイトマップ
    urls = [BASE] + [BASE + fn for fn in ["mansion.html", "house.html", "pet.html", "shueki.html", "tochi.html"]
                     if os.path.exists(os.path.join(ROOT, fn))]
    urls += [f"{BASE}p/{s}.html" for s in order]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>" for u in urls]
    sm.append("</urlset>")
    wr("sitemap.xml", "\n".join(sm) + "\n")
    print(f"個別ページ {len(made)}件（削除 {removed}件）、サイトマップ {len(urls)}URL")


if __name__ == "__main__":
    build()
