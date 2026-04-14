"""Authentication Blueprint - Login, Register, Logout"""
from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from werkzeug.security import generate_password_hash, check_password_hash
from app import get_db

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return _redirect_by_role(session.get('role'))

    active_role = request.args.get('role', 'student')
    if active_role not in ('student', 'staff', 'admin'):
        active_role = 'student'

    if request.method == 'POST':
        email     = request.form.get('email', '').strip()
        password  = request.form.get('password', '')
        role_hint = request.form.get('role_hint', 'student')
        db  = get_db()
        cur = db.cursor()
        cur.execute("SELECT * FROM users WHERE email=%s AND is_active=1", (email,))
        user = cur.fetchone()
        cur.close()

        if user and check_password_hash(user['password_hash'], password):
            if role_hint != user['role']:
                flash(f'This account is not a {role_hint} account. Use the correct portal.', 'warning')
                return render_template('auth/login.html', active_role=role_hint)
            session.clear()
            session['user_id']   = user['id']
            session['user_name'] = user['name']
            session['role']      = user['role']
            flash(f"Welcome back, {user['name']}!", 'success')
            return _redirect_by_role(user['role'])
        else:
            flash('Invalid email or password.', 'danger')

    return render_template('auth/login.html', active_role=active_role)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if session.get('user_id'):
        return _redirect_by_role(session.get('role'))

    if request.method == 'POST':
        student_id = request.form.get('student_id', '').strip().upper()
        name       = request.form.get('name', '').strip()
        email      = request.form.get('email', '').strip()
        password   = request.form.get('password', '')
        confirm    = request.form.get('confirm_password', '')
        db  = get_db()
        cur = db.cursor()

        cur.execute("SELECT * FROM student_records WHERE student_id=%s", (student_id,))
        record = cur.fetchone()
        if not record:
            flash('Student ID not found in registry. Contact admin.', 'danger')
            cur.close()
            return render_template('auth/register.html')
        if record['is_registered']:
            flash('This Student ID already has an account. Please login.', 'warning')
            cur.close()
            return render_template('auth/register.html')
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        if cur.fetchone():
            flash('Email already in use.', 'danger')
            cur.close()
            return render_template('auth/register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            cur.close()
            return render_template('auth/register.html')
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            cur.close()
            return render_template('auth/register.html')

        cur.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (%s,%s,%s,%s) RETURNING id",
            (name, email, generate_password_hash(password), 'student')
        )
        uid = cur.fetchone()['id']
        cur.execute(
            "INSERT INTO student_profiles (user_id, student_id, branch, room_number) VALUES (%s,%s,%s,%s)",
            (uid, student_id, record['branch'], record['room_number'])
        )
        cur.execute(
            "UPDATE student_records SET is_registered=1 WHERE student_id=%s", (student_id,)
        )
        db.commit()
        cur.close()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('auth.login', role='student'))

    return render_template('auth/register.html')


@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('main.landing'))


def _redirect_by_role(role):
    if role == 'admin':
        return redirect(url_for('admin.dashboard'))
    elif role == 'staff':
        return redirect(url_for('staff.dashboard'))
    return redirect(url_for('student.dashboard'))
