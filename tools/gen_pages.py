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
    s = re.sub(r'href="((?:index|mansion|house|pet|shueki[1-4]?|tochi)\.html(?:#[^"]*)?)"', r'href="../\1"', s)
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
    head = re.sub(r'<link rel="canonical"[^>]*>', "", head)  # 12/26 一覧ページの canonical を個別・エリア別ページに持ち込まない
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
        # 収益物件は、投資の検索語（種類・表面利回り）をタイトルと説明に入れる（12/23 HP集客チーム連携）
        ykey = next((k for k in sp if k.startswith("表面利回り")), "")
        if ykey:
            shu = sp.get("種類", "").replace("（賃貸中）", "・賃貸中")
            mb = re.search(r"（(.+?)）", ykey)
            basis = mb.group(1) if mb else ""
            yv = sp.get(ykey, "").split("（")[0].strip()
            nm = kind if kind != city else ""
            title = (f"{city}の" + (f"{nm}" + (f"（{shu}）" if shu else "") if nm else shu) + f" 表面利回り{yv}" + (f"（{basis}）" if basis else "")
                     + f" {price_str}｜こころ不動産")
            inc = sp.get("年間賃料収入・入居状況", "")
            bits = [f"{loc}の収益物件、{kind}（{price_str}）。" + (f"{shu}、" if shu else "")
                    + f"表面利回り{yv}" + (f"（{basis}）" if basis else "") + (f"、年間賃料収入{inc.replace('年額 ', '')}" if inc and "問い合わせ" not in inc else "") + "。"]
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
        art2 = relink(re.sub(r"<a class=\"c-detail\"[^>]*>.*?</a>", "", art, flags=re.S))
        art2 = re.sub(r'<details class="spec">', '<details class="spec" open>', art2)
        # 2026-12-29 価格のすぐ下に「この物件をLINEで問い合わせる」（物件番号を送るだけ）を入れる
        pline = ('<div class="p-line-box" style="margin:12px 0 4px;text-align:center;">'
                 '<a class="p-line" href="https://lin.ee/yKYPjeb" target="_blank" rel="noopener" style="display:block;padding:15px 10px;'
                 'background:#06C755;color:#fff;font-weight:bold;font-size:17px;text-decoration:none;border-radius:6px;">この物件をLINEで問い合わせる</a>'
                 f'<div style="margin-top:6px;font-size:14px;color:#555;">物件番号（{sno}）を送るだけ</div></div>')
        if '<div class="chips">' in art2:
            art2 = art2.replace('<div class="chips">', pline + '<div class="chips">', 1)
        else:
            art2 = re.sub(r'(<div class="price">.*?</div>)', lambda m: m.group(1) + pline, art2, count=1, flags=re.S)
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

    # エリア別の一覧ページ（物件が5件以上ある組み合わせだけ。薄いページを作らない）
    area_urls = make_area_pages(head, header, tail, upd, today)

    # サイトマップ
    urls = [BASE] + [BASE + fn for fn in ["mansion.html", "house.html", "pet.html", "shueki.html", "shueki1.html", "shueki2.html", "shueki3.html", "shueki4.html", "tochi.html"]
                     if os.path.exists(os.path.join(ROOT, fn))]
    urls += area_urls
    urls += [f"{BASE}p/{s}.html" for s in order]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>" for u in urls]
    sm.append("</urlset>")
    wr("sitemap.xml", "\n".join(sm) + "\n")
    print(f"個別ページ {len(made)}件（削除 {removed}件）、サイトマップ {len(urls)}URL")


MIN_AREA = 5
KINDS = {"house.html": ("一戸建て", "一戸建て（新築・中古）", "house"),
         "mansion.html": ("マンション", "マンション（中古・新築）", "mansion"),
         "shueki.html": ("収益物件", "収益物件（一棟・区分）", "shueki")}
