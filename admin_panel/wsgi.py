"""Punto de entrada de Gunicorn para el panel: gunicorn -c admin_panel/gunicorn.conf.py admin_panel.wsgi:app"""

from admin_panel import create_app

app = create_app()
