#!/usr/bin/env python3
"""Regenerate SEO tags, static per-language pages and sitemap.xml.

Run from anywhere after editing any <App>/index.html:

    python3 scripts/build_seo.py

What it does (idempotent):
  1. Every <App>/index.html gets a block between <!-- seo:begin --> and
     <!-- seo:end --> with canonical, hreflang, Open Graph, apple-itunes-app
     and SoftwareApplication JSON-LD.
  2. For apps whose index.html switches language with JS (MULTI below), a
     static copy per language is written to <App>/<lang>/index.html. Those
     files are generated: edit <App>/index.html, never the copies.
  3. sitemap.xml is rebuilt from the files on disk.
"""
import datetime
import glob
import html
import json
import os
import re
import subprocess
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'https://j-devhouse.github.io/'

# dir: (name, icon, app store id, schema category, operating system, free download)
# App store id stays None until the app is on sale (TempoFlow 6831690142 and
# IryohiReceipt 6840263052 are waiting for review): set it when they are released.
APPS = {
    'MManager':       ('家計簿', 'app-icon.jpeg', '6758864044', 'FinanceApplication', 'iOS', True),
    'Shashin+':       ('Shashin+', 'icon.png', '6763210168', 'MultimediaApplication', 'iOS', True),
    'CurrencyCam':    ('CurrencyCam', 'icon_256.png', '6760966205', 'FinanceApplication', 'iOS', False),
    'VideoSorter':    ('VideoSorter', 'icon_256.png', '6762550006', 'UtilitiesApplication', 'iOS', False),
    'TempoFlow':      ('TempoFlow', 'icon.png', None, 'MultimediaApplication', 'iOS', False),
    'WhenCanUFire':   ('WhenCanUFire', 'icon.png', None, 'FinanceApplication', 'iOS', False),
    'IryohiReceipt':  ('医療費レシート', 'icon.png', None, 'FinanceApplication', 'iOS', False),
    'Madori3D':       ('Madori3D', 'icon.png', None, 'DesignApplication', 'iOS', False),
    'MarkdownReader': ('AI Doc Reader', 'icon_256.png', '6806612200', 'UtilitiesApplication', 'macOS, iOS, iPadOS', True),
    'AirConnect':     ('AirConnect', 'app-icon.png', '6806792911', 'UtilitiesApplication', 'iOS, Android, Windows, macOS', False),
}
# Pages without a <meta name="description"> of their own.
FALLBACK_DESC = {
    'AirConnect': '同じWiFiでアプリを開くだけで、スマホ・PC・タブレットが互いを自動発見。写真・リンク・テキストをサーバーを経由せず直接転送できます。',
}
# Apps whose index.html holds one <div id="LANG" class="section"> per language.
MULTI = ['MarkdownReader', 'CurrencyCam', 'VideoSorter']
HREFLANG = {'en': 'en', 'ja': 'ja', 'zh': 'zh-Hans', 'zh-hant': 'zh-Hant', 'es': 'es', 'ko': 'ko'}
OG_LOCALE = {'en': 'en_US', 'ja': 'ja_JP', 'zh': 'zh_CN', 'zh-hant': 'zh_TW', 'es': 'es_ES', 'ko': 'ko_KR'}
BADGE = {'en': ('en-us', 'Download on the App Store'), 'ja': ('ja-jp', 'App Storeでダウンロード'),
         'zh': ('zh-cn', '在 App Store 下载'), 'zh-hant': ('zh-tw', '在 App Store 下載'),
         'es': ('es-es', 'Descargar en el App Store'), 'ko': ('ko-kr', 'App Store에서 다운로드')}

SEO_RE = re.compile(r'[ \t]*<!-- seo:begin -->.*?<!-- seo:end -->\n?', re.S)
SECTION_RE = re.compile(r'<div id="([a-z-]+)" class="section[^"]*">')
REL_URL_RE = re.compile(r'\b(src|href|poster)="(?!https?:|mailto:|javascript:|data:|tel:|#|/)([^"]+)"')


def url(*parts):
    return BASE + urllib.parse.quote('/'.join(parts))


def esc(s):
    return html.escape(s, quote=True)


