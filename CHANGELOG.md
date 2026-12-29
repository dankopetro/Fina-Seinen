# Historial de Versiones (Changelog) - Fina Seinen

Todas las actualizaciones y cambios notables de este proyecto serán documentados en este archivo.

## 🚀 ¿Qué archivo descargar en cada Release?
A partir de las versiones `v3.5.x`, en la página de **Releases** encontrarás dos formatos de instaladores `.AppImage`:

1.  **fina-seinen_v..._amd64.AppImage (RECOMENDADO)**: Es una versión reempaquetada y optimizada. Tiene compresión **XZ** (pesa un 35% menos y se descarga más rápido) y contiene parches vitales de librerías (`libfuse2`) para garantizar que el ícono de la aplicación y la integración de escritorio funcionen perfectamente en sistemas modernos como Ubuntu 24.04+ y Linux Mint 22+.
2.  **fina-seinen_v..._x86_64.AppImage**: Es el archivo genérico y crudo generado por el compilador de Tauri. Si la primera opción falla en tu distribución, siempre puedes recurrir a este.

---

## [v0.1.23] - 2026-12-28 (Ventana de cierre del timbre + voz Piper en plugin M8)

- **Pregunta de cierre del timbre** (portado de Fina Ergen al core genérico): al recibir `doorbell-hangup` con el panel abierto, Fina pregunta por voz "La llamada terminó. ¿Cierro la ventana del timbre?". Sí cierra el panel; No lo deja abierto y lanza la vista en vivo si el plugin declara `liveview_script`; sin respuesta en 20 s se cierra solo. El "No, dejar" del panel también se respeta y la ventana de gracia de 40 s permite ver/cerrar el timbre sin wake word.
- **UI del timbre**: tarjetas de conexión fallida (`doorbell-connection-failed`), contador de vistas en vivo (`doorbell-preview-state`) y pregunta de cierre con botones **Sí, cerrar** / **No, dejar**; la UI publica el estado del panel (`doorbell_panel_open`/`doorbell_close_declined`) y consume las nuevas secuencias.
- **API**: `StateUpdate` acepta POSTs parciales (`status` opcional) y se agrega `GET /api/doorbell-panel-state` sin consumir `pending_command`; `/api/command` y `/api/doorbells/{id}/ring` incrementan las secuencias de eventos del timbre (`ring`, `hangup`, `conn_failed`, `preview_quota`).
- **Eventos de plugins**: la integración ya no duplica comandos UI para `doorbell-ring`/`doorbell-hangup`, aplica mute de arranque y dedupe de 10 s para el aviso hablado, y el watcher de `main.py` deriva eventos por API.
- **Idiomas e intents**: se completan las claves de timbre en los 7 idiomas (`lang.json`) y se agregan/amplían los intents `close_doorbell_window`, `close_doorbell_liveview`, `show_doorbell_stream` y `hangup_doorbell` (`intents-*.json`).
- **Voz del timbre en Seinen**: `utils.py` prioriza los binarios/librerías de Piper instalados en `/usr/lib/Fina Seinen/binaries/...`; el plugin M8 v3.6.1 sintetiza con módulo `piper` o binario y reproduce en el sink `FinaVoice`.

---

## [v0.1.22] - 2026-12-28 (Core liviano de timbres IP genéricos)

