"""Export gaokao.db to compact JS modules. Summary uses array format for minimal size."""

import sqlite3
import json
import os

DB_PATH = r'D:\opencode\gz\高考\win-x64\Database\gaokao.db'
OUT_DIR = r'D:\opencode\gz\高考\wechat-miniprogram\data'


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def build_rank_lookup(conn):
    lookup = {}
    rows = conn.execute('''
        SELECT Year, SubjectType, Score, CumulativeRank
        FROM ScoreSegments WHERE Province = '黑龙江省'
    ''').fetchall()
    for r in rows:
        lookup[(r['Year'], r['SubjectType'], r['Score'])] = r['CumulativeRank']
    return lookup


def _clean_code(code):
    """Remove .0 suffix from codes like '1001.0'."""
    if not code:
        return ''
    code = str(code).strip()
    if code.endswith('.0'):
        code = code[:-2]
    return code


def export_admission_data(conn, rank_lookup):
    """Export summary + groups in compact formats."""
    rows = conn.execute('''
        SELECT Year, SubjectType, UniversityCode, UniversityName,
               GroupCode, GroupName, AdmissionScore
        FROM AdmissionLines
        WHERE Province = '黑龙江省'
          AND AdmissionScore IS NOT NULL AND AdmissionScore > 0
        ORDER BY Year, SubjectType, UniversityCode, GroupCode
    ''').fetchall()

    summary_map = {}
    group_map = {}

    for r in rows:
        score = r['AdmissionScore']
        key = (r['Year'], r['SubjectType'], score)
        rank = rank_lookup.get(key, 0)
        if rank == 0:
            continue

        uc = _clean_code(r['UniversityCode'])
        gc = _clean_code(r['GroupCode'])
        gkey = f"{r['Year']}_{r['SubjectType']}"
        if gkey not in group_map:
            group_map[gkey] = []
        group_map[gkey].append([
            uc, r['UniversityName'] or '',
            gc, r['GroupName'] or '',
            score, rank
        ])

        sk = (r['Year'], r['SubjectType'], uc)
        if sk not in summary_map:
            summary_map[sk] = {'name': r['UniversityName'] or '', 'scores': [], 'ranks': []}
        summary_map[sk]['scores'].append(score)
        summary_map[sk]['ranks'].append(rank)

    # Summary: [code, name, avgScore, avgRank] per university
    summary_out = {}
    for (year, subject, code), v in summary_map.items():
        key = f'{year}_{subject}'
        if key not in summary_out:
            summary_out[key] = []
        avg_score = round(sum(v['scores']) / len(v['scores']))
        avg_rank = round(sum(v['ranks']) / len(v['ranks']))
        summary_out[key].append([code, v['name'], avg_score, avg_rank])

    for key in summary_out:
        summary_out[key].sort(key=lambda x: -x[2])

    js = ('const ADMISSION_SUMMARY = ' +
          json.dumps(summary_out, ensure_ascii=False, separators=(',', ':')) +
          ';\nmodule.exports = ADMISSION_SUMMARY;\n')
    path = os.path.join(OUT_DIR, 'admission_summary.js')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(js)

    total_entries = sum(len(v) for v in summary_out.values())
    print(f'admission_summary.js: {total_entries} entries across {len(summary_out)} keys')
    for k in sorted(summary_out.keys()):
        print(f'  {k}: {len(summary_out[k])} universities')

    # Groups detail file
    js2 = ('const ADMISSION_GROUPS = ' +
           json.dumps(group_map, ensure_ascii=False, separators=(',', ':')) +
           ';\nmodule.exports = ADMISSION_GROUPS;\n')
    path2 = os.path.join(OUT_DIR, 'admission_groups.js')
    with open(path2, 'w', encoding='utf-8') as f:
        f.write(js2)
    total_groups = sum(len(v) for v in group_map.values())
    print(f'admission_groups.js: {total_groups} records')


def export_metadata(conn):
    tags_rows = conn.execute('''
        SELECT t.UniversityCode, t.UniversityName,
               t.Level985, t.Level211, t.DoubleFirstClass,
               t.Province, t.City, t.SoftRank, t.UniversityType
        FROM UniversityTags t ORDER BY t.UniversityCode
    ''').fetchall()
    tags = {}
    for r in tags_rows:
        tags[r['UniversityCode']] = {
            'n': r['UniversityName'] or '', '985': bool(r['Level985']),
            '211': bool(r['Level211']), 'df': bool(r['DoubleFirstClass']),
            'p': r['Province'] or '', 'c': r['City'] or '',
            'sr': r['SoftRank'] or 0, 't': r['UniversityType'] or ''
        }

    uni_rows = conn.execute(
        'SELECT code, name, city, province, level, type FROM universities'
    ).fetchall()
    unis = {}
    for r in uni_rows:
        unis[r['code']] = {
            'n': r['name'] or '', 'c': r['city'] or '',
            'p': r['province'] or '', 'l': r['level'] or '',
            't': r['type'] or ''
        }

    js = ('const UNIVERSITY_METADATA = ' +
          json.dumps({'tags': tags, 'universities': unis},
                     ensure_ascii=False, separators=(',', ':')) +
          ';\nmodule.exports = UNIVERSITY_METADATA;\n')
    path = os.path.join(OUT_DIR, 'university_metadata.js')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(js)
    print(f'university_metadata.js: {len(tags)} tags, {len(unis)} universities')


def export_control_lines(conn):
    rows = conn.execute('''
        SELECT Year, SubjectType, BatchType, ControlScore
        FROM ProvinceControlLines
        WHERE Province = '黑龙江省' ORDER BY Year, SubjectType, BatchType
    ''').fetchall()
    lines = {}
    for r in rows:
        lines[f"{r['Year']}_{r['SubjectType']}_{r['BatchType']}"] = r['ControlScore']
    js = ('const CONTROL_LINES = ' +
          json.dumps(lines, ensure_ascii=False, separators=(',', ':')) +
          ';\nmodule.exports = CONTROL_LINES;\n')
    path = os.path.join(OUT_DIR, 'control_lines.js')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(js)
    print(f'control_lines.js: {len(lines)} entries')


def main():
    conn = connect()
    rank_lookup = build_rank_lookup(conn)
    os.makedirs(OUT_DIR, exist_ok=True)
    export_admission_data(conn, rank_lookup)
    export_metadata(conn)
    export_control_lines(conn)
    conn.close()
    print('Done.')


if __name__ == '__main__':
    main()