def text_of(fragment):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', fragment))).strip()


def find(pattern, s, default=None):
    m = re.search(pattern, s, re.S)
    return m.group(1) if m else default


def seo_block(app, page_url, title, desc, lang, alternates):
    name, icon, app_id, category, os_name, free = APPS[app]
    lines = ['<!-- seo:begin -->', f'<link rel="canonical" href="{page_url}">']
    for hl, href in alternates:
        lines.append(f'<link rel="alternate" hreflang="{hl}" href="{href}">')
    if app_id:
        lines.append(f'<meta name="apple-itunes-app" content="app-id={app_id}">')
    image = url(app, icon)
    lines += [
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="J-DevHouse">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(desc)}">',
        f'<meta property="og:url" content="{page_url}">',
        f'<meta property="og:image" content="{image}">',
        f'<meta property="og:locale" content="{OG_LOCALE.get(lang, "ja_JP")}">',
        '<meta name="twitter:card" content="summary">',
    ]
    ld = {
        '@context': 'https://schema.org',
        '@type': 'SoftwareApplication',
        'name': title.split(' - ')[0] if lang in HREFLANG and app in MULTI else name,
        'description': desc,
        'applicationCategory': category,
        'operatingSystem': os_name,
        'url': page_url,
        'image': image,
        'inLanguage': HREFLANG.get(lang, lang),
        'author': {'@type': 'Organization', 'name': 'J-DevHouse', 'url': BASE},
    }
    if app_id:
        ld['installUrl'] = f'https://apps.apple.com/app/id{app_id}'
    if free:
        ld['offers'] = {'@type': 'Offer', 'price': '0', 'priceCurrency': 'JPY'}
    lines.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + '</script>')
    lines.append('<!-- seo:end -->')
    return '\n'.join(lines) + '\n'


def insert_seo(page, block, desc):
    page = SEO_RE.sub('', page)
    if '<meta name="description"' not in page:
        page = re.sub(r'(<title>.*?</title>\n)', lambda m: m.group(1) + f'<meta name="description" content="{esc(desc)}">\n', page, count=1, flags=re.S)
    return re.sub(r'([ \t]*<meta name="description"[^>]*>\n)', lambda m: m.group(1) + block, page, count=1)


def sections(page):
    """Return {lang: (start, end)} for each language section, by matching divs."""
    out = {}
    for m in SECTION_RE.finditer(page):
        depth, end = 0, None
        for t in re.finditer(r'<div\b|</div>', page[m.start():]):
            depth += 1 if t.group() != '</div>' else -1
            if depth == 0:
                end = m.start() + t.end()
                break
        if end is None:
            raise SystemExit(f'unbalanced <div> in section {m.group(1)}')
        out[m.group(1)] = (m.start(), end)
    return out


def js_strings(page):
    """Evaluate the page's inline script in node and return per-language hero strings."""
    script = find(r'<script>(.*?)</script>', page)
    probe = ('var window={};' + script + ';var o={};'
             'if(typeof appInfo!=="undefined")for(var k in appInfo)o[k]=appInfo[k];'
             'if(typeof APP_NAMES!=="undefined")for(var k in APP_NAMES)'
             'o[k]={name:APP_NAMES[k],subtitle:APP_TAGLINES[k],title:APP_NAMES[k]+" - "+APP_TAGLINES[k]};'
             'console.log(JSON.stringify(o));')
    return json.loads(subprocess.run(['node', '-e', probe], capture_output=True, text=True, check=True).stdout)


def set_inner(page, element_id, text):
    return re.sub(r'(id="%s"[^>]*>)[^<]*(<)' % element_id, lambda m: m.group(1) + esc(text) + m.group(2), page, count=1)


