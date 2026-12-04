# -*- coding: utf-8 -*-
"""黑龙江高考志愿 PDF 解析器 v5 —— 修复字段分配"""
import re

def clean(s):
    """清理字符串中的多余空白字符"""
    if not s: return ''
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def _ocr_num(s):
    """将 OCR 识别出的数字字符转换为整数"""
    try:
        return int(s.replace('O','0').replace('o','0').replace('l','1').replace('I','1')
                   .replace('A','4').replace('B','8').replace('S','8').replace('b','6').replace('~','5'))
    except (ValueError, TypeError):
        return None

def parse_university_line(line):
    """解析院校行，提取院校代号、名称和城市"""
    line = clean(line)
    if not line: return None
    trimmed = re.sub(r'\s+\d{1,4}\s*$', '', line)
    m = re.match(r'^(\d{4})\s+(.+?)\s*[\(\[（]([^\)\]）]+?)[\)\])】]\s*$', trimmed)
    if m: return {'code': m.group(1), 'name': clean(m.group(2)), 'city': clean(m.group(3))}
    m = re.match(r'^(\d{4})\s+(.+)$', trimmed)
    if m: return {'code': m.group(1), 'name': clean(m.group(2)), 'city': ''}
    return None

def parse_major_group_line(line):
    """解析专业组行，提取专业组代号和计划数"""
    line = clean(line)
    if not line: return None
    m = re.match(r'^(\d{3})\s+第(\d+)\s*组?\s*(\d{1,4})?\s*(.*)$', line)
    if m: return {'group_code': m.group(1), 'plan_count': m.group(3) or '',
                  'subjects': clean(m.group(4))}
    return None

def parse_major_line(line):
    """解析专业行，提取专业代号、名称、学制、计划数和学费"""
    line = clean(line)
    if not line or len(line) < 4: return None
    skip = ['院校代号','院校名称','院校城市','再选科目','收费标准','学制','计划数',
            '专业代号','普通类','提前批','本科批','专科批','特殊类型','国家专项',
            '高校专项','地方专项','强基计划','高水平','单设批','定向']
    for p in skip:
        if line.startswith(p): return None
    # 修复：添加小写 o
    m = re.match(r'^([0-9OoIlIS]{2,3})\s+(.+)$', line)
    if not m: return None
    raw = m.group(1)
    fixed = raw.replace('O','0').replace('o','0').replace('l','1').replace('I','1').replace('S','8')
    if not (fixed.isdigit() and len(fixed) <= 3): return None
    rest = m.group(2).strip()
    name, dur, plan, tuition = split_fields_v2(rest)
    return {'major_code': fixed, 'major_name': name, 'duration': dur,
            'plan_count': plan, 'tuition': tuition}

def split_fields_v2(text):
    """新算法：
    1. 专业名 = 第一个数字之前的所有token
    2. 数字字段：假设格式为 [学制] [计划数] [学费]
       - 学制 = 第一个1位数字
       - 计划数 = 紧随其后的2-4位数字
       - 学费 = 最后的数字
    """
    text = clean(text)
    if not text: return '', '', '', ''

    # 处理pipe：
    # 情况1: 专业名 | 数字字段 → 不截断（pipe后有>=2个数字）
    # 情况2: 数字字段 | 备注 → 截断（pipe后只有文字或<=1个数字）
    pipe = text.find('|')
    if pipe >= 5:
        after_pipe = text[pipe+1:].strip()
        # 检查pipe后有多少个数字
        nums_after_pipe = sum(1 for p in after_pipe.split()[:5] if _ocr_num(p) is not None)
        if nums_after_pipe <= 1:
            # 数字少，说明pipe后是备注，截断
            text = text[:pipe].strip()
        # else: 数字多，说明pipe在专业名后，不截断

    parts = text.split()
    if not parts: return '', '', '', ''

    # 找所有数字token及其位置
    digit_tokens = []
    for i, p in enumerate(parts):
        v = _ocr_num(p)
        if v is not None:
            digit_tokens.append((str(v), i))

    if not digit_tokens:
        return text, '', '', ''

    # 专业名 = 第一个数字之前
    first_digit_pos = digit_tokens[0][1]
    name = ' '.join(parts[:first_digit_pos]) if first_digit_pos > 0 else ''

    # 数字字段分配（假设3个数字：学制 计划数 学费）
    # 根据位置分配：第1个=学制(1位)，第2个=计划数(任意)，第3个=学费
    if len(digit_tokens) >= 3:
        dur = digit_tokens[0][0] if len(digit_tokens[0][0]) == 1 else ''
        plan = digit_tokens[1][0]  # 计划数可以是任意位数（包括0）
        tuition = digit_tokens[2][0]
    elif len(digit_tokens) == 2:
        # 两个数字：可能是 学制+计划数 或 计划数+学费
        d1, d2 = digit_tokens[0][0], digit_tokens[1][0]
        if len(d1) == 1:
            dur, plan = d1, d2
            tuition = ''
        elif len(d2) >= 4:  # d2看起来像学费
            plan, tuition = d1, d2
            dur = ''
        else:
            dur, plan = '', d1
            tuition = d2
    else:
        # 只有1个数字
        d = digit_tokens[0][0]
        if len(d) == 1:
            dur = d
        elif 2 <= len(d) <= 4:
            plan = d
        else:
            tuition = d

    return name, dur, plan, tuition

def parse_page_sm(text):
    """解析整页文本，提取所有高校和专业记录"""
    records, current_uni, current_group, remarks_buf = [], None, None, []
    for line in text.split('\n'):
        line = clean(line)
        if not line: continue
        uni = parse_university_line(line)
        if uni:
            current_uni, current_group = uni, None; remarks_buf = []; continue
        grp = parse_major_group_line(line)
        if grp and current_uni:
            current_group = grp; continue
        major = parse_major_line(line)
        if major and current_uni:
            rec = dict(current_uni)
            if current_group:
                rec.update(current_group); current_group = None
            rec.update(major)
            rec['remarks'] = ' '.join(remarks_buf[:2])[:200]; remarks_buf = []
            records.append(rec); continue
        if current_uni and not line[0].isdigit() and len(line) > 8:
            if not any(line.startswith(p) for p in ['院校专业','收费标准','及专业','学制','计划']):
                remarks_buf.append(line)
    return records

if __name__ == '__main__':
    with open(r'D:\aimax\claw\.qclaw\workspace\GaokaoVolunteer\page80_raw.txt', encoding='utf-8') as f:
        text = f.read()
    records = parse_page_sm(text)
    with open(r'D:\aimax\claw\.qclaw\workspace\GaokaoVolunteer\v5_results.txt','w',encoding='utf-8') as f:
        f.write('Page 80 解析结果 (%d records)\n\n' % len(records))
        for r in records:
            f.write('%s | %s | %s\n' % (r.get('code',''), r.get('name',''), r.get('city','')))
            f.write('  G:%s M:%s %s | D:%s P:%s T:%s\n' % (
                r.get('group_code',''), r.get('major_code',''), r.get('major_name',''),
                r.get('duration',''), r.get('plan_count',''), r.get('tuition','')))
            f.write('\n')
    print('OK: %d records' % len(records))
