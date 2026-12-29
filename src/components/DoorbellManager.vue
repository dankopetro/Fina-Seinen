<template>
  <div class="fixed inset-0 z-[210] flex items-center justify-center bg-black/80 backdrop-blur-xl p-4" @click.self="$emit('close')">
    <div class="w-full max-w-4xl max-h-[90vh] overflow-y-auto bg-slate-950/95 border border-cyan-500/30 rounded-[32px] p-6 shadow-2xl">
      <div class="flex items-center justify-between gap-4 mb-5">
        <div>
          <h2 class="text-2xl font-black text-white uppercase tracking-tight">Timbres</h2>
          <p class="text-[11px] text-slate-400 mt-1">
            Timbres IP genéricos: detección local y configuración liviana. Los timbres que usan app propietaria se instalan como plugin del Market.
          </p>
        </div>
        <button @click="$emit('close')" class="w-10 h-10 rounded-full bg-white/5 hover:bg-white/10 text-slate-300 text-xl">✕</button>
      </div>

      <div v-if="error" class="mb-4 p-3 rounded-2xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs">{{ error }}</div>
      <div v-if="notice" class="mb-4 p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs">{{ notice }}</div>

      <!-- Configurados -->
      <section class="mb-6">
        <div class="flex items-center justify-between mb-3">
          <h3 class="text-xs font-black text-cyan-400 uppercase tracking-[0.2em]">Configurados</h3>
          <button @click="loadAll" class="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-[10px] font-bold text-slate-300 uppercase">Actualizar</button>
        </div>

        <div v-if="loading" class="text-xs text-slate-500">Cargando...</div>
        <div v-else-if="!devices.length" class="p-4 rounded-2xl bg-white/[0.03] border border-white/5 text-xs text-slate-400">
          Todavía no hay timbres configurados. Buscá en la red o agregá uno manualmente.
        </div>
        <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div v-for="dev in devices" :key="dev.id" class="p-4 rounded-2xl bg-white/[0.04] border border-white/10">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-black text-white truncate">{{ dev.name || 'Timbre' }}</span>
                  <span v-if="!dev.enabled" class="text-[9px] px-2 py-0.5 rounded-full bg-slate-700 text-slate-300 uppercase">Deshabilitado</span>
                </div>
                <div class="text-[11px] text-slate-400 mt-0.5">{{ dev.ip || dev.snapshot_url || dev.stream_url }}</div>
                <div class="flex flex-wrap gap-1.5 mt-2">
                  <span v-for="cap in dev.capabilities" :key="cap" class="text-[9px] px-2 py-0.5 rounded-full bg-cyan-500/10 border border-cyan-500/20 text-cyan-300 uppercase">{{ cap }}</span>
                  <span class="text-[9px] px-2 py-0.5 rounded-full bg-white/5 text-slate-400 uppercase">{{ dev.protocol }}</span>
                </div>
              </div>
              <div v-if="dev.snapshot_endpoint" class="w-16 h-16 rounded-xl overflow-hidden bg-black/50 border border-white/10 shrink-0">
                <img :src="`${API}${dev.snapshot_endpoint}?t=${imgTick}`" class="w-full h-full object-cover" @error="e => e.target.style.display='none'" />
              </div>
            </div>
            <div class="flex flex-wrap gap-2 mt-3">
              <button @click="showDevice(dev)" class="px-3 py-1.5 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-300 text-[10px] font-black uppercase">Ver</button>
              <button @click="ringDevice(dev)" class="px-3 py-1.5 rounded-xl bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 text-amber-300 text-[10px] font-black uppercase">Simular toque</button>
              <button v-if="dev.ip" @click="probeDevice(dev)" class="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 text-[10px] font-black uppercase" :disabled="busyId === dev.id">
                {{ busyId === dev.id ? 'Probando...' : 'Probar imagen' }}
              </button>
              <button @click="editDevice(dev)" class="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 text-[10px] font-black uppercase">Editar</button>
              <button @click="removeDevice(dev)" class="px-3 py-1.5 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-300 text-[10px] font-black uppercase">Eliminar</button>
            </div>
          </div>
        </div>
      </section>

      <!-- Plugins de timbre con app -->
      <section v-if="plugins.length" class="mb-6">
        <h3 class="text-xs font-black text-cyan-400 uppercase tracking-[0.2em] mb-3">Plugins de timbre con app</h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div v-for="(p, idx) in plugins" :key="idx" class="p-4 rounded-2xl bg-white/[0.03] border border-white/10">
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm font-black text-white">{{ p.name }} <span class="text-[10px] text-slate-500">v{{ p.version }}</span></span>
              <span class="text-[9px] px-2 py-0.5 rounded-full uppercase font-bold"
                :class="runtimeClass(p.runtime_status)">{{ runtimeLabel(p.runtime_status) }}</span>
            </div>
            <p class="text-[11px] text-slate-400 mt-2">{{ runtimeDetail(p.runtime_status) }}</p>
            <p v-if="p.runtime === 'waydroid'" class="text-[10px] text-slate-500 mt-2">
              El plugin maneja su propio runtime (Waydroid/ADB) y no modifica el núcleo de Fina ni una instalación existente.
            </p>
          </div>
        </div>
      </section>

      <!-- Descubrimiento -->
      <section class="mb-6">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h3 class="text-xs font-black text-cyan-400 uppercase tracking-[0.2em]">Descubrir en la red local</h3>
          <div class="flex flex-wrap gap-2">
            <button @click="runDiscover(false)" :disabled="scanning" class="px-4 py-2 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-300 text-[10px] font-black uppercase disabled:opacity-50">
              {{ scanning ? 'Buscando...' : 'Búsqueda pasiva' }}
            </button>
            <button @click="runDiscover(true)" :disabled="scanning" class="px-4 py-2 rounded-xl bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-500/30 text-indigo-300 text-[10px] font-black uppercase disabled:opacity-50">
              Búsqueda activa (subred)
            </button>
          </div>
        </div>
        <p class="text-[10px] text-slate-500 mb-3">
          Pasiva: ONVIF WS-Discovery, SSDP y tabla ARP local. Activa: además sondea puertos de cámara en tu subred /24 (solo se ejecuta si la pedís).
        </p>
        <div v-if="!candidates.length" class="text-[11px] text-slate-500">Sin resultados todavía.</div>
        <div v-else class="flex flex-col gap-2">
          <div v-for="c in candidates" :key="c.ip + c.protocol" class="p-3 rounded-2xl bg-white/[0.03] border border-white/10 flex flex-wrap items-center justify-between gap-3">
            <div class="min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-bold text-white">{{ c.name || c.ip }}</span>
                <span class="text-[10px] text-slate-400">{{ c.ip }}</span>
                <span v-if="c.mac" class="text-[10px] text-slate-500">{{ c.mac }}</span>
                <span class="text-[9px] px-2 py-0.5 rounded-full bg-white/5 text-slate-300 uppercase">{{ c.protocol }}</span>
                <span v-if="c.configured" class="text-[9px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-300 uppercase">Configurado</span>
                <span v-if="c.needs_plugin" class="text-[9px] px-2 py-0.5 rounded-full bg-purple-500/15 text-purple-300 uppercase">Requiere plugin de app</span>
              </div>
              <div v-if="c.suggested_plugin" class="text-[10px] text-purple-300 mt-1">Plugin sugerido: {{ c.suggested_plugin }} {{ c.suggested_plugin_version || '' }}</div>
              <div v-if="c.detected_protocols && c.detected_protocols.length" class="text-[10px] text-slate-500 mt-1">Detectado: {{ c.detected_protocols.join(', ') }}</div>
            </div>
            <button v-if="!c.needs_plugin" @click="useCandidate(c)" class="px-3 py-1.5 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-300 text-[10px] font-black uppercase">Usar</button>
          </div>
        </div>
      </section>

      <!-- Formulario manual -->
      <section class="p-4 rounded-2xl bg-white/[0.03] border border-white/10">
        <h3 class="text-xs font-black text-cyan-400 uppercase tracking-[0.2em] mb-3">{{ form.id ? 'Editar timbre' : 'Agregar timbre manualmente' }}</h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input v-model="form.name" placeholder="Nombre (ej. Portón)" class="bg-slate-900/70 border border-white/10 rounded-xl px-3 py-2 text-xs text-white outline-none focus:border-cyan-500/50" />
          <input v-model="form.ip" placeholder="IP (ej. 192.168.0.50)" class="bg-slate-900/70 border border-white/10 rounded-xl px-3 py-2 text-xs text-white outline-none focus:border-cyan-500/50" />
          <input v-model="form.snapshot_url" placeholder="URL de snapshot (http://.../snapshot.jpg)" class="bg-slate-900/70 border border-white/10 rounded-xl px-3 py-2 text-xs text-white outline-none focus:border-cyan-500/50" />
          <input v-model="form.stream_url" placeholder="URL de stream HTTP/MJPEG (opcional)" class="bg-slate-900/70 border border-white/10 rounded-xl px-3 py-2 text-xs text-white outline-none focus:border-cyan-500/50" />
          <input v-model="form.username" placeholder="Usuario (opcional)" class="bg-slate-900/70 border border-white/10 rounded-xl px-3 py-2 text-xs text-white outline-none focus:border-cyan-500/50" />
          <input v-model="form.password" type="password" :placeholder="form.id ? 'Contraseña (dejar vacío para conservar)' : 'Contraseña (opcional)'" class="bg-slate-900/70 border border-white/10 rounded-xl px-3 py-2 text-xs text-white outline-none focus:border-cyan-500/50" />
        </div>
        <div class="flex flex-wrap gap-2 mt-4">
          <button @click="saveDevice" :disabled="saving" class="px-5 py-2 rounded-xl bg-cyan-500 text-slate-950 text-[11px] font-black uppercase disabled:opacity-50">{{ saving ? 'Guardando...' : (form.id ? 'Guardar cambios' : 'Agregar timbre') }}</button>
          <button v-if="form.id" @click="resetForm" class="px-4 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 text-[11px] font-black uppercase">Cancelar edición</button>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue';

