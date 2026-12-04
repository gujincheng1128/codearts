import sqlite3
import sys
import os
from contextlib import contextmanager


APP_VERSION = "v1.2"


def get_db_path():
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "gaokao.db")


@contextmanager
def get_db():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS school (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                city TEXT,
                level TEXT,
                type TEXT,
                nature TEXT,
                belong TEXT,
                tags TEXT,
                founded_year TEXT
            );

            CREATE TABLE IF NOT EXISTS major (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                code TEXT,
                year TEXT,
                degree TEXT,
                salary TEXT,
                category TEXT,
                male_ratio REAL DEFAULT 0,
                female_ratio REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS school_major (
                school_id INTEGER NOT NULL,
                major_id INTEGER NOT NULL,
                PRIMARY KEY (school_id, major_id)
            );

            CREATE TABLE IF NOT EXISTS favorite (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL CHECK(type IN ('school','major')),
                target_id INTEGER NOT NULL,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                UNIQUE(type, target_id)
            );

            CREATE TABLE IF NOT EXISTS crawl_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS score (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                school_id INTEGER NOT NULL,
                special_id INTEGER NOT NULL,
                year INTEGER NOT NULL,
                type TEXT,
                batch TEXT,
                sp_name TEXT,
                zslx_name TEXT,
                local_batch_name TEXT,
                min_score TEXT,
                max_score TEXT,
                average TEXT,
                min_section TEXT,
                lq_num TEXT,
                info TEXT,
                sg_name TEXT,
                sg_info TEXT,
                UNIQUE(school_id, special_id, year, type, batch, zslx_name)
            );
        """)


def search_schools(keyword="", tag="", city="", type_=""):
    with get_db() as db:
        sql = "SELECT * FROM school WHERE 1=1"
        params = []
        if keyword:
            sql += " AND (name LIKE ? OR city LIKE ?)"
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        if tag:
            sql += " AND tags LIKE ?"
            params.append(f"%{tag}%")
        if city:
            sql += " AND city LIKE ?"
            params.append(f"%{city}%")
        if type_:
            sql += " AND type = ?"
            params.append(type_)
        sql += " ORDER BY name"
        return [dict(r) for r in db.execute(sql, params).fetchall()]


def get_school_detail(school_id):
    with get_db() as db:
        school = db.execute("SELECT * FROM school WHERE id=?", (school_id,)).fetchone()
        if not school:
            return None
        majors = db.execute("""
            SELECT m.* FROM major m
            JOIN school_major sm ON sm.major_id = m.id
            WHERE sm.school_id = ?
            ORDER BY m.name
        """, (school_id,)).fetchall()
        result = dict(school)
        result["majors"] = [dict(m) for m in majors]
        return result


def search_majors(keyword="", category="", sort_by="name", sort_order="ASC"):
    with get_db() as db:
        allowed_sort = {"name", "salary", "year"}
        if sort_by not in allowed_sort:
            sort_by = "name"
        if sort_order.upper() not in ("ASC", "DESC"):
            sort_order = "ASC"
        sql = f"SELECT * FROM major WHERE 1=1"
        params = []
        if keyword:
            sql += " AND (name LIKE ? OR code LIKE ?)"
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += f" ORDER BY {sort_by} {sort_order}"
        return [dict(r) for r in db.execute(sql, params).fetchall()]


def get_major_detail(major_id):
    with get_db() as db:
        major = db.execute("SELECT * FROM major WHERE id=?", (major_id,)).fetchone()
        if not major:
            return None
        schools = db.execute("""
            SELECT s.* FROM school s
            JOIN school_major sm ON sm.school_id = s.id
            WHERE sm.major_id = ?
            ORDER BY s.name
        """, (major_id,)).fetchall()
        result = dict(major)
        result["schools"] = [dict(s) for s in schools]
        return result


def get_hot_schools(limit=10):
    with get_db() as db:
        rows = db.execute("""
            SELECT id, name, city, tags FROM school
            ORDER BY id LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]


def get_hot_majors(limit=8):
    with get_db() as db:
        rows = db.execute("""
            SELECT id, name, salary FROM major
            ORDER BY CAST(REPLACE(REPLACE(salary,'元',''),',','') AS INTEGER) DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]


def toggle_favorite(type_, target_id):
    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM favorite WHERE type=? AND target_id=?",
            (type_, target_id)
        ).fetchone()
        if existing:
            db.execute("DELETE FROM favorite WHERE id=?", (existing["id"],))
            return False
        else:
            db.execute(
                "INSERT INTO favorite(type,target_id) VALUES(?,?)",
                (type_, target_id)
            )
            return True


def is_favorite(type_, target_id):
    with get_db() as db:
        row = db.execute(
            "SELECT 1 FROM favorite WHERE type=? AND target_id=?",
            (type_, target_id)
        ).fetchone()
        return row is not None


def get_favorites():
    with get_db() as db:
        schools = db.execute("""
            SELECT s.* FROM school s
            JOIN favorite f ON f.target_id = s.id AND f.type = 'school'
            ORDER BY f.created_at DESC
        """).fetchall()
        majors = db.execute("""
            SELECT m.* FROM major m
            JOIN favorite f ON f.target_id = m.id AND f.type = 'major'
            ORDER BY f.created_at DESC
        """).fetchall()
        return [dict(s) for s in schools], [dict(m) for m in majors]


def batch_insert_scores(scores):
    with get_db() as db:
        db.executemany("""
            INSERT OR IGNORE INTO score
                (school_id, special_id, year, type, batch, sp_name, zslx_name,
                 local_batch_name, min_score, max_score, average, min_section,
                 lq_num, info, sg_name, sg_info)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, scores)


def get_school_scores(school_id):
    with get_db() as db:
        rows = db.execute("""
            SELECT * FROM score WHERE school_id = ?
            ORDER BY year DESC, sp_name
        """, (school_id,)).fetchall()
        return [dict(r) for r in rows]


def clear_all_data():
    with get_db() as db:
        db.execute("DELETE FROM score")
        db.execute("DELETE FROM school_major")
        db.execute("DELETE FROM school")
        db.execute("DELETE FROM major")
        db.execute("DELETE FROM favorite")


def get_crawl_state(key):
    with get_db() as db:
        row = db.execute("SELECT value FROM crawl_state WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None


def set_crawl_state(key, value):
    with get_db() as db:
        db.execute("INSERT OR REPLACE INTO crawl_state(key, value) VALUES (?, ?)", (key, str(value)))


def clear_crawl_state():
    with get_db() as db:
        db.execute("DELETE FROM crawl_state")


def batch_insert_schools(schools):
    with get_db() as db:
        db.executemany(
            "INSERT OR REPLACE INTO school(id,name,city,level,type,nature,belong,tags,founded_year) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            schools
        )


def batch_insert_majors(majors):
    with get_db() as db:
        db.executemany(
            "INSERT OR REPLACE INTO major(id,name,code,year,degree,salary,category,male_ratio,female_ratio) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            majors
        )


def batch_insert_school_major(relations):
    with get_db() as db:
        db.executemany(
            "INSERT OR IGNORE INTO school_major(school_id,major_id) VALUES(?,?)",
            relations
        )
