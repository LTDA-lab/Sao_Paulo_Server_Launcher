import tkinter as tk
from tkinter import ttk
import os
import sys
import re
import gzip
import socket
import time
import threading
import json
import urllib.request
import urllib.parse
import webbrowser
import ctypes


BUSQUEDA_SERVIDORES = "Sao Paulo Mapvote"

if "__compiled__" in globals() or getattr(sys, "frozen", False):
    ruta_exe_real = os.environ.get("NUITKA_ONEFILE_BINARY") or sys.argv[0] or sys.executable
    CARPETA_BASE = os.path.dirname(os.path.abspath(ruta_exe_real))
else:
    CARPETA_BASE = os.path.dirname(os.path.abspath(__file__))

RUTA_CACHE = os.path.join(CARPETA_BASE, "servers_cache.json")
PRIMERA_EJECUCION = not os.path.exists(RUTA_CACHE)
aviso_primera_ejecucion = None

MAPAS = {
    "mp_la": "Aftermath", "mp_dockside": "Cargo", "mp_carrier": "Carrier",
    "mp_drone": "Drone", "mp_express": "Express", "mp_hijacked": "Hijacked",
    "mp_meltdown": "Meltdown", "mp_overflow": "Overflow", "mp_nightclub": "Plaza",
    "mp_raid": "Raid", "mp_slums": "Slums", "mp_village": "Standoff",
    "mp_turbine": "Turbine", "mp_socotra": "Yemen", "mp_nuketown_2020": "Nuketown 2025",
    "mp_downhill": "Downhill", "mp_mirage": "Mirage", "mp_hydro": "Hydro",
    "mp_skate": "Grind", "mp_concert": "Encore", "mp_magma": "Magma",
    "mp_vertigo": "Vertigo", "mp_studio": "Studio", "mp_uplink": "Uplink",
    "mp_bridge": "Detour", "mp_castaway": "Cove", "mp_paintball": "Rush",
    "mp_dig": "Dig", "mp_frostbite": "Frost", "mp_pod": "Pod", "mp_takeoff": "Takeoff",
    "zm_transit": "TranZit", "zm_nuked": "Nuketown Zombies", "zm_highrise": "Die Rise",
    "zm_prison": "Mob of the Dead", "zm_buried": "Buried", "zm_tomb": "Origins"
}

MODOS = {
    "tdm": "Team Deathmatch", "dm": "Free-For-All", "dom": "Domination",
    "sd": "Search & Destroy", "ctf": "Capture the Flag", "hq": "Headquarters",
    "dem": "Demolition", "kc": "Kill Confirmed", "koth": "Hardpoint",
    "conf": "Kill Confirmed", "oic": "One in the Chamber", "sas": "Sticks and Stones",
    "gun": "Gun Game", "shrp": "Sharpshooter", "zclassic": "Classic",
    "zstandard": "Survival", "zgrief": "Grief"
}

tarjetas_activas = {}
orden_actual_tabs = {"t6mp": [], "t6zm": []}
servidores_descubiertos = []
lock_servidores = threading.Lock()
lock_estado_api = threading.Lock()
lock_estado_udp = threading.Lock()
buscando_en_api = False
actualizando_udp = False
ultimo_fetch_api = 0.0
def cargar_cache_disco():
    try:
        if os.path.exists(RUTA_CACHE):
            with open(RUTA_CACHE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [
                    servidor for servidor in data
                    if isinstance(servidor, dict)
                    and servidor.get("key")
                    and servidor.get("ip")
                    and servidor.get("port")
                ]
    except Exception:
        pass
    return []


def guardar_cache_disco(lista):
    temporal = RUTA_CACHE + ".tmp"
    try:
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False)
        os.replace(temporal, RUTA_CACHE)
    except Exception:
        try:
            if os.path.exists(temporal):
                os.remove(temporal)
        except Exception:
            pass


servidores_descubiertos = cargar_cache_disco()


def limpiar_colores(texto):
    return re.sub(r"\^[0-9a-zA-Z]", "", str(texto)).strip()


def enviar_texto_a_consola_externa(hwnd, texto):
    user32 = ctypes.windll.user32
    WM_CHAR = 0x0102
    WM_KEYDOWN = 0x0100
    WM_KEYUP = 0x0101
    for ch in texto:
        user32.PostMessageW(hwnd, WM_CHAR, ord(ch), 0)
        time.sleep(0.01)
    user32.PostMessageW(hwnd, WM_KEYDOWN, 0x0D, 0x001C0001)
    time.sleep(0.02)
    user32.PostMessageW(hwnd, WM_KEYUP, 0x0D, 0xC01C0001)


