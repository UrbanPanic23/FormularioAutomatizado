"""
FormularioAutomatizado - Automatización de llenado de Google Forms
a partir de datos extraídos de archivos PDF.

Extrae información de solicitudes en PDF (Nombre, Correo, Teléfono, Solicitud)
y las ingresa automáticamente en un formulario de Google Forms usando Selenium.

Uso:
    python formulario_automatizado.py
    python formulario_automatizado.py --pdf-carpeta solicitudes_pdf
    python formulario_automatizado.py --dry-run
    python formulario_automatizado.py --headless
"""

import argparse
import logging
import os
import re
import time

import pandas as pd
import PyPDF2 as p2
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

# ---------------------------------------------------------------------------
# Configuración del logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("formulario")

# ---------------------------------------------------------------------------
# Datos fijos del alumno (se inyecta en el campo "Nombre del alumno")
# ---------------------------------------------------------------------------
NOMBRE_ALUMNO = "Edgar Leonel Rodriguez Meza"

# ---------------------------------------------------------------------------
# XPath del formulario Google Forms — NO MODIFICAR
# ---------------------------------------------------------------------------
XPATH_ALUMNO = (
    '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[1]/div/div/div[2]/div/div[1]/div/div[1]/input'
)
XPATH_USUARIO = (
    '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[2]/div/div/div[2]/div/div[1]/div[2]/textarea'
)
XPATH_CORREO = (
    '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[3]/div/div/div[2]/div/div[1]/div/div[1]/input'
)
XPATH_DOMINIO = (
    '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[4]/div/div/div[2]/div/div[1]/div[1]/div[1]/span'
)
XPATH_TELEFONO = (
    '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[5]/div/div/div[2]/div/div[1]/div/div[1]/input'
)
XPATH_SOLICITUD = (
    '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[6]/div/div/div[2]/div/div[1]/div[2]/textarea'
)
XPATH_ENVIAR = (
    '//*[@id="mG61Hd"]/div[2]/div/div[3]/div[1]/div[1]/div/span/span'
)

# ---------------------------------------------------------------------------
# Opciones de dominio de correo (dropdown del formulario)
# ---------------------------------------------------------------------------
DOMINIOS = {
    "yahoo.com": (
        '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[4]/div/div/div[2]/div/div[2]/div[3]'
    ),
    "hotmail.com": (
        '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[4]/div/div/div[2]/div/div[2]/div[4]'
    ),
    "outlook.com": (
        '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[4]/div/div/div[2]/div/div[2]/div[5]'
    ),
    "gmail.com": (
        '//*[@id="mG61Hd"]/div[2]/div/div[2]/div[4]/div/div/div[2]/div/div[2]/div[6]'
    ),
}

# ---------------------------------------------------------------------------
# URL por defecto del formulario
# ---------------------------------------------------------------------------
URL_FORMULARIO = (
    "https://docs.google.com/forms/d/1WMHpnfEGRuATKsr69Ct_YhfG0efnDWhhGtLBIkTgec8/viewform"
)


# ===================================================================
# Funciones
# ===================================================================


def extraer_pdf(pdf_archivo: str) -> dict:
    """Extrae los campos Nombre, Correo, Teléfono y Solicitud de un PDF.

    Args:
        pdf_archivo: Ruta al archivo PDF.

    Returns:
        Diccionario con las llaves 'Nombre', 'Correo', 'Teléfono', 'Solicitud'.
        Los campos no encontrados se devuelven como cadena vacía.
    """
    log.info("Procesando archivo: %s", pdf_archivo)

    with open(pdf_archivo, "rb") as f:
        pdf_lector = p2.PdfReader(f)
        contenido = "".join(pagina.extract_text() or "" for pagina in pdf_lector.pages)

    regex_nom = r"Nombre:\s*([^\n]+)"
    nom = re.search(regex_nom, contenido)

    regex_correo = r"Correo:\s*([^\s]+)"
    cor = re.search(regex_correo, contenido)

    regex_tel = r"Teléfono:\s*(\d{6}-\d{3}-\d{3})"
    tel = re.search(regex_tel, contenido)

    regex_sol = r"Solicitud:\s*([^\.]+)"
    sol = re.search(regex_sol, contenido)

    datos = {
        "Nombre": nom.group(1).strip() if nom else "",
        "Correo": cor.group(1).strip() if cor else "",
        "Teléfono": tel.group(1).strip() if tel else "",
        "Solicitud": sol.group(1).strip() if sol else "",
    }

    log.info("Extracción completada para: %s", datos.get("Nombre", "<sin nombre>"))
    return datos


def configurar_chrome(headless: bool = False, detach: bool = True) -> webdriver.Chrome:
    """Crea y devuelve una instancia de ChromeDriver con opciones configurables.

    Args:
        headless: Si es True, ejecuta Chrome en modo headless (sin interfaz gráfica).
        detach: Si es True, mantiene el navegador abierto después de que el script termine.

    Returns:
        Instancia de WebDriver de Chrome lista para usar.
    """
    options = Options()
    options.add_experimental_option("detach", detach)
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.maximize_window()
    return driver


