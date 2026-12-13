#!/usr/bin/env python3
"""Exercise the adopted notebook publishing contracts in a disposable copy."""
import re
import hashlib
from pathlib import Path
import tempfile, shutil, json, subprocess, sys
SOURCE = Path(__file__).resolve().parent
def run(folder, *args):
    result = subprocess.run([sys.executable, *args], cwd=folder, capture_output=True, text=True)
    return result
with tempfile.TemporaryDirectory(prefix='blackjack-site-check-') as tmp:
    root = Path(tmp) / 'site'
    shutil.copytree(SOURCE, root, ignore=shutil.ignore_patterns('dist', '__pycache__'))
    # Private working notes are excluded even if accidentally restored to the asset tree.
    (root/'assets/thermal-twin/original-model-readme.md').write_text('Private model-development notes.')
    postfile = root / 'content/posts.json'
    posts = [p for p in json.loads(postfile.read_text()) if p.get('chapter') != 'birth-2026-12']
    # Exercise all historical publishing contracts without the new chapter fixture.
    # The legacy fixture excludes the new chapter and its dated update links.
    timeline_body=root/'content/posts/04-the-weekly-build.html'
    timeline_body.write_text(re.sub(r'<aside\b[^>]*data-birth-update[^>]*>.*?</aside>', '', timeline_body.read_text(), flags=re.S))
    # Test draft exclusion independently of the actual publication state.
    for post in posts:
        if post.get('chapter') == 'bench-2026-11': post['draft'] = True
    posts[0]['demo'] = True
    postfile.write_text(json.dumps(posts))
    result = run(root, 'build.py', '--production')
    assert result.returncode != 0 and 'Replace demo' in result.stderr
    posts[0]['demo'] = False
    draft = dict(posts[0], slug='unpublished-fixture', draft=True)
    posts.append(draft)
    postfile.write_text(json.dumps(posts))
    cfgfile = root / 'site.json'
    cfg = json.loads(cfgfile.read_text())
    cfg.update(theme='field-light', url='https://example.org/projects/blackjack')
    cfgfile.write_text(json.dumps(cfg))
    result = run(root, 'build.py', '--production')
    assert result.returncode == 0, result.stderr
    result = run(root, 'check.py')
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (root / 'dist/styleguide.html').exists()
    assert not (root / 'dist/blog/unpublished-fixture').exists()
    assert not (root / 'dist/assets/thermal-twin/original-model-readme.md').exists()
    home = (root / 'dist/index.html').read_text()
    assert 'data-theme="field-light"' in home
    assert 'LOCAL REVIEW' not in home
    article = (root / 'dist/blog/01-a-bigger-question/index.html').read_text()
    assert 'https://example.org/projects/blackjack/blog/01-a-bigger-question/' in article
    assert '../../assets/style.css' in article
    assert '../../assets/video/blackjack-launch-v6.mp4' in article
    assert '../../assets/video/blackjack-launch-v6-portrait.mp4' in article
    assert '../../assets/images/blackjack-launch-v6-portrait-poster.jpg' in article
    assert 'unpublished-fixture' not in (root / 'dist/feed.xml').read_text()
    # Journal milestones must not silently backdate actual publication metadata.
    assert '<time datetime="2026-11-13">13 November 2026</time>' in article
    assert '"datePublished": "2026-11-15"' in article
    assert 'Published 15 November 2026' in article
    assert '13 Nov 2026' in home and '14 Nov 2026' in home and '15 Nov 2026' in home
    assert 'Arduino VENTUNO Q robot, Qualcomm &amp; Waveshare</title>' in home
    home_notes=home[home.index('id="latest"'):]
    assert home_notes.index('blog/03-the-decisions-under-the-skin/') < home_notes.index('blog/02-inside-blackjack/') < home_notes.index('blog/01-a-bigger-question/')
    assert 'id="software-route"' in home and 'Qualcomm AI Hub' in home
    assert home.count('class="architecture-step"')==4
    assert 'Diagram revision 02' in home and 'Evidence feeds the next decision.' in home
    stack_article=(root / 'dist/blog/02-inside-blackjack/index.html').read_text()
    assert 'id="software-stack"' in stack_article and 'IQ-9075 EVK' in stack_article
    assert 'YOLOX-Small' in stack_article and 'QIR SDK 2.6.1' in stack_article
    assert 'id="essential-bom"' in home
    # Preserve the project homepage: the notebook archive is a separate destination.
    home_sections=['hero hero--video','id="software-route"','class="section launch-feature"','id="essential-bom"','class="season-strip"','id="about"','id="latest"','class="section detail-finale"']
    assert all(marker in home for marker in home_sections)
    assert [home.index(marker) for marker in home_sections]==sorted(home.index(marker) for marker in home_sections)
    assert 'Qualcomm Dragonwing IQ8 (QCS8275) + STM32H5F5' in home
    from html.parser import HTMLParser
    class StructuredData(HTMLParser):
        def __init__(self):super().__init__();self.active=False;self.chunks=[]
        def handle_starttag(self,tag,attrs):self.active = tag=='script' and dict(attrs).get('type')=='application/ld+json'
        def handle_endtag(self,tag):
            if tag=='script':self.active=False
        def handle_data(self,data):
            if self.active:self.chunks.append(data)
    parser=StructuredData();parser.feed(article);data=json.loads(''.join(parser.chunks))
    assert data['author']['name']=='Alessandro Pistella'
    assert data['about'][0]['name']=='Arduino VENTUNO Q'
    assert data['mainEntityOfPage']['breadcrumb']['itemListElement'][0]['item']=='https://example.org/projects/blackjack/'
    assert data['datePublished']=='2026-11-15'
    assert data['mainEntityOfPage']['@id']!=data['@id']
    assert data['mainEntityOfPage']['url']==data['url']

    assert '<pubDate>Sun, 15 Nov 2026' in (root / 'dist/feed.xml').read_text()

    # Review is a separate noindex build: draft studies must never leak to production.
    assert not (root / 'dist/blog/05-ventuno-q-power').exists()
    result = run(root, 'build.py', '--review')
    assert result.returncode == 0, result.stderr
    review_note=(root / 'dist/blog/05-ventuno-q-power/index.html').read_text()
    assert 'noindex,nofollow' in review_note and 'data-bench="trace"' in review_note
    assert 'bench-lab.js' in review_note
    twin_note=(root / 'dist/blog/09-ventuno-q-thermal-twin/index.html').read_text()
    assert 'data-thermal-twin' in twin_note and 'thermal-twin/viewer.js' in twin_note
    assert 'Study index' in twin_note and '5 studies' in twin_note
    assert not (root/'dist/assets/thermal-twin/original-model-readme.md').exists()
    assert 'original-model-readme.md' not in twin_note and 'initial fitting approach' not in twin_note
    assert '{{bench-navigation}}' not in twin_note and '{{thermal-twin}}' not in twin_note
    review_home=(root/'dist/index.html').read_text()
    expected_css_version=hashlib.sha256((root/'assets/style.css').read_bytes()).hexdigest()[:12]
    assert f'assets/style.css?v={expected_css_version}' in review_home
    assert 'assets/thermal-twin/preview.png' in review_home and 'data-bench-home="chapter"' in review_home
    review_sections=[marker.replace('class="section launch-feature"','class="section launch-feature bench-home-feature"') for marker in home_sections]
    assert all(marker in review_home for marker in review_sections)
    assert review_home.index('id="software-route"') < review_home.index('data-bench-home="chapter"') < review_home.index('id="essential-bom"')
    assert 'Before the first wheel turns.' not in review_home
    first_notes=re.findall(r'<h3><a href="blog/([^/]+)/index.html">',review_home)
    assert first_notes[:3]==['08-ventuno-q-service-stops','09-ventuno-q-thermal-twin','07-blackjack-battery'],first_notes
    assert set(first_notes)=={p['slug'] for p in posts if p['slug']!='04-the-weekly-build'}
    assert '<a href="blog/08-ventuno-q-service-stops/index.html">Latest work</a>' in review_home
    assert '<a class="button" href="blog/08-ventuno-q-service-stops/index.html">Explore the latest work' in review_home
    assert 'class="progress-route"' in review_home and 'class="progress-node"' in review_home
    timeline=(root/'dist/blog/04-the-weekly-build/index.html').read_text()
    assert '02 / 16–22 November / DONE' in timeline
    assert 'https://www.linkedin.com/feed/update/urn:li:activity:7529983462062047232/' in timeline
    # Article IDs and timeline episodes are separate: verify the scope agreed with the owner.
    episode_owners={'05-ventuno-q-power':5,'06-ventuno-q-thermal':8,'07-blackjack-battery':5,'08-ventuno-q-service-stops':5,'09-ventuno-q-thermal-twin':8}
    for slug,owner in episode_owners.items():
        meta=next(p for p in posts if p['slug']==slug)
        assert meta['episode']==owner and 'episode-03' not in meta['tags']
        note=(root/f'dist/blog/{slug}/index.html').read_text()
        assert f'<p class="bench-tag">Episode {owner:02d} /' in note
        assert '<details open><summary>Study index' in note
        assert 'class="bench-scope"' not in note
        assert 'class="article-timeline"' in note or 'caption article-timeline' in note
        assert 'BENCH DOSSIER / EPISODES 05 + 08' in note
        assert 'Episode 03 /' not in note and '{{episode-context}}' not in note
        assert ('Preparatory evidence' in note) if owner==8 else ('Work brought forward' in note)
    ep03=re.search(r'<section class="episode" id="episode-03">(.*?)</section>',timeline,re.S).group(1)
    assert 'thermal' not in ep03.lower() and 'Fusion' in ep03
    ep05=re.search(r'<section class="episode" id="episode-05">(.*?)</section>',timeline,re.S).group(1)
    for study in episode_owners:
        assert f'../{study}/index.html' in ep05
    # Historical future tense remains valid; later outcomes are separate dated updates.
    for slug in ['01-a-bigger-question','02-inside-blackjack','03-the-decisions-under-the-skin']:
        original=(root/f'dist/blog/{slug}/index.html').read_text()
        assert 'Design-stage record / first published 15 November 2026.' in original
    design01=(root/'dist/blog/01-a-bigger-question/index.html').read_text()
    assert 'My first run will record' in design01
    assert 'The cells themselves have not been selected.' in stack_article and 'Vap Procell' in stack_article
    ep08=re.search(r'<section class="episode" id="episode-08">(.*?)</section>',timeline,re.S).group(1)
    assert 'Preparatory work' in ep08 and 'They do not validate the enclosure' in ep08
    assert 'Bench studies / episodes 05 + 08 / work brought forward' in review_home
    for slug in ['01-a-bigger-question','02-inside-blackjack']:
        original=(root/f'dist/blog/{slug}/index.html').read_text()
        assert 'episode 03 bench' not in original and '#episode-03">episode 03' not in original
    assert re.findall(r'<section class="episode".*?<h3>(.*?)</h3>',timeline,re.S)==['A small network. A bigger question.', 'From a model to an order.', 'Will the drawing fit the part?', 'A flat sheet becomes Blackjack.', 'The first power-on.', 'Blackjack moves.', 'A rover’s view of the room.', 'What the finished shell changes.', 'The room becomes a map.', 'Give it a destination.', 'Inference leaves the desk.', 'Can a network take the wheel?', 'Outside, with a better position.', 'What can it do with what it sees?']
    # A visible chapter entry must not expose a withheld sibling through the shared index.
    fixture_body=root/'content/posts/chapter-fixture.html'
    fixture_body.write_text('{{bench-navigation}}<h2 id="method">Method</h2><p>Publishing contract fixture.</p>')
    visible=dict(posts[0],slug='visible-chapter-fixture',body='chapter-fixture.html',chapter='fixture-chapter',chapter_label='Visible study',chapter_order=0,draft=False)
    withheld=dict(visible,slug='withheld-chapter-fixture',chapter_label='Withheld study',chapter_order=1,draft=True)
    posts.extend([visible,withheld]);postfile.write_text(json.dumps(posts))
    result=run(root,'build.py','--production')
    assert result.returncode==0,result.stderr
    visible_html=(root/'dist/blog/visible-chapter-fixture/index.html').read_text()
    assert '1 study' in visible_html and 'withheld-chapter-fixture' not in visible_html
    assert not (root/'dist/blog/09-ventuno-q-thermal-twin').exists()
    result=run(root,'build.py','--review')
    assert result.returncode==0,result.stderr
    result=run(root,'check.py')
    assert result.returncode == 0, result.stdout+result.stderr
    result=run(root,'build.py','--review','--production')
    assert result.returncode != 0 and 'cannot be published' in result.stderr

    # Publishing the bench dossier promotes its feature in the original home slot.
    for post in posts:
        if post.get('chapter') == 'bench-2026-11': post['draft'] = False
    postfile.write_text(json.dumps(posts))
    result=run(root,'build.py','--production')
    assert result.returncode==0,result.stderr
    released_home=(root/'dist/index.html').read_text()
    assert released_home.count('class="section launch-feature')==1
    assert 'id="launch-title"' in released_home and 'id="published-launch-title"' not in released_home
    assert 'LOCAL REVIEW' not in released_home and 'noindex,nofollow' not in released_home
    assert 'blog/08-ventuno-q-service-stops/index.html' in released_home
    for post in posts:
        if post.get('chapter')=='bench-2026-11':
            released=(root/f'dist/blog/{post["slug"]}/index.html').read_text()
            assert 'Local review draft' not in released and 'Not yet published' not in released
    posts[0]['work_date'] = '2026-11-16'
    postfile.write_text(json.dumps(posts))
    result = run(root, 'build.py', '--production')
    assert result.returncode != 0 and 'work_date follows publication' in result.stderr
    posts[0]['work_date'] = '2026-11-13'
    posts.append(posts[0].copy())
    postfile.write_text(json.dumps(posts))
    result = run(root, 'build.py')
    assert result.returncode != 0 and 'duplicate slug' in result.stderr
print('PASS / demo gate, draft exclusion, production banner removal, article output, theme, nested canonical, relative media, RSS, duplicate slug rejection')
