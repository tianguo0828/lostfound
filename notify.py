# -*- coding: utf-8 -*-
"""站内通知：写入 message 表，页面顶部提示。"""
from datetime import datetime

from database import get_conn


def push_message(student_no, content):
    """给指定学号写一条站内消息。学号为空或格式异常时静默跳过。"""
    if not student_no or not str(student_no).isdigit():
        return False
    conn = get_conn()
    try:
        conn.execute(
            'INSERT INTO message (student_no, content, is_read, created_at) VALUES (?,?,0,?)',
            (student_no, content, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        conn.commit()
        return True
    finally:
        conn.close()