- **Nuevo `doorbell_manager.py`**: configuración local `~/.config/Fina/doorbells.json` (contraseñas guardadas con permisos 600 y nunca devueltas por la API), descubrimiento pasivo (ONVIF WS-Discovery, SSDP y tabla ARP) y activo opt-in (sondeo TCP de la subred `/24`), matchers de plugins instalados por OUI/puertos y snapshot/stream proxy local con credenciales del dispositivo.
- **API REST**: `GET/POST /api/doorbells`, `DELETE /api/doorbells/{id}`, `POST /api/doorbells/discover`, `GET /api/doorbells/{id}/snapshot`, `GET /api/doorbells/{id}/stream`, `POST /api/doorbells/{id}/probe`, `POST /api/doorbells/{id}/ring` (webhook local que emite `doorbell-ring` por UDP 13333 + estado UI) y `GET /api/doorbells/{id}/status`.
- **Panel de Timbres en la UI** (`DoorbellManager.vue`): lista de configurados, búsqueda pasiva/activa, alta/edición manual con IP/URLs/usuario/clave, prueba de snapshot, simulación de toque, eliminación y estado del runtime de plugins de timbre con app.
- **Eventos y voz**: `doorbell-ring`/`doorbell-hangup` enriquecidos llegan a la UI y disparan un único aviso hablado; el overlay acepta snapshot/stream genérico o el streamer del plugin. Comandos de voz de timbre ahora responden y el colgado usa hooks declarados por plugins (`hangup_script`) o cierra el panel genérico.
- **Arranque sin Android en el core**: se elimina el hack de auto-arranque Waydroid/M8 de `main.py`; el plugin del market gestiona su propio runtime (ADB físico o Waydroid) con detección y setup opt-in. La UI invoca hooks genéricos declarados en `plugin.yaml` (`POST /api/doorbells/plugins/hook`) en vez de rutas hardcodeadas al colgar. Se expone `FINA_FLAVOR=seinen` para que el plugin no auto-inicie Waydroid en Seinen y conserve el comportamiento legado en Ergen.

---

## [v0.1.21] - 2026-12-28 (Fix clasificador: sinónimos/conjugaciones ES)

- **TF-IDF con normalización de sinónimos y conjugaciones** (`encender/prender`, `tele/tv/televisión`, `apagar`): corrige que "encendé la tele" diera `None` (0.53) en v0.1.14+. Ahora `encendé la tele` → `turn_on_tv` (0.82), `prendé la tele` → `turn_on_tv`, `prende el aire` → `ac_control`, etc.

---

## [v0.1.20] - 2026-12-28 (Respaldo CEC movido al plugin del market)

- Se revierte del core el respaldo HDMI-CEC añadido en v0.1.19: la lógica de encendido de TV pertenece al plugin del market, no a Fina.
- Publicado en `Fina-Plugins-Market` → **plugin Fina TV Manager v1.1.1** (`TVs/TCL/tcl32s60a/tv_on.py`): si ADB/WoL no despiertan la TV, enciende el deco conectado por HDMI y la TV despierta por CEC.

---

## [v0.1.19] - 2026-12-28 (Encendido de TV por respaldo HDMI-CEC)

- (Movido al market en v0.1.20) Respaldo CEC añadido inicialmente en `turn_on_tv`; ahora vive en el plugin del market.

---

## [v0.1.18] - 2026-12-28 (Piper actualizado a piper1-gpl)

- **TTS actualizado**: el runtime Piper pasa a `piper-tts` (OHF piper1-gpl, sucesor mantenido del Piper original en pausa desde 2023). El worker persistente usa `python -m piper` si el módulo está instalado, con fallback al binario empaquetado.
- **Voz femenina neutra por defecto**: `es_MX-ald-medium` vuelve como descarga por defecto (compatible con piper1-gpl; crasheaba con el binario 2023). `claude-high` queda primera en prioridad de archivos existentes por compatibilidad universal.

---

## [v0.1.17] - 2026-12-28 (Voz femenina neutra compatible)

- Voz por defecto en español: **es_MX-claude-high** (femenina neutra). Las voces medium nuevas de Piper (`ald-medium`, `sharvard-medium`) crashean con el Piper empaquetado (`"aɪ" is not a single codepoint`, verificado en el laboratorio); se retiran de la prioridad y de la descarga por defecto. En el laboratorio, modo persistente: 1ª frase 2,11 s / siguientes ~0,7 s.

---

## [v0.1.16] - 2026-12-28 (Fix RNNoise empaquetado)

- RNNoise: buscar también en `../binaries/librnnoise/` (layout `.deb`/AppImage, junto a `_up_/`). Verificado en la laptop laboratorio: la librería empaquetada carga y el streamer procesa audio.

---

## [v0.1.15] - 2026-12-28 (Recordatorios, calendario real, correo robusto, Piper persistente)

