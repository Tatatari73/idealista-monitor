import os
import json
import time
import hashlib
import logging
import requests
from bs4 import BeautifulSoup
from datetime import datetime

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# ── Config desde variables de entorno ────────────────────────────────────────
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL_MINUTES", "30")) * 60  # segundos
DATA_FILE = "seen_listings.json"

# ── Municipios de La Safor ────────────────────────────────────────────────────
MUNICIPIOS = [
    {"nombre": "Llocnou de Sant Jeroni", "url_slug": "llocnou-de-sant-jeroni"},
    {"nombre": "Almiserà",               "url_slug": "almisera"},
    {"nombre": "Alfauir",                "url_slug": "alfauir"},
    {"nombre": "Ador",                   "url_slug": "ador"},
    {"nombre": "Potries",                "url_slug": "potries"},
    {"nombre": "Refelcofer",             "url_slug": "refelcofer"},
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# ── Persistencia ─────────────────────────────────────────────────────────────

def load_seen() -> dict:
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_seen(data: dict):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ── Scraping ─────────────────────────────────────────────────────────────────

def scrape_municipio(slug: str) -> list[dict]:
    """Devuelve lista de anuncios [{id, titulo, precio, m2, url, imagen}]."""
    url = f"https://www.idealista.com/venta-viviendas/{slug}/"
    listings = []
    page = 1

    while True:
        paged_url = url if page == 1 else f"{url}pagina-{page}.htm"
        try:
            resp = requests.get(paged_url, headers=HEADERS, timeout=15)
            if resp.status_code == 404:
                break
            if resp.status_code != 200:
                log.warning(f"HTTP {resp.status_code} en {paged_url}")
                break
        except requests.RequestException as e:
            log.error(f"Error de red en {paged_url}: {e}")
            break

        soup = BeautifulSoup(resp.text, "html.parser")
        articles = soup.select("article.item")
        if not articles:
            break

        for art in articles:
            try:
                # ID único del anuncio
                listing_id = art.get("data-adid") or art.get("data-element-id") or ""
                if not listing_id:
                    # Fallback: hash de la URL del anuncio
                    link_tag = art.select_one("a.item-link")
                    href = link_tag["href"] if link_tag else ""
                    listing_id = hashlib.md5(href.encode()).hexdigest()[:12]

                # Título
                titulo_tag = art.select_one("a.item-link")
                titulo = titulo_tag.get("title", "Sin título") if titulo_tag else "Sin título"
                href = titulo_tag["href"] if titulo_tag else ""
                full_url = f"https://www.idealista.com{href}" if href.startswith("/") else href

                # Precio
                precio_tag = art.select_one(".item-price")
                precio_str = precio_tag.get_text(strip=True) if precio_tag else "N/D"

                # Detalles (m², habitaciones)
                detalles = [li.get_text(strip=True) for li in art.select(".item-detail")]
                detalles_str = " · ".join(detalles) if detalles else ""

                # Imagen
                img_tag = art.select_one("img.item-multimedia")
                imagen_url = img_tag.get("src") or img_tag.get("data-src") if img_tag else None

                listings.append({
                    "id": listing_id,
                    "titulo": titulo,
                    "precio": precio_str,
                    "detalles": detalles_str,
                    "url": full_url,
                    "imagen": imagen_url,
                })
            except Exception as e:
                log.warning(f"Error parseando anuncio: {e}")

        # ¿Hay página siguiente?
        next_btn = soup.select_one("a[rel='next']")
        if not next_btn:
            break
        page += 1
        time.sleep(2)  # pausa educada entre páginas

    return listings


# ── Telegram ─────────────────────────────────────────────────────────────────

def send_telegram(text: str, imagen_url: str | None = None):
    base = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
    if imagen_url:
        try:
            requests.post(
                f"{base}/sendPhoto",
                data={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "photo": imagen_url,
                    "caption": text,
                    "parse_mode": "HTML",
                },
                timeout=10,
            )
            return
        except Exception:
            pass  # Si falla la foto, mandamos solo texto

    requests.post(
        f"{base}/sendMessage",
        data={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        },
        timeout=10,
    )


def fmt_new(listing: dict, municipio: str) -> str:
    return (
        f"🏠 <b>NUEVA VIVIENDA — {municipio.upper()}</b>\n\n"
        f"📌 {listing['titulo']}\n"
        f"💶 <b>{listing['precio']}</b>\n"
        f"📐 {listing['detalles']}\n"
        f"🔗 <a href='{listing['url']}'>Ver en Idealista</a>"
    )


def fmt_price_change(listing: dict, municipio: str, precio_ant: str, precio_nuevo: str) -> str:
    # Detectar si subió o bajó
    def parse_precio(p: str) -> float:
        digits = "".join(c for c in p if c.isdigit())
        return float(digits) if digits else 0.0

    ant = parse_precio(precio_ant)
    nuevo = parse_precio(precio_nuevo)
    emoji = "📉" if nuevo < ant else "📈"

    return (
        f"{emoji} <b>CAMBIO DE PRECIO — {municipio.upper()}</b>\n\n"
        f"📌 {listing['titulo']}\n"
        f"💶 ~~{precio_ant}~~ → <b>{precio_nuevo}</b>\n"
        f"📐 {listing['detalles']}\n"
        f"🔗 <a href='{listing['url']}'>Ver en Idealista</a>"
    )


# ── Ciclo principal ───────────────────────────────────────────────────────────

def check_all():
    seen = load_seen()
    nuevos_total = 0
    cambios_total = 0

    for mun in MUNICIPIOS:
        nombre = mun["nombre"]
        slug = mun["url_slug"]
        log.info(f"Comprobando {nombre}…")

        listings = scrape_municipio(slug)
        log.info(f"  → {len(listings)} anuncios encontrados")

        for lst in listings:
            lid = lst["id"]
            precio_actual = lst["precio"]

            if lid not in seen:
                # Anuncio nuevo
                log.info(f"  ✨ Nuevo: {lst['titulo']} ({precio_actual})")
                send_telegram(fmt_new(lst, nombre), lst.get("imagen"))
                seen[lid] = {"precio": precio_actual, "municipio": nombre}
                nuevos_total += 1
                time.sleep(1)

            else:
                # Comprobar cambio de precio
                precio_ant = seen[lid].get("precio", "")
                if precio_ant and precio_actual and precio_ant != precio_actual:
                    log.info(f"  💱 Precio: {precio_ant} → {precio_actual} ({lst['titulo']})")
                    send_telegram(
                        fmt_price_change(lst, nombre, precio_ant, precio_actual),
                        lst.get("imagen"),
                    )
                    seen[lid]["precio"] = precio_actual
                    cambios_total += 1
                    time.sleep(1)

        time.sleep(3)  # pausa entre municipios

    save_seen(seen)
    log.info(f"✅ Ciclo completado — {nuevos_total} nuevos, {cambios_total} cambios de precio")


def main():
    log.info("🚀 Monitor Idealista iniciado")
    log.info(f"📍 Municipios: {', '.join(m['nombre'] for m in MUNICIPIOS)}")
    log.info(f"⏱  Intervalo: cada {CHECK_INTERVAL // 60} minutos")

    # Primera comprobación al arrancar (modo silencioso para poblar el histórico)
    log.info("📥 Primera ejecución: cargando histórico de anuncios existentes…")
    seen = load_seen()
    if not seen:
        # Carga inicial sin notificar (para no spamear con todo lo que ya existe)
        for mun in MUNICIPIOS:
            listings = scrape_municipio(mun["url_slug"])
            for lst in listings:
                seen[lst["id"]] = {"precio": lst["precio"], "municipio": mun["nombre"]}
            time.sleep(3)
        save_seen(seen)
        log.info(f"📚 Histórico cargado: {len(seen)} anuncios existentes (no se notifican)")
        send_telegram(
            f"✅ <b>Monitor Idealista activo</b>\n\n"
            f"Vigilando {len(MUNICIPIOS)} municipios de La Safor.\n"
            f"📚 {len(seen)} anuncios existentes registrados.\n"
            f"🔔 A partir de ahora te avisaré de nuevos anuncios y cambios de precio."
        )

    # Bucle de monitorización
    while True:
        time.sleep(CHECK_INTERVAL)
        log.info("🔍 Iniciando nueva comprobación…")
        try:
            check_all()
        except Exception as e:
            log.error(f"Error en ciclo de comprobación: {e}")


if __name__ == "__main__":
    main()
