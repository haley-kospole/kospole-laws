#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
공공기관 관련법령 한눈에 — 한국스포츠레저(주)

legalize-kr 저장소(국가법령정보센터 현행 법령을 Markdown + git 이력으로 옮긴 것)에서
laws.json 에 적은 법령만 골라 조문 단위로 쪼개고, 사규 한눈에(page_base.py)와 같은 화면으로
index.html 을 만든다.  직전 개정본을 함께 담아 신구대조표가 나온다.

  사용법
    python build_laws.py <legalize-kr 폴더> [출력파일]

  legalize-kr 폴더는 git 이력이 있어야 직전 개정본을 읽는다.
    git clone --filter=blob:none https://github.com/legalize-kr/legalize-kr.git
"""
import json
import os
import re
import subprocess
import sys

import page_base as R
import guide_sections

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP_VERSIONS = 2   # 화면에 남길 판 수(현행+직전)
PREV_VERSIONS = 5   # 시행 예정본이 섞여도 직전본이 남도록 넉넉히 읽는다
SITE_URL = ''              # 게시 주소가 정해지면 적는다 (QR 생성용)


# ──────────────────────────────────────────────────────────────────────────
# Markdown 한 파일 → 조문 단위
# ──────────────────────────────────────────────────────────────────────────
RE_ART = re.compile(r'^#{5}\s*제(\d+)조(?:의(\d+))?\s*(?:\((.*?)\))?\s*(.*)$')
RE_CHAP = re.compile(r'^##\s+(제\s*\d+\s*장.*)$')
RE_SEC = re.compile(r'^###\s+(제\s*\d+\s*절.*)$')
RE_ADD_HEAD = re.compile(r'^##\s+부칙')
RE_ADD_BLOCK = re.compile(r'^부칙\s*<')
RE_TAG = re.compile(r'\s*<(?:개정|신설|전문개정|본조신설|제목개정|종전)[^>]*>')


def split_front(raw):
    if raw.startswith('---'):
        end = raw.find('\n---', 3)
        if end > 0:
            return raw[3:end], raw[end + 4:]
    return '', raw


def front_meta(fm):
    """yaml 을 들이지 않고 필요한 값만 읽는다."""
    meta, att, cur = {}, [], None
    for ln in fm.split('\n'):
        m = re.match(r'^([^\s:#-][^:]*):\s*(.*)$', ln)
        if m:
            meta[m.group(1).strip()] = m.group(2).strip().strip("'\"")
            cur = None
            continue
        m = re.match(r'^-\s+별표번호:\s*(.*)$', ln)
        if m:
            cur = {'번호': m.group(1).strip().strip("'\"")}
            att.append(cur)
            continue
        m = re.match(r'^\s+(\S+):\s*(.*)$', ln)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2).strip().strip("'\"")
    meta['_att'] = att
    return meta


def clean(lines):
    out = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        s = s.replace('**', '')
        s = re.sub(r'\\([.\-*_#()\[\]>])', r'\1', s)
        out.append(s)
    return '\n'.join(out).strip()


def parse_md(raw, name, cat, date, rev):
    fm, body = split_front(raw)
    meta = front_meta(fm)
    lines = body.split('\n')
    units, cur = [], None
    chapter = section = ''
    mode = '본칙'
    add_blocks = []

    def flush():
        nonlocal cur
        if cur is not None:
            cur['text'] = clean(cur.pop('_buf'))
            if cur['text'] or cur['kind'] == '조문':
                units.append(cur)
        cur = None

    for ln in lines:
        if mode == '부칙':
            if RE_ADD_BLOCK.match(ln.strip()):
                add_blocks.append([ln.strip()])
            elif add_blocks:
                add_blocks[-1].append(ln)
            continue
        if ln.startswith('# '):
            continue
        if RE_ADD_HEAD.match(ln):
            flush(); mode = '부칙'
            continue
        m = RE_CHAP.match(ln)
        if m:
            flush(); chapter = re.sub(r'\s+', ' ', RE_TAG.sub('', m.group(1))).strip(); section = ''
            continue
        m = RE_SEC.match(ln)
        if m:
            flush(); section = re.sub(r'\s+', ' ', RE_TAG.sub('', m.group(1))).strip()
            continue
        m = RE_ART.match(ln)
        if m:
            flush()
            no, sub, title, rest = m.groups()
            cur = {'kind': '조문', 'no': int(no), 'sub': int(sub) if sub else None,
                   'title': (title or '').strip(),
                   'chapter': chapter + (' · ' + section if section else ''),
                   '_buf': [rest] if rest and rest.strip() else []}
            continue
        if cur is None:
            continue                         # 조문 앞 머리말은 없다
        cur['_buf'].append(ln)
    flush()

    # 부칙은 가장 최근 것 하나만 (나머지는 개정 이력이라 검색에 방해가 된다)
    if add_blocks:
        blk = add_blocks[-1]
        head = blk[0]
        units.append({'kind': '부칙', 'no': None, 'sub': None, 'title': head,
                      'chapter': '부칙', 'text': clean(blk[1:])})

    # 별표·서식 — 본문은 국가법령정보센터 파일로만 있어 제목과 내려받기 주소를 담는다
    for a in meta['_att']:
        t = a.get('제목', '').strip()
        if not t:
            continue
        kind = a.get('별표구분', '별표')
        no = int(a.get('번호', '0') or 0)
        br = int(a.get('별표가지번호', '0') or 0)
        label = '%s %d%s' % (kind, no, ('의%d' % br) if br else '')
        units.append({'kind': '별표', 'no': None, 'sub': None,
                      'title': label + ' ' + t, 'chapter': '',
                      'text': t + '\n(본문은 국가법령정보센터 첨부파일로 제공됩니다)',
                      'url': a.get('PDF링크') or a.get('파일링크') or ''})

    for u in units:
        u['reg'], u['cat'], u['date'], u['rev'] = name, cat, date, rev
        num = ''
        if u['no'] is not None:
            num = '제%d조' % u['no'] + ('의%d' % u['sub'] if u.get('sub') else '')
        if u['kind'] == '조문':
            u['label'] = num + ('(%s)' % u['title'] if u['title'] else '')
        else:
            u['label'] = u['title']
    return units, meta


# ──────────────────────────────────────────────────────────────────────────
# git 이력에서 판(版) 고르기
# ──────────────────────────────────────────────────────────────────────────
def git(repo, *args):
    return subprocess.run(['git', '-C', repo, '-c', 'core.quotepath=off'] + list(args),
                          capture_output=True, text=True, encoding='utf-8').stdout


def versions(repo, rel, n):
    """[(commit, 개정구분)] 최신순, n+1개까지."""
    out = git(repo, 'log', '--format=%H\t%s', '-%d' % (n + 1), '--', rel)
    res = []
    for ln in out.strip().split('\n'):
        if not ln.strip():
            continue
        h, s = ln.split('\t', 1)
        m = re.search(r'\(([^)]*)\)\s*$', s)
        res.append((h, m.group(1) if m else ''))
    return res


def law_kind(stem):
    if stem == '법률':
        return '법률'
    if stem == '시행령' or stem.endswith('대통령령'):
        return '대통령령'
    return '부령·규칙'


def file_order(stem):
    return {'법률': 0, '시행령': 1, '시행규칙': 2}.get(stem, 3)


GDIR = os.path.join(HERE, 'guides')
CAT_G = '04. 공공기관 지침'
_G = json.load(open(os.path.join(GDIR, 'versions.json'), encoding='utf-8'))   # update_guides.py 가 채운다
EXTRA = [{
    'file': os.path.join(GDIR, v['file']), 'cat': CAT_G, 'name': _G['계열'][v['계열']]['name'],
    'date': v['date'], 'rev': v['rev'], 'dept': v['dept'], 'al': _G['계열'][v['계열']]['al'],
    'form': _G['계열'][v['계열']].get('형식', ''),
    'url': 'https://www.alio.go.kr/etc/etcLawDtl.do?boardNo=%s&type=title&pageNo=1' % v['boardNo']}
    for k in _G['계열'] for v in _G['버전'] if v['계열'] == k]


def extra_reg(e, us):
    return {'reg': e['name'], 'cat': e['cat'], 'date': e['date'], 'rev': e['rev'],
            'units': len(us), 'arts': len([u for u in us if u['kind'] == '조문']),
            'lk': '지침', 'al': e['al'], 'dept': e['dept'], 'pub': e['date'], 'alio': e['url']}


def collect_extra(data):
    import tempfile
    for e in EXTRA:
        if e['form'] == '항목':                            # '제N조'가 없는 지침
            us = guide_sections.units(open(e['file'], encoding='utf-8').read(),
                                      e['name'], e['cat'], e['date'], e['rev'])
            data['regs'].append(extra_reg(e, us))
            data['units'].extend(us)
            continue
        d = tempfile.mkdtemp()
        fn = os.path.join(d, '%s (%s년 %d월 %d일 %s).md' % (
            e['name'], e['date'][:4], int(e['date'][5:7]), int(e['date'][8:]), e['rev']))
        raw = open(e['file'], encoding='utf-8').read()
        raw = re.split(r'\n[<\[]\s*별지', raw)[0]          # 별지 서식은 제외
        raw = re.sub(r'(?m)^[ \t]*부\s*칙\s*[<〈]\s*([^>〉\n]*?)\s*[>〉]\s*$', r'부칙\n〈\1〉', raw)
        open(fn, 'w', encoding='utf-8').write(raw)
        us, name, date, kind = R.parse(fn, e['cat'])
        us = [u for u in us if u['kind'] in ('조문', '부칙')]
        for u in us:
            u['reg'], u['date'], u['rev'] = e['name'], e['date'], e['rev']
        data['regs'].append(extra_reg(e, us))
        data['units'].extend(us)
    names = {e['name'] for e in EXTRA}
    for x in data['regs'] + data['units']:
        if x['reg'] in names:
            x['cur'] = True
            x['rkey'] = x['reg'] + '|' + x['date']
    for i, u in enumerate(data['units']):
        u['id'] = i
    return data


def today_kr():
    import datetime
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).date().isoformat()


def staged_dates(raw, pub, num):
    """그 개정의 부칙 시행일 조항에서 '공포 후 N개월이 경과한 날', '○년 ○월 ○일부터' 를 날짜로 푼다.

    한 법이 조문별로 날짜를 나눠 시행될 때, 원본 자료에는 첫 시행일만 적혀 있어 필요하다."""
    import datetime, calendar
    m = None
    for m in re.finditer(r'(?m)^부칙[^\n]*<제%s호[^>\n]*>[ \t]*$' % re.escape(num), raw):
        pass
    if not m or not pub:
        return []
    body = raw[m.end():]
    body = re.split(r'(?m)^부칙', body)[0].strip()
    body = re.split(r'(?m)^제2조', body)[0]
    if '시행' not in body[:200]:
        return []
    y, mo, d = map(int, pub.split('-'))
    out = []
    for n, unit in re.findall(r'공포\s*후\s*(\d+)\s*(년|개월|일)이?\s*경과한\s*날', body):
        n = int(n)
        if unit == '일':
            t = datetime.date(y, mo, d) + datetime.timedelta(days=n + 1)
        else:
            k = mo - 1 + n * (12 if unit == '년' else 1)
            yy, mm = y + k // 12, k % 12 + 1
            t = datetime.date(yy, mm, min(d, calendar.monthrange(yy, mm)[1])) + datetime.timedelta(days=1)
        out.append(t.isoformat())
    for a, b, c in re.findall(r'(\d{4})년\s*(\d+)월\s*(\d+)일', body):
        try:
            out.append(datetime.date(int(a), int(b), int(c)).isoformat())
        except ValueError:
            pass
    return [x for x in out if x >= pub]


def pick_versions(repo, rel, today):
    """[(본문, 메타, 개정구분, 표시 시행일)] — 현행과 직전본.

    · 현행 본문 = 이미 시행된 개정 가운데 가장 나중에 공포된 판 (앞선 개정이 모두 합쳐진 글).
      시행일만 보고 고르면, 먼저 공포되고 늦게 시행된 옛 글이 현행으로 잡힌다.
    · 표시 시행일 = 오늘까지 도래한 시행일 중 가장 늦은 날 (법제처 표기와 같음)."""
    vs = []
    for h, rev in (versions(repo, rel, PREV_VERSIONS) or [('HEAD', '')]):
        raw = git(repo, 'show', '%s:%s' % (h, rel)) if h != 'HEAD' else \
            open(os.path.join(repo, rel), encoding='utf-8').read()
        if not raw:
            continue
        meta = front_meta(split_front(raw)[0])
        eff, pub = meta.get('시행일자', ''), meta.get('공포일자', '')
        if not eff or eff > today:
            continue                                   # 아직 시행 전
        num = str(meta.get('공포번호', '')).strip("'\"")
        done = [eff] + [x for x in staged_dates(raw, pub, num) if x <= today]
        vs.append([raw, meta, rev, max(done), pub, int(num) if num.isdigit() else 0])
    vs.sort(key=lambda v: (v[4], v[5]), reverse=True)  # 공포일 → 공포번호
    for i in range(len(vs)):
        vs[i][3] = max(v[3] for v in vs[i:])
    out = []
    for v in vs:
        if not out or v[3] < out[-1][3]:
            out.append(v)
    return [v[:4] for v in out[:KEEP_VERSIONS]]


def collect(repo, conf):
    kr = os.path.join(repo, 'kr')
    units, regs, missing = [], [], []
    for c in conf['분류']:
        cat = c['이름']
        for law in c['법령']:
            folder = law['폴더']
            d = os.path.join(kr, folder)
            if not os.path.isdir(d):
                missing.append(folder); continue
            stems = sorted([os.path.splitext(f)[0] for f in os.listdir(d)
                            if f.endswith('.md') and '(' not in f], key=file_order)
            if law.get('파일'):
                stems = [s for s in stems if s in law['파일']]
            alias = (law.get('약칭') or '').split()
            for stem in stems:
                rel = 'kr/%s/%s.md' % (folder, stem)
                for raw, meta, rev, date in pick_versions(repo, rel, today_kr()):
                    name = meta.get('제목') or folder
                    us, _ = parse_md(raw, name, cat, date, rev or '현행')
                    if not us:
                        continue
                    al = ' '.join(a + ('' if stem == '법률' else ' ' + stem) for a in alias)
                    regs.append({'reg': name, 'cat': cat, 'date': date, 'rev': rev,
                                 'units': len(us),
                                 'arts': len([u for u in us if u['kind'] == '조문']),
                                 'lk': law_kind(stem), 'al': al,
                                 'dept': meta.get('소관부처', ''),
                                 'pub': meta.get('공포일자', ''), 'num': str(meta.get('공포번호', '')).strip("'\""),
                                 'alio': 'https://www.law.go.kr/법령/' + re.sub(r'\s+', '', name)})
                    units.extend(us)
    # 현행 표시
    latest = {}
    for r in regs:
        if r['date'] > latest.get(r['reg'], ''):
            latest[r['reg']] = r['date']
    for x in regs + units:
        x['cur'] = (x['date'] == latest.get(x['reg'], x['date']))
        x['rkey'] = x['reg'] + '|' + x['date']
    for i, u in enumerate(units):
        u['id'] = i
    return {'units': units, 'regs': regs, 'excluded': [],
            'alioList': 'https://www.law.go.kr/', 'org': ''}, missing


# ──────────────────────────────────────────────────────────────────────────
# 화면 — 사규 한눈에 화면을 법령용으로 고친다
# ──────────────────────────────────────────────────────────────────────────
def sub1(s, old, new, count=1):
    n = s.count(old)
    if n != count:
        raise SystemExit('화면 고치기 실패 (%d곳 발견, %d곳 예상): %r' % (n, count, old[:70]))
    return s.replace(old, new)


def patch_head(h):
    h = sub1(h, '<title>사규 한눈에 - 한국스포츠레저 전자규정집</title>',
             '<title>관련법령 한눈에 - 한국스포츠레저 공공기관 법령집</title>')
    return h


def patch_mid(m):
    m = sub1(m, '<span>전자규정집</span>', '<span>관련법령집</span>')
    m = sub1(m, '<h1>전자규정집</h1>', '<h1>관련법령집</h1>')
    m = sub1(m, '<p>한국스포츠레저(주) 내부규정</p>', '<p>한국스포츠레저(주) 공공기관 관련법령</p>')
    m = sub1(m, 'title="사규 현황판 — 분류와 구분으로 한눈에 보기"', 'title="법령 현황판 — 분류와 법령 단계로 한눈에 보기"')
    m = sub1(m, '(예: 경조사 휴가 / 인사규정 23조 / 법인카드)', '(예: 고객만족도 조사 / 공운법 13조 / 외부강의)')
    m = sub1(m, 'aria-label="규정 목록 열기"', 'aria-label="법령 목록 열기"')
    m = sub1(m, '>별표·서식만<', '>별표만<')
    # QR 은 이 페이지 주소가 정해진 뒤에 붙인다
    m = re.sub(r'<a class="qrbox".*?</a>\s*<p class="qrcap">.*?</p>', '', m, count=1, flags=re.S)
    return m


JS_PATCHES = [
    # 원문 바로가기: 알리오 → 국가법령정보센터
    ("'title=\"알리오 공시 페이지에서 한글 원본 내려받기\">'+(label||'알리오 원문')",
     "'title=\"국가법령정보센터에서 원문 보기\">'+(label||'법령정보센터 원문')"),
    ("goLink(u0.reg,'알리오')", "goLink(u0.reg,'원문',u0.date)"),
    ("esc(r0.reg),goLink(r0.reg),'</h2>',", "esc(r0.reg),goLink(r0.reg,'',r0.date),'</h2>',"),
    ("function alioOf(reg){\n  var vs=byReg[reg]||[];\n",
     "function alioOf(reg,date){\n  var vs=byReg[reg]||[];\n  if(date) for(var j=0;j<vs.length;j++){ if(vs[j].date===date && vs[j].alio) return vs[j].alio; }\n"),
    ("function goLink(reg,label){\n  return '<a class=\"go\" href=\"'+esc(alioOf(reg))+'\" target=\"_blank\" rel=\"noopener\" '+",
     "function goLink(reg,label,date){\n  if(REGLK[reg]==='지침') return '<a class=\"go\" href=\"'+esc(alioOf(reg,date))+'\" target=\"_blank\" rel=\"noopener\" title=\"알리오에서 원문 보기\">알리오 원문 &#8599;</a>';\n  return '<a class=\"go\" href=\"'+esc(alioOf(reg,date))+'\" target=\"_blank\" rel=\"noopener\" '+"),
    # 약칭 검색
    ("var s=0, hay=u.text, lab=u.label, reg=u.reg;",
     "var s=0, hay=u.text, lab=u.label, reg=u.reg+(REGAL[u.reg]||'');"),
    ("var byKey={};",
     "var REGAL={}, REGLK={}; REGS.forEach(function(r){ if(r.al) REGAL[r.reg]=' '+r.al; REGLK[r.reg]=r.lk; });\nvar byKey={};"),
    ("    put(k,r);\n",
     "    put(k,r);\n    String(r.al||'').split(' ').forEach(function(a){ a=normReg(a); if(a.length>=3 && !regIndex[a]) regIndex[a]=r; });\n"),
    # 홈
    ("var QUICK=['여비 숙박비','연차휴가','경조사 휴가','법인카드','출장','징계','겸직 외부강의','복무 근무시간','채용','성과급'];",
     "var QUICK=['고객만족도 조사','경영공시','임원 임기','임원 보수','안전관리등급','정보공개 청구','기록물 폐기','복리후생','수의계약','체육진흥투표권'];"),
    ("'<div class=\"rl-t\">내부규정<span", "'<div class=\"rl-t\">관련법령<span"),
    ("'<option value=\"date\"'+(state.sort==='date'?' selected':'')+'>제·개정일순</option>'",
     "'<option value=\"date\"'+(state.sort==='date'?' selected':'')+'>시행일순</option>'"),
    ("'<span class=\"rl-d\"><i>제·개정일</i>'", "'<span class=\"rl-d\"><i>시행일</i>'"),
    ("해당 분류에 현행 규정이 없습니다.", "해당 분류에 현행 법령이 없습니다."),
    ("'<li>이 페이지는 한글 원본을 자동 변환하였으며 키워드 중심으로 규정을 검색할 때 사용하는 검색용 사본입니다. 두 단어 이상 검색하시면 더 정확히 검색하실 수 있습니다.</li>'+",
     "'<li>국가법령정보센터 현행 법령과 알리오 공시 지침을 옮긴 검색용 사본입니다. 지침 원문은 알리오에서 확인하세요. 결재·보고·감사에 인용할 조문은 국가법령정보센터 원문에서 확인하세요.</li>'+"
     "'<li>기타공공기관에 적용되는지는 법령·조문마다 다릅니다(예: 공운법 제48조 경영실적 평가는 공기업·준정부기관 대상). 적용 대상 조문을 먼저 확인하세요.</li>'+"),
    ("'<li>사규 목록은 매일 오전 8시 자동 업데이트 됩니다.</li>'+",
     "'<li>법령(01~03)과 알리오 지침(04) 모두 매일 오전 8시 자동 업데이트 됩니다. 직전 개정본이 함께 있어 신구대조표를 볼 수 있습니다.</li>'+"),
    ("'<h2 class=\"home-h\">사규 조문 검색</h2>'", "'<h2 class=\"home-h\">관련법령 조문 검색</h2>'"),
    ("'<p class=\"home-p\">현행 규정 '+nReg+'건, 조문 '", "'<p class=\"home-p\">현행 법령 '+nReg+'건, 조문 '"),
    ("<span class=\"kbd\">인사규정 23조</span>처럼", "<span class=\"kbd\">공운법 13조</span>처럼"),
    ("'규정명을 누르면 과거 개정본까지 함께 볼 수 있습니다.</p>'", "'법령명을 누르면 직전 개정본과 신구대조표를 볼 수 있습니다.</p>'"),
    ("<h3>최근 시행된 규정</h3>", "<h3>최근 시행된 법령</h3>"),
    # 문서 화면
    ("'<th class=\"num\">번호</th><th class=\"tl\">규정명</th>", "'<th class=\"num\">번호</th><th class=\"tl\">법령명</th>"),
    ("(state.q ? '검색 결과로 돌아갑니다' : '규정 목록으로 돌아갑니다')", "(state.q ? '검색 결과로 돌아갑니다' : '법령 목록으로 돌아갑니다')"),
    ("'<div class=\"artbody\">',indentBody(hiHtml(linkify(liveTables(mdTable(esc(u.text)))),terms)),'</div>','</div>');",
     "'<div class=\"artbody\">',indentBody(hiHtml(linkify(liveTables(mdTable(esc(u.text)))),terms)),"
     "(u.url?'<p><a class=\"go\" href=\"'+esc(u.url)+'\" target=\"_blank\" rel=\"noopener\">'+esc(u.label.split(' ')[0]+' '+u.label.split(' ')[1])+' 내려받기 &#8599;</a></p>':''),'</div>','</div>');"),
    # 현황판
    ("var MAPKIND = ['정관','규정','시행세칙','지침'];", "var MAPKIND = ['법률','대통령령','부령·규칙','지침'];"),
    ("var KINDFIX = {'법인카드사용및관리기준':'지침','체육진흥투표권판매인선정기준':'지침'};", "var KINDFIX = {};"),
    ("  if(KINDFIX[n])               return KINDFIX[n];",
     "  if(REGLK[name])              return REGLK[name];\n  if(KINDFIX[n])               return KINDFIX[n];"),
    ("    '사규 현황판',\n    '<a class=\"go\" href=\"',esc(DATA.alioList||'#'),'\" target=\"_blank\" rel=\"noopener\">알리오 목록 &#8599;</a>',",
     "    '법령 현황판',\n    '<a class=\"go\" href=\"',esc(DATA.alioList||'#'),'\" target=\"_blank\" rel=\"noopener\">국가법령정보센터 &#8599;</a>',"),
    ("'개 · 구분은 사규관리규정 제26조 효력순위</span>'", "'개 · 법률 › 대통령령 › 부령·규칙 › 지침</span>'"),
    ("    '<col style=\"width:15%\"><col style=\"width:7%\"><col style=\"width:23%\">',\n    '<col style=\"width:22%\"><col style=\"width:33%\"></colgroup>');",
     "    '<col style=\"width:14%\"><col style=\"width:22%\"><col style=\"width:22%\">',\n    '<col style=\"width:22%\"><col style=\"width:20%\"></colgroup>');"),
    ("    '&middot; 알리오에 공시된 <b>현행 사규</b>만 담았습니다. 과거 개정본은 규정명을 누르면 게시판으로 나옵니다.<br>',\n"
     "    '&middot; 분류와 구분은 <b>사내 전자규정집 현황판</b>을 따르고, 사규 목록과 시행일은 ',\n"
     "    '<b>매일 오전 8시</b> 알리오 공시정보와 자동으로 맞춰집니다.',",
     "    '&middot; 국가법령정보센터의 <b>현행 법령</b>과 직전 개정본을 담았습니다. 법령명을 누르면 게시판과 신구대조표가 나옵니다.<br>',\n"
     "    '&middot; 본문은 <b>매일 오전 8시</b> 법령 개정 내역과 자동으로 맞춰집니다. 「04. 공공기관 지침」은 알리오에 새 개정본이 올라오면 같은 시각에 자동으로 추가됩니다.',"),
    # 개인 저장값 — 같은 주소(github.io)의 사규 페이지와 섞이지 않게
    ("'사규검색.", "'법령검색.", 10),
    # 의견 접수함은 사규 페이지용 → 이 페이지에서는 연습 모드
    ("var TALK_URL = 'https://script.google.com/macros/s/AKfycbxPT6Nzxg1LoAnelP_jXHU63xyM-pd67Ev6tp414JxMNLyiSgWyiFcBaBOMKtSsgbg/exec';",
     "var TALK_URL = '';"),
    # 접수 창구가 연결되기 전에는 버튼을 숨긴다 (눌러도 아무에게도 전달되지 않으므로)
    ("h.push('<button class=\"talkbtn',", "h.push('<button'+(TALK_URL?'':' hidden style=\"display:none\"')+' class=\"talkbtn',"),
    # 신구대조표 안내
    ("'<p>정관 제정본은 알리오에서 확인해 주세요.</p>'+", "'<p>이전 판은 국가법령정보센터 연혁법령에서 확인해 주세요.</p>'+"),
    ("rel=\"noopener\">알리오 원문 &#8599;</a>'+", "rel=\"noopener\">원문 &#8599;</a>'+"),
    ("esc(alioOf(diffState.reg))", "esc(alioOf(diffState.reg,side.date))"),
    ("판은 알리오에 스캔 이미지로만 공시되어 '+", "판은 본문 글자가 없어 '+"),
    ("'본문 글자가 없습니다. 알리오 원문을 내려받아 확인해 주세요.</span>';", "'비교할 수 없습니다. 국가법령정보센터 원문을 확인해 주세요.</span>';"),
    # 효력 순위
    ("function regRank(name){\n  var n = String(name||'');\n  if(n.indexOf('정관') === 0) return 1;\n  if(/세칙$/.test(n)) return 3;\n  if(/규정$/.test(n)) return 2;\n  return 4;\n}\nvar RANKNAME = {1:'정관', 2:'규정', 3:'시행세칙', 4:'지침'};",
     "function regRank(name){\n  var k = REGLK[name];\n  return k==='법률' ? 1 : (k==='대통령령' ? 2 : (k==='부령·규칙' ? 3 : 4));\n}\nvar RANKNAME = {1:'법률', 2:'대통령령', 3:'부령·규칙', 4:'지침'};"),
    # AI 질문
    ("p.push('당신은 한국스포츠레저(주)의 사내규정을 찾아 주는 도우미입니다.');",
     "p.push('당신은 기타공공기관인 한국스포츠레저(주) 직원이 관련 법령을 찾도록 돕는 도우미입니다.');"),
    ("  p.push('2. 관련 조문이 여럿이면 하나만 고르지 말고 전부 찾아 쓰세요. 이 회사 사규는');\n"
     "  p.push('   정관 → 규정 → 시행세칙 → 지침 으로 짜여 있어, 한 사안이 여러 사규에');\n"
     "  p.push('   나뉘어 있는 것이 보통입니다. 기준은 규정에, 절차와 서식은 시행세칙·지침에');\n"
     "  p.push('   있는 식입니다. 한쪽만 보고 답하면 틀립니다.');\n"
     "  p.push('3. 사규끼리 어긋나면 이 회사 사규관리규정 제26조를 따르세요.');\n"
     "  p.push('   ① 정관·규정·시행세칙·지침 순으로 효력을 가지며, 상위 사규가 하위 사규에 우선한다.');\n"
     "  p.push('   ② 같은 순위끼리는 나중에 시행된 사규가 앞선다.');\n"
     "  p.push('   어긋나는 곳이 있으면 어느 쪽이 우선인지 밝혀 주세요.');",
     "  p.push('2. 관련 조문이 여럿이면 하나만 고르지 말고 전부 찾아 쓰세요. 법령은');\n"
     "  p.push('   법률 → 시행령(대통령령) → 시행규칙(부령) 으로 짜여 있어, 기준은 법률에,');\n"
     "  p.push('   세부 기준과 절차는 시행령·시행규칙에 나뉘어 있는 것이 보통입니다.');\n"
     "  p.push('3. 적용 대상을 꼭 확인하세요. 공공기관의 운영에 관한 법률은 조문마다 대상이');\n"
     "  p.push('   공기업·준정부기관인지 공공기관 전체(기타공공기관 포함)인지 다릅니다.');\n"
     "  p.push('   질문한 기관은 기타공공기관이며, 다른 법률이 특별법으로 우선하는지도 밝혀 주세요.');"),
    ("  p.push('관련 조문을 빠짐없이, 사규 순위가 높은 것부터.');\n  p.push('- 규정명 제N조(제목) — 그 조문이 정한 것 한 줄');\n  p.push('시행세칙이나 지침이 어느 규정을 구체화하는 관계면 그 관계도 적어 주세요.');",
     "  p.push('관련 조문을 빠짐없이, 법률부터.');\n  p.push('- 법령명 제N조(제목) — 그 조문이 정한 것 한 줄');\n  p.push('시행령·시행규칙이 어느 법률 조문을 구체화하는 관계면 그 관계도 적어 주세요.');"),
    ("p.push('결재·보고·감사에 인용할 조문은 원본 한글 파일에서 확인하세요.');",
     "p.push('결재·보고·감사에 인용할 조문은 국가법령정보센터 원문에서 확인하세요.');"),
    ("p.push('## 규정 지도 (현행 '", "p.push('## 법령 지도 (현행 '"),
    ("      : '## 조문 발췌 (' + units.length + '개 · 사규 순위가 높은 것부터)');",
     "      : '## 조문 발췌 (' + units.length + '개 · 법률부터)');"),
    ("'이 페이지의 사규는 모두 알리오에 공시된 문서입니다. 다만", "'이 페이지의 법령은 모두 공개된 국가 법령입니다. 다만"),
    ("<textarea id=\"askq\" rows=\"3\" placeholder=\"예) 경조사 휴가 며칠 쓸 수 있나요?\"></textarea>",
     "<textarea id=\"askq\" rows=\"3\" placeholder=\"예) 기타공공기관도 고객만족도 조사를 해야 하나요?\"></textarea>"),
    ("[로그인 필요] 약 400KB · 파일 업로드 기반 AI 작동", "[로그인 필요] 용량이 큽니다 · 파일 업로드 기반 AI 작동"),
    ("    '첨부한 사규 자료의 조문만 근거로 아래 질문에 답해 주세요.',",
     "    '첨부한 법령 자료의 조문만 근거로 아래 질문에 답해 주세요.',"),
    ("    '  이 회사 사규는 정관 → 규정 → 시행세칙 → 지침 으로 짜여 있어,',\n"
     "    '  기준은 규정에, 절차와 서식은 시행세칙·지침에 나뉘어 있는 것이 보통입니다.',\n"
     "    '- 사규끼리 어긋나면 사규관리규정 제26조에 따라 상위 사규를 우선하고,',\n"
     "    '  같은 순위끼리는 나중에 시행된 것을 우선하여 어느 쪽이 맞는지 밝혀 주세요.',",
     "    '  법령은 법률 → 시행령 → 시행규칙 으로 짜여 있어, 세부 기준은 하위 법령에 있는 것이 보통입니다.',\n"
     "    '- 질문한 기관은 기타공공기관입니다. 조문의 적용 대상(공기업·준정부기관만인지)을 꼭 밝혀 주세요.',"),
    ("    '### 근거 — 관련 조문 전부, 사규 순위가 높은 것부터. 「규정명 제N조(제목) — 정한 내용」',",
     "    '### 근거 — 관련 조문 전부, 법률부터. 「법령명 제N조(제목) — 정한 내용」',"),
    ("    '마지막 줄: 결재·보고·감사에 인용할 조문은 원본 한글 파일에서 확인하세요.'",
     "    '마지막 줄: 결재·보고·감사에 인용할 조문은 국가법령정보센터 원문에서 확인하세요.'"),
    ("a.download = '사규질문_'", "a.download = '법령질문_'"),
]


def patch_js(js):
    for p in JS_PATCHES:
        old, new = p[0], p[1]
        js = sub1(js, old, new, p[2] if len(p) > 2 else 1)
    return js


def assemble(data):
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    return (patch_head(R._HEAD) + R._CSS + patch_mid(R._MID) + payload +
            R._TAIL + patch_js(R._JS) + R._FOOT)


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 1
    repo = argv[1]
    out = argv[2] if len(argv) > 2 else os.path.join(HERE, 'index.html')
    conf = json.load(open(os.path.join(HERE, 'laws.json'), encoding='utf-8'))
    cache = os.environ.get('LAWS_CACHE')
    import datetime
    TODAY = today_kr()
    if cache and os.path.exists(cache):
        data, missing = json.load(open(cache, encoding='utf-8')), []
    else:
        data, missing = collect(repo, conf)
        data = collect_extra(data)
        if cache:
            json.dump(data, open(cache, 'w', encoding='utf-8'), ensure_ascii=False)
    if missing:
        print('없는 폴더:', ', '.join(missing))
    # 시행일이 오늘 이후인 개정본은 현행에서 제외 (시행 예정본)
    inforce = {}
    for r in data['regs']:
        if r['date'] <= TODAY and r['date'] > inforce.get(r['reg'], ''):
            inforce[r['reg']] = r['date']
    for x in data['regs'] + data['units']:
        if x['reg'] in inforce:
            x['cur'] = (x['date'] == inforce[x['reg']])
    data['regs'] = [r for r in data['regs'] if r['date'] <= TODAY or r['reg'] not in inforce]
    data['units'] = [u for u in data['units'] if u['date'] <= TODAY or u['reg'] not in inforce]
    for i, u in enumerate(data['units']):
        u['id'] = i
    html = assemble(data)
    open(out, 'w', encoding='utf-8').write(html)
    cur = [r for r in data['regs'] if r['cur']]
    print('법령 %d건(과거본 %d건) · 검색 단위 %d개 · %.1f MB → %s' % (
        len(cur), len(data['regs']) - len(cur), len(data['units']), len(html.encode()) / 1e6, out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