### 📅 Agenda y recordatorios (porte liviano desde Fina Ergen)
- **Scheduler activo**: hilo cada 20 s que dispara recordatorios de Fina (y los borra al sonar) y anuncia eventos del calendario.
- **Calendario real** (`GET /api/agenda/day`): proveedores autodetectados solo-lectura — Evolution Data Server (caché/tareas), ICS locales, Orage, KOrganizer y rutas/URLs ICS configurables (`AGENDA_ICS_PATHS`/`AGENDA_ICS_URLS`).
- **Mi Día conectado**: la UI muestra eventos reales del día (sintéticos removidos).

### 🔊 Voz
- **Piper persistente**: el modelo se carga una vez y cada frase llega por stdin (2ª frase ~0,1 s extra vs ~1,6 s de recarga por frase en i3). Fallback automático al modo por frase.
- **RNNoise empaquetado** (`librnnoise.so` en los resources de Tauri): denoizado de escucha sin instalación manual, con degradación elegante.

### ✉️ Correo robusto
- Fallo de IMAP ya no se disfraza de «0 correos» (`None != 0`), sin pregunta «¿los leo?» cuando no hay, y lectura tal cual si la IA (Groq) no responde. Sin cuelgues al desempacar.

---

## [v0.1.14] - 2026-12-28 (Fluidez en equipos modestos: sin PyTorch)

### ⚡ Rendimiento / hardware adaptativo
- **Clasificador de intenciones sin torch**: TF-IDF disperso en Python puro (+ rerank opcional con `rapidfuzz`), misma API `detect_intent()`. Inicializa en ~0,1 s y sin descargas de modelos.
- **`hardware_profiler` cableado**: se detecta al arrancar, se expone en `GET /api/hardware` y la UI se adapta al tier (FPS/partículas del avatar, `backdrop-blur` desactivado en tier_0/tier_1).
- **Voice ID gateado por perfil**: en tier_0/tier_1 no se carga resemblyzer/torch (alcanza huella/PAM) y no se captura audio extra en `listen()`.
- **Piper según tier**: voz `low` en tier_0_minimal.
- **`requirements.txt` adelgazado** (solo núcleo usado) y sidecar `brain-seinen` sin instalaciones pesadas de torch/resemblyzer en el primer arranque.

---

## [v0.1.13] - 2026-12-28 (Porte desde Fina Ergen + IA Groq en la UI)

### 🧠 Cerebro (porte Fina Ergen → Seinen, liviano)
- **Reglas determinísticas `thanks` y `yes`/`negative`** en el clasificador de intenciones (respuesta directa a "gracias", guardia anti-sueño ante un "no" suelto de Vosk) — costo de CPU cero.
- **Wake + comando en un enunciado** (`_wake_content`, estilo Alexa): "Fina, ¿qué hora es?" se ejecuta al despertar sin pasar por "Esperando Comando…".
- **`sleep_now` con `answer_consumer`** para consumir respuestas sí/no sin decir la wake word.
- **RNNoise interno opcional** en la escucha (ctypes): supresión de ruido solo para lo que Fina escucha, con degradación elegante a escucha cruda si no hay `librnnoise.so`. Respeta equipos con pocos recursos.

### 🤖 IA en la nube (sin costo local)
- Proveedor migrado de GitHub Models/Azure (retirado, sin DNS) a **Groq** (`openai/gpt-oss-120b`, configurable `GROQ_MODEL`). Corre en la nube: no consume CPU/RAM local.
- Campo **Groq API Key** en la UI (Configuración de Servicios & APIs → Nivel de Inteligencia), guardado en el `~/.config/Fina/settings.json` de cada máquina donde se instale. `i18n()` acepta idioma explícito.

### 🌍 i18n
- Claves `msg_ai_key_missing`, `msg_ai_connect_error`, `msg_thanks_reply` en los 7 idiomas y categoría `thanks` en los modismos regionales.

---

## [v3.5.9-1] - 2026-03-12 (Edición de Fluidez y Regionalismo)

### 🌍 Regionalismo Global (I18N)
- **🚀 Expansión Masiva**: Implementación de más de 200 frases regionales para más de 20 locales, incluyendo España, México, Argentina, Uruguay, Paraguay, Chile, Perú, Colombia, Venezuela, Centroamérica, Caribe, Brasil, Portugal, Francia, Quebec, Bélgica, Alemania, Suiza, Austria, Japón y China (Mandarín y Cantonés).
- **🗣️ Detección Automática**: El sistema ahora detecta el locale y el idioma del sistema operativo para saludar y despedirse de forma natural.