def buscar_ventanas_plutonium():
    user32 = ctypes.windll.user32
    hwnd_juego = None
    hwnd_consola = None

    def enum_cb(hwnd, _):
        nonlocal hwnd_juego, hwnd_consola
        largo = user32.GetWindowTextLengthW(hwnd)
        if largo > 0:
            buf = ctypes.create_unicode_buffer(largo + 1)
            user32.GetWindowTextW(hwnd, buf, largo + 1)
            titulo = buf.value.lower()
            clase_buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, clase_buf, 64)
            clase = clase_buf.value

            if "plutonium t6" in titulo or "black ops ii" in titulo:
                hwnd_juego = hwnd
            elif clase == "ConsoleWindowClass" and ("plutonium" in titulo or "t6" in titulo):
                hwnd_consola = hwnd
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return hwnd_juego, hwnd_consola


def lanzar_plutonium(modo_juego):
    url = f"plutonium://play/{modo_juego}/"
    try:
        os.startfile(url)
    except Exception:
        pass


def conectar_automaticamente(datos_srv):
    comando_connect = f"connect {datos_srv['ip']}:{datos_srv['port']}"
    hwnd_juego, hwnd_consola = buscar_ventanas_plutonium()

    if hwnd_juego or hwnd_consola:
        if hwnd_consola:
            enviar_texto_a_consola_externa(hwnd_consola, "disconnect")
            time.sleep(1.3)
            enviar_texto_a_consola_externa(hwnd_consola, comando_connect)
        return

    root.after(0, lambda: lanzar_plutonium(datos_srv["modo_juego"]))

    for _ in range(40):
        time.sleep(0.5)
        hwnd_juego, hwnd_consola = buscar_ventanas_plutonium()
        if hwnd_juego and hwnd_consola:
            time.sleep(5.5)
            enviar_texto_a_consola_externa(hwnd_consola, comando_connect)
            return


def conectar_servidor(datos_srv, boton):
    comando_consola = f"connect {datos_srv['ip']}:{datos_srv['port']}"
    try:
        root.clipboard_clear()
        root.clipboard_append(comando_consola)
        root.update_idletasks()
    except tk.TclError:
        return

    temporizador_anterior = getattr(boton, "_temporizador_reset", None)
    if temporizador_anterior is not None:
        try:
            root.after_cancel(temporizador_anterior)
        except tk.TclError:
            pass

    boton.config(
        text="Connecting...",
        bg="#2e7d32",
        activebackground="#388e3c"
    )
    root.update_idletasks()

    threading.Thread(
        target=conectar_automaticamente,
        args=(dict(datos_srv),),
        daemon=True
    ).start()

    def restaurar_boton():
        try:
            if boton.winfo_exists():
                boton.config(
                    text="CONNECT",
                    bg="#e65100",
                    activebackground="#ff6d00"
                )
                boton._temporizador_reset = None
        except tk.TclError:
            pass

    boton._temporizador_reset = root.after(2500, restaurar_boton)

def descargar_json_curl_paralelo(url, timeout_seg=5):
    url_limpia = "".join(url.split())
    solicitud = urllib.request.Request(
        url_limpia,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Accept-Encoding": "gzip"
        }
    )

    with urllib.request.urlopen(solicitud, timeout=float(timeout_seg)) as respuesta:
        contenido = respuesta.read()
        if respuesta.headers.get("Content-Encoding") == "gzip" or contenido[:2] == b"\x1f\x8b":
            contenido = gzip.decompress(contenido)
        return json.loads(contenido.decode("utf-8", errors="ignore"))


