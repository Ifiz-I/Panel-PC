# Panel PC

> Convierte un móvil viejo en un panel de control privado para tu PC con Windows.

🇬🇧 [Read in English](README.md)

Panel PC enseña en tu móvil el estado de tu PC en directo, te deja abrir y cerrar aplicaciones, lanzar acciones rápidas, seguir las descargas de Steam / Epic / Windows y ver cualquier ventana o pantalla del PC (por ejemplo Discord con las cámaras de tus amigos) mientras juegas en el monitor principal. Funciona solo en **tu** PC y en **tu** red privada: no hay servidor en la nube, ni cuentas, ni telemetría.

**Idiomas:** English · Español · Français · Deutsch · Português · Italiano · 中文 · 日本語 · Русский · 한국어 (se cambian desde la ventana del PC y desde el móvil).

---

## Funciones

| Pestaña | Qué hace |
|---|---|
| **Recursos** | CPU, GPU (NVIDIA), RAM (GB usados / totales), temperatura de la GPU, gráfica de CPU del último minuto, velocidad de bajada y subida de **Ethernet** y del enlace, **discos** con el espacio usado (internos, **externos/USB** y de red) y los 4 procesos que más CPU consumen. |
| **Control** | Eliges tus aplicaciones (detectadas desde el menú Inicio, con sus iconos reales) y las abres. Lista de aplicaciones abiertas en el PC con su RAM; las cierras con calma o a la fuerza. Acciones rápidas: silenciar / desilenciar, bloquear, captura, suspender, reiniciar, apagar (con confirmación), bajar / subir volumen, play / pausa. **Girar 180°** da la vuelta a todo el panel (útil si el móvil descansa boca abajo mientras carga). |
| **Descargas** | Steam (descargando, en pausa, actualizaciones pendientes, progreso), Epic Games (instalaciones en curso, % aproximado), Windows Update (actualizaciones pendientes y descargadas, reinicio pendiente). Se muestran **Por instalar** primero, luego **Descargadas, listas para instalar** (✓) y después **Completadas** ("X ha sido instalado / se ha actualizado", con el icono del juego). |
| **Cámaras** | Vídeo en directo de cualquier ventana o pantalla del PC en el móvil. Funciona con la ventana minimizada o detrás de otras (mira *Limitaciones conocidas*). Calidad Ligera / Normal / Fluida. También indica si [Spacedesk](https://www.spacedesk.net) está en marcha y la dirección del PC en la red local. |

Más detalles:

- Las aplicaciones instaladas se buscan en los accesos directos del menú Inicio; tus favoritas se guardan en el PC, no en el móvil.
- Cerrar una aplicación pide confirmación; si unos segundos después sigue abierta, el botón pasa a **Forzar**.
- Reiniciar y apagar se ejecutan a los 5 segundos para que el móvil reciba antes la respuesta.
- La ventana del PC permite copiar la dirección, cambiar el PIN, volver a buscar aplicaciones, crear el acceso directo de Discord, iniciar con Windows, permitir la red local y cambiar de idioma.

## Cómo funciona

```
 Móvil (navegador o app Android)  ──Tailscale (cifrado)──►  PanelPC.exe en tu PC
        muestra la página del panel                          · sirve la página del panel
        envía tus pulsaciones                                · lee CPU / discos / descargas…
                                                             · ejecuta las acciones que confirmas
```

1. **`PanelPC.exe`** arranca un pequeño servidor web en el puerto `8765`. Lee los datos del propio PC y ejecuta las acciones.
2. **Tailscale** crea una red privada y cifrada entre tu móvil y tu PC, con tu propia cuenta.
3. El **móvil** abre la página del panel que sirve el PC (en cualquier navegador o en la app Android opcional, que es solo una ventana a pantalla completa a esa página).

Quien lo instala ve **su propio PC** en el panel: todo es local a la máquina donde se ejecuta `PanelPC.exe`.

## Requisitos

- Windows 10 / 11.
- [Tailscale](https://tailscale.com/download) en el PC y en el móvil, con la **misma cuenta** (basta el plan personal gratuito).
- Un móvil con navegador. App Android opcional: Android 7.0 o superior.
- Para compilar desde el código: [Python](https://www.python.org) 3.10 o superior (marca *Add Python to PATH*).

## Instalación

### Opción A – descargar el programa
Entra en **Releases** y descarga `PanelPC.exe` (y `PanelPC.apk` para Android). Windows o tu antivirus pueden avisar de que el programa no está firmado: los programas empaquetados con PyInstaller a veces se marcan por error.

### Opción B – compilarlo tú
1. Instala Python (con *Add Python to PATH*).
2. Descarga o clona este repositorio.
3. Haz doble clic en **`build.bat`**. Instala las dependencias y crea `dist\PanelPC.exe`. El propio script cierra una copia abierta.

### Opción C – ejecutarlo desde el código
```bat
pip install -r requirements.txt
python panel_app.py     :: ventana + servidor
python server.py        :: solo el servidor, muestra la dirección y el PIN en la consola
```

## Primer uso

1. Instala Tailscale en el PC y en el móvil e inicia sesión con la misma cuenta. Déjalo conectado en el móvil.
2. Abre `PanelPC.exe`. Si el firewall de Windows pregunta, permite redes **privadas y públicas** (el propio programa rechaza todo lo que no venga de Tailscale).
3. La ventana muestra la **dirección** (`http://100.x.y.z:8765`) y el **PIN**.
4. En el móvil, abre esa dirección e introduce el PIN. Queda recordado en ese móvil.
5. En la ventana, marca **Iniciar con Windows** para que arranque solo y minimizado.

Uso diario: enciendes el PC y abres el panel en el móvil.

## App Android (opcional)

La carpeta `android/` es una app Android muy pequeña: una ventana a pantalla completa al panel que mantiene la pantalla encendida mientras está abierta. La primera vez pide la dirección Tailscale del PC (el PIN queda recordado). Dentro de la app, **Control → Esta app → Cambiar dirección del PC** permite cambiarla después. El panel se carga desde el PC, así que **no hace falta recompilar la app cuando cambia el panel**.

Compílala gratis con GitHub Actions:

1. Sube este repositorio a GitHub.
2. El workflow *Build APK* se ejecuta en cada subida a `main` (el APK aparece como archivo de esa ejecución).
3. Para tener un enlace de descarga, crea un **Release** con una etiqueta tipo `v1.0`: `PanelPC.apk` y `PanelPC.exe` se adjuntan solos.
4. En el móvil, descarga `PanelPC.apk` e instálalo (permite *instalar apps desconocidas* a tu navegador; elige *Instalar de todos modos* si Play Protect avisa). Es una compilación firmada en modo depuración.

Consejo: en Android activa **VPN siempre activa** para Tailscale y quítale las restricciones de batería para que la conexión esté siempre lista.

## Modelo de seguridad

- **Red:** el servidor solo acepta conexiones del propio PC y del rango de Tailscale (`100.64.0.0/10`). La red local está bloqueada salvo que marques *Permitir también la red local* en la ventana (menos seguro).
- **PIN:** todas las peticiones necesitan el PIN. Tras 5 intentos fallidos desde un dispositivo, se bloquea un minuto. El PIN se genera al azar la primera vez y se puede cambiar (4–8 cifras).
- **Acciones:** solo se puede ejecutar una lista fija de acciones. Suspender, reiniciar y apagar exigen una confirmación explícita. Solo se pueden abrir o cerrar aplicaciones que aparezcan en las listas escaneadas o en ejecución.
- **La transmisión de pantalla** usa un token temporal (1 hora) y como máximo 2 transmisiones a la vez.
- **Nunca** expongas el puerto 8765 a internet: ni redirección de puertos ni Tailscale Funnel. El tráfico dentro de Tailscale va cifrado de extremo a extremo.
- Recuerda que quien tenga el PIN **y** acceso a tu red de Tailscale puede controlar el PC.

## Privacidad

Sin telemetría, sin analíticas y sin cuentas propias. No se envía nada al autor. Las únicas peticiones externas las hace el móvil: la propia Tailscale y, en la lista *Completadas*, la imagen del juego desde la CDN de Steam cuando el PC no tiene un icono local.

## Configuración y archivos

Los ajustes se guardan en `%APPDATA%\PanelPC`:

| Archivo | Contenido |
|---|---|
| `config.json` | `pin`, `lang`, `favorites`, `allow_lan`, `spacedesk_port` (por defecto 28252) |
| `apps_cache.json` | caché de las aplicaciones detectadas y sus iconos |
| `history.json` | instalaciones / actualizaciones completadas (hasta 15, 7 días) |

Puedes editar `config.json` (cierra antes el programa). Un `panel.html` o `lang.json` colocado en esa carpeta **sustituye** al incluido, así que puedes cambiar el diseño o las traducciones sin recompilar.

## Idiomas

Todos los textos están en `lang.json`, compartido por el panel del móvil y la ventana del PC. Para añadir un idioma:

1. Copia el bloque `"en"`, cambia el código (por ejemplo `"nl"`) y traduce todos los valores. Pon en `"_name"` el nombre del idioma en ese idioma.
2. Deja intactos los marcadores (`{n}`, `{w}`, `{used}`…).
3. Aparece solo en los dos menús de idioma.

Para los mensajes de la propia app Android, añade `android/app/src/main/res/values-xx/strings.xml`.

## Estructura del proyecto

```
server.py        servidor local: estadísticas, acciones, apps, descargas, transmisión de pantalla
panel.html       el panel del móvil (un solo archivo, sin dependencias externas)
lang.json        traducciones
panel_app.py     la ventana del PC (se convierte en PanelPC.exe)
build.bat        crea dist\PanelPC.exe
requirements.txt psutil, pycaw (opcional), pillow
android/         app Android (WebView) compilada con GitHub Actions
.github/workflows/release.yml   compila PanelPC.exe al crear una etiqueta (windows-latest)
.github/workflows/apk.yml       compila PanelPC.apk (ubuntu-latest)
```

## API HTTP interna

Todos los puntos salvo `/`, `/lang.json` y `/stream` necesitan la cabecera `X-Pin`. Son una interfaz interna entre el panel y el servidor y pueden cambiar.

| Método | Ruta | Para qué |
|---|---|---|
| GET | `/api/stats` | CPU, GPU, RAM, temperatura, estado del sonido, procesos, discos, Ethernet |
| GET | `/api/apps` · POST `/api/launch`, `/api/favorites` | aplicaciones instaladas, favoritas, abrir |
| GET | `/api/running` · POST `/api/close` | aplicaciones abiertas, cerrar / forzar |
| POST | `/api/action` | silenciar, volumen, bloquear, captura, suspender, reiniciar, apagar… |
| GET | `/api/downloads` · POST `/api/clear_done` | estado e historial de Steam / Epic / Windows |
| GET | `/api/sources`, `/api/stream_token` · `/stream` | ventanas y pantallas, transmisión MJPEG |
| GET | `/api/spacedesk` | estado de Spacedesk y dirección de la red local |

## Solución de problemas

- **`PermissionError` / acceso denegado al compilar:** `PanelPC.exe` sigue abierto (cerrar la ventana solo la minimiza). Usa **Salir** en la ventana o finaliza el proceso en el Administrador de tareas y vuelve a ejecutar `build.bat`.
- **El móvil no conecta:** Tailscale debe estar activo en el móvil y en el PC, con la misma cuenta. Revisa la dirección en la ventana del PC. Si el servidor responde *403*, el móvil no está entrando por Tailscale.
- **Firewall de Windows:** permite el programa en redes privadas **y** públicas la primera vez.
- **La GPU marca 0 %:** solo se leen tarjetas NVIDIA (con `nvidia-smi`).
- **El botón de silenciar se desajusta:** leer el estado real necesita `pycaw`; sin él el botón solo alterna.
- **El vídeo de Discord se congela o sale gris al minimizarlo o taparlo:** Discord deja de dibujar el vídeo en ese caso. En la ventana del PC usa **Crear acceso directo de Discord para el panel**, cierra Discord del todo (también en la bandeja) y ábrelo con ese acceso directo. Si aun así se congela, deja Discord visible en una segunda pantalla (o la pantalla virtual de Spacedesk) y transmite esa pantalla.
- **Discord no aparece en Cámaras:** minimízalo con el botón *—*; si está oculto en la bandeja, no tiene ventana que capturar.
- **Suspender hiberna:** depende de la configuración de energía de Windows (hibernación activada).
- **Algunas aplicaciones de la Microsoft Store** no tienen icono o no aparecen en *Abiertas ahora*.
- **Aviso del antivirus con el .exe:** es un falso positivo conocido de los programas de PyInstaller; siempre puedes compilarlo tú.

## Limitaciones conocidas

- Solo Windows. Varias funciones dependen de APIs de Windows (captura de ventanas, detección de discos, Steam / Epic / Windows Update, teclas de volumen) y funcionan "en la medida de lo posible": pueden comportarse distinto en algunos equipos. Abre una incidencia con los detalles.
- El porcentaje de Epic Games es una estimación; el progreso de Steam combina varias pistas porque Steam no siempre actualiza su manifiesto mientras descarga.
- La captura de aplicaciones que dibujan con la GPU (como Discord) puede salir negra o congelada según la aplicación.
- Spacedesk está pensado para redes locales; fuera de casa puede no funcionar.
- La app Android es una compilación firmada en modo depuración y usa HTTP dentro de la red de Tailscale (que ya va cifrada).

## Preguntas frecuentes

**Si alguien lo instala, ¿verá mi PC?** No. Cada instalación muestra el PC donde se ejecuta, con su propio PIN y su propia red de Tailscale.

**¿Funciona fuera de casa?** Sí, a través de Tailscale (salvo Spacedesk).

**¿Se puede usar sin Tailscale?** Solo en la red local, marcando *Permitir también la red local* (menos seguro).

**¿Varios móviles o varios PCs?** Varios móviles pueden usar la misma dirección y PIN. Para varios PCs, instálalo en cada uno; cada uno tiene su dirección.

**¿Necesito la app Android?** No, vale el navegador de cualquier móvil. La app solo añade pantalla completa y mantiene la pantalla encendida.

## Contribuir

Las incidencias y las pull requests son bienvenidas. La forma más fácil de ayudar es revisar o añadir traducciones en `lang.json`.
