#!/usr/bin/env python3
"""Draws the profile cards in img/ from public GitHub data.

Run: python draw.py   (needs: pip install fonttools brotli)
A GitHub Action runs it every night, so the numbers stay current.
GH_TOKEN is optional; it only raises the API rate limit.
"""
import base64, datetime, html, io, json, os, re, urllib.request
from fontTools import subset
from fontTools.ttLib import TTFont

USER = 'Deshan555'
NAME = 'Buttowski'
RELEASES = 'Deshan555/Andromon_Releases'
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'img')

BG, DOT, LINE, TILE = '#101113', '#1d1e22', '#2a2b30', '#17181b'
TEXT, MUTED, LIME, LIME2 = '#f2f3ee', '#a9abb3', '#9CD237', '#E3F786'
LEVELS = ['#1b1c20', '#34451a', '#56771f', '#789f2a', LIME]
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
WEIGHTS = {400: 'poppins-400.woff2', 600: 'poppins-600.woff2', 700: 'poppins-700.woff2'}


# ---------- data ----------
def get(url, accept='application/vnd.github+json'):
    req = urllib.request.Request(url, headers={'User-Agent': 'profile-cards', 'Accept': accept})
    token = os.environ.get('GH_TOKEN')
    if token and 'api.github.com' in url:
        req.add_header('Authorization', 'Bearer ' + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def try_json(url, default):
    try:
        return json.loads(get(url))
    except Exception as e:
        print('warning:', url, e)
        return default


def load():
    d = {}
    d['user'] = try_json(f'https://api.github.com/users/{USER}', {})
    repos, page = [], 1
    while True:
        part = try_json(f'https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}', [])
        repos += part
        if len(part) < 100:
            break
        page += 1
    d['repos'] = [r for r in repos if not r.get('fork')]
    d['latest'] = try_json(f'https://raw.githubusercontent.com/{RELEASES}/master/latest.json', {})
    d['downloads'] = try_json(f'https://raw.githubusercontent.com/{RELEASES}/master/stats/badge.json', {}).get('message', '')
    # Contributions per day, from the public calendar on the profile page.
    days = {}
    try:
        page = get(f'https://github.com/users/{USER}/contributions', 'text/html').decode()
        tips = dict(re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)', page))
        for td in re.findall(r'<td[^>]*data-date="[^"]+"[^>]*>', page):
            date = re.search(r'data-date="([^"]+)"', td).group(1)
            cid = re.search(r' id="([^"]+)"', td)
            level = re.search(r'data-level="(\d)"', td)
            m = re.match(r'\s*([\d,]+) contribution', tips.get(cid.group(1), '') if cid else '')
            days[date] = (int(m.group(1).replace(',', '')) if m else 0, int(level.group(1)) if level else 0)
    except Exception as e:
        print('warning: contributions', e)
    d['days'] = days
    try:
        d['avatar'] = base64.b64encode(get(f'https://github.com/{USER}.png?size=280', '*/*')).decode()
    except Exception as e:
        print('warning: avatar', e)
        d['avatar'] = ''
    return d


# ---------- drawing helpers ----------
FONTS = {w: TTFont(os.path.join(HERE, 'fonts', f)) for w, f in WEIGHTS.items()}
CMAP = {w: f.getBestCmap() for w, f in FONTS.items()}


def tw(text, size, weight=400):
    """Width of text in pixels, from the font's own metrics."""
    f, cmap = FONTS[weight], CMAP[weight]
    hmtx, upm = f['hmtx'], f['head'].unitsPerEm
    return sum(hmtx[cmap.get(ord(c), '.notdef')][0] if cmap.get(ord(c)) in hmtx.metrics else upm * .6 for c in text) * size / upm


def esc(s):
    return html.escape(str(s), quote=False)


def t(x, y, s, size, weight=400, fill=TEXT, anchor='start', extra=''):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="p" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{extra}>{esc(s)}</text>'


def mono(x, y, s, size=14, fill=MUTED, extra=''):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="m" font-size="{size}" fill="{fill}"{extra}>{esc(s)}</text>'


def chip(x, y, s, size=15, fill=TILE, stroke=LINE, color=TEXT, h=34):
    w = tw(s, size, 400) + 30
    return (f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{fill}" stroke="{stroke}"/>'
            + t(x + 15, y + h / 2 + size * .36, s, size, 400, color)), w


def fit(s, size, width, weight=400):
    s = (s or '').strip()
    if tw(s, size, weight) <= width:
        return s
    while s and tw(s + '…', size, weight) > width:
        s = s[:-1]
    return s.rstrip(' ,.;:') + '…'


def faces(svg):
    text = ''.join(re.findall(r'>([^<>]+)<', svg)) + ' …'
    text = html.unescape(text)
    out = []
    for w, f in WEIGHTS.items():
        if f'font-weight="{w}"' not in svg:
            continue
        font = TTFont(os.path.join(HERE, 'fonts', f))
        s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern']))
        s.populate(text=text)
        s.subset(font)
        b = io.BytesIO()
        font.flavor = 'woff2'
        font.save(b)
        out.append("@font-face{font-family:'P';font-weight:%d;src:url(data:font/woff2;base64,%s) format('woff2')}"
                   % (w, base64.b64encode(b.getvalue()).decode()))
    return ''.join(out)


def save(name, w, h, body, label, frame=True, rx=22):
    back = ''
    if frame:
        back = (f'<defs><pattern id="g" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.2" fill="{DOT}"/></pattern></defs>'
                f'<rect width="{w}" height="{h}" rx="{rx}" fill="{BG}"/><rect width="{w}" height="{h}" rx="{rx}" fill="url(#g)"/>'
                f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx - .5}" fill="none" stroke="{LINE}"/>')
    css = (".p{font-family:'P',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}.m{font-family:" + MONO + "}"
           ".up{animation:up .7s cubic-bezier(.2,.8,.2,1) both}@keyframes up{from{opacity:0;transform:translateY(10px)}}"
           ".bl{animation:bl 1.1s steps(2) infinite}@keyframes bl{50%{opacity:0}}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{html.escape(label)}">'
           f'<style>/*F*/{css}</style>{back}{body}</svg>')
    svg = svg.replace('/*F*/', faces(svg))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + '.svg'), 'w') as f:
        f.write(svg)
    print(f'img/{name}.svg', round(len(svg) / 1024), 'KB')


