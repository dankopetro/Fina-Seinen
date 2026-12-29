# AGENTS.md — Fina Seinen (Arquitectura Universal Adaptativa)

Este documento sirve como guía técnica, arquitectónica y de contexto para cualquier agente o desarrollador que trabaje en **Fina Seinen** (tanto en esta base **Lite** de laboratorio como en el repositorio principal / nueva versión unificada).

---

## 1. Visión y Objetivo del Proyecto

**Fina Seinen** es un asistente de voz modular, offline-first, multilingüe y domótico para escritorio Linux (con proyección multiplataforma).

### Cambio de Paradigma: De dos ramas ("Principal" vs "Lite") a un Solo Instalador Adaptativo
En lugar de mantener dos versiones separadas, **Fina debe distribuirse en un único paquete universal** que, al instalarse y arrancar en cualquier PC o notebook (armada o de marca, en cualquier idioma del mundo), **detecte automáticamente su hardware real** y active los motores óptimos para esa máquina — permitiendo además al usuario ajustar o forzar su perfil manualmente desde la UI.

> Documento maestro portable con el plan completo, matriz de perfiles, reemplazos tecnológicos y roadmap de migración: [docs/PLAN_ARQUITECTURA_ADAPTATIVA.md](docs/PLAN_ARQUITECTURA_ADAPTATIVA.md).

### Hardware Mínimo de Referencia (Baseline)
Equipo real de prueba en red local (`danko@192.168.0.200`, host `petro`):
- **CPU:** Intel Core i3-3227U @ 1.90 GHz (Ivy Bridge 3ra Gen, 2 núcleos / 4 hilos, 800–1900 MHz, **sin AVX2/FMA**, solo AVX).
- **RAM:** 7.6 GiB totales (DDR3).
- **GPU:** Intel HD Graphics 4000 integrada (sensible a `backdrop-blur`, transparencia X11 y Canvas a 60 FPS).
- **SO / Runtime:** Linux Mint 22.3 (base Ubuntu 24.04) / Kernel 6.8 / Python 3.12.

Cualquier arquitectura nueva debe funcionar fluida desde este piso hacia arriba (notebooks modernos, desktops sin GPU dedicada, y estaciones con GPU NVIDIA/AMD).

---

## 2. Arquitectura General

El sistema corre dividido en tres capas coordinadas:

1. **Frontend / Shell de Escritorio (`src/` + `src-tauri/`):**
   - **Tauri v2** (Rust en [src-tauri/src/lib.rs](src-tauri/src/lib.rs)) + **Vue 3** + **Tailwind/Vite** ([src/App.vue](src/App.vue)).
   - Al arrancar, Rust lanza el sidecar universal `brain` ([src-tauri/binaries/brain-x86_64-unknown-linux-gnu](src-tauri/binaries/brain-x86_64-unknown-linux-gnu)).
   - La UI debe adaptar FPS del avatar ([src/components/FinaAvatar.vue](src/components/FinaAvatar.vue)), efectos `backdrop-blur`, transparencia y frecuencias de polling según el perfil de hardware recibido desde el backend.
2. **Backend REST (`fina_api.py`):**
   - Servidor **FastAPI + Uvicorn** en `0.0.0.0:18000` (puerto reservado `18000`).
   - Expone estado (`/api/state`), comandos (`/api/command`), auth de respaldo (`/api/auth/password`), settings, contactos, plugins, migración y perfil de hardware.
