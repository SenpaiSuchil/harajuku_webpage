# Runbook de Despliegue a Producción - Harajuku GDL

> La carga de contenido y el acceso administrativo vigentes están en [ADMIN_RUNBOOK.md](ADMIN_RUNBOOK.md). Las secciones antiguas de este documento que usan `mc`, `psycopg2` o exposición pública del bucket no deben ejecutarse.

**Versión:** 1.0.0  
**Fecha:** 2026-12-17  
**Autor:** Equipo de Operaciones

---

## Tabla de Contenidos

1. [Pre-requisitos](#pre-requisitos)
2. [Preparación del Ambiente](#preparación-del-ambiente)
3. [Despliegue de Infraestructura](#despliegue-de-infraestructura)
4. [Carga de Contenido Inicial](#carga-de-contenido-inicial)
5. [Configuración de Cloudflare Tunnel](#configuración-de-cloudflare-tunnel)
6. [Verificación y Monitoreo](#verificación-y-monitoreo)
7. [Operación Diaria](#operación-diaria)
8. [Mantenimiento y Backups](#mantenimiento-y-backups)
9. [Escalabilidad](#escalabilidad)
10. [Troubleshooting](#troubleshooting)
11. [Checklist de Seguridad](#checklist-de-seguridad)

---

## 1. Pre-requisitos

### Sistema Requerido

| Requisito | Mínimo | Recomendado |
|-----------|--------|-------------|
| CPU | 2 núcleos | 4 núcleos |
| RAM | 2 GB | 4 GB |
| Disco | 20 GB | 50 GB SSD |
| OS | Linux (Ubuntu 22.04+) |  |
| Docker | 24.0+ |  |
| Docker Compose | 2.20+ |  |

### Software Necesario

```bash
# Verificar versiones
docker --version        # >= 24.0
docker compose version  # >= 2.20
mc --version            # MinIO Client >= RELEASE.2023-05-18T01-47-58Z
```

### Archivos Necesarios

Antes del despliegue, asegurar que existan:

```
harajuku_webpage/
├── docker-compose.production.yml
├── docker-compose.yml  # (modificado para producción)
├── .env.production     # (generado)
├── init-db.sql
├── init-minio.sh
├── Dockerfile
├── gunicorn.conf.py
├── requirements.txt
├── static/             # contenido actual
├── templates/          # plantillas Jinja
└── config/
    └── cloudflared/  # token de tunnel
```

---

## 2. Preparación del Ambiente

### Paso 1: Clonar el Repositorio

```bash
# En el servidor de producción
cd /var/www
git clone <REPO_URL> harajuku_webpage
cd harajuku_webpage

# Crear rama de producción
git checkout -b production
git branch --set-upstream-to=origin/production production
```

### Paso 2: Configurar Variables de Entorno

```bash
# Copiar ejemplo y editar
cp .env.production.example .env.production

# Editar con contraseñas seguras
nano .env.production
```

**Generar contraseñas seguras:**

```bash
# PostgreSQL password (mínimo 20 caracteres)
openssl rand -base64 32 | cut -c1-30 | passwd --stdin

# MinIO root password (mínimo 20 caracteres)
openssl rand -base64 32 | cut -c1-30 | passwd --stdin

# MinIO service key (mínimo 20 caracteres)
openssl rand -base64 32 | cut -c1-30 | passwd --stdin

# MinIO secret (mínimo 30 caracteres)
openssl rand -base64 50 | cut -c1-40 | passwd --stdin
```

### Paso 3: Configurar Cloudflare Tunnel

```bash
# Instalar cloudflared
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb -o cloudflared.deb
sudo dpkg -i cloudflared.deb

# Autenticar con tu cuenta
cloudflared tunnel login

# Crear tunnel (o usar existente)
cloudflared tunnel create harajuku-gdl

# Generar token de credenciales
cloudflared tunnel Token <TUNNEL_ID> --json > config/cloudflared/credentials.json

# Configurar routing
cloudflared tunnel route dns harajuku-gdl pagina.harajuku.com.mx
```

---

## 3. Despliegue de Infraestructura

### Paso 1: Crear Usuario y Permisos

```bash
# Crear usuario para la aplicación (opcional, seguridad)
sudo useradd -r -s /bin/false harajuku

# Crear directorios para datos
sudo mkdir -p /var/www/harajuku_webpage
sudo chown -R harajuku:harajuku /var/www/harajuku_webpage

# Crear directorios para RustFS (UID 10001)
sudo mkdir -p /mnt/disk-hdd/harajuku_rustfs
sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_rustfs

# Crear directorios para PostgreSQL
sudo mkdir -p /mnt/disk-hdd/harajuku_postgres
sudo chown -R 10001:10001 /mnt/disk-hdd/harajuku_postgres
```

### Paso 2: Configuración de Firewall

```bash
# Solo permitir puertos necesarios
sudo ufw allow 22/tcp     # SSH
sudo ufw allow 80/tcp     # HTTP (temporalmente, hasta Cloudflare)
sudo ufw allow 443/tcp    # HTTPS (temporalmente)
sudo ufw enable

# Docker necesita acceso a puertos internos
# Los contenedores NO exponen puertos públicos
```

### Paso 3: Inicializar Docker Compose

```bash
# Configurar docker-compose.yml para producción
# (Reemplazar el original temporalmente o usar override)

# Crear override de producción
cat > docker-compose.override.yml << 'EOF'
version: '3.8'
services:
  web:
    ports: []  # Desactivar puertos expuestos
EOF
```

### Paso 4: Levantar los Servicios

```bash
# Descargar imágenes base
docker compose pull

# Levantar infraestructura (solo DB y RustFS primero)
docker compose up -d db rustfs

# Verificar estado
docker compose ps

# Verificar salud de servicios
docker compose exec db pg_isready -U harajuku_reader
docker compose exec rustfs curl -fsS http://127.0.0.1:9000/health/ready
```

---

## 4. Carga de Contenido Inicial

### Paso 1: Verificar Base de Datos

```bash
# Conectar y verificar estructura
docker compose exec db psql -U harajuku_reader -d harajuku -c "\dt"

# Verificar que las tablas se crearon
docker compose exec db psql -U harajuku_reader -d harajuku -c "SELECT * FROM media_assets;"
```

### Paso 2: Preparar Bucket de RustFS

```bash
# RustFS crea el bucket automáticamente, pero verificar:
docker compose exec rustfs mc alias set local http://localhost:9000 ${MINIO_ROOT_USER} ${MINIO_ROOT_PASSWORD}

# Verificar bucket existe
docker compose exec rustfs mc bucket ls local/

# Si no existe, crearlo
docker compose exec rustfs mc mb local/harajuku-public
# No hacer público el bucket. Usa el publicador o la consola según ADMIN_RUNBOOK.md.
```

### Paso 3: Subir Imágenes de Ejemplo (Opcional para pruebas)

```bash
# Subir algunas imágenes mock para pruebas
docker compose exec rustfs mc cp static/mock/ local/harajuku-public/ --recursive

# Verificar upload
docker compose exec rustfs mc ls local/harajuku-public/
```

### Paso 4: Levantar la Aplicación Web

```bash
# Levantar web
docker compose up -d web

# Verificar logs
docker compose logs -f web --tail=50

# Esperar a que esté listo (healthcheck)
```

---

## 5. Configuración de Cloudflare Tunnel

### Paso 1: Crear Archivo de Configuración

```bash
# Crear configuración del tunnel
cat > config/cloudflared/config.yml << EOF
tunnel: <TUNNEL_ID>
credentials-file: /etc/cloudflared/credenciales.json

ingress:
  - hostname: pagina.harajuku.com.mx
    service: http://web:8000
  - service: http_status:404
EOF

# Aplicar configuración
sudo cloudflared tunnel run --config config/cloudflared/config.yml
```

### Paso 2: Verificar Exposición

```bash
# Verificar DNS
dig pagina.harajuku.com.mx +short

# Probar conexión
curl -I https://pagina.harajuku.com.mx
```

---

## 6. Verificación y Monitoreo

### Pruebas de Conectividad

```bash
# Verificar servicios
docker compose ps

# Verificar logs
docker compose logs db --tail=100
docker compose logs minio --tail=100
docker compose logs web --tail=100

# Verificar conectividad interna
docker compose exec web python -c "
import psycopg2
conn = psycopg2.connect('${DATABASE_URL}')
print('PostgreSQL OK')
"

docker compose exec web python -c "
from minio import Minio
mc = Minio('${MINIO_ENDPOINT}', access_key='${MINIO_ACCESS_KEY}', secret_key='${MINIO_SECRET_KEY}', secure=False)
print('MinIO OK:', mc.bucket_exists('${MINIO_BUCKET}'))
"
```

### Configuración de Monitoreo (Opcional)

```bash
# Crear script de healthcheck
cat > scripts/healthcheck.sh << 'EOF'
#!/bin/bash
cd /var/www/harajuku_webpage

# Check Docker containers
docker compose ps | grep -q "Up" || exit 1

# Check PostgreSQL
docker compose exec db pg_isready -U harajuku_reader || exit 1

# Check MinIO
docker compose exec minio mc ready this --insecure || exit 1

# Check Web (via localhost)
curl -sf http://127.0.0.1:8000/ > /dev/null || exit 1

echo "All systems OK"
EOF

chmod +x scripts/healthcheck.sh
```

---

## 7. Operación Diaria

### Comandos Útiles

```bash
# Ver estado de servicios
docker compose ps

# Ver logs (en tiempo real)
docker compose logs -f web

# Ver logs de PostgreSQL
docker compose logs -f db

# Ver logs de RustFS
docker compose logs -f rustfs

# Reiniciar servicios
docker compose restart web

# Ver uso de recursos
docker stats
```

### Monitoreo de Recursos

```bash
# Ver uso de disco por contenedor
docker system df

# Ver espacio de RustFS
docker compose exec rustfs df -h /data

# Ver logs de aplicación
journalctl -u docker -f
```

---

## 8. Mantenimiento y Backups

### Backup de PostgreSQL

```bash
#!/bin/bash
# Script: backup-postgres.sh

BACKUP_DIR="/backups/postgres"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# Dump de base de datos
docker compose exec db pg_dump -U harajuku_reader harajuku > $BACKUP_DIR/dump_$DATE.sql

# Comprimir
gzip $BACKUP_DIR/dump_$DATE.sql

# Mantener solo últimos 7 días
find $BACKUP_DIR -name "dump_*.sql.gz" -mtime +7 -delete

echo "Backup completado: $BACKUP_DIR/dump_$DATE.sql.gz"
```

### Backup de RustFS

```bash
#!/bin/bash
# Script: backup-rustfs.sh

BACKUP_DIR="/backups/rustfs"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# Listar objetos y descargar
docker compose exec rustfs mc mirror --overwrite local/harajuku-public $BACKUP_DIR/bucket_$DATE

# Comprimir
tar -czf $BACKUP_DIR/bucket_$DATE.tar.gz -C $BACKUP_DIR bucket_$DATE
rm -rf $BACKUP_DIR/bucket_$DATE

# Mantener solo últimos 7 días
find $BACKUP_DIR -name "bucket_*.tar.gz" -mtime +7 -delete

echo "Backup completado: $BACKUP_DIR/bucket_$DATE.tar.gz"
```

### Script de Backup Completo

```bash
# Programar backup diario con cron
crontab -e

# Añadir:
0 2 * * * /var/www/harajuku_webpage/scripts/backup-postgres.sh >> /var/log/backup-postgres.log 2>&1
30 2 * * * /var/www/harajuku_webpage/scripts/backup-rustfs.sh >> /var/log/backup-rustfs.log 2>&1
```

---

## 9. Escalabilidad

### Escalar Flask

```yaml
# En docker-compose.production.yml
deploy:
  replicas: 3  # Escalar a 3 réplicas
  resources:
    limits:
      memory: 512M
      cpus: '0.5'
```

### Configuración de Load Balancer (Cloudflare)

```bash
# Cloudflare ya actúa como load balancer
# Configurar en dashboard de Cloudflare:
# - Load Balancing > Create Load Balancer
# - Pool:Agregar IPs de los workers
# - Health Check: /health
```

---

## 10. Troubleshooting

### Problema: PostgreSQL no conecta

```bash
# Ver logs
docker compose logs db

# Verificar network
docker compose exec web ping db

# Verificar credenciales
docker compose exec db env | grep POSTGRES

# Reiniciar con limpieza
docker compose down -v
docker compose up -d db
```

### Problema: RustFS no accesible

```bash
# Verificar healthcheck
docker compose ps rustfs | grep -q "healthy"
docker compose exec rustfs curl -fsS http://127.0.0.1:9000/health/ready

# Ver logs
docker compose logs rustfs

# Reiniciar
docker compose restart rustfs

# Verificar mc alias
docker compose exec rustfs mc alias list
```

### Problema: Web no carga

```bash
# Ver logs de app
docker compose logs -f web

# Verificar variables de entorno
docker compose exec web env | grep -E "DATABASE|MINIO"

# Verificar conectividad
docker compose exec web python -c "
import psycopg2
try:
    psycopg2.connect('${DATABASE_URL}')
    print('DB OK')
except Exception as e:
    print('DB Error:', e)
"
```

### Problema: Cloudflare Tunnel caído

```bash
# Verificar estado
cloudflared tunnel list

# Reiniciar tunnel
sudo systemctl restart cloudflared

# Ver logs
journalctl -u cloudflared -f

# Verificar token
ls -la config/cloudflared/
```

---

## 11. Checklist de Seguridad

### ✅ Antes del Primer Despliegue

- [ ] Generar contraseñas fuertes (mínimo 20 caracteres)
- [ ] No exponer puertos 5432 ni 9000/9001 al público
- [ ] Configurar `.env.production` con contraseñas seguras
- [ ] Verificar que `.env.production` está en `.gitignore`
- [ ] Configurar firewall (ufw)
- [ ] Verificar certificados SSL de Cloudflare
- [ ] Habilitar monitoring de recursos

### ✅ Después del Primer Despliegue

- [ ] Verificar que PostgreSQL solo acepta conexiones desde Docker network
- [ ] Verificar que RustFS no tiene puertos expuestos
- [ ] Probar acceso vía Cloudflare Tunnel
- [ ] Verificar que media sirve correctamente
- [ ] Configurar backups automáticos
- [ ] Documentar credenciales en gestor de contraseñas

### ✅ Configuración de `.gitignore`

```gitignore
# Environment variables - NEVER commit
.env
.env.*
!.env.example
!.env.production.example

# Backups
/backups/
*.backup

# Logs
*.log
logs/

# Local development
venv/
.venv/
__pycache__/
*.pyc
*.pyo
```

---

## Apéndice A: Comandos de Recuperación de Emergencia

```bash
# Acceso a PostgreSQL desde host
docker compose exec db psql -U harajuku_reader -d harajuku

# Acceso a RustFS desde host
docker compose exec rustfs /bin/sh

# Acceso a Flask (shell)
docker compose exec web /bin/sh

# Detener todo el stack
docker compose down

# Reiniciar todo
docker compose up -d

# Limpiar volúmenes (¡PÉRDIDA DE DATOS!)
docker compose down -v
```

---

## Apéndice B: Monitoreo con Prometheus (Opcional)

```yaml
# Agregar a docker-compose.production.yml
services:
  prometheus:
    image: prom/prometheus
    ports:
      - "127.0.0.1:9090:9090"
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
    networks:
      - app_network
```

---

**¡Listo!** Este runbook cubre el despliegue completo de Harajuku GDL a producción con PostgreSQL y RustFS privados.