def llenar_formulario(
    driver: webdriver.Chrome,
    fila: pd.Series,
    url_formulario: str,
) -> None:
    """Navega al formulario y llena los campos con los datos de una fila.

    Args:
        driver: Instancia activa de ChromeDriver.
        fila: Serie de pandas con los campos Nombre, Correo, Teléfono, Solicitud.
        url_formulario: URL completa del formulario Google Forms.

    Raises:
        selenium.common.exceptions.TimeoutException: Si algún campo no es accesible.
        Exception: Si ocurre cualquier otro error durante el llenado.
    """
    log.info("Llenando formulario para: %s", fila.get("Nombre", "<desconocido>"))
    driver.get(url_formulario)

    WebDriverWait(driver, 12).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_ALUMNO))
    ).send_keys(NOMBRE_ALUMNO)

    usuario = fila["Nombre"]
    WebDriverWait(driver, 6).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_USUARIO))
    ).send_keys(usuario)

    correo_sin_dominio = fila["Correo"].split("@")[0] if fila["Correo"] else ""
    WebDriverWait(driver, 6).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_CORREO))
    ).send_keys(correo_sin_dominio)

    dominio = fila["Correo"].split("@")[-1].lower() if fila["Correo"] else ""
    WebDriverWait(driver, 6).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_DOMINIO))
    ).click()

    xpath_dominio_opcion = DOMINIOS.get(dominio)
    if xpath_dominio_opcion:
        WebDriverWait(driver, 6).until(
            EC.element_to_be_clickable((By.XPATH, xpath_dominio_opcion))
        ).click()
    else:
        log.warning("Dominio no reconocido: '%s' — se omite selección", dominio)

    WebDriverWait(driver, 6).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_TELEFONO))
    ).send_keys(fila["Teléfono"])

    WebDriverWait(driver, 6).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_SOLICITUD))
    ).send_keys(fila["Solicitud"])

    WebDriverWait(driver, 6).until(
        EC.element_to_be_clickable((By.XPATH, XPATH_ENVIAR))
    ).click()
    time.sleep(6)

    log.info("Formulario enviado correctamente para: %s", fila.get("Nombre", ""))


def main(
    pdf_folder: str = "solicitudes_pdf",
    form_url: str | None = None,
    headless: bool = False,
    dry_run: bool = False,
) -> None:
    """Flujo principal del script.

    1. Escanea la carpeta de PDFs.
    2. Extrae los datos de cada PDF.
    3. Muestra el DataFrame generado.
    4. Si no es dry-run, abre el navegador y llena el formulario con cada fila.

    Args:
        pdf_folder: Ruta a la carpeta que contiene los PDFs con solicitudes.
        form_url: URL del formulario Google Forms (usa la constante por defecto si es None).
        headless: Ejecuta Chrome sin interfaz gráfica.
        dry_run: Solo muestra qué se haría, sin abrir el navegador ni enviar datos.
    """
    url = form_url or URL_FORMULARIO
    carpeta = pdf_folder

    # ---- 1. Extraer PDFs ----
    if not os.path.isdir(carpeta):
        log.error("La carpeta '%s' no existe. Verifica la ruta.", carpeta)
        return

    log.info("Buscando archivos PDF en: %s", carpeta)
    lista_solicitudes: list[dict] = []

    for archivo in os.listdir(carpeta):
        if archivo.lower().endswith(".pdf"):
            ruta = os.path.join(carpeta, archivo)
            try:
                info = extraer_pdf(ruta)
                lista_solicitudes.append(info)
            except Exception as e:
                log.error("Error al procesar '%s': %s", archivo, e)

    if not lista_solicitudes:
        log.warning("No se encontraron archivos PDF en la carpeta '%s'.", carpeta)
        return

    # ---- 2. Generar DataFrame ----
    log.info("Generando DataFrame con %d solicitudes", len(lista_solicitudes))
    df = pd.DataFrame(lista_solicitudes)
    df.index = range(1, len(df) + 1)
    print("\n", df, "\n")

    # ---- 3. Modo dry-run ----
    if dry_run:
        log.info("Modo dry-run activado: no se abrirá el navegador ni se enviarán datos.")
        log.info("Se procesarían %d solicitudes contra: %s", len(df), url)
        for idx, row in df.iterrows():
            log.info(
                "  [%d] %s | %s | %s | %s",
                idx,
                row["Nombre"],
                row["Correo"],
                row["Teléfono"],
                row["Solicitud"][:60],
            )
        return

    # ---- 4. Inicializar navegador y llenar formularios ----
    log.info("Inicializando ChromeDriver...")
    driver = configurar_chrome(headless=headless)
    log.info("Navegador listo. URL del formulario: %s", url)

    exit_code = 0
    for index, row in df.iterrows():
        try:
            llenar_formulario(driver, row, url)
        except Exception as e:
            log.error("Error al procesar la fila %d (%s): %s", index, row.get("Nombre", ""), e)
            exit_code = 1

    driver.quit()
    log.info("Proceso terminado.")

    if exit_code:
        log.warning("Algunas filas no pudieron procesarse. Revisa los errores anteriores.")


# ===================================================================
# Punto de entrada
# ===================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Automatiza el llenado de un Google Forms desde datos extraídos de PDFs."
    )
    parser.add_argument(
        "--pdf-carpeta",
        default="solicitudes_pdf",
        help="Ruta a la carpeta con los archivos PDF (default: solicitudes_pdf)",
    )
    parser.add_argument(
        "--form-url",
        default=None,
        help="URL del formulario Google Forms (default: formulario preconfigurado)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Ejecuta Chrome en modo headless (sin ventana visible)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo muestra los datos extraídos sin abrir el navegador ni enviar nada",
    )
    args = parser.parse_args()

    main(
        pdf_folder=args.pdf_carpeta,
        form_url=args.form_url,
        headless=args.headless,
        dry_run=args.dry_run,
    )
