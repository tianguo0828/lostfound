# -*- coding: utf-8 -*-
"""匹配算法：字段加权得分 + 文本相似度，输出 0~1 的可解释分数。"""
import difflib
import re

# 各字段权重，合计 1.0
WEIGHTS = {
    'category': 0.30,   # 类别一致是前提
    'color': 0.20,
    'brand': 0.10,
    'place': 0.15,
    'time': 0.10,
    'text': 0.15,       # 原描述文本相似度
}

CONF_THRESHOLD = 0.55   # 低于该分不写入匹配表
TIME_WINDOW_DAYS = 7    # 粗筛时间窗


def _norm(s):
    return re.sub(r'\s+', '', (s or '')).lower()


def text_similarity(a, b):
    """字面相似度，取最长公共子序列比例，避免同义不同字完全失配。"""
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def _field_score(va, vb):
    """单字段得分：完全一致 1，包含关系 0.6，均空不计入分母（返回 None）。"""
    va, vb = _norm(va), _norm(vb)
    if not va or not vb:
        return None
    if va == vb:
        return 1.0
    if va in vb or vb in va:
        return 0.6
    return 0.0


def score_pair(a, b):
    """返回 (总分, 明细字符串)。两个方向相反类型（失物配招领）才计算。"""
    if a['kind'] == b['kind']:
        return 0.0, '类型相同，不参与匹配'

    total, used = 0.0, 0.0
    parts = []
    for field, w in WEIGHTS.items():
        if field == 'text':
            s = text_similarity(a['raw_text'], b['raw_text'])
            total += s * w
            used += w
            parts.append('描述%.2f' % s)
            continue
        s = _field_score(a.get(field), b.get(field))
        if s is None:
            continue
        total += s * w
        used += w
        parts.append('%s%.2f' % (field, s))

    if used < 0.45:      # 可比较字段过少，视为信息不足
        return 0.0, '可比字段不足'
    score = total / used
    return round(score, 3), ' '.join(parts)


def candidate_pool(conn, me, limit=80):
    """粗筛：相反类型、在架、时间窗内，按类别优先排序取前 limit 条。"""
    sql = '''SELECT * FROM item
             WHERE kind != ? AND status = 1 AND id != ?
               AND julianday(?) - julianday(created_at) <= ?
             ORDER BY (category = ?) DESC, id DESC
             LIMIT ?'''
    rows = conn.execute(sql, (me['kind'], me['id'], me['created_at'],
                              TIME_WINDOW_DAYS, me['category'], limit)).fetchall()
    return [dict(r) for r in rows]


if __name__ == '__main__':
    a = {'kind': 'lost', 'raw_text': '丢了一个白色充电宝', 'category': '电子设备',
         'color': '白色', 'brand': '', 'place': '图书馆', 'time': '昨天'}
    b = {'kind': 'found', 'raw_text': '在图书馆捡到白色充电宝一个', 'category': '电子设备',
         'color': '白色', 'brand': '', 'place': '图书馆', 'time': '昨天'}
    print(score_pair(a, b))
