import sqlite3
from datetime import datetime

DB_PATH = "database.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            is_banned BOOLEAN DEFAULT 0,
            ban_issued_by INTEGER,
            ban_issued_at TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS punishments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            duration TEXT,
            issued_by INTEGER NOT NULL,
            issued_at TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1,
            expires_at TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS appeals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            punishment_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            resolved_by INTEGER,
            resolved_at TEXT,
            resolution_reason TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS promocodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            punishment_type TEXT NOT NULL,
            action TEXT NOT NULL,
            action_value INTEGER,
            max_uses INTEGER NOT NULL,
            used_count INTEGER DEFAULT 0,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS temp_admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            issued_by INTEGER NOT NULL,
            issued_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            can_issue BOOLEAN DEFAULT 1,
            can_create_promo BOOLEAN DEFAULT 1,
            is_active BOOLEAN DEFAULT 1
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS log_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            log_type TEXT NOT NULL,
            period_days INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            requested_at TEXT NOT NULL,
            resolved_by INTEGER,
            resolved_at TEXT
        )
    ''')
    conn.commit()
    
    # Добавляем BOSS
    cur.execute('INSERT OR IGNORE INTO users (telegram_id, username) VALUES (?, ?)', (8342362734, "boss"))
    cur.execute('INSERT OR IGNORE INTO users (telegram_id, username) VALUES (?, ?)', (8850479370, "blaner"))
    cur.execute('INSERT OR IGNORE INTO users (telegram_id, username) VALUES (?, ?)', (1729567467, "zemix"))
    conn.commit()
    conn.close()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_user_username(telegram_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT username FROM users WHERE telegram_id = ?', (telegram_id,))
    result = cur.fetchone()
    conn.close()
    return result['username'] if result else str(telegram_id)

def is_boss(user_id):
    return user_id == 8342362734

def is_temp_admin(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        SELECT * FROM temp_admins 
        WHERE user_id = ? AND is_active = 1 AND expires_at > datetime("now")
    ''', (user_id,))
    result = cur.fetchone()
    conn.close()
    return result is not None