### 💤 Sleep Mode Inteligente
- **🛡️ Acceso Simplificado**: El comando "dormir" ya no requiere autenticación biométrica (voz o huella), permitiendo un descanso inmediato.
- **👁️ Despertar por Intenciones**: Separada la lógica de sueño de la de salida del sistema. Fina ahora despierta reconociendo intenciones de activación en lugar de simples palabras clave.

### 🌡️ Aire Acondicionado (IoT)
- **🚀 Refresco Asíncrono (No-blocking)**: Implementado sistema de ejecución en segundo plano (`spawn`) que elimina completamente el congelamiento de las animaciones y el habla de Fina durante la consulta al equipo.
- **📊 Datos de Energía Reales**: Corregido el puente de datos para visualizar kWh totales y mensuales correctamente en el Dashboard y Panel de Control.
- **📡 Parseo Robusto**: Nueva lógica basada en Regex para extraer datos JSON, haciendo la interfaz inmune a advertencias de red o ruidos en la terminal.
- **⚙️ Optimización de Arranque**: Reordenada la secuencia de inicio para garantizar que los ajustes (IP) se carguen antes del primer refresco de hardware.

### 🕒 Sincronización y Tiempos
- **🔄 Intervalos Inteligentes**: 
    - Aire Acondicionado: Refresco cada **5 minutos** (balance óptimo de datos y red).
    - Clima/Weather: Sincronización cada **15 minutos** alineada con el reloj del sistema (minutos :00, :15, :30, :45).

### 🧼 Estabilidad de Core
- **📦 Limpieza de Importaciones**: Reorganización de `main.py` para mejorar la velocidad de carga y eliminar errores visuales de análisis en el editor.
- **🛡️ Protección de Datos**: Implementada capa de seguridad en la UI para evitar que el polling del backend borre valores de energía obtenidos por los plugins.



## [v3.5.8-23] - 2026-03-11 (Hotfix: UI Rendering & AC Sync)

### 🖥️ UI / UX
- **🚀 Optimización de Arranque**: Eliminada la pantalla en blanco inicial mediante carga asíncrona de recursos pesados. La interfaz ahora es instantánea.
- **🎨 Visualización Fluida**: El reloj y el fondo se dibujan antes que cualquier conexión al backend.

### 🩹 Arreglado
- **🌡️ Sincronización de Aire AC**: Corregido bug que impedía mostrar Watts y Consumo Mensual en tiempo real.
- **🧹 Limpieza de Sintaxis**: Removidos fragmentos de código corruptos en `App.vue` que causaban fallas críticas de ejecución.



## [v3.5.8-22] - 2026-03-09 (Edición "M8 Visionary" & Air-Pulse)

### Añadido
- **🔔 Despertar Automático de M8**: Implementación de gesto 'swipe' sutil vía ADB (100px) para forzar el despertado del video del timbre Tuya.
- **🛡️ Auto-Heal de Infraestructura**: El monitor ahora verifica no solo el proceso Weston, sino la conexión ADB real. Si el Android de fondo se cuelga (fantasma), lo reinicia automáticamente.
- **⚡ Proactividad Total**: Weston y Waydroid ahora inician al detectar el plugin, reduciendo el tiempo de espera al sonar el timbre.
- **📟 Feedback Visual**: Al iniciar el sistema o detectar el timbre, la ventana salta al frente 3 segundos para confirmar el estado del stream.

### Arreglado
- **🩹 Conflicto de Rutas**: Limpieza de plugins duplicados entre la raíz y la carpeta de usuario.
- **🔧 Foco de Ventana**: Corregido el pgrep de Weston para detectar variantes `--config=` y `--config`.
- **🌡️ Sincronía de Clima**: Mejora en la persistencia de datos energéticos del aire acondicionado.

## [v3.5.8-21] - 2026-03-09 (Bugfixes de Aire y Streamer)
- Correcciones menores en la detección de IP dinámica de Waydroid.
- Estabilización del proceso de colgado del timbre.