3. **Cerebro de Voz, IA e Intenciones (`main.py`, `utils.py`, `intent_classifier.py`):**
   - **VAD + Wake Word (Objetivo):** `Silero VAD` (ONNX) como compuerta previa de silencio + detector de wake word (`openWakeWord` / `sherpa-onnx` KWS).
   - **STT (Escucha):** `Vosk Small` (~45 MB) en baseline legacy / `sherpa-onnx` (`Zipformer` / `SenseVoice`) o `Moonshine` / `faster-whisper` en hardware moderno.
   - **TTS (Voz):** `Piper` en modo persistente en memoria (`low`/`medium`) para baseline, o `kokoro-onnx` (`Kokoro-82M`: `ef_dora`, `em_alex`, etc.) en CPUs modernas.
   - **Clasificador de Intenciones:** [intent_classifier.py](intent_classifier.py) sobre `intents-<lang>.json` + `~/.config/Fina/custom_intents.json` + reglas deterministas rápidas. **Objetivo inmediato:** migrar de `sentence-transformers` + `torch` a **TF-IDF + `rapidfuzz`** o **`Model2Vec`** (`numpy` puro, sin PyTorch).
   - **Biometría:** Huella (`fprintd`) + contraseña PAM en [auth/fingerprint_auth.py](auth/fingerprint_auth.py); voz vía **`sherpa-onnx` Speaker ID** (CAM++/TitaNet ONNX, reemplazando a `resemblyzer` + `torch` de [auth/voice_auth.py](auth/voice_auth.py)).
   - **SLM Local Opcional (`llama.cpp`):** Modelos cuantizados (`Q4_K_M`) según RAM/CPU/GPU (`SmolLM2-360M` / `Qwen2.5-0.5B` bajo demanda en 8 GB RAM hasta `Qwen3-3B/4B` en equipos con 16+ GB / dGPU) para conversación libre, resúmenes y tool calling, manteniendo `lang.json` estático para UI.
   - **Plugins Modulares:** [plugin_manager.py](plugin_manager.py) y [fina_plugin_integration.py](fina_plugin_integration.py) descubren plugins en `plugins/` (`biometria`, `system`, `web_apps`) y `~/.config/Fina/plugins/`, comunicándose vía eventos **UDP en `127.0.0.1:13333`**.

### Rutas y Convenciones Críticas
- **Configuración de usuario persistente:** `~/.config/Fina/` (respetando `$XDG_CONFIG_HOME/Fina`), incluyendo `settings.json`, `config.py`, `contacts.json`, `custom_intents.json`, `model/`, `voice_models/`, `plugins/`, `Logs/`, `venv/`.
- **Prioridad de configuración:** UI (`settings.json`) > `config.py` de usuario > `config.py` interno (`utils.get_unified_config`).
- **Idiomas soportados actualmente:** `es`, `en`, `fr`, `de`, `ja`, `zh`, `pt` (`intents-*.json`, `lang.json`, `modismos.json`), con fallback automático a `en` y descarga modular bajo demanda.

---

## 3. Estado Actual de esta Carpeta (2026)

> **Actualizado: 2026-12-29 — versión actual v0.1.23** (`package.json`, `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml`, `pyproject.toml`, `fina_api.py`).
> Historial detallado por versión: [CHANGELOG.md](CHANGELOG.md).

### Últimos hitos (v0.1.13 → v0.1.23)
- **v0.1.13:** porte de mejoras de Fina Ergen (wake + comando, RNNoise, UI Groq).
- **v0.1.14 / v0.1.21:** clasificador de intenciones **TF-IDF en Python puro + `rapidfuzz` opcional** en [intent_classifier.py](intent_classifier.py) (sin `sentence-transformers` ni `torch`), con normalización de sinónimos/conjugaciones en ES.
- **v0.1.14:** [hardware_profiler.py](hardware_profiler.py) implementado y cableado (`/api/hardware`); la UI adapta partículas/FPS del avatar y desactiva blur según perfil.
- **v0.1.15 / v0.1.16:** agenda y recordatorios (scheduler 20 s, calendario real `GET /api/agenda/day`, correo robusto), **Piper persistente** en memoria con fallback por frase, **RNNoise empaquetado** (`librnnoise/`).
- **v0.1.17 / v0.1.18:** voz femenina neutra por defecto (`es_MX-claude-high` / `es_MX-ald-medium`) y runtime Piper actualizado a **`piper-tts` (piper1-gpl)**.
- **v0.1.19 / v0.1.20:** el respaldo HDMI-CEC de encendido de TV vive en el plugin del market, no en el core.
- **v0.1.22:** **core liviano de timbres IP** en [doorbell_manager.py](doorbell_manager.py): `~/.config/Fina/doorbells.json`, descubrimiento ONVIF/SSDP/ARP, API `/api/doorbells*`, panel `DoorbellManager.vue`, intents de timbre en 7 idiomas.
- **v0.1.23:** cierre del timbre tras colgar (`doorbell-hangup`), `GET /api/doorbell-panel-state`, secuencias de eventos (`ring`/`hangup`/`conn_failed`/`preview_quota`), mute de arranque 60 s + dedupe 10 s, ventana de gracia 40 s y voz Piper en el plugin M8. Ver [docs/DOORBELL_INTEGRATION.md](docs/DOORBELL_INTEGRATION.md) y [docs/DOORBELL_SETUP.md](docs/DOORBELL_SETUP.md).

