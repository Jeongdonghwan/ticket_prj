"""블로그 서브도메인(blog.맥스페이.com) 정적 생성기 — content/webblog/*.md → out_blog/

  python -I scripts/build_webblog.py            (scripts/deploy_blog.sh 가 부른다)
  env: BUILD_DATE=2026-12-10 (기본 오늘 KST) · BLOG_URL · MAIN_URL(기본 config.SITE_URL) · OUT(기본 out_blog)

- 글 = content/webblog/*.md, '_' 로 시작하는 파일은 빼고 date ≤ 오늘(KST)인 것만. 형식은 content/webblog/_example.md.
- 본 사이트의 Jinja 템플릿(_seo_base.html → templates/webblog/*)과 mdlite 를 Flask app 으로 그대로 렌더.
- 만드는 것: / (블로그 홈, data-webblog-home) · /blog/ · /blog/<slug>/ · /about/ · 404.html · sitemap.xml · robots.txt
  · rss.xml(최신 50편 본문 전체) · llms.txt · og/blog-*.jpg(1200x630) · static/img(로고·파비콘·히어로·글 사진)
- 본문 안 링크: /blog/·/about/·/static/·/og/ 는 블로그 안, 그 밖의 / 경로는 본 도메인 절대 주소로 바꾼다.
인자 없이 `python -I scripts/build_webblog.py --test` 면 자체 점검만.
"""
import datetime, html, json, os, re, shutil, sys
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

HOME_TITLE = '서울·대구·대전·부산·광주 신세계상품권·상품권매입·롯데상품권 | 맥스페이'
HOME_DESC = '서울·대구·대전·부산·광주·인천·수원·울산·청주 신세계상품권·상품권매입·롯데상품권·문화상품권 현금화·백화점상품권·상품권현금화. 맥스페이'
LIST_TITLE = '인천·수원·울산·청주·명동 상품권매입·신세계상품권·롯데상품권 | 맥스페이'
LIST_DESC = '인천·수원·울산·청주·명동·잠실·강남·서면·센텀 상품권매입·신세계상품권·롯데상품권·백화점상품권·문화상품권 현금화 전체 글. 맥스페이'
ABOUT_TITLE = '맥스페이 상품권매입 신세계상품권 롯데상품권 백화점상품권 매입 업체 정보'
ABOUT_DESC = '맥스페이는 신세계상품권·롯데상품권·백화점상품권 매입을 비대면으로 상담합니다. 연중무휴 09:00~24:00, 판매자 본인 명의 계좌로만 입금.'
INSIDE = ('blog/', 'about/', 'static/', 'og/', 'rss.xml')
STATIC_KEEP = ('favicon-32.png', 'apple-touch-icon.png', 'logo-m.png', 'hero-maxpay.jpg')
FONTS = ('C:/Windows/Fonts/malgunbd.ttf', '/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf', '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')


def today_kst():
    return os.environ.get('BUILD_DATE') or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()


def parse(text):
    """--- 프런트매터 --- + 본문 → (dict, body). 값의 앞뒤 따옴표는 뗀다."""
    m = re.match(r'(?s)\A---\s*\n(.*?)\n---\s*\n(.*)\Z', text.replace('\r\n', '\n'))
    if not m: return None, text
    meta = {}
    for line in m.group(1).split('\n'):
        k = re.match(r'^([A-Za-z_]+):\s*(.*)$', line)
        if k: meta[k.group(1)] = k.group(2).strip().strip('"\'')
    return meta, m.group(2)


def relink(h, main, blog):
    """본문 html 의 링크 정리: 블로그 밖 / 경로 → 본 도메인, 본·블로그 도메인 링크엔 nofollow·새 창을 붙이지 않는다."""
    h = re.sub(r'href="/(?!/)([^"]*)"', lambda m: m.group(0) if m.group(1).startswith(INSIDE) else f'href="{main}/{m.group(1)}"', h)
    own = re.escape(main) + '|' + re.escape(blog)
    return re.sub(rf'(href="(?:{own})[^"]*") rel="noopener nofollow" target="_blank"', r'\1', h)