SLUG = {"千葉市中央区": "chiba-chuo", "千葉市花見川区": "chiba-hanamigawa", "千葉市稲毛区": "chiba-inage",
        "千葉市若葉区": "chiba-wakaba", "千葉市緑区": "chiba-midori", "千葉市美浜区": "chiba-mihama",
        "船橋市": "funabashi", "市川市": "ichikawa", "習志野市": "narashino", "八千代市": "yachiyo",
        "四街道市": "yotsukaido", "柏市": "kashiwa", "松戸市": "matsudo", "流山市": "nagareyama",
        "佐倉市": "sakura", "成田市": "narita", "浦安市": "urayasu", "江東区": "tokyo-koto", "江戸川区": "tokyo-edogawa",
        "葛飾区": "tokyo-katsushika", "荒川区": "tokyo-arakawa", "足立区": "tokyo-adachi", "港区": "tokyo-minato",
        "品川区": "tokyo-shinagawa", "大田区": "tokyo-ota", "目黒区": "tokyo-meguro", "渋谷区": "tokyo-shibuya",
        "新宿区": "tokyo-shinjuku", "千代田区": "tokyo-chiyoda", "中央区": "tokyo-chuo", "板橋区": "tokyo-itabashi",
        "北区": "tokyo-kita", "豊島区": "tokyo-toshima", "台東区": "tokyo-taito", "墨田区": "tokyo-sumida",
        "世田谷区": "tokyo-setagaya", "中野区": "tokyo-nakano", "杉並区": "tokyo-suginami", "練馬区": "tokyo-nerima",
        "文京区": "tokyo-bunkyo", "渋谷": "tokyo-shibuya"}


def area_label(a):
    if a.endswith("区") and not a.startswith("千葉市") and not a.startswith("東京都"):
        return "東京都" + a
    return a


def area_slug(a):
    if a in SLUG:
        return SLUG[a]
    import hashlib
    return "area-" + hashlib.md5(a.encode("utf-8")).hexdigest()[:8]


WISH_URL = "https://line.me/R/oaMessage/@920adres/?%E5%B8%8C%E6%9C%9B%E6%9D%A1%E4%BB%B6%E3%82%92%E7%99%BB%E9%8C%B2%E3%81%97%E3%81%9F%E3%81%84"
WISH = ('<!--WISH--><div class="wish" style="margin:12px 0 18px;padding:16px 18px;border:1px solid #5B5445;background:#fafafa;line-height:1.8;">'
        '<b style="font-size:17px;">ぴったりの物件が見つからないときは</b><br>'
        'ご希望のエリア・予算・間取りをLINEで登録しておくと、条件に合いそうな新着が出たときに担当からお知らせします。'
        '<a href="' + WISH_URL + '" target="_blank" rel="noopener" style="display:block;margin:10px 0 0;padding:12px;text-align:center;background:#06C755;color:#fff;font-weight:bold;text-decoration:none;">希望条件をLINEで登録する</a>'
        '</div><!--/WISH-->')


