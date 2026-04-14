"""Staff Blueprint - View assigned tickets, update status, comments"""
from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from app import get_db
from app.auth_helpers import staff_required

staff_bp = Blueprint('staff', __name__, url_prefix='/staff')


@staff_bp.route('/')
@staff_bp.route('/dashboard')
@staff_required
def dashboard():
    db  = get_db()
    cur = db.cursor()
    cur.execute(
        """SELECT s.id, d.name as dept_name
           FROM staff s
           LEFT JOIN departments d ON d.id=s.department_id
           WHERE s.user_id=%s""",
        (session['user_id'],)
    )
    staff = cur.fetchone()

    tickets = []
    if staff:
        cur.execute(
            """SELECT t.*, u.name as student_name
               FROM tickets t JOIN users u ON u.id=t.student_id
               WHERE t.assigned_to_id=%s
               ORDER BY t.created_at DESC""",
            (staff['id'],)
        )
        tickets = [dict(r) for r in cur.fetchall()]

    cur.close()
    stats = {
        'total':         len(tickets),
        'open':          sum(1 for t in tickets if t['status'] == 'Open'),
        'in_progress':   sum(1 for t in tickets if t['status'] == 'In Progress'),
        'resolved':      sum(1 for t in tickets if t['status'] in ('Resolved', 'Closed')),
        'high_priority': sum(1 for t in tickets if t['priority'] == 'High'),
    }
    return render_template('staff/dashboard.html', tickets=tickets, stats=stats,
                           staff=dict(staff) if staff else None)


@staff_bp.route('/tickets/<int:ticket_id>')
@staff_required
def view_ticket(ticket_id):
    db  = get_db()
    cur = db.cursor()
    cur.execute(
        """SELECT t.*, u.name as student_name, d.name as dept_name
           FROM tickets t
           JOIN users u ON u.id=t.student_id
           LEFT JOIN departments d ON d.id=t.department_id
           WHERE t.id=%s""",
        (ticket_id,)
    )
    ticket = cur.fetchone()
    if not ticket:
        flash('Ticket not found.', 'danger')
        cur.close()
        return redirect(url_for('staff.dashboard'))
    ticket = dict(ticket)

    cur.execute(
        """SELECT c.*, u.name as author_name, u.role as author_role
           FROM comments c JOIN users u ON u.id=c.author_id
           WHERE c.ticket_id=%s ORDER BY c.created_at""",
        (ticket_id,)
    )
    comments = [dict(c) for c in cur.fetchall()]
    cur.close()
    return render_template('staff/view_ticket.html', ticket=ticket, comments=comments)


@staff_bp.route('/tickets/<int:ticket_id>/update', methods=['POST'])
@staff_required
def update_ticket(ticket_id):
    db         = get_db()
    cur        = db.cursor()
    new_status = request.form.get('status', '')
    note       = request.form.get('note', '').strip()
    is_internal = 1 if request.form.get('internal') == 'on' else 0

    valid = ['Open', 'In Progress', 'Resolved', 'Closed']
    if new_status in valid:
        if new_status in ('Resolved', 'Closed'):
            cur.execute(
                "UPDATE tickets SET status=%s, resolved_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (new_status, ticket_id)
            )
        else:
            cur.execute(
                "UPDATE tickets SET status=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (new_status, ticket_id)
            )

    if note:
        cur.execute(
            "INSERT INTO comments (content, ticket_id, author_id, is_internal) VALUES (%s,%s,%s,%s)",
            (note, ticket_id, session['user_id'], is_internal)
        )
    db.commit()
    cur.close()
    flash('Ticket updated successfully.', 'success')
    return redirect(url_for('staff.view_ticket', ticket_id=ticket_id))