def extraer_coincidencia_gameservers(servidor, busqueda_limpia):
    if not isinstance(servidor, dict):
        return None

    nombre_bruto = servidor.get("name") or servidor.get("hostname") or ""
    nombre = limpiar_colores(nombre_bruto)
    if busqueda_limpia not in nombre.lower():
        return None

    ip = str(servidor.get("ip", "")).strip()
    try:
        puerto = int(servidor.get("port", 0))
    except (TypeError, ValueError):
        puerto = 0

    if (not ip or not puerto) and ":" in str(servidor.get("address", "")):
        direccion = str(servidor["address"]).split(":", 1)
        ip = direccion[0].strip()
        try:
            puerto = int(direccion[1].strip())
        except (IndexError, TypeError, ValueError):
            puerto = 0

    if not ip or not puerto:
        return None

    juego = servidor.get("game", {})
    id_juego = str(juego.get("id", "") if isinstance(juego, dict) else juego).upper()
    modo_juego = (
        "t6zm"
        if ("ZM" in id_juego or "ZOMBIE" in nombre.upper() or servidor.get("isZombies") is True)
        else "t6mp"
    )

    mapa_obj = servidor.get("map", {})
    mapa_raw = (
        str(mapa_obj.get("display") or mapa_obj.get("raw") or "")
        if isinstance(mapa_obj, dict)
        else str(mapa_obj)
    ).strip()

    modo_obj = servidor.get("mode", {})
    modo_raw = (
        str(modo_obj.get("display") or modo_obj.get("raw") or "")
        if isinstance(modo_obj, dict)
        else str(modo_obj)
    ).strip()

    jugadores_obj = servidor.get("players", {})
    try:
        if isinstance(jugadores_obj, dict):
            jugadores = int(jugadores_obj.get("current", 0))
            max_jugadores = str(jugadores_obj.get("max", 18))
        else:
            jugadores = int(jugadores_obj or 0)
            max_jugadores = "18"
    except (TypeError, ValueError):
        jugadores = 0
        max_jugadores = "18"

    return {
        "key": f"{ip}:{puerto}",
        "ip": ip,
        "port": puerto,
        "nombre": nombre,
        "modo_juego": modo_juego,
        "mapa_api": MAPAS.get(mapa_raw, mapa_raw or "Unknown"),
        "modo_api": MODOS.get(modo_raw.lower(), modo_raw or "Unknown"),
        "jug_api": jugadores,
        "max_api": max_jugadores
    }


def convertir_cache_a_resultados(lista):
    resultados = []
    for servidor in lista:
        try:
            resultados.append({
                "key": servidor["key"],
                "ip": servidor["ip"],
                "port": servidor["port"],
                "nombre": servidor["nombre"],
                "modo_juego": servidor["modo_juego"],
                "mapa": servidor.get("mapa_api", "Unknown"),
                "modo": servidor.get("modo_api", "Unknown"),
                "jugadores": servidor.get("jug_api", 0),
                "max_jug": servidor.get("max_api", "18"),
                "ping_txt": "...",
                "color_ping": "#888888"
            })
        except (KeyError, TypeError):
            continue
    return resultados
def agregar_descubiertos_y_pintar(nuevos_items):
    global servidores_descubiertos
    if not nuevos_items:
        return

    with lock_servidores:
        existentes = {
            servidor["key"]: servidor
            for servidor in servidores_descubiertos
            if isinstance(servidor, dict) and servidor.get("key")
        }
        for item in nuevos_items:
            existentes[item["key"]] = item
        servidores_descubiertos = list(existentes.values())
        copia_completa = list(servidores_descubiertos)
        guardar_cache_disco(copia_completa)

    resultados_api = convertir_cache_a_resultados(copia_completa)
    root.after(0, lambda datos=resultados_api: sincronizar_interfaz(datos))
    threading.Thread(target=actualizar_estado_udp, daemon=True).start()


def descargar_desde_gameservers_paralelo():
    global servidores_descubiertos
    busqueda = " ".join(BUSQUEDA_SERVIDORES.split()).lower()
    marca_tiempo = int(time.time() * 1000)
    host = "gameserve" + ".rs"
    ruta = "/" + "/".join(["api", "v1", "servers"])
    offsets = [0, 500, 1000, 1500, 2000, 2500, 3000]
    paginas_ok = [0]
    encontrados_totales = {}
    lock_barrido = threading.Lock()

    def consultar_pagina(offset):
        parametros = urllib.parse.urlencode({"limit": 500, "offset": offset, "t": marca_tiempo})
        url = f"https://{host}{ruta}?{parametros}"
        try:
            respuesta = descargar_json_curl_paralelo(url, timeout_seg=5)
            bloque = respuesta.get("data", {}) if isinstance(respuesta, dict) else {}
            servidores = bloque.get("servers", []) if isinstance(bloque, dict) else []
            encontrados = []
            for servidor in servidores:
                item = extraer_coincidencia_gameservers(servidor, busqueda)
                if item:
                    encontrados.append(item)
            with lock_barrido:
                paginas_ok[0] += 1
                for item in encontrados:
                    encontrados_totales[item["key"]] = item
            if encontrados:
                agregar_descubiertos_y_pintar(encontrados)
        except Exception:
            pass

    hilos = [threading.Thread(target=consultar_pagina, args=(offset,), daemon=True) for offset in offsets]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    if paginas_ok[0] == len(offsets) and encontrados_totales:
        lista_limpia = list(encontrados_totales.values())
        with lock_servidores:
            servidores_descubiertos = lista_limpia
            guardar_cache_disco(lista_limpia)
        resultados_api = convertir_cache_a_resultados(lista_limpia)
        root.after(0, lambda datos=resultados_api: sincronizar_interfaz(datos))
        threading.Thread(target=actualizar_estado_udp, daemon=True).start()


