#!/usr/bin/env python3
"""Publishing contracts, checked in an isolated copy without changing the preview."""
from pathlib import Path
import tempfile, shutil, json, subprocess, sys, re
SOURCE=Path(__file__).resolve().parent

def run(root,*args):
 r=subprocess.run([sys.executable,*args],cwd=root,capture_output=True,text=True)
 assert r.returncode==0,r.stdout+r.stderr
 return r
with tempfile.TemporaryDirectory(prefix='blackjack-publishing-') as tmp:
 root=Path(tmp)/'site';shutil.copytree(SOURCE,root,ignore=shutil.ignore_patterns('dist','__pycache__'))
 posts=json.loads((root/'content/posts.json').read_text());new=[p for p in posts if p.get('chapter')=='birth-2026-12']
 assert len(new)==4 and all(not p['demo'] for p in new)
 for p in new:p['draft']=True
 (root/'content/posts.json').write_text(json.dumps(posts))
 # Production must remain coherent when the four new notes are withheld.
 run(root,'build.py','--production');run(root,'check.py')
 home=(root/'dist/index.html').read_text()
 assert 'LOCAL REVIEW' not in home and 'noindex,nofollow' not in home
 assert 'data-home-birth-highlight' not in home
 for p in new:
  assert not(root/f'dist/blog/{p["slug"]}').exists()
  assert p['slug'] not in (root/'dist/feed.xml').read_text()
  assert p['slug'] not in home
 # Drafts are visible only in an explicitly noindex review.
 run(root,'build.py','--review');run(root,'check.py')
 home=(root/'dist/index.html').read_text()
 assert 'noindex,nofollow' in home and 'data-home-birth-highlight' in home
 assert 'data-home-bench-highlight' not in home
 sections=['hero hero--video','id="software-route"','data-home-birth-highlight','id="essential-bom"','class="season-strip"','id="about"','id="latest"']
 assert all(s in home for s in sections)
 assert [home.index(s)for s in sections]==sorted(home.index(s)for s in sections)
 for p in new:
  note=(root/f'dist/blog/{p["slug"]}/index.html').read_text()
  assert 'birth/birth.js' in note and 'noindex,nofollow' in note
  assert note.count('<h1>')==1 and '"datePublished"' not in note
  assert 'episode-03 bench' not in note
  assert p['slug'] in home
 # Review controls and scripts must not be injected into historical studies.
 for p in posts:
  if p['slug'] in [n['slug']for n in new] or p['slug']=='04-the-weekly-build':continue
  note=(root/f'dist/blog/{p["slug"]}/index.html').read_text()
  assert 'birth/birth.js' not in note and 'birth/birth.css' not in note
  assert (root/'content/posts'/p['body']).read_bytes()==(SOURCE/'content/posts'/p['body']).read_bytes()
 # Nested project roots and private model-note exclusion remain publishing contracts.
 cfg=json.loads((root/'site.json').read_text());cfg['url']='https://example.org/projects/blackjack';(root/'site.json').write_text(json.dumps(cfg))
 (root/'assets/thermal-twin/original-model-readme.md').write_text('Private working notes')
 run(root,'build.py','--review');run(root,'check.py')
 note=(root/f'dist/blog/{new[0]["slug"]}/index.html').read_text()
 assert 'https://example.org/projects/blackjack/blog/' in note
 assert '../../assets/birth/birth.js' in note
 assert not(root/'dist/assets/thermal-twin/original-model-readme.md').exists()
 # Invalid publishing combinations and duplicate metadata must fail, not silently emit.
 r=subprocess.run([sys.executable,'build.py','--production','--review'],cwd=root,capture_output=True,text=True);assert r.returncode!=0
 posts.append(posts[0].copy());(root/'content/posts.json').write_text(json.dumps(posts))
 r=subprocess.run([sys.executable,'build.py'],cwd=root,capture_output=True,text=True);assert r.returncode!=0 and 'duplicate slug' in r.stderr
print('PASS / production draft exclusion, review visibility, original home order, historical asset isolation, nested roots, private-note exclusion, invalid configuration gates')