def num(n):
    return f'{n:,}'


# ---------- cards ----------
def hero(d):
    W, H = 1200, 300
    b = []
    if d['avatar']:
        b.append(f'<clipPath id="av"><circle cx="118" cy="150" r="70"/></clipPath>'
                 f'<image x="48" y="80" width="140" height="140" clip-path="url(#av)" xlink:href="data:image/png;base64,{d["avatar"]}" href="data:image/png;base64,{d["avatar"]}"/>'
                 f'<circle cx="118" cy="150" r="72" fill="none" stroke="{LIME}" stroke-width="3"/>')
    else:
        b.append(f'<circle cx="118" cy="150" r="72" fill="{LIME}"/>' + t(118, 176, NAME[0], 72, 700, BG, 'middle'))
    x = 226
    hi = "Hi, I'm"
    b.append(t(x, 122, hi, 62, 700, TEXT, extra=' letter-spacing="-1.5"'))
    nx = x + tw(hi, 62, 700) - 1.5 * len(hi) + 22
    nw = tw(NAME, 62, 700) - 1.5 * len(NAME) + 30
    b.append(f'<rect x="{nx:.1f}" y="62" width="{nw:.1f}" height="78" rx="14" fill="{LIME}" class="up"/>')
    b.append(t(nx + 15, 122, NAME, 62, 700, BG, extra=' letter-spacing="-1.5"'))
    b.append(t(x + 2, 176, 'Full-stack developer in Colombo, Sri Lanka. I build Andromon,', 21, 400, MUTED))
    b.append(t(x + 2, 205, 'a free Android phone manager for Windows, macOS and Linux.', 21, 400, MUTED))
    cx = x + 2
    chips = ['full-stack developer', 'open source', 'Android · desktop · web']
    if d['user'].get('hireable'):
        chips.append('open to work')
    for i, c in enumerate(chips):
        s, w = chip(cx, 230, c, 14, stroke=LIME if i == 0 else LINE)
        b.append(f'<g class="up" style="animation-delay:{.3 + i * .08:.2f}s">{s}</g>')
        cx += w + 10
    save('hero', W, H, ''.join(b), f"Hi, I'm {NAME}. Full-stack developer in Colombo, Sri Lanka. I build Andromon, a free Android phone manager for Windows, macOS and Linux.")


