# Guía de Despliegue Local - Servidor HDD

**Esta guía está diseñada para tu servidor Ubuntu local con disco HDD externo.**

---

## 📋 Requisitos del Sistema

| Componente | Especificación |
|------------|----------------|
| CPU | 2+ núcleos |
| RAM | 16 GB (tienes 16 GB) |
| SSD Principal | 240 GB (sistema operativo) |
| HDD Externo | Para datos (PostgreSQL + RustFS) |
| OS | Ubuntu Server |

---

## 🔧 Paso 1: Preparar el Disco HDD

### 1.1 Verificar que el disco esté conectado

```bash
# Ver discos disponibles
lsblk
# o
sudo fdisk -l

# Busca tu disco HDD (ej: /dev/sdb, /dev/sdc...)
```

### 1.2 Crear partición (si es necesario)

```bash
# Si el disco no tiene partición:
sudo fdisk /dev/sdb

# En fdisk:
# - o (crear nueva tabla de particiones)
# - n (nueva partición)
# - p (primaria)
# - 1 (número)
# - Enter (todo el disco)
# - w (escribir cambios)
```

### 1.3 Formatear el disco

```bash
# Formatear como ext4
sudo mkfs.ext4 /dev/sdb1
```

### 1.4 Crear punto de montaje

```bash
# Crear directorio de montaje
sudo mkdir -p /mnt/disk-hdd

# Montar temporalmente
sudo mount /dev/sdb1 /mnt/disk-hdd

# Crear estructura de directorios
sudo mkdir -p /mnt/disk-hdd/harajuku_postgres
sudo mkdir -p /mnt/disk-hdd/harajuku_rustfs
```

### 1.5 Permisos para Docker

```bash
# Asignar permisos (el UID de Docker es 1000 en la mayoría de casas)
sudo chown -R 1000:1000 /mnt/disk-hdd

# Verificar
ls -la /mnt/disk-hdd/
```

### 1.6 Configurar montaje automático

```bash
# Obtener UUID del disco
sudo blkid /dev/sdb1

# Editar /etc/fstab
sudo nano /etc/fstab

# Añadir esta línea (reemplaza UUID):
UUID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx /mnt/disk-hdd ext4 defaults,noatime 0 2

# Probar montaje
sudo mount -a
```

---

## 🐳 Paso 2: Instalar Docker

```bash
# Actualizar sistema
sudo apt update && sudo apt upgrade -y

# Instalar dependencias
sudo apt install -y ca-certificates curl gnupg

# Crear directorio para keys
sudo mkdir -p /etc/apt/keyrings

# Añadir clave de Docker
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

# Añadir repositorio
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# Instalar Docker
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Agregar usuario a grupo docker
sudo usermod -aG docker $USER
newgrp docker  # o logout/login
```

### Verificar Docker

```bash
docker --version
docker compose version
```

---

## ⚙️ Paso 3: Configurar el Proyecto

```bash
# Clonar o copiar el proyecto
cd /ruta/donde/mesclar/proyecto

# Crear archivo de variables de entorno
cp .env.local.example .env

# Editar contraseñas seguras
nano .env
```

### Generar contraseñas seguras

```bash
# PostgreSQL password (20+ caracteres)
openssl rand -base64 32 | cut -c1-30 | head -c 20

# MinIO passwords
openssl rand -base64 32 | cut -c1-30
```

---

## 🌐 Paso 4: Configurar Cloudflare Tunnel

```bash
# Instalar cloudflared
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb -o cloudflared.deb
sudo dpkg -i cloudflared.deb

# Autenticar con tu cuenta
cloudflared tunnel login

# Crear tunnel
cloudflared tunnel create harajuku-gdl

# Crear archivo de configuración
mkdir -p config/cloudflared
cloudflared tunnel --no-autoupdate run --command "harajuku-gdl" > config/cloudflared/config.yml 2>&1 || true

# Editar manualmente si es necesario
nano config/cloudflared/config.yml
```

Contenido recomendado de `config.yml`:

```yaml
tunnel: <TU_TUNNEL_ID>
credentials-file: /ruta/al/proyecto/config/cloudflared/credentials.json

ingress:
  - hostname: pagina.harajuku.com.mx
    service: http://web:8000
  - service: http_status:404
```

---

## 🚀 Paso 5: Levantar los Servicios

```bash
# Verificar variables de entorno
cat .env | grep -v "^#" | grep -v "^$"

# Levantar todo el stack
docker compose up -d

# Verificar estado
docker compose ps

# Ver logs (si hay problema)
docker compose logs -f db --tail=50
docker compose logs -f minio --tail=50
docker compose logs -f web --tail=50
```

