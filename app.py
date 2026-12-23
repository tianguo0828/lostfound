# -*- coding: utf-8 -*-
"""应用入口：校园失物招领智能匹配系统

运行：
    pip install -r requirements.txt
    python app.py
浏览器访问 http://127.0.0.1:5000
"""
import os
from datetime import datetime, timedelta

from flask import Flask, render_template, request, redirect, url_for, flash, session

from database import get_conn, init_db
from extractor import extract_fields
from matcher import score_pair, candidate_pool, CONF_THRESHOLD
from notify import push_message

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'lostfound-demo-secret')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

CATEGORIES = ['证件卡类', '电子设备', '雨具', '水杯', '钥匙', '书籍资料', '衣物', '其他']


@app.route('/')
def index():
    """首页列表：支持类别、类型、关键词筛选，按时间或匹配度排序。"""
    cat = request.args.get('cat', '').strip()
    kind = request.args.get('kind', '').strip()
    kw = request.args.get('kw', '').strip()
    order = request.args.get('order', 'time')

    sql = 'SELECT * FROM item WHERE status = 1'
    args = []
    if cat:
        sql += ' AND category = ?'
        args.append(cat)
    if kind:
        sql += ' AND kind = ?'
        args.append(kind)
    if kw:
        sql += ' AND (title LIKE ? OR raw_text LIKE ?)'
        args += ['%' + kw + '%', '%' + kw + '%']
    sql += ' ORDER BY id DESC LIMIT 100'

    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    items = [dict(r) for r in rows]
    if order == 'score':
        items.sort(key=lambda x: x.get('best_score') or 0, reverse=True)
    return render_template('index.html', items=items, categories=CATEGORIES,
                           cat=cat, kind=kind, kw=kw, order=order)


@app.route('/publish', methods=['GET', 'POST'])
def publish():
    """发布失物或招领信息：调用 AI 抽取结构化字段，再做匹配。"""
    if request.method == 'GET':
        return render_template('publish.html', categories=CATEGORIES)

    kind = request.form.get('kind', 'lost')
    title = request.form.get('title', '').strip()
    raw = request.form.get('desc', '').strip()
    contact = request.form.get('contact', '').strip()
    place = request.form.get('place', '').strip()
    student_no = request.form.get('student_no', '').strip()

    if not title or not raw:
        flash('标题和描述不能为空')
        return redirect(url_for('publish'))
    if len(raw) > 500:
        flash('描述请控制在 500 字以内')
        return redirect(url_for('publish'))
    if not student_no.isdigit() or len(student_no) != 10:
        flash('请填写 10 位学号，仅用于身份标识')
        return redirect(url_for('publish'))

    fields, source = extract_fields(raw, place)
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    with get_conn() as conn:
        cur = conn.execute(
            '''INSERT INTO item
               (kind, title, raw_text, category, color, brand, place, happen_time,
                contact, student_no, created_at, status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,1)''',
            (kind, title, raw, fields['category'], fields['color'], fields['brand'],
             fields['place'], fields['time'], contact, student_no, now))
        new_id = cur.lastrowid

    matched = run_match(new_id)
    flash('发布成功，已为你找到 %d 条可能匹配的信息' % len(matched))
    return redirect(url_for('detail', item_id=new_id, matched=1))