def consultar_udp_directo(ip, puerto):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(1.5)
    try:
        inicio = time.perf_counter()
        sock.sendto(b"\xff\xff\xff\xffgetstatus\n", (ip, puerto))
        datos, _ = sock.recvfrom(8192)
        ping = int((time.perf_counter() - inicio) * 1000)

        lineas = datos.decode("latin-1", errors="ignore").split("\n")
        info = {}
        if len(lineas) > 1:
            partes = lineas[1].split("\\")
            for indice in range(1, len(partes) - 1, 2):
                info[partes[indice].lower()] = partes[indice + 1]

        jugadores_reales = 0
        for linea in lineas[2:]:
            campos = linea.strip().split()
            if len(campos) >= 2 and campos[1] != "0":
                jugadores_reales += 1

        mapa_raw = info.get("mapname", "").strip()
        modo_raw = (info.get("g_gametype") or info.get("gametype") or "").strip()
        mapa = MAPAS.get(mapa_raw, mapa_raw) if mapa_raw else ""
        modo = MODOS.get(modo_raw.lower(), modo_raw.upper()) if modo_raw else ""

        return ping, jugadores_reales, info.get("sv_maxclients", ""), mapa, modo
    except Exception:
        return None
    finally:
        sock.close()
def tarea_descubrir_en_segundo_plano():
    global buscando_en_api, ultimo_fetch_api
    with lock_estado_api:
        if buscando_en_api:
            return
        buscando_en_api = True

    try:
        descargar_desde_gameservers_paralelo()
    finally:
        with lock_estado_api:
            ultimo_fetch_api = time.time()
            buscando_en_api = False


def actualizar_estado_udp():
    global actualizando_udp
    with lock_estado_udp:
        if actualizando_udp:
            return
        actualizando_udp = True

    try:
        with lock_servidores:
            copia = list(servidores_descubiertos)
        if not copia:
            return

        resultados = []
        lock_resultados = threading.Lock()

        def procesar(servidor):
            udp = consultar_udp_directo(servidor["ip"], servidor["port"])
            if udp is None:
                resultado = {
                    "key": servidor["key"], "ip": servidor["ip"], "port": servidor["port"],
                    "nombre": servidor["nombre"], "modo_juego": servidor["modo_juego"],
                    "mapa": servidor.get("mapa_api", "Unknown"),
                    "modo": servidor.get("modo_api", "Unknown"),
                    "jugadores": servidor.get("jug_api", 0),
                    "max_jug": servidor.get("max_api", "18"),
                    "ping_txt": "VPN", "color_ping": "#4caf50"
                }
            else:
                ping, jugadores, max_udp, mapa_udp, modo_udp = udp
                if ping < 80:
                    color_ping = "#4caf50"
                elif ping < 150:
                    color_ping = "#ff9800"
                else:
                    color_ping = "#f44336"

                resultado = {
                    "key": servidor["key"], "ip": servidor["ip"], "port": servidor["port"],
                    "nombre": servidor["nombre"], "modo_juego": servidor["modo_juego"],
                    "mapa": mapa_udp or servidor.get("mapa_api", "Unknown"),
                    "modo": modo_udp or servidor.get("modo_api", "Unknown"),
                    "jugadores": jugadores,
                    "max_jug": max_udp or servidor.get("max_api", "18"),
                    "ping_txt": f"{ping} ms", "color_ping": color_ping
                }

            with lock_resultados:
                resultados.append(resultado)

        hilos = [threading.Thread(target=procesar, args=(servidor,), daemon=True) for servidor in copia]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()

        if resultados:
            root.after(0, lambda datos=resultados: sincronizar_interfaz(datos))
    finally:
        with lock_estado_udp:
            actualizando_udp = False


