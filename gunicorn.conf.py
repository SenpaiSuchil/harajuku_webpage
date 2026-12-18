# gunicorn.conf.py
import multiprocessing
import os

# Dirección donde escucha Gunicorn (dentro del contenedor)
bind = "0.0.0.0:8000"

# Valores moderados para un servidor local; ambos se pueden ajustar por entorno.
workers = int(os.environ.get("GUNICORN_WORKERS", min(4, multiprocessing.cpu_count() + 1)))
threads = int(os.environ.get("GUNICORN_THREADS", 4))

# Reinicia workers cada N requests para evitar fugas de memoria
max_requests = 1000
max_requests_jitter = 50

# Timeout de un worker (segundos)
timeout = 120

# Logs a stdout/stderr para que Docker los capture
log_file = "-"
accesslog = "-"
errorlog = "-"

# Loglevel
loglevel = "info"
