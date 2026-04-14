"""Admin Blueprint - Dashboard, analytics, student registry, tickets, staff management"""
from flask import Blueprint, render_template, redirect, url_for, flash, request, session, jsonify
from werkzeug.security import generate_password_hash
from app import get_db
from app.auth_helpers import admin_required
from app.ai_utils import generate_insights

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


# ── Dashboard ─────────────────────────────────────────────

@admin_bp.route('/')
@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    db  = get_db()
    cur = db.cursor()

    def one(sql, params=()):
        cur.execute(sql, params)
        row = cur.fetchone()
        return list(row.values())[0] if row else 0

    total        = one("SELECT COUNT(*) FROM tickets")
    open_count   = one("SELECT COUNT(*) FROM tickets WHERE status='Open'")
    in_progress  = one("SELECT COUNT(*) FROM tickets WHERE status='In Progress'")
    resolved     = one("SELECT COUNT(*) FROM tickets WHERE status IN ('Resolved','Closed')")
    high_priority= one("SELECT COUNT(*) FROM tickets WHERE priority='High'")

    cur.execute("SELECT category, COUNT(*) as cnt FROM tickets GROUP BY category")
    by_category = {r['category']: r['cnt'] for r in cur.fetchall()}

    cur.execute("SELECT status, COUNT(*) as cnt FROM tickets GROUP BY status")
    by_status = {r['status']: r['cnt'] for r in cur.fetchall()}

    cur.execute("SELECT priority, COUNT(*) as cnt FROM tickets GROUP BY priority")
    by_priority = {r['priority']: r['cnt'] for r in cur.fetchall()}

    cur.execute(
        """SELECT t.*, u.name as student_name FROM tickets t
           JOIN users u ON u.id=t.student_id
           ORDER BY t.created_at DESC LIMIT 10"""
    )
    recent_tickets = [dict(r) for r in cur.fetchall()]

    total_students = one("SELECT COUNT(*) FROM users WHERE role='student'")
    total_staff    = one("SELECT COUNT(*) FROM users WHERE role='staff'")
    cur.close()

    stats = {
        'total': total, 'open_count': open_count, 'in_progress': in_progress,
        'resolved_count': resolved, 'high_priority_count': high_priority,
        'by_category': by_category, 'by_status': by_status,
        'total_students': total_students, 'total_staff': total_staff,
    }
    ai_insights = generate_insights(stats)
    return render_template('admin/dashboard.html',
                           stats=stats, by_category=by_category,
                           by_status=by_status, by_priority=by_priority,
                           recent_tickets=recent_tickets, ai_insights=ai_insights)


# ── Student Registry ──────────────────────────────────────

@admin_bp.route('/students')
@admin_required
def students():
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM student_records ORDER BY student_id")
    records = [dict(r) for r in cur.fetchall()]
    cur.close()
    return render_template('admin/students.html', records=records)


@admin_bp.route('/students/add', methods=['POST'])
@admin_required
def add_student():
    sid    = request.form.get('student_id', '').strip().upper()
    name   = request.form.get('name', '').strip()
    branch = request.form.get('branch', '').strip()
    room   = request.form.get('room_number', '').strip()
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM student_records WHERE student_id=%s", (sid,))
    if cur.fetchone():
        flash('Student ID already exists.', 'warning')
    elif not sid or not name:
        flash('Student ID and name are required.', 'danger')
    else:
        cur.execute(
            "INSERT INTO student_records (student_id, name, branch, room_number) VALUES (%s,%s,%s,%s)",
            (sid, name, branch, room)
        )
        db.commit()
        flash(f'Student {sid} added to registry.', 'success')
    cur.close()
    return redirect(url_for('admin.students'))