---

## ✅ Paso 6: Verificación

### Verificar PostgreSQL

```bash
# Verificar healthcheck
docker compose exec db pg_isready -U harajuku_reader -d harajuku

# Conectar y verificar estructura
docker compose exec db psql -U harajuku_reader -d harajuku -c "\dt"
```

### Verificar MinIO

```bash
# Verificar bucket
docker compose exec minio mc bucket ls local/

# Verificar política
docker compose exec minio mc policy get local/harajuku-public
```

### Verificar Web

```bash
# Hacer request
curl -I http://127.0.0.1:8000/

# Verificar que funciona
curl http://127.0.0.1:8000/ | grep -o "<title>.*</title>"
```

---

## 📊 Uso de Recursos (para tu servidor)

Con 16GB de RAM, puedes ajustar:

| Servicio | Memory Limit | CPU Limit | Comentario |
|----------|--------------|-----------|------------|
| web | 512MB | 0.5 cores | Flask + Gunicorn |
| db | 2GB | 1 core | PostgreSQL |
| minio | 512MB | 0.5 cores | Object storage |

Para ajustar, edita `docker-compose.production.yml`:

```yaml
deploy:
  resources:
    limits:
      memory: 2G  # db
      cpus: '1.0'
```

---

## 🛠️ Comandos Útiles

```bash
# Ver uso de disco en HDD
df -h /mnt/disk-hdd
du -sh /mnt/disk-hdd/*

# Reiniciar todo
docker compose down
docker compose up -d

# Reiniciar solo un servicio
docker compose restart db
docker compose restart minio
docker compose restart web

# Ver logs en tiempo real
docker compose logs -f

# Ver stats de contenedores
docker stats
```

---

## 🔒 Seguridad del Servidor Local

### Firewall básico

```bash
# Instalar ufw
sudo apt install ufw

# Configurar reglas básicas
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow ssh
sudo ufw allow 80/tcp   # HTTP temporalmente
sudo ufw allow 443/tcp  # HTTPS temporalmente
sudo ufw enable
```

### Actualizaciones automáticas (opcional)

```bash
# Instalar unattended-upgrades
sudo apt install unattended-upgrades

# Configurar
sudo dpkg-reconfigure -plow unattended-upgrades
```

---

## 📝 Cron Jobs Sugeridos

```bash
# Editar crontab
crontab -e

# Backup PostgreSQL diario a las 2 AM
0 2 * * * docker exec harajuku_db pg_dump -U harajuku_reader harajuku > /mnt/disk-hdd/backups/db_$(date +\%F).sql 2>&1

# Limpiar backups viejos (7 días)
0 3 * * * find /mnt/disk-hdd/backups -name "*.sql" -mtime +7 -delete

# Verificar salud del sistema
*/30 * * * * /ruta/al/proyecto/scripts/verify-production.sh >> /var/log/harajuku-health.log 2>&1
```

---

## 🆘 Solución de Problemas Comunes (Servidor Local)

### Error: "permission denied" al montar disco

```bash
# Verificar permisos
ls -la /mnt/disk-hdd

# Si problemas, cambiar owner
sudo chown -R 1000:1000 /mnt/disk-hdd
# o
sudo chmod -R 755 /mnt/disk-hdd
```

### Error: "no space left on device"

```bash
# Verificar espacio
df -h /mnt/disk-hdd

# Limpiar espacio en SSD
docker system prune -a
```

### Error: "healthcheck failed" después de reinicio

```bash
# Esperar a que servicios estén listos
sleep 60

# Si persiste, reiniciar
docker compose restart db minio
```

### Error: "mount point not found"

```bash
# Verificar que el directorio existe
ls -la /mnt/disk-hdd

# Si no existe, crear
sudo mkdir -p /mnt/disk-hdd/harajuku_postgres
sudo mkdir -p /mnt/disk-hdd/harajuku_rustfs
```

---

## 📊 Próximos Pasos

1. **Prueba local primero** - Asegúrate de que funciona sin Cloudflare
2. **Configura Cloudflare Tunnel** - Solo cuando esté funcionando localmente
3. **Configura DNS** - Apunta `pagina.harajuku.com.mx` al tunnel
4. **Activa HTTPS** - Cloudflare provee SSL automáticamente

---

## 📞 Soporte

- GitHub Issues: [Link a tu repo]
- Comunidad Discord: [Link si tienes]
- Email personal: [Tu email]