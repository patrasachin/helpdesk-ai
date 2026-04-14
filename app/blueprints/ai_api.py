"""AI API Blueprint - AJAX endpoints for AI features"""
from flask import Blueprint, request, jsonify, session
from app.auth_helpers import login_required
from app.ai_utils import analyze_text, chatbot_to_ticket

ai_bp = Blueprint('ai', __name__, url_prefix='/api/ai')


@ai_bp.route('/analyze', methods=['POST'])
@login_required
def analyze():
    data = request.get_json() or {}
    description = data.get('description', '').strip()
    if not description:
        return jsonify({'error': 'Description required'}), 400
    result = analyze_text(description)
    return jsonify(result)


@ai_bp.route('/chat', methods=['POST'])
@login_required
def chat():
    data = request.get_json() or {}
    message = data.get('message', '').strip()
    if not message:
        return jsonify({'error': 'Message required'}), 400
    result = chatbot_to_ticket(message)
    return jsonify(result)
