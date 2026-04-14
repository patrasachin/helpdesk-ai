"""Student Blueprint - Dashboard, ticket creation, chatbot"""
from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from app import get_db
from app.auth_helpers import student_required
from app.ai_utils import analyze_text, chatbot_to_ticket

student_bp = Blueprint('student', __name__, url_prefix='/student')


@student_bp.route('/')
@student_bp.route('/dashboard')
@student_required
def dashboard():
    db  = get_db()
    cur = db.cursor()
    uid = session['user_id']
    cur.execute("SELECT * FROM tickets WHERE student_id=%s ORDER BY created_at DESC", (uid,))
    tickets = [dict(t) for t in cur.fetchall()]
    cur.close()
    stats = {
        'total':       len(tickets),
        'open':        sum(1 for t in tickets if t['status'] == 'Open'),
        'in_progress': sum(1 for t in tickets if t['status'] == 'In Progress'),
        'resolved':    sum(1 for t in tickets if t['status'] in ('Resolved', 'Closed')),
    }
    return render_template('student/dashboard.html', tickets=tickets, stats=stats)


@student_bp.route('/tickets/new', methods=['GET', 'POST'])
@student_required
def new_ticket():
    if request.method == 'POST':
        title         = request.form.get('title', '').strip()
        description   = request.form.get('description', '').strip()
        category      = request.form.get('category', 'General')
        priority      = request.form.get('priority', 'Normal')
        ai_suggestion = request.form.get('ai_suggestion', '')

        if not title or not description:
            flash('Title and description are required.', 'danger')
            return redirect(url_for('student.new_ticket'))

        db  = get_db()
        cur = db.cursor()

        cur.execute("SELECT id FROM departments WHERE category=%s", (category,))
        dept    = cur.fetchone()
        dept_id = dept['id'] if dept else None

        assigned_staff_id = None
        if dept_id:
            cur.execute(
                """SELECT s.id FROM staff s
                   JOIN users u ON u.id = s.user_id
                   WHERE s.department_id=%s AND u.is_active=1
                   LIMIT 1""",
                (dept_id,)
            )
            s = cur.fetchone()
            if s:
                assigned_staff_id = s['id']

        cur.execute(
            """INSERT INTO tickets
               (title, description, category, priority, ai_suggestion,
                student_id, department_id, assigned_to_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (title, description, category, priority, ai_suggestion,
             session['user_id'], dept_id, assigned_staff_id)
        )
        tid           = cur.fetchone()['id']
        ticket_number = f'TKT{tid:05d}'
        cur.execute("UPDATE tickets SET ticket_number=%s WHERE id=%s", (ticket_number, tid))
        db.commit()
        cur.close()

        flash(f'Ticket {ticket_number} submitted successfully!', 'success')
        return redirect(url_for('student.view_ticket', ticket_id=tid))

    return render_template('student/new_ticket.html')


@student_bp.route('/tickets/<int:ticket_id>')
@student_required
def view_ticket(ticket_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute(
        "SELECT * FROM tickets WHERE id=%s AND student_id=%s",
        (ticket_id, session['user_id'])
    )
    ticket = cur.fetchone()
    if not ticket:
        flash('Ticket not found.', 'danger')
        cur.close()
        return redirect(url_for('student.dashboard'))
    ticket = dict(ticket)

    if ticket['department_id']:
        cur.execute("SELECT name FROM departments WHERE id=%s", (ticket['department_id'],))
        dept = cur.fetchone()
        ticket['dept_name'] = dept['name'] if dept else 'Unassigned'
    else:
        ticket['dept_name'] = 'Unassigned'

    if ticket['assigned_to_id']:
        cur.execute(
            "SELECT u.name FROM users u JOIN staff s ON s.user_id=u.id WHERE s.id=%s",
            (ticket['assigned_to_id'],)
        )
        row = cur.fetchone()
        ticket['assignee_name'] = row['name'] if row else 'Pending'
    else:
        ticket['assignee_name'] = 'Pending'

    cur.execute(
        """SELECT c.*, u.name as author_name, u.role as author_role
           FROM comments c JOIN users u ON u.id=c.author_id
           WHERE c.ticket_id=%s AND c.is_internal=0
           ORDER BY c.created_at""",
        (ticket_id,)
    )
    comments = [dict(c) for c in cur.fetchall()]
    cur.close()
    return render_template('student/view_ticket.html', ticket=ticket, comments=comments)


@student_bp.route('/tickets/<int:ticket_id>/comment', methods=['POST'])
@student_required
def add_comment(ticket_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute(
        "SELECT id FROM tickets WHERE id=%s AND student_id=%s",
        (ticket_id, session['user_id'])
    )
    if not cur.fetchone():
        flash('Ticket not found.', 'danger')
        cur.close()
        return redirect(url_for('student.dashboard'))
    content = request.form.get('content', '').strip()
    if content:
        cur.execute(
            "INSERT INTO comments (content, ticket_id, author_id) VALUES (%s,%s,%s)",
            (content, ticket_id, session['user_id'])
        )
        db.commit()
        flash('Reply added.', 'success')
    cur.close()
    return redirect(url_for('student.view_ticket', ticket_id=ticket_id))


@student_bp.route('/chatbot')
@student_required
def chatbot():
    return render_template('student/chatbot.html')
