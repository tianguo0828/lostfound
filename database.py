# -*- coding: utf-8 -*-
"""数据库访问与初始化：SQLite 单文件存储，四张表。"""
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'lostfound.db')

SCHEMA = '''
CREATE TABLE IF NOT EXISTS item (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,          -- lost 失物 / found 招领
    title       TEXT NOT NULL,
    raw_text    TEXT NOT NULL,          -- 用户原始描述
    category    TEXT,                   -- AI 抽取：类别
    color       TEXT,                   -- AI 抽取：颜色
    brand       TEXT,                   -- AI 抽取：品牌
    place       TEXT,                   -- AI 抽取：地点
    happen_time TEXT,                   -- AI 抽取：时间
    contact     TEXT,
    student_no  TEXT,
    best_score  REAL DEFAULT 0,
    status      INTEGER DEFAULT 1,      -- 1 在架 / 0 已认领
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS match_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    item_a     INTEGER NOT NULL,
    item_b     INTEGER NOT NULL,
    score      REAL NOT NULL,
    detail     TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS claim (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id    INTEGER NOT NULL,
    applicant  TEXT,
    feature    TEXT NOT NULL,           -- 只有失主知道的特征
    status     INTEGER DEFAULT 0,       -- 0 待核验 / 1 通过 / 2 驳回
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS message (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_no TEXT NOT NULL,
    content    TEXT NOT NULL,
    is_read    INTEGER DEFAULT 0,
    created_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_item_cat  ON item(category);
CREATE INDEX IF NOT EXISTS idx_item_time ON item(created_at);
CREATE INDEX IF NOT EXISTS idx_match_a   ON match_log(item_a);
'''


def get_conn():
    """返回带 Row 工厂的连接，支持 with 语句自动提交与关闭。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def init_db():
    """建表；表已存在则跳过。"""
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


if __name__ == '__main__':
    init_db()
    print('数据库已初始化：', DB_PATH)
