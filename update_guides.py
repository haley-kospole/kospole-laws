#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""알리오 '공공기관 법령·지침' 게시판에서 지침 7종의 새 게시물을 찾아 guides/ 에 추가한다.

    python update_guides.py

- 이미 가진 게시물(boardNo)은 건너뛴다. 기존 버전은 지우거나 고치지 않는다.
- 새 원문은 글자 변환 → 조문 수 확인을 통과해야만 추가한다. 실패하면 종료코드 1.
"""
import datetime, json, os, re, sys, tempfile, time
import http.cookiejar, urllib.request
import page_base as R
import guide_sections

HERE = os.path.dirname(os.path.abspath(__file__))
GDIR = os.path.join(HERE, 'guides')
VPATH = os.path.join(GDIR, 'versions.json')
SITE = 'https://www.alio.go.kr'
PAGE = SITE + '/etc/etcLawList.do'
LIST = SITE + '/etc/findEtcLawList.json?type=title&word=&pageNo=%d'
DTL = SITE + '/etc/findEtcLawDtl.json?boardNo=%s'
DOWN = SITE + '/download/download.json?fileNo=%s'


class Alio:
    def __init__(self):
        self.op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, url):
        for n in range(4):
            try:
                q = urllib.request.Request(url, headers={
                    'User-Agent': R.UA, 'Accept-Language': 'ko-KR,ko;q=0.9', 'Referer': PAGE})
                return self.op.open(q, timeout=60).read()
            except Exception:
                if n == 3:
                    raise
                time.sleep(5 * (n + 1))

    def js(self, url):
        j = json.loads(self.get(url).decode('utf-8'))
        if not j.get('data'):
            raise RuntimeError('알리오 응답에 data 가 없습니다: ' + url)
        return j['data']

    def posts(self):
        self.get(PAGE)
        out, p = [], 1
        while p <= 50:
            d = self.js(LIST % p)
            out += d.get('result') or []
            if p >= int((d.get('page') or {}).get('totalPage') or 1):
                break
            p += 1
        if not out:
            raise RuntimeError('알리오 목록이 비어 있습니다. 게시판 구조가 바뀌었을 수 있습니다.')
        return out


def norm(s):
    return re.sub(r'[\s·ㆍ․･‧.,]', '', s or '')


def family(title, fams):
    """제목 → 계열. 연도별 예산지침 같은 다른 문서는 None."""
    t = re.sub(r'^\d{4}년도?', '', norm(title))
    for k, f in fams.items():
        if t.startswith(norm(f['name'])):
            return k
    return None


def ymd(y, m, d):
    y = int(y)
    y = y + 2000 if y < 100 else y
    try:
        return datetime.date(y, int(m), int(d)).isoformat()
    except ValueError:
        return ''


def title_date(title):
    m = re.search(r"(\d{4}|\d{2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", title)
    if not m:
        m = re.search(r'(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)', title)
    return ymd(*m.groups()) if m else ''


def body_date(text):
    ds = [ymd(*x) for x in re.findall(
        r'[〔\[]\s*(?:제정|일부개정|전부개정|타법개정)\s*(\d{4})\.\s*(\d+)\.\s*(\d+)\.?\s*[〕\]]', text[:4000])]
    return max(ds) if ds else ''


def to_text(blob):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'f')
        open(p, 'wb').write(blob)
        if blob[:4] == b'\xd0\xcf\x11\xe0':
            return R.hwp_to_text(p)
        if blob[:2] == b'PK':
            return R.hwpx_to_text(p)
        if blob[:4] == b'%PDF':
            return R.pdf_to_text(p)
    raise RuntimeError('한글·PDF 파일이 아닙니다')


def articles(t, form=''):
    if form == '항목':
        return len(guide_sections.sections(t))
    return len(set(re.findall(r'^\s*(제\s*\d+조(?:의\s*\d+)?)\s*[\(（]', t, flags=re.M)))


def pick(files):
    """신구조문 대비표를 빼고 원문을 고른다. 한글 파일 우선."""
    fs = [f for f in files if not re.search(r'신구|대비표|비교표', f['fileNm'])]
    fs.sort(key=lambda f: 0 if re.search(r'\.hwpx?$', f['fileNm'], re.I) else 1)
    return fs


def read(v):
    return open(os.path.join(GDIR, v['file']), encoding='utf-8').read()


def main():
    conf = json.load(open(VPATH, encoding='utf-8'))
    fams, vers = conf['계열'], conf['버전']
    known = {str(v['boardNo']) for v in vers} | {str(b) for b in conf.get('제외', {})}
    al, added, bad, old = Alio(), [], [], []
    posts = al.posts()
    todo = [(p, family(p['rtitle'], fams)) for p in posts if str(p['boardNo']) not in known]
    todo = [(p, k) for p, k in todo if k]
    for p, k in sorted(todo, key=lambda x: x[0]['boardNo']):
        no, title = str(p['boardNo']), p['rtitle'].strip()
        try:
            files = pick(al.js(DTL % no).get('fileList') or [])
            if not files:
                raise RuntimeError('원문 첨부가 없습니다')
            text = to_text(al.get(DOWN % files[0]['fileNo']))
            mine = [v for v in vers if v['계열'] == k]
            form = fams[k].get('형식', '')
            n = articles(text, form)
            need = max([5] + [int(articles(read(v), form) * 0.5) for v in mine[:1]]) if mine else 5
            if title_date(title) and mine and title_date(title) < min(v['date'] for v in mine):
                need = 5                       # 옛 제정본은 조문이 적을 수 있다
            if n < need:
                raise RuntimeError('조문이 %d개만 읽혔습니다(기준 %d개)' % (n, need))
            if any(norm(read(v)) == norm(text) for v in mine):
                conf.setdefault('제외', {})[no] = '기존 버전과 같은 내용: ' + title
                print('같은 내용이라 건너뜀:', title)
                continue
            used = {v['date'] for v in mine}
            bdate = (p.get('bdate') or '').replace('.', '-')
            cand = [d for d in (body_date(text), title_date(title), bdate) if d and d not in used]
            if not cand:
                raise RuntimeError('개정일을 정하지 못했습니다')
            date = cand[0]
            rev = ('제정' if '제정' in title else '개정안' if '개정안' in title
                   else '일부개정' if body_date(text) or title_date(title) else '알리오 게시')
            if form == '항목':                         # 연도별 지침: '2027년도 개정'
                y = re.match(r'\s*(\d{4}년도)', title)
                rev = ((y.group(1) + ' ') if y else '') + ('개정' if '개정' in title else '')
                rev = rev.strip() or '알리오 게시'
            fn = 'b%s.txt' % no
            open(os.path.join(GDIR, fn), 'w', encoding='utf-8').write(text)
            vers.append({'계열': k, 'date': date, 'rev': rev, 'boardNo': int(no), 'file': fn,
                         'dept': p.get('pname') or '재정경제부'})
            vers.sort(key=lambda v: v['date'], reverse=True)
            added.append('%s(%s, 조문 %d개)' % (fams[k]['name'], date, n))
        except Exception as e:
            newest = max([v['date'] for v in vers if v['계열'] == k] or [''])
            when = title_date(title) or (p.get('bdate') or '').replace('.', '-')
            # 현행보다 옛 게시물은 알리기만 하고, 새 개정본을 못 읽었을 때만 실패로 친다
            (bad if when >= newest else old).append('%s [%s]: %s' % (title, no, str(e)[:120]))
    json.dump(conf, open(VPATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('알리오 게시물 %d건 확인 · 새 지침 %d건' % (len(posts), len(added)))
    for a in added:
        print('추가:', a)
    for b in bad:
        print('::warning::지침 추가 실패 —', b)
    for b in old:
        print('::notice::과거본 추가 안 됨 —', b)
    if not bad:                                    # 화면의 '자료 갱신' 날짜 (한국시간)
        kst = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
        with open(os.path.join(GDIR, 'checked.txt'), 'w', encoding='utf-8') as f:
            f.write(kst.date().isoformat() + '\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