def load_posts(today):
    posts, errs = [], []
    for f in sorted((ROOT / 'content' / 'webblog').glob('*.md')):
        if f.name.startswith('_'): continue
        meta, body = parse(f.read_text(encoding='utf-8'))
        miss = [k for k in ('slug', 'title', 'description', 'date') if not (meta or {}).get(k)]
        if miss: errs.append(f'{f.name}: 프런트매터 없음 {miss}'); continue
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', meta['date']): errs.append(f'{f.name}: date 형식'); continue
        if meta['date'] > today: continue
        meta['updated'] = meta.get('updated') or meta['date']
        meta['body'] = body
        posts.append(meta)
    slugs = [p['slug'] for p in posts]
    errs += [f'slug 겹침: {s}' for s in set(slugs) if slugs.count(s) > 1]
    if errs: sys.exit('build_webblog: ' + ' / '.join(errs))
    return sorted(posts, key=lambda p: (p['date'], p['slug']), reverse=True)


def og_card(path, title, sub):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1200, 630
    font = next((f for f in FONTS if os.path.exists(f)), None)
    if not font: sys.exit('build_webblog: 한글 글꼴이 없음(맑은 고딕·나눔고딕) — og 이미지를 만들 수 없음')
    im = Image.new('RGB', (W, H), (10, 36, 99))
    d = ImageDraw.Draw(im)
    for i in range(H):   # 남색 → 파랑 대각 띠
        d.line([(0, i), (W, i)], fill=(10 + i // 30, 36 + i // 12, 99 + i // 5))
    d.rectangle([0, H - 14, W, H], fill=(47, 123, 255))
    size = 56
    while True:   # 네이버는 가운데 정사각형으로 잘라 보이므로 글자는 가운데 600px 안
        f = ImageFont.truetype(font, size); lines, cur = [], ''
        for w in title.split(' '):
            t = (cur + ' ' + w).strip()
            if d.textlength(t, font=f) <= 600 or not cur: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
        if len(lines) <= 5 or size <= 36: break
        size -= 4
    lh = int(size * 1.32); y = (H - lh * len(lines)) // 2 - 10
    d.text((300, y - 56), sub, font=ImageFont.truetype(font, 24), fill=(143, 182, 255))
    for i, ln in enumerate(lines): d.text((300, y + i * lh), ln, font=f, fill=(255, 255, 255))
    d.text((300, y + len(lines) * lh + 22), '맥스페이 · 상품권 매입 상담', font=ImageFont.truetype(font, 26), fill=(201, 213, 238))
    im.save(path, 'JPEG', quality=82, optimize=True)


def build():
    sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')
    import config, mdlite
    from flask import render_template
    from markupsafe import Markup
    from app import app

    main = os.environ.get('MAIN_URL', config.SITE_URL).rstrip('/')
    blog = os.environ.get('BLOG_URL', 'https://blog.xn--b02b03nv4dg7o.com').rstrip('/')
    out = ROOT / os.environ.get('OUT', 'out_blog')
    today = today_kst()
    posts = load_posts(today)
    phone = '' if config.PHONE_NUMBER.startswith('0000') else config.PHONE_NUMBER
    url = lambda p: blog + quote(p, safe='/')
    logo = blog + '/static/img/apple-touch-icon.png'
    org = {'@type': 'Organization', 'name': '맥스페이', 'url': main + '/', 'logo': {'@type': 'ImageObject', 'url': logo}}
    crumbs_ld = lambda cs: [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': url(u)} for i, (n, u) in enumerate(cs)]
    item_list = lambda ps: {'@context': 'https://schema.org', '@type': 'ItemList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'url': url(f"/blog/{p['slug']}/"), 'name': p['title'], 'image': url(f"/og/blog-{p['slug']}.jpg")}
        for i, p in enumerate(ps)]}

    if out.exists(): shutil.rmtree(out)
    (out / 'og').mkdir(parents=True)
    (out / 'static' / 'img').mkdir(parents=True)
    for n in STATIC_KEEP: shutil.copy2(ROOT / 'static' / 'img' / n, out / 'static' / 'img' / n)

    def write(path, text):
        p = out / path.strip('/') / 'index.html' if not path.endswith(('.html', '.xml', '.txt')) else out / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8', newline='\n')

    def page(tpl, path, title, desc, crumbs, jsonld, og, og_alt, **kw):
        cs = [('홈', '/')] + crumbs
        return render_template(tpl, page_title=title, page_desc=desc, canonical=url(path), og_image=url(og), og_image_alt=og_alt,
                               crumbs=cs if crumbs else None, crumb_ld=crumbs_ld,
                               jsonld=[{'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': crumbs_ld(cs)}] * (not crumbs) + jsonld,
                               MAIN=main, BLOG=blog, PHONE=phone, MAIN_LABEL='맥스페이.com', **kw)

    imgs = set()
    with app.test_request_context(base_url=blog):
        og_card(out / 'og' / 'blog-home.jpg', '맥스페이 블로그, 상품권 팔기 전에 읽는 글', 'MAXPAY · BLOG')
        og_card(out / 'og' / 'blog.jpg', '상품권 매입 전체 글', 'MAXPAY · BLOG')
        site_ld = {'@context': 'https://schema.org', '@type': 'WebSite', 'name': '맥스페이 블로그', 'url': blog + '/', 'publisher': org}
        write('/', page('webblog/home.html', '/', HOME_TITLE, HOME_DESC, [], [site_ld, item_list(posts[:20])], '/og/blog-home.jpg',
                        '맥스페이 블로그 상품권 매입 글', posts=posts[:20], section='home'))
        write('/blog/', page('webblog/list.html', '/blog/', LIST_TITLE, LIST_DESC, [('전체 글', '/blog/')], [item_list(posts)],
                             '/og/blog.jpg', '맥스페이 상품권 매입 전체 글', posts=posts, section='blog'))
        write('/about/', page('webblog/about.html', '/about/', ABOUT_TITLE, ABOUT_DESC, [('맥스페이 소개', '/about/')],
                              [dict(org, **{'@context': 'https://schema.org'})], '/og/blog-home.jpg', '맥스페이 상품권 매입 업체 소개', section='about'))
        write('404.html', page('webblog/404.html', '/404.html', '찾는 글이 없습니다 | 맥스페이', '주소가 바뀌었거나 아직 공개되지 않은 글입니다.', [], [],
                               '/og/blog.jpg', '맥스페이 블로그', section='').replace('<head>', '<head>\n<meta name="robots" content="noindex">', 1))
        live = {p['slug'] for p in posts}
        for p in posts:
            path, og = f"/blog/{p['slug']}/", f"/og/blog-{p['slug']}.jpg"
            og_card(out / og.strip('/'), p['title'], (p.get('region') or 'MAXPAY') + ' · 상품권 매입')
            alt = p.get('keyword') or p['title']   # 사진 alt 기본값 = 지역 + 검색어
            if p.get('region') and p['region'] not in alt: alt = f"{p['region']} {alt}"
            body = relink(mdlite.render(p['body'], alt=alt), main, blog)
            # 아직 공개 안 된 글(날짜가 뒤)로 가는 링크는 글자만 남긴다 — 그 글이 열리는 날 다시 빌드하면 링크가 된다
            body = re.sub(r'<a\s[^>]*href="(?:' + re.escape(blog) + r')?/blog/([^"/?#]+)/?"[^>]*>(.*?)</a>',
                          lambda m: m.group(0) if unquote(m.group(1)) in live else m.group(2), body, flags=re.S)
            imgs |= set(re.findall(r'src="/(static/[^"]+)"', body))
            p['html'] = body
            ld = {'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': p['title'][:110], 'description': p['description'],
                  'image': [url(og)], 'datePublished': p['date'] + 'T09:00:00+09:00', 'dateModified': p['updated'] + 'T09:00:00+09:00',
                  'author': org, 'publisher': org, 'mainEntityOfPage': url(path), 'inLanguage': 'ko-KR'}
            if p.get('keyword'): ld['keywords'] = p['keyword']
            related = [x for x in posts if x is not p][:4]
            write(path, page('webblog/post.html', path, p['title'], p['description'], [('전체 글', '/blog/'), (p['title'], path)], [ld],
                             og, alt, post=p, body_html=Markup(body), related=related, section='blog', og_type='article'))
    for i in imgs:   # 글에 넣은 사진(/static/...)을 같이 옮긴다
        src = ROOT / i
        if not src.is_file(): sys.exit(f'build_webblog: 글 사진이 없음 {i}')
        (out / i).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, out / i)

    last = max([p['updated'] for p in posts], default=today)
    urls = [('/', last), ('/blog/', last), ('/about/', '')] + [(f"/blog/{p['slug']}/", p['updated']) for p in posts]
    write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + '\n'.join(f'<url><loc>{html.escape(url(u))}</loc>' + (f'<lastmod>{d}</lastmod>' if d else '') + '</url>' for u, d in urls) + '\n</urlset>\n')
    write('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {blog}/sitemap.xml\n')
    pub = lambda d: format_datetime(datetime.datetime.fromisoformat(d + 'T09:00:00+09:00'))
    items = ''.join(f"<item><title>{html.escape(p['title'])}</title><link>{html.escape(url('/blog/' + p['slug'] + '/'))}</link>"
                    f"<guid isPermaLink=\"true\">{html.escape(url('/blog/' + p['slug'] + '/'))}</guid><pubDate>{pub(p['date'])}</pubDate>"
                    f"<description><![CDATA[{p['html'].replace(']]>', ']]&gt;')}]]></description></item>\n" for p in posts[:50])
    write('rss.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
          f'<title>맥스페이 블로그</title><link>{blog}/</link><description>{html.escape(HOME_DESC)}</description><language>ko</language>\n{items}</channel></rss>\n')
    write('llms.txt', f'# 맥스페이 블로그 ({blog})\n\n> {HOME_DESC}\n\n본 사이트: {main}/\n업체 소개: {blog}/about/\n\n## 글\n'
          + ''.join(f"- [{p['title']}]({url('/blog/' + p['slug'] + '/')}): {p['description']}\n" for p in posts))
    print(f'build_webblog: {today} 기준 글 {len(posts)}편 → {out.name}/ (사이트맵 {len(urls)}개 주소, 본 도메인 {main})')


def demo():
    meta, body = parse('---\nslug: 대구-상품권-매입\ntitle: "대구 상품권 매입"\ndate: 2026-12-08\n---\n## 답\n본문\n')
    assert meta == {'slug': '대구-상품권-매입', 'title': '대구 상품권 매입', 'date': '2026-12-08'} and body.startswith('## 답'), meta
    h = relink('<a href="/blog/a/">글</a><a href="/privacy">개인</a><a href="https://m.kr/" rel="noopener nofollow" target="_blank">홈</a>'
               '<a href="https://x.kr/" rel="noopener nofollow" target="_blank">밖</a><img src="/static/img/a.jpg">', 'https://m.kr', 'https://b.m.kr')
    assert h == ('<a href="/blog/a/">글</a><a href="https://m.kr/privacy">개인</a><a href="https://m.kr/">홈</a>'
                 '<a href="https://x.kr/" rel="noopener nofollow" target="_blank">밖</a><img src="/static/img/a.jpg">'), h
    print('demo ok')


if __name__ == '__main__':
    demo() if '--test' in sys.argv else build()