### Otros cambios de estado
- **Producto:** `productName` = `"Fina Seinen"`; el flavor se expone como `FINA_FLAVOR=seinen`. El arranque de Waydroid/Android ya no vive en `main.py`: lo gestiona el plugin del market.
- **Biometría:** `resemblyzer` deshabilitado en [auth/voice_auth.py](auth/voice_auth.py) (`HAS_RESEMBLYZER = False`); se mantienen huella (`fprintd`) y contraseña PAM. La migración a `sherpa-onnx` Speaker ID sigue como objetivo.
- **Release:** `.github/workflows/release.yml` compila solo el `.deb` con `npm run tauri:deb` (sin `linuxdeploy`) y arma el AppImage extrayendo el `.deb` con `dpkg-deb -x` + `appimagetool` (`APPIMAGE_EXTRACT_AND_RUN=1`).

### Deuda técnica prioritaria (estado 2026-12-29)
1. **`model_manager.py` aún no existe:** gestor limpio de descarga/verificación/limpieza de modelos por idioma y perfil (solo definido en [docs/PLAN_ARQUITECTURA_ADAPTATIVA.md](docs/PLAN_ARQUITECTURA_ADAPTATIVA.md), Fase 4).
2. **Referencias legacy en el sidecar:** [requirements.txt](requirements.txt) ya no instala `torch`, `resemblyzer` ni `openai-whisper` (comentados como opcionales), pero [brain-x86_64-unknown-linux-gnu](src-tauri/binaries/brain-x86_64-unknown-linux-gnu) todavía incluye `resemblyzer` en el chequeo `import ... resemblyzer` y los textos "PyTorch / Resemblyzer" (revisar/limpiar).
3. **`backdrop-blur`:** siguen presentes en [src/App.vue](src/App.vue) y [src/components/WeatherModule.vue](src/components/WeatherModule.vue) (`backdrop-blur-2xl` en la línea 3). En tier_0/tier_1 hay regla CSS que los apaga, pero conviene consolidarlo.
4. **Avatar:** [src/components/FinaAvatar.vue](src/components/FinaAvatar.vue) ya acepta `targetFps` y en [src/App.vue](src/App.vue) se pasa `hwProfile.recommended_ui_fps` / `recommended_ui_particles`; sigue usando `createRadialGradient` por partícula (optimización pendiente).
5. **Piper:** el modo persistente es el principal en [utils.py](utils.py); queda fallback por frase con `subprocess.run(..., shell=True)` y conviene revisar el log repetido de rescate de modelo.
6. **CI:** `ruff --exit-zero` y `mypy ... || true` siguen temporales hasta limpiar deuda (ver §5.1).
7. **Documentación/release:** `.fina_last_commit.md` está desactualizado; el borrador `crear el AppImage en gral` no está integrado. Unificar la estrategia AppImage (XZ vs zstd, `--no-appstream`, `--comp`) entre el workflow, este documento y el README.

### Próximos pasos sugeridos
1. Implementar `model_manager.py` (manifiesto por idioma/perfil, barra de progreso en UI, verificación de espacio y limpieza).
2. Avanzar Fases 3–4 del plan maestro: VAD + wake word, STT/Voice ID con `sherpa-onnx`, SLM local opcional con `llama.cpp`.
3. Limpiar deuda de frontend (blur/avatar) y referencias legacy del sidecar; activar CI estricto.
4. Unificar el flujo de release AppImage y actualizar la documentación afectada.

---

## 4. Reglas Innegociables de Diseño para Ambas Ramas

- **Cero PyTorch en el instalador base:** El runtime principal de inferencia debe basarse en **`ONNX Runtime` + `numpy` / `scikit-learn` + `llama.cpp` (opcional/modular)**.
- **Adaptación automática sin suposiciones de marca:** Detectar capacidades reales (CPU flags `avx`/`avx2`, núcleos físicos, RAM libre, VRAM/Vulkan/CUDA, tipo de sesión X11/Wayland, batería, espacio en disco, locale del SO).
- **Descarga modular por idioma y perfil:** El `.deb`/`.AppImage` base debe ser liviano; los modelos de voz/STT/SLM se descargan solo según perfil + idioma del usuario, con verificación y limpieza de obsoletos.
- **Compatibilidad total hacia atrás:** Preservar `detect_intent(text, confidence_threshold)` -> `(intent, confidence)`, API `:18000`, UDP `:13333`, esquema `~/.config/Fina/` y fallback de autenticación por contraseña/huella.
- **Verificación real en baseline:** Todo cambio estructural debe medirse en `danko@192.168.0.200` (RSS RAM, %CPU en `idle`, latencia fin-de-voz -> audio TTS, y tamaño total en disco).