def cerrar_aviso_primera_ejecucion():
    global aviso_primera_ejecucion
    if aviso_primera_ejecucion is not None:
        try:
            if aviso_primera_ejecucion.winfo_exists():
                aviso_primera_ejecucion.destroy()
        except tk.TclError:
            pass
        aviso_primera_ejecucion = None


def mostrar_aviso_primera_ejecucion():
    global aviso_primera_ejecucion
    if not PRIMERA_EJECUCION or aviso_primera_ejecucion is not None:
        return

    ventana = tk.Toplevel(root)
    aviso_primera_ejecucion = ventana
    ventana.title("First startup")
    ventana.configure(bg="#1e1e1e")
    ventana.resizable(False, False)
    ventana.transient(root)

    ancho = 390
    alto = 190
    root.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - ancho) // 2
    y = root.winfo_rooty() + (root.winfo_height() - alto) // 2
    ventana.geometry(f"{ancho}x{alto}+{x}+{y}")

    estilo = ttk.Style(ventana)
    estilo.configure("FirstRun.TNotebook", background="#1e1e1e", borderwidth=0)
    estilo.configure("FirstRun.TNotebook.Tab", background="#2a2a2a", foreground="#bbbbbb", padding=[12, 5], font=("Segoe UI", 8, "bold"))
    estilo.map("FirstRun.TNotebook.Tab", background=[("selected", "#e65100"), ("active", "#333333")], foreground=[("selected", "#ffffff"), ("active", "#ffffff")])
    estilo.layout("FirstRun.TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [("Notebook.label", {"side": "top", "sticky": ""})]})]})])

    pestanas = ttk.Notebook(ventana, style="FirstRun.TNotebook")
    pestanas.pack(fill="both", expand=True, padx=12, pady=(12, 6))

    mensajes = {
        "ES": "¡Primera ejecución!\n\nEsperá unos segundos mientras se actualiza la lista de servidores.",
        "EN": "First startup!\n\nPlease wait a few seconds while the server list is updated.",
        "BR": "Primeira execução!\n\nAguarde alguns segundos enquanto a lista de servidores é atualizada."
    }

    for idioma in ("ES", "EN", "BR"):
        pagina = tk.Frame(pestanas, bg="#1e1e1e")
        pestanas.add(pagina, text=idioma)
        tk.Label(
            pagina, text=mensajes[idioma], font=("Segoe UI", 9),
            bg="#1e1e1e", fg="#dddddd", justify="center", anchor="center", wraplength=340
        ).pack(fill="both", expand=True, padx=12, pady=12)

    tk.Button(
        ventana, text="Close", font=("Segoe UI", 8, "bold"), width=6, height=1,
        bg="#333333", fg="white", activebackground="#444444", activeforeground="white",
        bd=0, highlightthickness=0, takefocus=0, cursor="hand2", command=cerrar_aviso_primera_ejecucion
    ).pack(anchor="e", padx=12, pady=(0, 10))

    ventana.bind("<Escape>", lambda _event: cerrar_aviso_primera_ejecucion())
def sincronizar_interfaz(resultados):
    if resultados:
        lbl_estado.config(text=f"Active servers: {len(resultados)}", fg="#888888")
    else:
        lbl_estado.config(text="Searching servers...", fg="#ffb74d")

    claves = {resultado["key"] for resultado in resultados}

    for key in list(tarjetas_activas.keys()):
        if key not in claves:
            tarjetas_activas[key]["frame"].destroy()
            del tarjetas_activas[key]

    for resultado in resultados:
        key = resultado["key"]
        if key not in tarjetas_activas:
            contenedor = tab_zm if resultado["modo_juego"] == "t6zm" else tab_mp

            frame = tk.Frame(contenedor, bg="#1e1e1e", bd=1, relief="solid", padx=14, pady=10)
            info_frame = tk.Frame(frame, bg="#1e1e1e")
            info_frame.pack(side="left", fill="both", expand=True)

            lbl_nombre = tk.Label(
                info_frame, text=resultado["nombre"],
                font=("Segoe UI", 11, "bold"), bg="#1e1e1e", fg="#ffffff", anchor="w"
            )
            lbl_nombre.pack(fill="x")

            lbl_info = tk.Label(
                info_frame, text="",
                font=("Segoe UI", 9), bg="#1e1e1e", fg="#dddddd", anchor="w"
            )
            lbl_info.pack(fill="x", pady=(3, 0))

            derecha = tk.Frame(frame, bg="#1e1e1e")
            derecha.pack(side="right")

            lbl_ping = tk.Label(
                derecha, text="",
                font=("Segoe UI", 9, "bold"), bg="#1e1e1e", fg="#4caf50", width=7
            )
            lbl_ping.pack(side="left", padx=(0, 10))

            datos_servidor = {
                "ip": resultado["ip"],
                "port": resultado["port"],
                "modo_juego": resultado["modo_juego"]
            }

            boton = tk.Button(
                derecha, text="CONNECT", font=("Segoe UI", 9, "bold"), width=24,
                bg="#e65100", fg="white", activebackground="#ff6d00", activeforeground="white",
                bd=0, padx=2, pady=7, cursor="hand2"
            )
            boton.config(command=lambda d=datos_servidor, b=boton: conectar_servidor(d, b))
            boton.pack(side="right")

            tarjetas_activas[key] = {
                "frame": frame,
                "lbl_nombre": lbl_nombre,
                "lbl_info": lbl_info,
                "lbl_ping": lbl_ping,
                "datos": datos_servidor
            }

        tarjeta = tarjetas_activas[key]
        tarjeta["datos"]["ip"] = resultado["ip"]
        tarjeta["datos"]["port"] = resultado["port"]
        tarjeta["datos"]["modo_juego"] = resultado["modo_juego"]

        tarjeta["lbl_nombre"].config(text=resultado["nombre"])
        tarjeta["lbl_info"].config(
            text=f"Map: {resultado['mapa']}  |  Mode: {resultado['modo']}  |  Players: {resultado['jugadores']}/{resultado['max_jug']}",
            fg="#dddddd"
        )
        tarjeta["lbl_ping"].config(text=resultado["ping_txt"], fg=resultado["color_ping"])

    for modo in ("t6mp", "t6zm"):
        grupo = [resultado for resultado in resultados if resultado["modo_juego"] == modo]
        grupo.sort(key=lambda item: (item["jugadores"], item["nombre"]), reverse=True)
        nuevo_orden = [item["key"] for item in grupo]

        if orden_actual_tabs[modo] != nuevo_orden:
            orden_actual_tabs[modo] = nuevo_orden
            for key in nuevo_orden:
                tarjeta = tarjetas_activas.get(key)
                if tarjeta:
                    tarjeta["frame"].pack_forget()
                    tarjeta["frame"].pack(fill="x", padx=4, pady=6)


def refrescar_manual():
    lbl_estado.config(text="Searching servers...", fg="#ffb74d")
    threading.Thread(target=actualizar_estado_udp, daemon=True).start()
    threading.Thread(target=tarea_descubrir_en_segundo_plano, daemon=True).start()


def ciclo_auto_refresh():
    threading.Thread(target=actualizar_estado_udp, daemon=True).start()
    with lock_estado_api:
        debe_buscar = (time.time() - ultimo_fetch_api) >= 45.0
    if debe_buscar:
        threading.Thread(target=tarea_descubrir_en_segundo_plano, daemon=True).start()
    root.after(3000, ciclo_auto_refresh)
def abrir_about():
    ventana = tk.Toplevel(root)
    ventana.title("About")
    ventana.configure(bg="#1e1e1e")
    ventana.resizable(False, False)
    ventana.transient(root)
    ventana.grab_set()

    ancho = 480
    alto = 370
    root.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - ancho) // 2
    y = root.winfo_rooty() + (root.winfo_height() - alto) // 2
    ventana.geometry(f"{ancho}x{alto}+{x}+{y}")

    estilo = ttk.Style(ventana)
    estilo.configure("About.TNotebook", background="#1e1e1e", borderwidth=0)
    estilo.configure("About.TNotebook.Tab", background="#2a2a2a", foreground="#bbbbbb", padding=[12, 5], font=("Segoe UI", 8, "bold"))
    estilo.map("About.TNotebook.Tab", background=[("selected", "#e65100"), ("active", "#333333")], foreground=[("selected", "#ffffff"), ("active", "#ffffff")])
    estilo.layout("About.TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [("Notebook.label", {"side": "top", "sticky": ""})]})]})])

    notebook_about = ttk.Notebook(ventana, style="About.TNotebook")
    notebook_about.pack(fill="both", expand=True, padx=12, pady=(12, 8))

    descripciones = {
        "ES": (
            "Explorador de servidores de Plutonium T6 (Multiplayer y Zombies).\n\n"
            "• Conexión directa: Presione CONNECT para iniciar el juego y conectarse "
            "automáticamente al servidor (si ya se encuentra en una partida, se desconectará "
            "y cambiará de servidor de forma automática).\n"
            "• Información en tiempo real: Visualice el mapa actual, el modo de juego, "
            "los jugadores activos y su latencia real.\n"
            "• Carga inmediata: Almacena la lista de servidores localmente para un inicio rápido."
        ),
        "EN": (
            "Server browser for Plutonium T6 (Multiplayer & Zombies).\n\n"
            "• Direct connection: Press CONNECT to launch the game and join the server "
            "automatically (if you are already in a match, it will disconnect and switch "
            "servers for you).\n"
            "• Real-time information: View the current map, game mode, active players, "
            "and your actual latency.\n"
            "• Instant loading: Caches the server list locally for a fast startup."
        ),
        "BR": (
            "Navegador de servidores do Plutonium T6 (Multiplayer e Zombies).\n\n"
            "• Conexão direta: Pressione CONNECT para iniciar o jogo e conectar-se "
            "automaticamente ao servidor (caso já esteja em uma partida, ele será "
            "desconectado e transferido para o novo servidor automaticamente).\n"
            "• Informações em tempo real: Visualize o mapa atual, o modo de jogo, "
            "os jogadores ativos e a sua latência real.\n"
            "• Carregamento imediato: Armazena a lista de servidores localmente para uma inicialização rápida."
        )
    }


    def copiar_correo(lbl):
        try:
            ventana.clipboard_clear()
            ventana.clipboard_append("ltda.lab.sa@gmail.com")
            lbl.config(text="ltda.lab.sa@gmail.com  (Copied!)", fg="#4caf50")
            ventana.after(1800, lambda: lbl.winfo_exists() and lbl.config(text="ltda.lab.sa@gmail.com", fg="#64b5f6"))
        except tk.TclError:
            pass

    for idioma in ("ES", "EN", "BR"):
        pagina = tk.Frame(notebook_about, bg="#1e1e1e")
        notebook_about.add(pagina, text=idioma)

        cabecera = tk.Frame(pagina, bg="#1e1e1e")
        cabecera.pack(fill="x", padx=14, pady=(12, 4))

        tk.Label(
            cabecera, text="Sao Paulo Server Launcher",
            font=("Segoe UI", 10, "bold"), bg="#1e1e1e", fg="#ffffff"
        ).pack(side="left")

        tk.Label(
            pagina, text=descripciones[idioma], font=("Segoe UI", 9),
            bg="#1e1e1e", fg="#cccccc", justify="left", anchor="nw", wraplength=425
        ).pack(fill="x", padx=14, pady=(2, 10))

        card = tk.Frame(pagina, bg="#252525", bd=1, relief="solid", padx=12, pady=8)
        card.pack(fill="x", padx=14, pady=(0, 8))

        fila_ver = tk.Frame(card, bg="#252525")
        fila_ver.pack(fill="x", pady=1)
        tk.Label(fila_ver, text="Version:", font=("Segoe UI", 8, "bold"), bg="#252525", fg="#aaaaaa", width=11, anchor="w").pack(side="left")
        tk.Label(fila_ver, text="1.0.0", font=("Segoe UI", 8), bg="#252525", fg="#ffffff", anchor="w").pack(side="left")

        fila_dev = tk.Frame(card, bg="#252525")
        fila_dev.pack(fill="x", pady=1)
        tk.Label(fila_dev, text="Created by:", font=("Segoe UI", 8, "bold"), bg="#252525", fg="#aaaaaa", width=11, anchor="w").pack(side="left")
        tk.Label(fila_dev, text="LTDA-lab", font=("Segoe UI", 8, "bold"), bg="#252525", fg="#4caf50", anchor="w").pack(side="left")

        fila_mail = tk.Frame(card, bg="#252525")
        fila_mail.pack(fill="x", pady=1)
        tk.Label(fila_mail, text="Contact:", font=("Segoe UI", 8, "bold"), bg="#252525", fg="#aaaaaa", width=11, anchor="w").pack(side="left")
        lbl_mail = tk.Label(fila_mail, text="ltda.lab.sa@gmail.com", font=("Segoe UI", 8, "underline"), bg="#252525", fg="#64b5f6", cursor="hand2", anchor="w")
        lbl_mail.pack(side="left")
        lbl_mail.bind("<Button-1>", lambda _e, l=lbl_mail: copiar_correo(l))

        fila_git = tk.Frame(card, bg="#252525")
        fila_git.pack(fill="x", pady=1)
        tk.Label(fila_git, text="GitHub:", font=("Segoe UI", 8, "bold"), bg="#252525", fg="#aaaaaa", width=11, anchor="w").pack(side="left")
        lbl_git = tk.Label(fila_git, text="https://github.com/LTDA-lab", font=("Segoe UI", 8, "underline"), bg="#252525", fg="#64b5f6", cursor="hand2", anchor="w")
        lbl_git.pack(side="left")
        lbl_git.bind("<Button-1>", lambda _e: webbrowser.open("https://github.com/LTDA-lab"))

    tk.Button(
        ventana, text="Close", font=("Segoe UI", 8, "bold"), width=6, height=1,
        bg="#333333", fg="white", activebackground="#444444", activeforeground="white",
        bd=0, padx=0, pady=1, highlightthickness=0, takefocus=0, cursor="hand2", command=ventana.destroy
    ).pack(anchor="e", padx=12, pady=(0, 10))

    ventana.bind("<Escape>", lambda _event: ventana.destroy())



# --- INTERFAZ GRÁFICA ---
root = tk.Tk()
root.title("Sao Paulo Server Launcher")
root.geometry("670x540")
root.configure(bg="#121212")
root.resizable(False, False)

style = ttk.Style()
style.theme_use("default")

style.configure("Main.TNotebook", background="#121212", borderwidth=0)
style.configure("Main.TNotebook.Tab", background="#1e1e1e", foreground="#aaaaaa", padding=[14, 6], font=("Segoe UI", 10, "bold"))
style.map("Main.TNotebook.Tab", background=[("selected", "#e65100"), ("active", "#333333")], foreground=[("selected", "#ffffff"), ("active", "#ffffff")])
style.layout("Main.TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [("Notebook.label", {"side": "top", "sticky": ""})]})]})])

header = tk.Frame(root, bg="#121212")
header.pack(fill="x", padx=20, pady=(15, 10))

titulo_frame = tk.Frame(header, bg="#121212")
titulo_frame.pack(side="left")

tk.Label(titulo_frame, text="Sao Paulo ", font=("Segoe UI", 14, "bold"), bg="#121212", fg="#4caf50").pack(side="left")
tk.Label(titulo_frame, text="Server Launcher", font=("Segoe UI", 14, "bold"), bg="#121212", fg="#ffffff").pack(side="left")

btn_refresh = tk.Button(
    header, text="↻ Refresh", font=("Segoe UI", 9, "bold"),
    bg="#2a2a2a", fg="#ffffff", activebackground="#3a3a3a", activeforeground="#ffffff",
    bd=0, padx=10, pady=5, cursor="hand2", command=refrescar_manual
)
btn_refresh.pack(side="right")

lbl_estado = tk.Label(header, text="Searching servers...", font=("Segoe UI", 9), bg="#121212", fg="#ffb74d")
lbl_estado.pack(side="right", padx=(0, 12))

btn_about = tk.Button(
    header, text="About", font=("Segoe UI", 8, "bold"),
    bg="#242424", fg="#aaaaaa", activebackground="#333333", activeforeground="#ffffff",
    bd=0, padx=8, pady=4, cursor="hand2", command=abrir_about
)
btn_about.pack(side="right", padx=(0, 10))


notebook = ttk.Notebook(root, style="Main.TNotebook")
notebook.pack(fill="both", expand=True, padx=20, pady=(0, 15))

tab_mp = tk.Frame(notebook, bg="#121212")
tab_zm = tk.Frame(notebook, bg="#121212")

notebook.add(tab_mp, text="  Multiplayer  ")
notebook.add(tab_zm, text="  Zombies  ")

if servidores_descubiertos:
    root.after(
        0,
        lambda datos=convertir_cache_a_resultados(servidores_descubiertos): sincronizar_interfaz(datos)
    )

if PRIMERA_EJECUCION:
    mostrar_aviso_primera_ejecucion()

threading.Thread(target=tarea_descubrir_en_segundo_plano, daemon=True).start()

ciclo_auto_refresh()
root.mainloop()