def build_lang_page(app, src, lang, langs, info):
    secs = sections(src)
    page = src
    # Drop every other language's section (back to front so offsets stay valid).
    for other, (start, end) in sorted(secs.items(), key=lambda kv: -kv[1][0]):
        if other != lang:
            page = page[:start] + page[end:]
    page = re.sub(r'<div id="%s" class="section[^"]*">' % lang, f'<div id="{lang}" class="section active">', page)
    start, end = sections(page)[lang]
    desc = text_of(find(r'<p class="tagline-sub">(.*?)</p>', page[start:end], ''))
    title = info['title']

    page = re.sub(r'<script>.*?</script>\n?', '', page, count=1, flags=re.S)
    page = re.sub(r'<html lang="[^"]*">', f'<html lang="{HREFLANG[lang]}">', page, count=1)
    page = re.sub(r'<title>.*?</title>', f'<title>{esc(title)}</title>', page, count=1, flags=re.S)
    page = re.sub(r'<meta name="description"[^>]*>', f'<meta name="description" content="{esc(desc)}">', page, count=1)
    for element_id, key in (('app-name', 'name'), ('hero-name', 'name'), ('app-subtitle', 'subtitle'),
                            ('hero-subtitle', 'subtitle'), ('app-pill', 'pill')):
        if key in info:
            page = set_inner(page, element_id, info[key])
    badge, badge_alt = BADGE[lang]
    page = re.sub(r'(download-on-the-app-store/black/)[a-z-]+(\?size=250x83" alt=")[^"]*"',
                  lambda m: m.group(1) + badge + m.group(2) + esc(badge_alt) + '"', page, count=1)

    page = REL_URL_RE.sub(lambda m: f'{m.group(1)}="../{m.group(2)}"', page)
    # Language switcher: real links between the static pages.
    def switch(m):
        target = m.group(1)
        cls = ' class="active"' if target == lang else ''
        return f'<a href="../{target}/" hreflang="{HREFLANG[target]}" data-lang="{target}"{cls}>'
    page = re.sub(r'''<a href="javascript:switchLang\('([a-z-]+)'\)" data-lang="[a-z-]+"(?: class="active")?>''', switch, page)

    block = seo_block(app, url(app, lang, ''), title, desc, lang, alternates(app, langs))
    page = insert_seo(page, block, desc)
    return page.replace('<head>\n', '<head>\n<!-- Generated by scripts/build_seo.py from ../index.html. Do not edit. -->\n', 1)


def alternates(app, langs):
    return [(HREFLANG[l], url(app, l, '')) for l in langs] + [('x-default', url(app, ''))]


def lastmod(path):
    out = subprocess.run(['git', 'status', '--porcelain', '--', path], capture_output=True, text=True, cwd=ROOT).stdout
    if not out.strip():
        d = subprocess.run(['git', 'log', '-1', '--format=%cs', '--', path], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        if d:
            return d
    return datetime.date.today().isoformat()


def main():
    os.chdir(ROOT)
    for app in APPS:
        path = os.path.join(app, 'index.html')
        src = open(path, encoding='utf-8').read()
        title = text_of(find(r'<title>(.*?)</title>', src))
        desc = html.unescape(find(r'<meta name="description" content="([^"]*)"', src) or FALLBACK_DESC[app])
        lang = find(r'<html lang="([^"]*)"', src, 'ja')
        langs = list(sections(src)) if app in MULTI else []
        new = insert_seo(src, seo_block(app, url(app, ''), title, desc, lang, alternates(app, langs) if langs else []), desc)
        if new != src:
            open(path, 'w', encoding='utf-8').write(new)
        if langs:
            info = js_strings(new)
            for l in langs:
                out = os.path.join(app, l, 'index.html')
                os.makedirs(os.path.dirname(out), exist_ok=True)
                page = build_lang_page(app, new, l, langs, info[l])
                if not os.path.exists(out) or open(out, encoding='utf-8').read() != page:
                    open(out, 'w', encoding='utf-8').write(page)
        print(f'{app}: ok' + (f' (+{len(langs)} language pages)' if langs else ''))

    files = ['index.html'] + sorted(glob.glob('*/*.html')) + sorted(glob.glob('*/*/index.html'))
    rows = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for f in files:
        loc = f[:-len('index.html')] if f.endswith('index.html') else f
        rows.append(f'  <url><loc>{BASE}{urllib.parse.quote(loc)}</loc><lastmod>{lastmod(f)}</lastmod></url>')
    rows.append('</urlset>')
    open('sitemap.xml', 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
    print(f'sitemap.xml: {len(files)} urls')


if __name__ == '__main__':
    main()