def make_area_pages(head, header, tail, upd, today):
    import collections
    os.makedirs(os.path.join(ROOT, "a"), exist_ok=True)
    made, urls = set(), []
    links_by_list = collections.defaultdict(list)
    for fn, (short, long_, key) in KINDS.items():
        path = os.path.join(ROOT, fn)
        if not os.path.exists(path):
            continue
        h = rd(fn)
        groups = collections.OrderedDict()
        # 区画をまとめたカード（card grp）も含める。件数は区画の数で数える
        for art in re.findall(r'<article class="card(?: grp)?".*?</article>', h, re.S):
            a = first(r'data-area="([^"]*)"', art)
            if a:
                groups.setdefault(a, []).append(art)
        def cnt(arts):
            return sum(max(1, len(re.findall(r'<input type="radio" class="gr"', x))) for x in arts)
        for a, arts in sorted(groups.items(), key=lambda x: -cnt(x[1])):
            n = cnt(arts)
            if n < MIN_AREA:
                continue
            label = area_label(a)
            fname = f"{area_slug(a)}-{key}.html"
            url = f"{BASE}a/{fname}"
            title = f"{label}の{long_} 物件一覧｜こころ不動産"
            # 2026-12-22 検索語「○○区 中古マンション」に合わせる：掲載が中古だけの地域は「中古マンション」と書く
            used_only = key == "mansion" and all(("新築" not in x) and ("中古マンション" in x) for x in arts)
            h1_label, h1_kind = label, short
            if used_only:
                pref = "東京都" if label.startswith("東京都") else ("千葉県" if (a.endswith("市") or a.startswith("千葉市")) else "")
                city = label[3:] if label.startswith("東京都") else label
                title = f"{city}の中古マンション 物件一覧" + (f"（{pref}）" if pref else "") + "｜こころ不動産"
                h1_label, h1_kind = city, "中古マンション"
            if key == "house":
                # 2026-12-22 一戸建ても検索語に合わせる：新築だけなら「新築一戸建て」、混在は「新築一戸建て・中古一戸建て」
                has_new = any("新築" in x for x in arts); has_used = any("中古" in x for x in arts)
                pref = "東京都" if label.startswith("東京都") else ("千葉県" if (a.endswith("市") or a.startswith("千葉市")) else "")
                city = label[3:] if label.startswith("東京都") else label
                hk = "新築一戸建て" if (has_new and not has_used) else ("中古一戸建て" if (has_used and not has_new) else "新築一戸建て・中古一戸建て")
                title = f"{city}の{hk} 物件一覧" + (f"（{pref}）" if pref else "") + "｜こころ不動産"
                h1_label, h1_kind = city, hk
            if key == "shueki":
                # 2026-12-24 収益のエリア別ページも他と同じ「○○区の… 物件一覧（東京都）」の形にそろえる
                pref = "東京都" if label.startswith("東京都") else ("埼玉県" if label.startswith("埼玉県") else ("千葉県" if (a.endswith("市") or a.startswith("千葉市")) else ""))
                city = label[3:] if label[:3] in ("東京都", "埼玉県") else label
                title = f"{city}の収益物件（一棟・区分） 物件一覧" + (f"（{pref}）" if pref else "") + "｜こころ不動産"
                h1_label = city
            desc = (f"{label}で販売中の{'中古マンション' if used_only else (h1_kind if key == 'house' else short)}を{n}件ご紹介しています。写真・間取り図・物件概要つき。"
                    f"気になる物件は、物件名と価格を公式LINEで送っていただければ担当からお返事します。")
            ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": url,
                  "dateModified": today, "description": desc}
            cards = "".join(relink(x).replace('href="p/', 'href="../p/') for x in arts)
            crumb = (f'<div class="crumb"><div class="wrap"><a href="../index.html">トップ</a> ＞ '
                     f'<a href="../{fn}">{short}</a> ＞ {html.escape(label)}</div></div>')
            page = (head + f"<title>{html.escape(title)}</title>\n"
                    + f'<meta name="description" content="{html.escape(desc)}">\n'
                    + f'<link rel="canonical" href="{url}">\n'
                    + f'<meta property="og:type" content="website">\n<meta property="og:title" content="{html.escape(title)}">\n'
                    + f'<meta property="og:description" content="{html.escape(desc)}">\n<meta property="og:url" content="{url}">\n'
                    + '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n"
                    + "</head>\n" + header
                    + '<!--PAGE_START--><div class="pg">\n' + crumb + "\n"
                    + '<section class="list"><div class="wrap">\n'
                    + f'<h1 style="font-size:24px;line-height:1.5;margin:18px 0 6px;">{html.escape(h1_label)}の{h1_kind}（{n}件）</h1>\n'
                    + f'<p style="margin:0 0 6px;line-height:1.8;">{html.escape(label)}で販売中の{short}をまとめています。'
                    + f'写真を横にスワイプ、間取り図はタップで拡大できます。各物件の「詳細ページを見る」から物件概要もご覧いただけます。</p>\n'
                    + (upd + "\n" if upd else "")
                    + WISH + '<div class="grid3">' + cards + "</div>\n"
                    + f'<p style="text-align:center;margin:26px 0 0;"><a href="../{fn}" style="display:inline-block;padding:14px 26px;border:1px solid #5B5445;color:#5B5445;font-weight:bold;text-decoration:none;">{short}の物件一覧（すべてのエリア）へ</a></p>\n'
                    + "</div></section>\n</div><!--PAGE_END-->" + tail)
            wr(f"a/{fname}", page)
            made.add(fname)
            urls.append(url)
            links_by_list[fn].append((label, n, f"a/{fname}"))
    for f in glob.glob(os.path.join(ROOT, "a", "*.html")):
        if os.path.basename(f) not in made:
            os.remove(f)
    # 一覧ページに「エリアから探す」を入れる（前回分は置き換える）
    for fn in KINDS:
        path = os.path.join(ROOT, fn)
        if not os.path.exists(path):
            continue
        h = rd(fn)
        h = re.sub(r"<!--AREA_LINKS-->.*?<!--/AREA_LINKS-->", "", h, flags=re.S)
        h = re.sub(r"<!--WISH-->.*?<!--/WISH-->", "", h, flags=re.S)
        ls = links_by_list.get(fn)
        if ls:
            block = ('<!--AREA_LINKS--><div class="area-links" style="margin:10px 0 16px;line-height:2.1;">'
                     '<b style="margin-right:8px;">エリアから探す：</b>'
                     + "".join(f'<a href="{u}" style="display:inline-block;margin:0 10px 0 0;color:#5B5445;font-weight:bold;">{html.escape(l)}（{n}件）</a>' for l, n, u in ls)
                     + "</div><!--/AREA_LINKS-->")
            i = h.find('<form class="finder"')
            j = h.find('</form>', i) if i >= 0 else -1
            if j >= 0:
                h = h[:j + 7] + block + WISH + h[j + 7:]
            else:
                h = h.replace('<section class="list">', '<section class="list">' + block, 1)
        wr(fn, h)
    print(f"エリア別ページ {len(made)}件")
    return urls


