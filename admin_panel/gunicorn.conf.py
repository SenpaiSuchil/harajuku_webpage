# Gunicorn del panel admin. Un solo proceso: es para una persona y evita sesiones duplicadas.
bind = "0.0.0.0:8100"
workers = 1
threads = 4
timeout = 120
accesslog = "-"
errorlog = "-"
loglevel = "info"
