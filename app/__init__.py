"""
Student Support Ticket System
Flask Application Factory — PostgreSQL version
"""
import os
import psycopg2
import psycopg2.extras
from flask import Flask, g


def get_db():
    """Return a PostgreSQL connection for the current request."""
    if 'db' not in g:
        g.db = psycopg2.connect(
            os.environ['DATABASE_URL'],
            cursor_factory=psycopg2.extras.RealDictCursor
        )
        g.db.autocommit = False
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-2024')
    app.config['GROQ_API_KEY'] = os.environ.get('GROQ_API_KEY', '')

    app.teardown_appcontext(close_db)

    from app.blueprints.main import main_bp
    from app.blueprints.auth import auth_bp
    from app.blueprints.student import student_bp
    from app.blueprints.staff import staff_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.ai_api import ai_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ai_bp)

    with app.app_context():
        init_db()
        seed_data()

    return app


def init_db():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT,
        role TEXT NOT NULL DEFAULT 'student',
        is_active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS student_records (
        id SERIAL PRIMARY KEY,
        student_id TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        branch TEXT,
        room_number TEXT,
        is_registered INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS student_profiles (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id),
        student_id TEXT UNIQUE NOT NULL,
        branch TEXT,
        room_number TEXT
    );

    CREATE TABLE IF NOT EXISTS departments (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        category TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS staff (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id),
        department_id INTEGER REFERENCES departments(id),
        employee_id TEXT UNIQUE
    );

    CREATE TABLE IF NOT EXISTS tickets (
        id SERIAL PRIMARY KEY,
        ticket_number TEXT UNIQUE,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        category TEXT DEFAULT 'General',
        priority TEXT DEFAULT 'Normal',
        status TEXT DEFAULT 'Open',
        ai_suggestion TEXT,
        student_id INTEGER NOT NULL REFERENCES users(id),
        department_id INTEGER REFERENCES departments(id),
        assigned_to_id INTEGER REFERENCES staff(id),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        resolved_at TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS comments (
        id SERIAL PRIMARY KEY,
        content TEXT NOT NULL,
        ticket_id INTEGER NOT NULL REFERENCES tickets(id),
        author_id INTEGER NOT NULL REFERENCES users(id),
        is_internal INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    db.commit()
    cur.close()


def seed_data():
    from werkzeug.security import generate_password_hash
    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT COUNT(*) as cnt FROM departments")
    if cur.fetchone()['cnt'] == 0:
        depts = [
            ('Technical Support', 'Technical'),
            ('Hostel Management', 'Hostel'),
            ('Academic Affairs', 'Academic'),
            ('Library Services', 'Library'),
            ('Transport', 'Transport'),
            ('General', 'General'),
        ]
        cur.executemany(
            "INSERT INTO departments (name, category) VALUES (%s, %s)", depts
        )
        db.commit()

    cur.execute("SELECT id FROM users WHERE email=%s", ('admin@college.edu',))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (%s,%s,%s,%s)",
            ('System Admin', 'admin@college.edu', generate_password_hash('admin123'), 'admin')
        )
        db.commit()

    cur.execute("SELECT COUNT(*) as cnt FROM users WHERE role='staff'")
    if cur.fetchone()['cnt'] == 0:
        staff_seed = [
            ('Tech Support Team',  'tech@college.edu',     'Technical'),
            ('Hostel Warden',      'hostel@college.edu',   'Hostel'),
            ('Academic Office',    'academic@college.edu', 'Academic'),
        ]
        for name, email, dept_cat in staff_seed:
            cur.execute("SELECT id FROM departments WHERE category=%s", (dept_cat,))
            dept = cur.fetchone()
            cur.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (%s,%s,%s,%s) RETURNING id",
                (name, email, generate_password_hash('staff123'), 'staff')
            )
            uid = cur.fetchone()['id']
            emp_id = f'EMP{uid:03d}'
            cur.execute(
                "INSERT INTO staff (user_id, department_id, employee_id) VALUES (%s,%s,%s)",
                (uid, dept['id'] if dept else 1, emp_id)
            )
        db.commit()

    cur.execute("SELECT COUNT(*) as cnt FROM student_records")
    if cur.fetchone()['cnt'] == 0:
        students = [
            ('STU001', 'Aarav Sharma', 'CSE',   'A-101'),
            ('STU002', 'Priya Patel',  'ECE',   'B-202'),
            ('STU003', 'Rohan Mehta',  'ME',    'C-303'),
            ('STU004', 'Sneha Roy',    'CSE',   'A-105'),
            ('STU005', 'Amit Kumar',   'Civil', 'B-210'),
        ]
        cur.executemany(
            "INSERT INTO student_records (student_id, name, branch, room_number) VALUES (%s,%s,%s,%s)",
            students
        )
        db.commit()

    cur.close()