# ---- 一覧・エリア別・物件ページを軽くする（2026-12-13 HP担当追加） ----
# 画面に入ったときに画像を読み込む（loading="lazy"）。ロゴと最初の2枚だけはすぐ読み込む。
# 何度実行しても同じ結果になる（すでに付いている属性は足さない）。
def lighten_html(h):
    n = [0]
    def fix(m):
        tag = m.group(0)
        if 'alt="こころ不動産"' in tag:
            return tag
        n[0] += 1
        add = ""
        if n[0] <= 2:
            # 最初の2枚（1件目の写真）は画面の一番上に出るので、すぐ読み込む
            tag = tag.replace(' loading="lazy"', "")
            if "fetchpriority=" not in tag:
                add += ' fetchpriority="high"'
        else:
            tag = tag.replace(' fetchpriority="high"', "")
            if "loading=" not in tag:
                add += ' loading="lazy"'
        if "decoding=" not in tag:
            add += ' decoding="async"'
        if not add:
            return tag
        return tag[:-1].rstrip("/").rstrip() + add + ">"
    return re.sub(r"<img\b[^>]*>", fix, h)


def lighten_all():
    files = [os.path.join(ROOT, fn) for fn, _ in LISTS]
    files += glob.glob(os.path.join(ROOT, "a", "*.html")) + glob.glob(os.path.join(ROOT, "p", "*.html"))
    changed = 0
    for f in files:
        if not os.path.exists(f):
            continue
        with open(f, encoding="utf-8") as fp:
            h = fp.read()
        h2 = lighten_html(h)
        if h2 != h:
            with open(f, "w", encoding="utf-8") as fp:
                fp.write(h2)
            changed += 1
    print(f"画像の読み込みを軽くしたページ {changed}件")


if __name__ == "__main__":
    build()
    lighten_all()
