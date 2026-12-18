# shooter-trade-feed

Feed central público y ligero de datos económicos de **alto impacto de EE. UU.** (`Investing.com`) para **SHOOTER-TRADE**.

Este repositorio **no contiene código fuente de SHOOTER-TRADE**: únicamente publica el archivo `calendario_semanal.json` para que todos los usuarios de la plataforma (con el repositorio principal privado) reciban el calendario semanal y los resultados `Actual` actualizados **sin necesitar `APIFY_TOKEN` local**.

## Cómo funciona

- GitHub Actions ejecuta `update_calendar.py` de lunes a viernes en horario EST/EDT (carga matutina ~7:00 AM ET y ventanas de publicación 8:30, 9:45, 10:00 y 14:00 ET).
- **Ahorro inteligente de créditos Apify:**
  - Descarga la semana laboral actual una sola vez por día hábil.
  - En las ventanas posteriores solo vuelve a llamar a Apify si una noticia de alto impacto de hoy ya pasó (+1 min) y todavía no tiene valor `Actual` publicado.
  - En cualquier otro caso omite la consulta con costo \$0.
- El token `APIFY_TOKEN` se guarda únicamente en los **Secrets** de GitHub Actions y nunca se expone en el repositorio ni en los PCs de los usuarios.

## Puesta en marcha (4 pasos)

1. Crea un repositorio **público** en GitHub llamado `ochapman84/shooter-trade-feed` (sin README ni `.gitignore` inicial).
2. Sube los archivos de esta carpeta a la rama `main`:
   ```powershell
   git init
   git branch -M main
   git add .
   git commit -m "feat: initial central economic calendar feed"
   git remote add origin https://github.com/ochapman84/shooter-trade-feed.git
   git push -u origin main
   ```
3. En GitHub, entra a **Settings → Secrets and variables → Actions → New repository secret**, crea el secreto **`APIFY_TOKEN`** con tu token de Apify y guárdalo.
4. Ve a la pestaña **Actions → Actualizar Calendario Económico → Run workflow** (puedes marcar `force_refresh: true` la primera vez) para generar el primer `calendario_semanal.json` publicado.

Una vez ejecutado, la URL consumida automáticamente por SHOOTER-TRADE será:
`https://raw.githubusercontent.com/ochapman84/shooter-trade-feed/main/calendario_semanal.json`