@admin_bp.route('/students/delete/<int:record_id>', methods=['POST'])
@admin_required
def delete_student(record_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM student_records WHERE id=%s", (record_id,))
    rec = cur.fetchone()
    if rec and not rec['is_registered']:
        cur.execute("DELETE FROM student_records WHERE id=%s", (record_id,))
        db.commit()
        flash('Student record deleted.', 'info')
    else:
        flash('Cannot delete a registered student.', 'warning')
    cur.close()
    return redirect(url_for('admin.students'))


# ── Staff Management ──────────────────────────────────────

@admin_bp.route('/staff')
@admin_required
def staff():
    db  = get_db()
    cur = db.cursor()
    cur.execute(
        """SELECT u.id as user_id, u.name, u.email, u.is_active,
                  s.id as staff_id, s.employee_id, s.department_id,
                  d.name as dept_name, d.category as dept_category
           FROM users u
           JOIN staff s ON s.user_id = u.id
           LEFT JOIN departments d ON d.id = s.department_id
           WHERE u.role = 'staff'
           ORDER BY u.name"""
    )
    staff_list = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT * FROM departments ORDER BY name")
    departments = [dict(d) for d in cur.fetchall()]
    cur.close()
    return render_template('admin/staff.html', staff_list=staff_list, departments=departments)


@admin_bp.route('/staff/add', methods=['POST'])
@admin_required
def add_staff():
    name        = request.form.get('name', '').strip()
    email       = request.form.get('email', '').strip().lower()
    dept_id     = request.form.get('department_id', '').strip()
    employee_id = request.form.get('employee_id', '').strip() or None
    password    = request.form.get('password', '')
    db  = get_db()
    cur = db.cursor()

    if not name or not email or not password:
        flash('Name, email, and password are required.', 'danger')
        cur.close(); return redirect(url_for('admin.staff'))
    if len(password) < 6:
        flash('Password must be at least 6 characters.', 'danger')
        cur.close(); return redirect(url_for('admin.staff'))
    cur.execute("SELECT id FROM users WHERE email=%s", (email,))
    if cur.fetchone():
        flash('Email address already in use.', 'warning')
        cur.close(); return redirect(url_for('admin.staff'))
    if employee_id:
        cur.execute("SELECT id FROM staff WHERE employee_id=%s", (employee_id,))
        if cur.fetchone():
            flash('Employee ID already exists.', 'warning')
            cur.close(); return redirect(url_for('admin.staff'))

    cur.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (%s,%s,%s,%s) RETURNING id",
        (name, email, generate_password_hash(password), 'staff')
    )
    uid = cur.fetchone()['id']
    if not employee_id:
        employee_id = f'EMP{uid:03d}'
    cur.execute(
        "INSERT INTO staff (user_id, department_id, employee_id) VALUES (%s,%s,%s)",
        (uid, int(dept_id) if dept_id else None, employee_id)
    )
    db.commit()
    cur.close()
    flash(f'Staff member {name} ({employee_id}) added successfully.', 'success')
    return redirect(url_for('admin.staff'))


@admin_bp.route('/staff/reset-password', methods=['POST'])
@admin_required
def reset_staff_password():
    user_id      = request.form.get('user_id', '').strip()
    new_password = request.form.get('new_password', '')
    confirm      = request.form.get('confirm_password', '')
    if not user_id or not new_password:
        flash('Missing required fields.', 'danger')
        return redirect(url_for('admin.staff'))
    if new_password != confirm:
        flash('Passwords do not match.', 'danger')
        return redirect(url_for('admin.staff'))
    if len(new_password) < 6:
        flash('Password must be at least 6 characters.', 'danger')
        return redirect(url_for('admin.staff'))
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, name FROM users WHERE id=%s AND role='staff'", (user_id,))
    user = cur.fetchone()
    if not user:
        flash('Staff member not found.', 'danger')
        cur.close(); return redirect(url_for('admin.staff'))
    cur.execute(
        "UPDATE users SET password_hash=%s WHERE id=%s",
        (generate_password_hash(new_password), int(user_id))
    )
    db.commit()
    cur.close()
    flash(f"Password updated for {user['name']}.", 'success')
    return redirect(url_for('admin.staff'))