## [v3.5.8-15] - 2026-03-09 (Energía Persistente: Surrey Edit)

### Añadido
- **📊 Monitoreo de Energía Histórico**: Implementación de persistencia para el consumo eléctrico del aire acondicionado. Ahora Fina guarda el total acumulado en `energy_ac.json`.
- **🌙 Consumo Mensual Automático**: Nuevo cálculo de KWh por mes con reseteo automático el día 1 de cada mes.
- **🎙️ Intento de Voz `aire_energia`**: Ya puedes preguntarle a Fina: *"¿Fina, cuánto lleva gastado de electricidad el aire?"* y te responderá el total del mes actual.
- **🖥️ UI Detallada**: Agregado el campo "MES" en el módulo de Clima para visualizar el gasto eléctrico mensual en tiempo real.
- **📦 Dependencias de Sistema**: Registradas oficialmente `msmart-ng` y `androidtvremote2` en el `requirements.txt` base para garantizar que todas las funciones de IoT nazcan funcionales.

### Arreglado
- **🩹 Precisión Decimal**: Corregido error de redondeo en `clima.py` (ahora usa 2 decimales reales para KWh).
- **🔧 Diagnóstico de TV**: Refactorizado `test_metadata.py` con auto-detección de certificados y entorno virtual de Fina.
- **🛠️ Estabilidad de Scripts**: El sidecar de Brain ahora reconoce correctamente la versión v3.5.8-15.

## [v3.5.8-14] - 2026-03-06 (Limpieza de Core: Arquitectura de Plugins)

### Arreglado
- **Desacoplamiento de IoT**: Se ha eliminado `iot/clima.py` del núcleo del sistema. Ahora el control del aire acondicionado es gestionado al 100% por el sistema de plugins, siguiendo la arquitectura modular.
- **Limpieza de `main.py`**: Eliminadas las rutas hardcodeadas hacia controladores de hardware específicos, delegando la responsabilidad plenamente a los plugins del Market.

## [v3.5.8-13] - 2026-03-06 (Verificación Funcional y Saludo)

### Añadido
- **Verificación Funcional en Arranque**: El sistema ahora verifica que el clima y el aire acondicionado respondan antes de saludar, eliminando la espera por tiempo fijo.
- **Nuevo Saludo**: El saludo inicial ahora solicita amablemente el nombre del usuario para comenzar la interacción.

## [v3.5.8-12] - 2026-03-06 (Hotfix: TV Scripts y Monitor M8)
Correcciones críticas para la ejecución de scripts en plugins y la infraestructura Android del timbre.

### Arreglado
* **Monitor M8**: Se corrigió la ruta de búsqueda del script `start_hidden_system.sh` para que funcione correctamente desde la carpeta de plugins del usuario.
* **Plugins de TV/Deco**: Se arregló la verificación de scripts para el modelo Deco (sei800tc1), permitiendo que detecte los scripts con prefijo `deco_`.
* **Estabilidad**: Se unificaron las salidas de error (stderr) con la salida estándar (stdout) en el `PluginManager` para evitar bloqueos por tuberías llenas.

## [v3.5.8-8] - 2026-03-06 (Limpieza de Plugins y Sintaxis)
Esta versión corrige la detección de plugins de red, mejora la estabilidad de la mensajería y limpia errores de sintaxis en la interfaz principal.

### Arreglado
* **Detección de Plugins**: Los plugins ahora se detectan de forma recursiva (hasta 3 niveles de profundidad), lo que permite organizar carpetas por categorías.
* **Sintaxis de Interfaz**: Se consolidaron las llamadas de traducción multilínea en `App.vue` para evitar errores de compilación.
* **Control de TV**: Se mejoró la resolución de rutas de scripts en el plugin de TV para mayor compatibilidad con diferentes marcas (TCL, Deco Telecentro).
* **Timbre M8**: El monitor de timbre ahora inicia correctamente los servicios de Weston y Waydroid al detectar actividad.

### Añadido
* **Botón de Mensajería**: Acceso directo al Centro de Mensajería Unificado incluso sin celular vinculado.
* **Estilos**: Temperatura del Aire Acondicionado ahora se muestra en negrita (`font-black`) para mejor legibilidad.
* **Herramientas**: Script local de mantenimiento de sintaxis para desarrolladores.