def button(name, label, primary=False):
    size = 19
    w = round(tw(label, size, 600) + 78)
    fill, stroke, color = (LIME, LIME, BG) if primary else (BG, LINE, TEXT)
    b = (f'<rect x="1" y="1" width="{w - 2}" height="62" rx="31" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
         + t(28, 39, label, size, 600, color)
         + f'<path d="M{w - 40} 32h14m-6-6l6 6-6 6" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    save('btn-' + name, w, 64, b, label, frame=False)


def stats(d):
    W, H = 1200, 214
    year = sum(c for c, _ in d['days'].values())
    stars = sum(r.get('stargazers_count', 0) for r in d['repos'])
    tiles = [(num(year), 'contributions, last year'), (num(d['user'].get('public_repos', len(d['repos']))), 'public repositories'),
             (num(stars), 'stars earned'), (num(d['user'].get('followers', 0)), 'followers'),
             (d['downloads'] or '–', 'Andromon downloads')]
    b = [mono(40, 46, 'MY GITHUB NUMBERS', 13, LIME, ' letter-spacing="1.5"')]
    gap, x0 = 16, 40
    tw_ = (W - 2 * x0 - gap * (len(tiles) - 1)) / len(tiles)
    for i, (n, label) in enumerate(tiles):
        x = x0 + i * (tw_ + gap)
        b.append(f'<g class="up" style="animation-delay:{i * .08:.2f}s"><rect x="{x:.1f}" y="66" width="{tw_:.1f}" height="112" rx="16" fill="{TILE}" stroke="{LINE}"/>'
                 + t(x + 20, 122, n, 40, 700, LIME if i in (0, 4) else TEXT) + t(x + 20, 154, label, 14, 400, MUTED) + '</g>')
    save('stats', W, H, ''.join(b), 'My GitHub numbers: ' + ', '.join(f'{n} {l}' for n, l in tiles))


def andromon(d):
    W, H = 1200, 270
    v = d['latest'].get('version', '')
    b = [mono(44, 52, 'NOW BUILDING', 13, LIME, ' letter-spacing="1.5"'),
         t(42, 116, 'Andromon', 56, 700, TEXT, extra=' letter-spacing="-1.2"'),
         t(44, 156, 'Your Android phone, on your computer: mirror the screen, text, move files,', 20, 400, MUTED),
         t(44, 184, 'back up and debloat. USB or Wi‑Fi, no root, no account.', 20, 400, MUTED)]
    cx = 44
    for i, c in enumerate([f'v{v}' if v else 'latest', 'Windows · macOS · Linux', 'free · GPL-3.0'] + ([f'{d["downloads"]} downloads'] if d['downloads'] else [])):
        s, w = chip(cx, 208, c, 14, stroke=LIME if i == 0 else LINE)
        b.append(s)
        cx += w + 10
    label = 'Download'
    bw = tw(label, 20, 600) + 84
    bx = W - 48 - bw
    b.append(f'<rect x="{bx:.1f}" y="103" width="{bw:.1f}" height="64" rx="32" fill="{LIME}"/>' + t(bx + 30, 142, label, 20, 600, BG)
             + f'<path d="M{W - 48 - 44:.1f} 135h14m-6-6l6 6-6 6" fill="none" stroke="{BG}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    save('andromon', W, H, ''.join(b), f'Now building: Andromon {v}, a free Android phone manager for Windows, macOS and Linux. Download.')


def heatmap(d):
    W, H, weeks = 1200, 310, 26
    today = max(d['days']) if d['days'] else datetime.date.today().isoformat()
    end = datetime.date.fromisoformat(today)
    start = end - datetime.timedelta(days=(end.weekday() + 1) % 7 + 7 * (weeks - 1))  # a Sunday
    x0, y0, pw, ph = 92, 96, 41, 27
    total, b, last_month = 0, [], None
    for i in range(weeks * 7):
        day = start + datetime.timedelta(days=i)
        if day > end:
            break
        col, row = divmod(i, 7)
        count, level = d['days'].get(day.isoformat(), (0, 0))
        total += count
        b.append(f'<rect x="{x0 + col * pw}" y="{y0 + row * ph}" width="{pw - 5}" height="{ph - 5}" rx="5" fill="{LEVELS[level]}"/>')
        if row == 0 and day.month != last_month and col < weeks - 1:
            b.append(mono(x0 + col * pw, y0 - 12, day.strftime('%b'), 12))
            last_month = day.month
    for row, label in ((1, 'Mon'), (3, 'Wed'), (5, 'Fri')):
        b.append(mono(44, y0 + row * ph + 15, label, 12))
    b.insert(0, mono(44, 48, 'CONTRIBUTIONS PER DAY · LAST 6 MONTHS', 13, LIME, ' letter-spacing="1.5"'))
    b.append(t(W - 44, 50, f'{num(total)} contributions', 16, 600, TEXT, 'end'))
    lx, ly = W - 44 - 40 - 5 * 26, y0 + 7 * ph + 14
    b.append(mono(lx - 12, ly + 11, 'less', 12, MUTED, ' text-anchor="end"')
             + ''.join(f'<rect x="{lx + i * 26}" y="{ly}" width="20" height="14" rx="4" fill="{c}"/>' for i, c in enumerate(LEVELS))
             + mono(W - 44, ly + 11, 'more', 12, MUTED, ' text-anchor="end"'))
    save('heatmap', W, ly + 40, ''.join(b), f'Contributions per day, last 6 months: {total}')


def months(d):
    W, H = 1200, 300
    end = datetime.date.fromisoformat(max(d['days'])) if d['days'] else datetime.date.today()
    keys = []
    y, m = end.year, end.month
    for _ in range(12):
        keys.insert(0, (y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    sums = {k: 0 for k in keys}
    for date, (count, _) in d['days'].items():
        k = (int(date[:4]), int(date[5:7]))
        if k in sums:
            sums[k] += count
    top = max(sums.values()) or 1
    b = [mono(44, 48, 'CONTRIBUTIONS PER MONTH · LAST 12 MONTHS', 13, LIME, ' letter-spacing="1.5"')]
    x0, pw, base, maxh = 44, (W - 88) / 12, 244, 140
    for i, k in enumerate(keys):
        h = max(4, sums[k] / top * maxh)
        x = x0 + i * pw
        best = sums[k] == top
        b.append(f'<g class="up" style="animation-delay:{i * .04:.2f}s"><rect x="{x + 8:.1f}" y="{base - h:.1f}" width="{pw - 16:.1f}" height="{h:.1f}" rx="8" fill="{LIME if best else LEVELS[2]}"/>'
                 + t(x + pw / 2, base - h - 10, num(sums[k]), 15, 600, LIME2 if best else TEXT, 'middle') + '</g>')
        b.append(mono(x + pw / 2, base + 24, datetime.date(k[0], k[1], 1).strftime('%b'), 12, MUTED, ' text-anchor="middle"'))
    save('months', W, H, ''.join(b), 'Contributions per month, last 12 months: ' + ', '.join(f'{datetime.date(k[0], k[1], 1):%b} {v}' for k, v in sums.items()))


def terminal(d):
    W = 1200
    v = d['latest'].get('version', '')
    langs = {}
    for r in d['repos']:
        if r.get('language'):
            langs[r['language']] = langs.get(r['language'], 0) + 1
    top = [l for l, _ in sorted(langs.items(), key=lambda kv: -kv[1]) if l not in ('HTML', 'CSS', 'SCSS')][:6]
    lines = [('$', 'whoami'), ('', f'{NAME.lower()} · full-stack developer · Colombo, Sri Lanka'),
             ('$', 'cat now.txt'),
             ('building', f'Andromon{" " + v if v else ""}, a phone manager for Android'),
             ('exploring', 'AI, local LLMs and MCP · maps and geospatial tech'),
             ('writing', ' · '.join(top) if top else 'code'),
             ('$', 'cat motto.txt'), ('', 'Zero chill. Infinite commits. Still shipping.')]
    H = 86 + len(lines) * 30 + 34
    b = [f'<rect x="1" y="1" width="{W - 2}" height="46" rx="21" fill="{TILE}"/><rect x="1" y="26" width="{W - 2}" height="21" fill="{TILE}"/><path d="M0 47.5H{W}" stroke="{LINE}"/>',
         ''.join(f'<circle cx="{30 + i * 22}" cy="24" r="6.5" fill="{c}"/>' for i, c in enumerate(('#ff5f57', '#febc2e', LIME))),
         mono(W / 2, 29, f'{USER.lower()} — zsh', 13, MUTED, ' text-anchor="middle"')]
    y = 86
    for key, text in lines:
        if key == '$':
            b.append(mono(40, y, '$', 16, LIME) + mono(62, y, text, 16, TEXT))
        elif key:
            b.append(mono(40, y, key, 16, LIME2) + mono(160, y, text, 16, MUTED))
        else:
            b.append(mono(40, y, text, 16, MUTED))
        y += 30
    b.append(mono(40, y, '$', 16, LIME) + f'<rect x="62" y="{y - 14}" width="9" height="18" fill="{LIME}" class="bl"/>')
    save('terminal', W, H, ''.join(b), 'whoami: ' + '. '.join(f'{k} {v}'.strip() for k, v in lines if k != '$'))


def repo_cards(d):
    top = sorted(d['repos'], key=lambda r: -r.get('stargazers_count', 0))[:4]
    for i, r in enumerate(top):
        W, H = 590, 170
        b = [t(28, 52, fit(r['name'].replace('-', ' ').replace('_', ' '), 22, W - 150, 600), 22, 600, TEXT),
             t(W - 28, 52, f'★ {num(r.get("stargazers_count", 0))}', 20, 600, LIME, 'end')]
        desc = r.get('description') or 'No description yet.'
        desc = ' '.join(''.join(c for c in desc if ord(c) in CMAP[400]).split())  # drop emoji the font can't draw
        words, line, rows = desc.split(), '', []
        for w in words:
            if tw((line + ' ' + w).strip(), 15) > W - 56:
                rows.append(line)
                line = w
            else:
                line = (line + ' ' + w).strip()
        rows.append(line)
        if len(rows) > 2:
            rows = [rows[0], fit(rows[1] + ' ' + ' '.join(rows[2:]), 15, W - 56)]
        for j, row in enumerate(rows):
            b.append(t(28, 84 + j * 23, row, 15, 400, MUTED))
        s, w = chip(28, 122, r.get('language') or 'Code', 13, h=28)
        b.append(s)
        if r.get('forks_count'):
            b.append(mono(28 + w + 14, 141, f'{r["forks_count"]} forks', 12))
        save(f'repo-{i + 1}', W, H, ''.join(b), f'{r["name"]}: {desc} {r.get("stargazers_count", 0)} stars', rx=18)
    return top


def readme(top):
    """Keeps the repository links in README.md in step with the four cards."""
    path = os.path.join(HERE, 'README.md')
    if not os.path.exists(path):
        return
    s = open(path).read()
    rows = ''.join(f'  <a href="{r["html_url"]}"><img src="img/repo-{i + 1}.svg" width="49%" alt="{html.escape(r["name"])}, {r.get("stargazers_count", 0)} stars"></a>\n'
                   + ('' if i % 2 == 0 else '') for i, r in enumerate(top))
    new = re.sub(r'(<!-- repos:start -->\n).*?(<!-- repos:end -->)', lambda m: m.group(1) + '<p>\n' + rows + '</p>\n' + m.group(2), s, flags=re.S)
    if new != s:
        open(path, 'w').write(new)


if __name__ == '__main__':
    data = load()
    hero(data)
    button('andromon', 'Andromon', primary=True)
    button('download', 'Download')
    button('portfolio', 'Portfolio')
    button('producthunt', 'Product Hunt')
    stats(data)
    andromon(data)
    heatmap(data)
    months(data)
    terminal(data)
    readme(repo_cards(data))
