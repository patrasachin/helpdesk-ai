"""
Student Support Ticket System
Entry point — run with: python run.py
"""
from app import create_app

app = create_app()

if __name__ == '__main__':
    print("\n" + "="*55)
    print("  🎓 Student Support Ticket System")
    print("  🚀 Running at: http://localhost:5000")
    print("  📧 Admin:   admin@college.edu  / admin123")
    print("  👔 Staff:   tech@college.edu   / staff123")
    print("  🎓 Students: Register with ID STU001–STU005")
    print("="*55 + "\n")
    app.run(debug=True, port=5000)
