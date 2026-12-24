# -*- coding: utf-8 -*-
"""'제N조'가 없는 지침(예산운용지침)을 Ⅰ·Ⅱ·Ⅲ 장과 1. (1) 항목으로 나눈다."""
import re

ROMAN = 'ⅠⅡⅢⅣⅤⅥⅦⅧ'


def clean(t):
    """한글 전용 글머리 문자를 보통 글자로."""
    def f(m):
        c = ord(m.group(0))
        c = c & 0xFFFF
        if 0xF02B1 & 0xFFFF <= c <= 0xF02B9 & 0xFFFF:
            return str(c - 0x02B0) + '. '
        if c == 0xF0A7:
            return '▪ '
        if 0xF081 <= c <= 0xF08A:
            return chr(0x2460 + c - 0xF081)
        return m.group(0)
    t = re.sub('[\U000f02b1-\U000f02b9\uf0a7\uf081-\uf08a]', f, t)
    return re.sub(r'(?<=▪) {2,}', ' ', t)


def _title(s):
    s = re.sub(r'\s+', ' ', s).strip().replace('‧', '·')
    return re.sub(r'^(.)\s(.)$', r'\1\2', s)          # '경 비' → '경비'


def sections(raw):
    """[{'chapter','title','text'}] — 별첨 서식(붙임 2 이후)은 뺀다."""
    t = clean(raw)
    t = re.split(r'(?m)^\s*\[붙임\s*2\]', t)[0]
    # 한 칸짜리 제목 상자를 한 줄 표시로 바꾼다
    t = re.sub(r'<table>\s*<tr><td>([%s])</td>(?:<td></td>)*<td>([^<]+)</td></tr>\s*</table>' % ROMAN,
               lambda m: '\n@@C %s. %s\n' % (m.group(1), _title(m.group(2))), t)
    t = re.sub(r'<table>\s*<tr><td>\s*(\d)\.\s+([^<\n]{4,80})</td></tr>\s*</table>',
               lambda m: '\n@@B %s. %s\n' % (m.group(1), _title(m.group(2))), t)
    out, chap, top, cur, depth = [], '', '', None, 0

    def start(title):
        nonlocal cur
        cur = {'chapter': chap, 'title': title, 'text': []}
        out.append(cur)

    for ln in t.split('\n'):
        s = ln.strip()
        if depth == 0:
            m = re.match(r'^@@C (.+)$', s)
            if m:
                chap, top = m.group(1), ''
                start(re.sub(r'^[%s]\.\s*' % ROMAN, '', chap)); continue
            m = re.match(r'^<\s*총\s*칙\s*>$', s)
            if m:
                chap = '총칙'; start('총칙'); continue
            m = re.match(r'^@@B (.+)$', s)
            if m:
                start(m.group(1)); continue
            m = re.match(r'^(\d)\.\s*(\S.{0,30})$', ln)
            if m and chap.startswith('Ⅱ') and not s.endswith(('.', '다')):
                top = '%s. %s' % (m.group(1), _title(m.group(2))); start(top); continue
            m = re.match(r'^\((\d)\)\s*(\S.{0,40})$', ln)
            if m and top and not s.endswith(('.', '다')):
                start('%s (%s) %s' % (top, m.group(1), _title(m.group(2)))); continue
            m = re.match(r'^\[붙임\s*1\]\s*(.*)$', s)
            if m:
                chap = '붙임'; top = ''; start('붙임 1 ' + _title(m.group(1))); continue
        depth += ln.count('<table>') - ln.count('</table>')
        if cur is not None:
            cur['text'].append(ln)
    for u in out:
        u['text'] = re.sub(r'\n{2,}', '\n', '\n'.join(u['text'])).strip()
    return [u for u in out if u['text']]


def units(raw, name, cat, date, rev):
    return [{'kind': '조문', 'no': None, 'sub': None, 'title': s['title'], 'label': s['title'],
             'chapter': s['chapter'], 'text': s['text'], 'reg': name, 'cat': cat, 'date': date, 'rev': rev}
            for s in sections(raw)]
