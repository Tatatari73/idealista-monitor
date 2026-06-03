# 🏠 Monitor Idealista — La Safor

Script de monitorización de viviendas en Idealista para los municipios de La Safor.
Notifica por Telegram cuando aparece un nuevo anuncio o cambia el precio de uno existente.

## Municipios monitorizados
- Llocnou de Sant Jeroni
- Almiserà
- Alfauir
- Ador
- Potries
- Refelcofer

## Variables de entorno necesarias

| Variable | Descripción | Ejemplo |
|---|---|---|
| `TELEGRAM_TOKEN` | Token de tu bot de Telegram | `7284920183:AAFxyz...` |
| `TELEGRAM_CHAT_ID` | Tu chat ID de Telegram | `123456789` |
| `CHECK_INTERVAL_MINUTES` | Intervalo entre comprobaciones (por defecto: 30) | `30` |

## Despliegue en Railway

1. Sube este repositorio a GitHub
2. En Railway: New Project → Deploy from GitHub repo
3. Añade las variables de entorno en la sección "Variables"
4. ¡Listo! El script arrancará automáticamente

## Funcionamiento

- **Primera ejecución**: registra todos los anuncios existentes SIN notificar (para no hacer spam)
- **Ejecuciones siguientes**: notifica solo los anuncios nuevos o con cambio de precio
- Los datos se guardan en `seen_listings.json`
