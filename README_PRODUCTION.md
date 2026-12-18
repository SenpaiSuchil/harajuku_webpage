# Harajuku GDL - Guía de Producción

**Bienvenido al despliegue a producción de Harajuku GDL.** Esta guía explica cómo configurar, desplegar y mantener la aplicación web en un entorno de producción con PostgreSQL y MinIO privados.

---

## 📋 Documentación Disponible

| Archivo | Propósito |
|---------|-----------|
| `RUNBOOK.md` | Guía completa de despliegue y operación |
| `docker-compose.production.yml` | Configuración Docker para producción |
| `.env.production.example` | Variables de entorno para producción |
| `init-db.sql` | Script de inicialización de PostgreSQL |
| `init-minio.sh` | Script de inicialización de MinIO |
| `changes/DOCKER-COMPOSE-CHANGES.md` | Diff de cambios necesarios |

---

## 🚀 Resumen de Despliegue

### Pasos Rápidos

```bash
# 1. Preparar variables de entorno
cp .env.production.example .env.production
nano .env.production  # Editar con contraseñas seguras

# 2. Levantar infraestructura
docker compose up -d db minio

# 3. Verificar salud
docker compose exec db pg_isready
docker compose exec minio mc ready this --insecure

# 4. Levantar la aplicación web
docker compose up -d web

# 5. Configurar Cloudflare Tunnel
cloudflared tunnel create harajuku-gdl
cloudflared tunnel route dns harajuku-gdl pagina.harajuku.com.mx

# 6. Verificar
curl -I https://pagina.harajuku.com.mx
```

---

## 🔐 Seguridad

### Principios Clave

1. **Red Privada:** PostgreSQL y MinIO solo accesibles desde Docker network
2. **Sin Puertos Públicos:** Ningún servicio expuesto directamente al internet
3. **Variables Sensibles:** `.env.production` nunca en repositorio
4. **Credenciales Fuerte:** Mínimo 20 caracteres para todas las contraseñas
5. **Firewall:** Solo puertos 22, 80, 443 expuestos

### Credenciales Requeridas

| Variable | Descripción | Formato |
|----------|-------------|---------|
| `POSTGRES_PASSWORD` | Password PostgreSQL reader | 20+ caracteres |
| `POSTGRES_ADMIN_PASSWORD` | Password PostgreSQL admin | 20+ caracteres |
| `MINIO_ROOT_PASSWORD` | Password root MinIO | 20+ caracteres |
| `MINIO_SECRET_KEY` | Secret key para Flask | 30+ caracteres |
| `MINIO_ACCESS_KEY` | Access key para Flask | 20+ caracteres |

---

## 🏗️ Arquitectura

### Diagrama

```
┌─────────────────┐
│  Navegador      │
│  (pagina.harajuku.com.mx)
└────────┬────────┘
         │ HTTPS (Cloudflare)
         ▼
┌──────────────────────────────────┐
│  Cloudflare Tunnel               │
│  (cloudflared)                    │
└────────────────┬─────────────────┘
                 │ HTTP
                 ▼
┌──────────────────────────────────┐
│  Docker Network (app_network)    │
│                                  │
│  ┌─────────────┐   ┌───────────┐│
│  │  web        │   │  db       ││
│  │  (Flask)    │◄──┤  (PostgreSQL)│
│  └─────────────┘   └───────────┘│
│        │                      │
│        │                        │
│        ▼                      │
│  ┌─────────────┐              │
│  │  minio      │              │
│  │  (Object    │              │
│  │   Storage)  │              │
│  └─────────────┘              │
└──────────────────────────────────┘
```

### Flujo de Datos

1. **Contenido Editorial:** Flask lee desde PostgreSQL (solo SELECT)
2. **Media:** Flask sirve vía `/media/<key>` usando SDK MinIO
3. **Sin Exposición:** db y minio tienen 0 puertos públicos

---

## 🔧 Configuración del Servicio

### Variables de Entorno

#### Fuente de Contenido