@admin_bp.route('/staff/toggle/<int:user_id>', methods=['POST'])
@admin_required
def toggle_staff(user_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, name, is_active FROM users WHERE id=%s AND role='staff'", (user_id,))
    user = cur.fetchone()
    if not user:
        flash('Staff member not found.', 'danger')
        cur.close(); return redirect(url_for('admin.staff'))
    new_status = 0 if user['is_active'] else 1
    cur.execute("UPDATE users SET is_active=%s WHERE id=%s", (new_status, user_id))
    db.commit()
    cur.close()
    action = 'activated' if new_status else 'deactivated'
    flash(f"{user['name']} has been {action}.", 'success')
    return redirect(url_for('admin.staff'))


@admin_bp.route('/staff/delete/<int:user_id>', methods=['POST'])
@admin_required
def delete_staff(user_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, name FROM users WHERE id=%s AND role='staff'", (user_id,))
    user = cur.fetchone()
    if not user:
        flash('Staff member not found.', 'danger')
        cur.close(); return redirect(url_for('admin.staff'))
    cur.execute(
        "SELECT COUNT(*) as cnt FROM tickets t JOIN staff s ON s.id=t.assigned_to_id WHERE s.user_id=%s",
        (user_id,)
    )
    assigned = cur.fetchone()['cnt']
    if assigned > 0:
        flash(f'Cannot delete {user["name"]} — {assigned} ticket(s) assigned. Reassign first.', 'warning')
        cur.close(); return redirect(url_for('admin.staff'))
    cur.execute("DELETE FROM staff WHERE user_id=%s", (user_id,))
    cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
    db.commit()
    cur.close()
    flash(f"Staff member {user['name']} deleted.", 'info')
    return redirect(url_for('admin.staff'))


# ── All Tickets ───────────────────────────────────────────

@admin_bp.route('/tickets')
@admin_required
def tickets():
    db       = get_db()
    cur      = db.cursor()
    status_f   = request.args.get('status', '')
    category_f = request.args.get('category', '')
    priority_f = request.args.get('priority', '')
    search     = request.args.get('search', '')

    query  = """SELECT t.*, u.name as student_name, su.name as assignee_name
                FROM tickets t
                JOIN users u ON u.id=t.student_id
                LEFT JOIN staff s ON s.id=t.assigned_to_id
                LEFT JOIN users su ON su.id=s.user_id
                WHERE 1=1"""
    params = []
    if status_f:
        query += " AND t.status=%s";    params.append(status_f)
    if category_f:
        query += " AND t.category=%s";  params.append(category_f)
    if priority_f:
        query += " AND t.priority=%s";  params.append(priority_f)
    if search:
        query += " AND (t.title ILIKE %s OR t.ticket_number ILIKE %s)"
        params += [f'%{search}%', f'%{search}%']
    query += " ORDER BY t.created_at DESC"

    cur.execute(query, params)
    ticket_list = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT DISTINCT category FROM tickets")
    categories = [r['category'] for r in cur.fetchall()]
    cur.close()

    return render_template('admin/tickets.html', tickets=ticket_list,
                           categories=categories,
                           filters={'status': status_f, 'category': category_f,
                                    'priority': priority_f, 'search': search})


@admin_bp.route('/tickets/<int:ticket_id>')
@admin_required
def view_ticket(ticket_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute(
        """SELECT t.*, u.name as student_name, d.name as dept_name, su.name as assignee_name
           FROM tickets t
           JOIN users u ON u.id=t.student_id
           LEFT JOIN departments d ON d.id=t.department_id
           LEFT JOIN staff s ON s.id=t.assigned_to_id
           LEFT JOIN users su ON su.id=s.user_id
           WHERE t.id=%s""",
        (ticket_id,)
    )
    row = cur.fetchone()
    if not row:
        flash('Ticket not found.', 'danger')
        cur.close(); return redirect(url_for('admin.tickets'))
    ticket = dict(row)

    cur.execute(
        """SELECT c.*, u.name as author_name, u.role as author_role
           FROM comments c JOIN users u ON u.id=c.author_id
           WHERE c.ticket_id=%s ORDER BY c.created_at""",
        (ticket_id,)
    )
    comments = [dict(c) for c in cur.fetchall()]

    cur.execute(
        """SELECT s.id, u.name, d.name as dept_name
           FROM staff s JOIN users u ON u.id=s.user_id
           LEFT JOIN departments d ON d.id=s.department_id
           WHERE u.is_active=1"""
    )
    all_staff = [dict(s) for s in cur.fetchall()]
    cur.close()
    return render_template('admin/view_ticket.html',
                           ticket=ticket, comments=comments, all_staff=all_staff)


@admin_bp.route('/tickets/<int:ticket_id>/assign', methods=['POST'])
@admin_required
def assign_ticket(ticket_id):
    db      = get_db()
    cur     = db.cursor()
    staff_id = request.form.get('staff_id', '').strip()
    if staff_id:
        cur.execute("UPDATE tickets SET assigned_to_id=%s WHERE id=%s", (int(staff_id), ticket_id))
        db.commit()
        flash('Ticket assigned successfully.', 'success')
    cur.close()
    return redirect(url_for('admin.view_ticket', ticket_id=ticket_id))


# ── Chart Data API ────────────────────────────────────────

@admin_bp.route('/api/chart-data')
@admin_required
def chart_data():
    db  = get_db()
    cur = db.cursor()
    cur.execute("SELECT category, COUNT(*) as cnt FROM tickets GROUP BY category")
    cats = {r['category']: r['cnt'] for r in cur.fetchall()}
    cur.execute("SELECT status, COUNT(*) as cnt FROM tickets GROUP BY status")
    statuses = {r['status']: r['cnt'] for r in cur.fetchall()}
    cur.execute("SELECT priority, COUNT(*) as cnt FROM tickets GROUP BY priority")
    priorities = {r['priority']: r['cnt'] for r in cur.fetchall()}
    cur.close()
    return jsonify({'categories': cats, 'statuses': statuses, 'priorities': priorities})
