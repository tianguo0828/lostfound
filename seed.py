# -*- coding: utf-8 -*-
"""演示数据：生成若干条失物与招领记录，便于截图和测试。

用法：
    python seed.py
"""
from datetime import datetime, timedelta

from database import get_conn, init_db
from extractor import extract_fields
from matcher import score_pair, CONF_THRESHOLD

DEMO = [
    ('lost', '白色华为充电宝', '昨天下午在图书馆三楼丢了一个白色的华为充电宝，上面贴着蓝色贴纸', '图书馆', '13800000001'),
    ('found', '捡到白色充电宝', '今天在图书馆三楼自习室捡到一个白色充电宝，背面有蓝色贴纸，已交到服务台', '图书馆', '13800000002'),
    ('lost', '黑色雨伞一把', '前天中午在二食堂门口丢了一把黑色长柄雨伞，伞柄有点磨损', '二食堂', '13800000003'),
    ('found', '拾到黑色雨伞', '二食堂门口捡到黑色长柄伞，伞柄磨损，放在食堂值班台', '二食堂', '13800000004'),
    ('lost', '校园卡丢失', '今天上午在教学楼丢了一张校园卡，姓名田果，学号尾号1146', '教学楼', '13800000005'),
    ('found', '捡到学生证', '教学楼二楼走廊捡到一张校园卡，已交到学工办', '教学楼', '13800000006'),
    ('found', '白色耳机盒', '体育馆看台捡到白色无线耳机充电盒一个，品牌是小米', '体育馆', '13800000007'),
    ('lost', '高数教材', '上周五在自习室丢了一本高等数学教材，封面写了名字', '实验楼', '13800000008'),
    ('found', '钥匙一串', '宿舍楼下捡到一串钥匙，有三把钥匙和一个小熊挂件', '宿舍楼', '13800000009'),
    ('lost', '红色保温杯', '昨天晚上在操场丢了一个红色保温杯，杯身有划痕', '操场', '13800000010'),
]


def main():
    init_db()
    conn = get_conn()
    base = datetime.now()
    try:
        for i, (kind, title, raw, place, contact) in enumerate(DEMO):
            fields, _ = extract_fields(raw, place)
            created = (base - timedelta(hours=len(DEMO) - i)).strftime('%Y-%m-%d %H:%M:%S')
            cur = conn.execute(
                '''INSERT INTO item (kind, title, raw_text, category, color, brand, place,
                   happen_time, contact, student_no, created_at, status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,1)''',
                (kind, title, raw, fields['category'], fields['color'], fields['brand'],
                 fields['place'], fields['time'], contact, '2026741146', created))
            new_id = cur.lastrowid
            # 与已有记录做一次匹配
            rows = conn.execute(
                'SELECT * FROM item WHERE kind != ? AND id != ?', (kind, new_id)).fetchall()
            best = 0.0
            for r in rows:
                s, detail = score_pair(dict(conn.execute('SELECT * FROM item WHERE id=?',
                                                         (new_id,)).fetchone()), dict(r))
                if s >= CONF_THRESHOLD:
                    conn.execute(
                        'INSERT INTO match_log (item_a, item_b, score, detail, created_at)'
                        ' VALUES (?,?,?,?,?)', (new_id, r['id'], s, detail, created))
                    best = max(best, s)
            if best:
                conn.execute('UPDATE item SET best_score = ? WHERE id = ?', (best, new_id))
        conn.execute("INSERT INTO claim (item_id, applicant, feature, status, created_at)"
                     " VALUES (2,'王小明','充电宝背面贴纸是星星形状的',0,?)",
                     (base.strftime('%Y-%m-%d %H:%M:%S'),))
        conn.execute("INSERT INTO message (student_no, content, is_read, created_at)"
                     " VALUES ('2026741146','白色华为充电宝 与你发布的信息可能匹配，匹配度 86%',0,?)",
                     (base.strftime('%Y-%m-%d %H:%M:%S'),))
        conn.commit()
        print('演示数据已写入，共 %d 条' % len(DEMO))
    finally:
        conn.close()


if __name__ == '__main__':
    main()