## 5. GitHub Actions — CI y Release

### 5.1 CI (`ci.yml`) — Integración Continua

Se dispara en cada `push` a `main` o Pull Request. **No genera instaladores**: solo verifica la calidad del código Python.

| Paso | Qué hace |
|---|---|
| Set up Python 3.12 | Runtime estándar del proyecto |
| Install uv | Gestor de dependencias rápido |
| `rm -rf .venv && uv sync --frozen --extra dev` | Elimina el venv previo (evita `File exists`), instala deps + grupo `dev` (ruff, mypy) desde el lockfile |
| `ruff check . --exit-zero` | Reporta errores de estilo/calidad pero **no falla el CI** (hay deuda técnica pendiente en `utils.py` etc.) |
| `mypy . --ignore-missing-imports \|\| true` | Verifica tipos sin bloquear el pipeline |

> **Nota:** `--exit-zero` y `|| true` son temporales. Cuando el código Python esté más limpio (ver deuda técnica en §3), quitarlos para que el CI sea estricto.

**Problemas conocidos resueltos:**
- `.venv` era un symlink trackeado en git → removido del índice con `git rm --cached .venv`.
- `ruff` y `mypy` no estaban declarados → agregados en `pyproject.toml` bajo `[project.optional-dependencies] dev`.

---

### 5.2 Release (`release.yml`) — Publicación de instaladores

Se dispara al crear un tag `v*` (ej: `git tag v0.1.10 && git push origin v0.1.10`) o manualmente desde GitHub Actions.

**Estrategia: CERO `linuxdeploy`** — Tauri compila solo el `.deb`; el AppImage se construye manualmente extrayendo ese `.deb`.

| Paso | Qué hace |
|---|---|
| Install system deps | `libgtk-3-dev`, `libwebkit2gtk-4.1-dev`, `libfuse2`, `patchelf`, etc. |
| Install frontend deps | `npm install` |
| Download Piper binary | Descarga `piper_amd64.tar.gz` v1.2.0 a `src-tauri/binaries/piper/` |
| `npm run tauri:deb` | Compila Rust + Vue y empaqueta **solo el `.deb`** (`--bundles deb`, sin `linuxdeploy`) |
| Extract deb → AppDir | `dpkg-deb -x *.deb $APPDIR` + `chmod 755 $APPDIR` + `AppRun`, `.desktop`, icono |
| `appimagetool` | Descarga `appimagetool-x86_64.AppImage` y ejecuta `APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 ./appimagetool-x86_64.AppImage "$APPDIR" "$APPIMAGE_NAME"` (sin `--comp` explícito). **Pendiente unificar:** el body del release anuncia XZ y el borrador `crear el AppImage en gral` propone `--no-appstream --comp xz`, mientras la lección previa decía que `xz` no estaba soportado. |
| Upload to Release | `softprops/action-gh-release@v2` sube el `.deb` y el `_patched_amd64.AppImage` |

**Script npm `tauri:deb` en `package.json`:**
```json
"tauri:deb": "tauri build --bundles deb"
```

**Lecciones aprendidas (errores resueltos):**
| Error | Causa | Solución |
|---|---|---|
| `failed to run linuxdeploy` | `tauri-action` con `--bundles deb,appimage` | Usar `npm run tauri:deb` directo (sin `tauri-action` para el build) |
| `File exists (.venv)` | `.venv` era symlink trackeado en git | `git rm --cached .venv` + agregar `.venv` a `.gitignore` |
| `fatal: No url found for submodule docs/Fina-Seinen.wiki` | Gitlink roto en el índice | `git rm --cached docs/Fina-Seinen.wiki` |
| `AppDir mode 0700` | `mktemp -d` crea con permisos restrictivos | `chmod 755 "$APPDIR"` inmediatamente después |
| `Compressor "xz" is not supported` | `appimagetool` moderno solo trae `zstd` | Quitar `--comp xz`; dejar compresión por defecto |

**Para crear un nuevo release:**
```bash
git tag v0.X.Y
git push origin v0.X.Y
```
Esto genera automáticamente en GitHub Releases:
- `Fina Seinen_vX.Y_amd64.deb`
- `Fina-Seinen_vX.Y_patched_amd64.AppImage`

