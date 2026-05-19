import sqlite3

DB_NAME = 'passgen.db'

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                birth_date TEXT,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS passwords (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                keyword TEXT NOT NULL,
                generated_password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                command TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS blacklist (
                word TEXT PRIMARY KEY,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

def register_user(user_id: int, username: str, first_name: str, last_name: str):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO users (user_id, username, first_name, last_name)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name
        ''', (user_id, username, first_name, last_name))

def save_user_info(user_id: int, first_name: str, last_name: str, birth_date: str):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            UPDATE users SET first_name = ?, last_name = ?, birth_date = ?
            WHERE user_id = ?
        ''', (first_name, last_name, birth_date, user_id))

def get_user_info(user_id: int):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('SELECT first_name, last_name, birth_date FROM users WHERE user_id = ?', (user_id,))
        row = cur.fetchone()
        return row if row else (None, None, None)

def save_password(user_id: int, keyword: str, password: str):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO passwords (user_id, keyword, generated_password)
            VALUES (?, ?, ?)
        ''', (user_id, keyword, password))

def get_user_history(user_id: int, limit: int = 10):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            SELECT keyword, generated_password, created_at
            FROM passwords
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        ''', (user_id, limit))
        return cur.fetchall()

def log_error(user_id: int, command: str, error: str):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO errors (user_id, command, error_message)
            VALUES (?, ?, ?)
        ''', (user_id, command, str(error)))

def get_statistics():
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        stats = {}
        cur.execute('SELECT COUNT(*) FROM users')
        stats['total_users'] = cur.fetchone()[0]
        cur.execute('SELECT COUNT(*) FROM passwords')
        stats['total_passwords'] = cur.fetchone()[0]
        cur.execute('''
            SELECT COUNT(*) FROM passwords
            WHERE created_at >= datetime('now', '-1 day')
        ''')
        stats['passwords_24h'] = cur.fetchone()[0]
        cur.execute('''
            SELECT COUNT(*) FROM errors
            WHERE created_at >= datetime('now', '-1 day')
        ''')
        stats['errors_24h'] = cur.fetchone()[0]
        return stats

def add_blacklist_word(word: str) -> bool:
    try:
        with sqlite3.connect(DB_NAME) as conn:
            cur = conn.cursor()
            cur.execute('INSERT INTO blacklist (word) VALUES (?)', (word.lower(),))
        return True
    except sqlite3.IntegrityError:
        return False

def remove_blacklist_word(word: str):
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('DELETE FROM blacklist WHERE word = ?', (word.lower(),))

def get_blacklist():
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('SELECT word FROM blacklist ORDER BY added_at DESC')
        return [row[0] for row in cur.fetchall()]