const emit = defineEmits(['close', 'show']);
const API = 'http://127.0.0.1:18000';

const devices = ref([]);
const plugins = ref([]);
const candidates = ref([]);
const loading = ref(false);
const scanning = ref(false);
const saving = ref(false);
const busyId = ref('');
const error = ref('');
const notice = ref('');
const imgTick = ref(Date.now());

const form = reactive({
  id: '', name: '', ip: '', mac: '', snapshot_url: '', stream_url: '',
  username: '', password: '', protocol: 'generic_ip', enabled: true
});

const clearMessages = () => { error.value = ''; notice.value = ''; };

const handleResponse = async (res) => {
  let data = {};
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) {
    const detail = data.detail || data.error || `HTTP ${res.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return data;
};

const loadAll = async () => {
  loading.value = true;
  clearMessages();
  try {
    const data = await handleResponse(await fetch(`${API}/api/doorbells`));
    devices.value = data.devices || [];
    plugins.value = data.plugins || [];
    imgTick.value = Date.now();
  } catch (e) {
    error.value = e.message || 'No se pudo cargar la lista de timbres.';
  } finally {
    loading.value = false;
  }
};

const runDiscover = async (active) => {
  scanning.value = true;
  clearMessages();
  try {
    const data = await handleResponse(await fetch(`${API}/api/doorbells/discover`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ active, timeout: active ? 2 : 2.5 })
    }));
    candidates.value = data.candidates || [];
    if (data.plugins) plugins.value = data.plugins;
    if (!candidates.value.length) notice.value = 'No se encontraron candidatos en la búsqueda.';
  } catch (e) {
    error.value = e.message || 'Falló la búsqueda.';
  } finally {
    scanning.value = false;
  }
};

const useCandidate = (c) => {
  form.id = '';
  form.name = c.name || `Timbre en ${c.ip}`;
  form.ip = c.ip || '';
  form.mac = c.mac || '';
  form.protocol = c.protocol === 'onvif' ? 'onvif' : 'generic_ip';
  form.snapshot_url = '';
  form.stream_url = '';
  form.username = '';
  form.password = '';
  form.enabled = true;
  notice.value = 'Candidato cargado en el formulario. Revisá o probá la URL de snapshot y guardá.';
  document.querySelector('.overflow-y-auto')?.scrollTo({ top: 99999, behavior: 'smooth' });
};

const editDevice = (dev) => {
  form.id = dev.id || '';
  form.name = dev.name || '';
  form.ip = dev.ip || '';
  form.mac = dev.mac || '';
  form.protocol = dev.protocol || 'generic_ip';
  form.snapshot_url = dev.snapshot_url || '';
  form.stream_url = dev.stream_url || '';
  form.username = dev.username || '';
  form.password = '';
  form.enabled = dev.enabled !== false;
  clearMessages();
};

const resetForm = () => {
  Object.assign(form, { id: '', name: '', ip: '', mac: '', snapshot_url: '', stream_url: '', username: '', password: '', protocol: 'generic_ip', enabled: true });
  clearMessages();
};

const saveDevice = async () => {
  saving.value = true;
  clearMessages();
  try {
    const payload = { ...form };
    if (form.id && !payload.password) delete payload.password;
    const data = await handleResponse(await fetch(`${API}/api/doorbells`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }));
    const savedName = data.device?.name || form.name || 'Timbre';
    resetForm();
    await loadAll();
    notice.value = `Timbre "${savedName}" guardado.`;
  } catch (e) {
    error.value = e.message || 'No se pudo guardar el timbre.';
  } finally {
    saving.value = false;
  }
};

const removeDevice = async (dev) => {
  if (!confirm(`¿Eliminar el timbre "${dev.name}"?`)) return;
  clearMessages();
  try {
    await handleResponse(await fetch(`${API}/api/doorbells/${dev.id}`, { method: 'DELETE' }));
    notice.value = 'Timbre eliminado.';
    await loadAll();
  } catch (e) {
    error.value = e.message || 'No se pudo eliminar.';
  }
};

const probeDevice = async (dev) => {
  busyId.value = dev.id;
  clearMessages();
  try {
    const data = await handleResponse(await fetch(`${API}/api/doorbells/${dev.id}/probe`, { method: 'POST' }));
    if (data.found) {
      notice.value = `Imagen encontrada: ${data.snapshot_url}`;
      imgTick.value = Date.now();
      await loadAll();
    } else {
      notice.value = 'No se encontró una imagen en las rutas comunes. Probá con la URL exacta del fabricante.';
    }
  } catch (e) {
    error.value = e.message || 'Falló la prueba de imagen.';
  } finally {
    busyId.value = '';
  }
};

const showDevice = (dev) => {
  emit('show', dev);
  emit('close');
};

const ringDevice = async (dev) => {
  clearMessages();
  try {
    await handleResponse(await fetch(`${API}/api/doorbells/${dev.id}/ring`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ manual: true })
    }));
    notice.value = 'Toque simulado enviado.';
  } catch (e) {
    error.value = e.message || 'No se pudo simular el toque.';
  }
};

const runtimeState = (rt) => (rt && rt.state) ? String(rt.state).toLowerCase() : 'unknown';
const runtimeLabel = (rt) => {
  const s = runtimeState(rt);
  if (['ready', 'running', 'installed', 'ok'].includes(s)) return 'Runtime listo';
  if (['not_installed', 'missing', 'absent'].includes(s)) return 'Falta runtime';
  if (['needs_app', 'no_app'].includes(s)) return 'Falta app';
  if (s === 'stopped') return 'Waydroid detenido';
  return 'Sin verificar';
};
const runtimeClass = (rt) => {
  const s = runtimeState(rt);
  if (['ready', 'running', 'installed', 'ok'].includes(s)) return 'bg-emerald-500/15 text-emerald-300';
  if (['not_installed', 'missing', 'absent', 'needs_app', 'no_app', 'stopped'].includes(s)) return 'bg-amber-500/15 text-amber-300';
  return 'bg-slate-700 text-slate-300';
};
const runtimeDetail = (rt) => (rt && (rt.detail || rt.message)) ? (rt.detail || rt.message) : 'El plugin verifica su runtime al abrir este panel.';

onMounted(loadAll);
</script>