## [v3.5.5] - 2026-03-03 (Edición de Internacionalización Completa)
Esta versión concluye la reestructuración completa de los archivos de localización, permitiendo que la interfaz cambie dinámicamente de idioma (Inglés/Español) sin valores estáticos en código.

### Añadido
* **Soporte Completo i18n**: Internacionalización nativa de todas las vistas, ajustes de TV, biometría, y el panel de Market de Plugins y nodos de red.
* **Actualización del paquete**: Bump de la versión base y dependencias pre-empaquetadas para compilación sólida en Debian/Ubuntu.

### Arreglado
* **Parches Quirúrgicos de Sintaxis HTML**: Resolución exhaustiva de etiquetas sin cierre, literales no terminados y atributos de clases duplicadas en Vue.
* **Componentes de UI de Seguridad**: Se reescribieron los widgets de escaneo de red que provocaban errores de parseo por cadenas incompletas.

## [v3.5.4-18] - 2026-02-22 (Edición "Tanque" Inteligente)
Esta versión perfecciona la portabilidad y la experiencia de primer usuario ("Out-of-the-box"), asegurando que Fina configure su propio cerebro sin intervención manual y facilitando la gestión de voces locales.

### Añadido
* **Unificación de Configuración (UI Priority)**: Fina ahora prioriza los ajustes realizados desde la Interfaz Visual (`Ajustes > Servicios & APIs`) sobre el archivo `config.py`. Los novatos pueden configurar Emails, APIs y Modelos sin tocar una línea de código.
* **Sección "Modelos & Heurísticas"**: Nuevo bloque en la UI para configurar rutas de modelos de voz (Piper) y reconocimiento (Vosk) de forma visual.
* **Multivocidad Dinámica**: El sistema ahora escanea automáticamente todos los archivos `.onnx` en la ruta configurada. Permite tener múltiples voces en una misma carpeta y rotar entre ellas con el comando de voz: *"Fina, cambiá la voz"*.
* **Estructura de Carpetas Automática**: Fina ahora autogenera todas sus carpetas esenciales (`voice_models`, `voice_profiles`, `temp_audio`, `plugins`, `Logs`) en `~/.config/Fina/` al primer arranque.
* **Auto-Bootstrap de IA (Full)**: Inclusión de `resemblyzer` en el instalador silencioso. Ahora la biometría de voz funciona en PCs nuevas sin necesidad de ejecutar comandos de terminal.

### Arreglado
* **📂 Estandarización Universal de Rutas**: Se realizó una revisión exhaustiva [EXHAUSTIVA] de todos los scripts (`tv_on`, `clima`, `scanners`, `plugins`) para asegurar que TODOS busquen y guarden ajustes en `~/.config/Fina/`.
* **🔧 Corección Crítica de Rutas (API)**: Se reparó un error que impedía a la API de Fina detectar correctamente la configuración del usuario dentro de AppImages.
* **Diagnóstico de Rutas Robusto**: Mejora en la detección y logueo de archivos de configuración (`channels.json`, `contacts.json`) para facilitar migraciones entre máquinas.
* **Sincronización de Entornos Virtuales**: Se unificó la ubicación del `venv` entre el Cerebro (Sidecar) y la UI en una ruta persistente única (`~/.config/Fina/venv`).
* **Optimización de Interfaz (UX)**: El botón del **Market de Plugins** ha sido movido a la sección de **Ajustes -> Nódulos**, su lugar lógico definitivo para la gestión de dispositivos.
* **Detección de Piper**: Mejora en la búsqueda de binarios de voz para mayor robustez en AppImages "Slim".
* **Persistencia de Canales**: Los scripts de escaneo (`scan_ultra_fast.py`) ahora guardan los resultados prioritariamente en la carpeta de configuración del usuario.

## [v3.5.4-14] - 2026-02-21 (Edición Visual y Estabilidad Crítica)
Esta actualización resuelve fricciones de portabilidad, automatiza servicios e introduce documentación de alta calidad.