def run_match(new_id):
    """对新记录做匹配：粗筛候选集，再逐条打分，超过阈值则写匹配表并推送。"""
    with get_conn() as conn:
        me = dict(conn.execute('SELECT * FROM item WHERE id = ?', (new_id,)).fetchone())
        pool = candidate_pool(conn, me)
        results = []
        for cand in pool:
            s, detail = score_pair(me, cand)
            if s >= CONF_THRESHOLD:
                conn.execute(
                    '''INSERT INTO match_log (item_a, item_b, score, detail, created_at)
                       VALUES (?,?,?,?,?)''',
                    (me['id'], cand['id'], round(s, 3), detail,
                     datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                results.append((cand, s))
        if results:
            best = max(results, key=lambda x: x[1])
            conn.execute('UPDATE item SET best_score = ? WHERE id = ?',
                         (round(best[1], 3), me['id']))
        conn.commit()
    for cand, s in results:
        other = cand['student_no']
        push_message(other, '%s 与你发布的信息可能匹配，匹配度 %.0f%%' % (me['title'], s * 100))
    return results


@app.route('/item/<int:item_id>')
def detail(item_id):
    """详情页：展示结构化字段、原描述和匹配列表。"""
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM item WHERE id = ?', (item_id,)).fetchone()
        if not row:
            flash('记录不存在或已下架')
            return redirect(url_for('index'))
        item = dict(row)
        matches = conn.execute(
            '''SELECT i.*, m.score FROM match_log m
               JOIN item i ON i.id = CASE WHEN m.item_a = ? THEN m.item_b ELSE m.item_a END
               WHERE (m.item_a = ? OR m.item_b = ?) AND i.id != ?
               ORDER BY m.score DESC LIMIT 10''',
            (item_id, item_id, item_id, item_id)).fetchall()
    return render_template('detail.html', item=item,
                           matches=[dict(m) for m in matches])


@app.route('/claim/<int:item_id>', methods=['POST'])
def claim(item_id):
    """认领申请：申请人必须填写只有失主知道的特征。"""
    feature = request.form.get('feature', '').strip()
    applicant = request.form.get('applicant', '').strip()
    if len(feature) < 4:
        flash('请补充物品特征，至少 4 个字，便于核验')
        return redirect(url_for('detail', item_id=item_id))

    with get_conn() as conn:
        conn.execute(
            '''INSERT INTO claim (item_id, applicant, feature, status, created_at)
               VALUES (?,?,?,0,?)''',
            (item_id, applicant or '匿名', feature,
             datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        conn.commit()
    flash('认领申请已提交，等待管理员核验')
    return redirect(url_for('detail', item_id=item_id))


@app.route('/my')
def my_records():
    """我的记录：按学号查看自己发布的信息和站内消息。"""
    student_no = request.args.get('student_no', '').strip()
    items, msgs = [], []
    if student_no:
        with get_conn() as conn:
            items = [dict(r) for r in conn.execute(
                'SELECT * FROM item WHERE student_no = ? ORDER BY id DESC',
                (student_no,)).fetchall()]
            msgs = [dict(r) for r in conn.execute(
                'SELECT * FROM message WHERE student_no = ? ORDER BY id DESC LIMIT 20',
                (student_no,)).fetchall()]
    return render_template('my.html', items=items, msgs=msgs, student_no=student_no)


@app.route('/admin')
def admin():
    """后台：待核验认领、过期条目清理、基础统计。"""
    with get_conn() as conn:
        claims = [dict(r) for r in conn.execute(
            '''SELECT c.*, i.title FROM claim c JOIN item i ON i.id = c.item_id
               WHERE c.status = 0 ORDER BY c.id DESC''').fetchall()]
        stats = {}
        stats['items'] = conn.execute('SELECT COUNT(*) c FROM item').fetchone()['c']
        stats['today'] = conn.execute(
            'SELECT COUNT(*) c FROM item WHERE date(created_at) = date(?)',
            (datetime.now().strftime('%Y-%m-%d'),)).fetchone()['c']
        stats['ok'] = conn.execute(
            'SELECT COUNT(*) c FROM claim WHERE status = 1').fetchone()['c']
        stats['match'] = conn.execute('SELECT COUNT(*) c FROM match_log').fetchone()['c']
    return render_template('admin.html', claims=claims, stats=stats)


@app.route('/admin/claim/<int:claim_id>/<action>')
def handle_claim(claim_id, action):
    """管理员通过或驳回认领。"""
    status = 1 if action == 'pass' else 2
    with get_conn() as conn:
        conn.execute('UPDATE claim SET status = ? WHERE id = ?', (status, claim_id))
        if status == 1:
            row = conn.execute('SELECT item_id FROM claim WHERE id = ?',
                               (claim_id,)).fetchone()
            conn.execute('UPDATE item SET status = 0 WHERE id = ?', (row['item_id'],))
        conn.commit()
    flash('处理完成')
    return redirect(url_for('admin'))


@app.route('/admin/clean')
def clean_expired():
    """清理 60 天前的记录。"""
    deadline = (datetime.now() - timedelta(days=60)).strftime('%Y-%m-%d %H:%M:%S')
    with get_conn() as conn:
        n = conn.execute('DELETE FROM item WHERE created_at < ? AND status = 1',
                         (deadline,)).rowcount
        conn.commit()
    flash('已清理 %d 条过期记录' % n)
    return redirect(url_for('admin'))


@app.template_filter('short_time')
def short_time(v):
    """把时间字符串截成 月-日 时:分。"""
    if not v:
        return ''
    return str(v)[5:16]


if __name__ == '__main__':
    init_db()
    app.run(host='127.0.0.1', port=5000, debug=True)