```bash
# Modo desarrollo (usa mocks.py)
CONTENT_SOURCE=mock

# Modo producción (usa PostgreSQL)
CONTENT_SOURCE=database
```

#### PostgreSQL

```bash
DATABASE_URL=postgresql://harajuku_reader:password@db:5432/harajuku
```

#### MinIO

```bash
MINIO_ENDPOINT=minio:9000
MINIO_SECURE=false
MINIO_BUCKET=harajuku-public
MINIO_ACCESS_KEY=...
MINIO_SECRET_KEY=...
```

---

## 🛠️ Monitoreo

### Comandos Útiles

```bash
# Estado de servicios
docker compose ps

# Logs en tiempo real
docker compose logs -f web
docker compose logs -f db
docker compose logs -f minio

# Uso de recursos
docker stats
docker system df

# Health check
docker compose exec db pg_isready
docker compose exec minio mc ready this --insecure
```

### Métricas a Monitorear

- **CPU/Memoria:** web (Flask + Gunicorn)
- **Disco:** uso de volúmenes db_data, minio_data
- **Conexiones:** PostgreSQL active connections
- **Latency:** tiempo de respuesta de media

---

## 💾 Backups

### PostgreSQL

```bash
# Manual
docker compose exec db pg_dump -U harajuku_reader harajuku > backup.sql

# Automático (cron)
0 2 * * * docker compose exec db pg_dump -U harajuku_reader harajuku > /backups/db_$(date +\%F).sql
```

### MinIO

```bash
# Manual
docker compose exec minio mc mirror local/harajuku-public /backups/minio

# Automático (cron)
30 2 * * * docker compose exec minio mc mirror local/harajuku-public /backups/minio_$(date +\%F)
```

---

## 🆘 Solución de Problemas

### Web no carga

```bash
# Ver logs
docker compose logs -f web --tail=100

# Verificar conectividad
docker compose exec web python -c "
import psycopg2
from minio import Minio
print('DB:', psycopg2.connect('${DATABASE_URL}') is not None)
print('MinIO:', Minio('${MINIO_ENDPOINT}', '${MINIO_ACCESS_KEY}', '${MINIO_SECRET_KEY}', secure=False).bucket_exists('${MINIO_BUCKET}'))
"
```

### PostgreSQL error de conexión

```bash
# Verificar variables
docker compose exec web env | grep DATABASE_URL

# Reiniciar db
docker compose restart db
```

### MinIO acceso denegado

```bash
# Verificar bucket
docker compose exec minio mc bucket ls local/

# Verificar política
docker compose exec minio mc policy get local/harajuku-public
```

### Cloudflare Tunnel caído

```bash
# Estado
cloudflared tunnel list

# Reiniciar
sudo systemctl restart cloudflared

# Ver logs
journalctl -u cloudflared -f
```

---

## 📊 Escalabilidad

### Escalar Flask

```yaml
# En docker-compose.production.yml
deploy:
  replicas: 3  # 3 workers
```

### Usar Redis para caché (futuro)

```yaml
redis:
  image: redis:7-alpine
  networks:
    - app_network
```

---

## 📝 Cronología de Actualizaciones

| Fecha | Acción | Responsable |
|-------|--------|-------------|
| 2026-12-17 | Creación de archivos de producción | Equipo |
| TBD | Primer despliegue a staging | DevOps |
| TBD | Despliegue a producción | DevOps |

---

## 📞 Soporte

- **Issue Tracker:** GitHub Issues
- **Email:** equipo@harajuku.com.mx
- **Horario:** Lunes a Viernes, 9:00 - 18:00 CST

---

## ✅ Próximos Pasos

1. [ ] Probar despliegue en entorno staging
2. [ ] Configurar monitoreo con Prometheus/Grafana
3. [ ] Configurar alertas de Slack/Discord
4. [ ] Documentar proceso de despliegue
5. [ ] Crear script de CI/CD

---

*"La infraestructura es invisible, pero la experiencia del usuario es tangible."*