### Añadido
* **Manual Visual de Usuario (10 Páginas)**: Guía práctica basada en 27 capturas reales de la interfaz. Ubicación: `docs/Manual_Usuario_Visual_Fina_v3.5.4.pdf` (Incluido en instaladores).
* **Manual Enciclopédico (20 Páginas)**: Tratado técnico avanzado del ecosistema Fina. Ubicación: `docs/Manual_Usuario_Fina_Seinen_v3.5.4.pdf`.
* **Auditoría de Servicios (Persistence Logs)**: Registro automático en `~/.config/Fina/fina_services.log` para servicios de fondo.

### Arreglado
* **Conflicto PYTHONHOME en AppImage**: Purga de variables de entorno en Rust para evitar el error "encodings" en entornos portables.
* **Auto-Arranque de Backend**: Los servicios de Python inician automáticamente junto con la aplicación.
* **Escaneo de Red Nativo**: Migración a comando Tauri de Rust para mayor velocidad y fiabilidad en el arranque.

## [v3.5.4-12] - 2026-02-21 (Edición Universal)
Esta versión marca un hito en el ciclo de vida de Fina Seinen, convirtiéndola en una aplicación 100% autodependiente e independiente de la ubicación donde se empaquete e instale.

### Añadido
* **Universalidad Total**: Fina ya no depende de rutas de código estáticas (como `/home/usuario/Descargas/Fina`). Ahora todas las rutas internas de ejecución (Python path, Root, Carpetas Temporales) se detectan de forma dinámica y se le comunican a la Interfaz Visual (UI) en el tiempo de arranque.
* **Persistencia Segura (User Data Separation)**: Los datos personales del usuario, el archivo maestro de configuración (`config.py`), los recordatorios, la biometría (firmas de voz) y los tokens OAuth de Tuya **han sido mudados a la carpeta `~/.config/Fina/`**. Esto permite que el usuario borre el programa o lo actualice usando un AppImage, y sus datos sigan estando perfectamente seguros e identificables.
* **Gestor de Plugins Avanzado (Dual Engine)**: Ahora Fina busca plugins en dos flujos en simuletáneo: su carpeta interna `/plugins` para dependencias del sistema, y la carpeta del usuario `~/.config/Fina/plugins`. Esto permite a los usuarios "tunear" o instalar nuevas extensiones (como las descargadas del Market), las cuales sobreviven a una actualización del binario principal.
* **Inteligencia en VENV (Entornos Virtuales)**: Un nuevo sistema de detección de entorno en el script de arranque (`lanzar_fina_simple.sh`). Busca tu motor de Python en modo descendiente, y si no tienes uno provisto, compila un entorno virtual salvaguardado de manera hermética.
* **Optimización Extrema de Recursos (IoT)**: Para los Plugins agresivos (como el Waydroid de Android usado para el Timbre Tuya), se instrumentó una regla de hierro. Si el usuario no tiene ninguna IP de timbre cargada en sus Configs, Fina no lanzará la máquina virtual Android de fondo. Esto salvaguardó el 25% de la carga base de RAM en computadoras ligeras!
* **Fast-Clima**: Reparaciones de sincronía de API. Ahora apenas Fina carga, se ejecuta su primer ciclo metereológico de OpenWeather y actualiza el Widget frontal, en lugar de que te salte "N/A" (A falta de un timeout del componente).

## [v3.5.4-11] a [v3.5.4-8] - 2026-02-21 (Refactor UI-Backend)
### Cambios
* Se comenzó el proceso paulatino de desconexión entre Tauri IPC Hard-shells (Comandos en Bash puros en la UI) y Arquitecturas de Larga Duración de API Rest.
* Integración del Backend Fina_API (`fina_api.py`) sirviendo JSON y estado unificado a todo el motor Tauri Frontend en simultáneo.

## [v3.5.4-7] a [v3.5.4-5] - 2026-02-21 (Mejoras Domóticas Base)
### Cambios
* Las arquitecturas de Plugins del Timbre y el Clima pasaron sus pruebas iniciales y se incorporaron al sistema dinámicamente como hilos estables desacoplados, previniendo cuelgues de las hebras maestras ante fallos en la conexión WiFi de tu red.

---
_Creado con amor. ¡Gracias por usar e instalar Fina!_
