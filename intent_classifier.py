"""Clasificador de intenciones liviano para Fina Seinen.

Reemplaza a sentence-transformers + torch (objetivo: cero PyTorch en el
runtime base) por TF-IDF disperso en Python puro + rerank opcional con
rapidfuzz si está disponible. API compatible hacia atrás:
``detect_intent(text, confidence_threshold=0.55) -> (intent, confidence)``.
"""
import logging
import json
import math
import os
import re
import unicodedata
from collections import Counter, defaultdict

import utils

logger = logging.getLogger("IntentClassifier")

# Compatibilidad con código que esperaba ``embedder`` (antes: SentenceTransformer).
embedder = None
phrase_embeddings = None
intent_labels = []
intent_phrases = []

_idf = {}
_phrase_vectors = []
_postings = defaultdict(list)
_ready = False


# Sinónimos/conjugaciones frecuentes (especialmente voseo rioplatense y
# variantes de imperativo) para que TF-IDF no pierda comandos como
# "encendé la tele" frente a "enciende el televisor".
_WORD_SYNONYMS = {
    "enciende": "encender", "encende": "encender", "encendé": "encender",
    "encender": "encender", "prendé": "encender", "prende": "encender",
    "prender": "encender", "prenda": "encender", "encendeme": "encender",
    "prendeme": "encender",
    "apaga": "apagar", "apagá": "apagar", "apague": "apagar",
    "apagar": "apagar", "apagala": "apagar", "apagalo": "apagar",
    "tele": "tv", "television": "tv", "televisor": "tv",
}


def _normalize(text: str) -> str:
    text = (text or "").lower().strip()
    text = "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )
    words = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
    if words:
        return " ".join(_WORD_SYNONYMS.get(w, w) for w in words)
    return text


def _features(text: str):
    """Unigramas + bigramas de palabras y n-gramas de caracteres (3-5)."""
    words = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
    feats = []
    feats.extend(words)
    feats.extend(f"{a} {b}" for a, b in zip(words, words[1:]))
    for w in words:
        padded = f" {w} "
        for n in (3, 4, 5):
            for i in range(len(padded) - n + 1):
                feats.append(padded[i:i + n])
    # Sin palabras (p. ej. CJK sin espacios): n-gramas sobre todo el texto.
    if not words and text:
        compact = re.sub(r"\s+", "", text)
        for n in (2, 3):
            for i in range(len(compact) - n + 1):
                feats.append(compact[i:i + n])
    return feats


def _vectorize(text: str):
    counts = Counter(_features(_normalize(text)))
    vec = {}
    norm = 0.0
    for tok, cnt in counts.items():
        idf = _idf.get(tok)
        if idf is None:
            continue
        weight = (1.0 + math.log(cnt)) * idf
        vec[tok] = weight
        norm += weight * weight
    if norm <= 0:
        return {}
    norm = math.sqrt(norm)
    return {tok: w / norm for tok, w in vec.items()}


def is_model_ready() -> bool:
    return _ready


def _initialize_model():
    """Construye el índice TF-IDF desde intents-<lang>.json (+ custom)."""
    global embedder, phrase_embeddings, intent_labels, intent_phrases
    global _idf, _phrase_vectors, _postings, _ready

    if _ready:
        return

    lang = utils.get_sys_lang()
    logger.info(f"⏳ Inicializando clasificador TF-IDF ({lang})...")

    intents_file = f"intents-{lang}.json"
    intents_path = os.path.join(os.path.dirname(__file__), intents_file)
    if not os.path.exists(intents_path):
        logger.warning(f"⚠️ {intents_file} no encontrado, usando intents-es.json")
        intents_path = os.path.join(os.path.dirname(__file__), "intents-es.json")

    with open(intents_path, "r", encoding="utf-8") as f:
        intents = json.load(f)

    try:
        from utils import CUSTOM_INTENTS_PATH
        if os.path.exists(CUSTOM_INTENTS_PATH):
            with open(CUSTOM_INTENTS_PATH, "r", encoding="utf-8") as f:
                custom_intents = json.load(f)
                for intent, phrases in custom_intents.items():
                    if intent in intents:
                        intents[intent].extend(phrases)
                    else:
                        intents[intent] = phrases
            logger.info(f"✨ Custom intents mezclados desde {CUSTOM_INTENTS_PATH}")
    except Exception as e:
        logger.warning(f"⚠️ Error cargando custom intents: {e}")

    intent_phrases = []
    intent_labels = []
    for intent, phrases in intents.items():
        for phrase in phrases:
            intent_phrases.append(phrase.lower().strip())
            intent_labels.append(intent)

    # IDF sobre el corpus de frases.
    df = Counter()
    tokenized = []
    for phrase in intent_phrases:
        feats = set(_features(_normalize(phrase)))
        tokenized.append(feats)
        df.update(feats)
    total = max(1, len(intent_phrases))
    _idf = {tok: math.log((total + 1) / (count + 1)) + 1.0 for tok, count in df.items()}

    _phrase_vectors = []
    _postings = defaultdict(list)
    for idx, phrase in enumerate(intent_phrases):
        vec = _vectorize(phrase)
        _phrase_vectors.append(vec)
        for tok in vec:
            _postings[tok].append(idx)

    embedder = "tfidf"
    phrase_embeddings = _phrase_vectors
    _ready = True
    logger.info(f"✅ Clasificador TF-IDF listo ({len(intent_labels)} frases, {len(_idf)} términos)")


def _tfidf_scores(text: str):
    query = _vectorize(text)
    if not query:
        return []
    scores = defaultdict(float)
    for tok, qw in query.items():
        for idx in _postings.get(tok, ()):  # solo candidatas con solape
            scores[idx] += qw * _phrase_vectors[idx].get(tok, 0.0)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return ranked[:20]


def _best_match(text: str):
    ranked = _tfidf_scores(text)
    if not ranked:
        return None, 0.0
    try:
        from rapidfuzz import fuzz
        best_idx, best_score = ranked[0]
        for idx, cos in ranked:
            combined = 0.75 * cos + 0.25 * (fuzz.token_set_ratio(text, intent_phrases[idx]) / 100.0)
            if combined > best_score:
                best_idx, best_score = idx, combined
        return intent_labels[best_idx], float(best_score)
    except Exception:
        idx, score = ranked[0]
        return intent_labels[idx], float(score)


def detect_intent(text, confidence_threshold=0.55):
    """Returns (intent, confidence) usando TF-IDF (+ reglas deterministas)."""
    _initialize_model()

    text = (text or "").lower().strip()

    # Regla específica: agradecimiento -> respuesta directa inmediata.
    # Sin esto, "gracias" caía por embeddings a increase_volume (0.91) y
    # Fina subía el volumen en vez de decir "De nada" (traído de Fina Ergen).
    _thanks = {
        "gracias", "muchas gracias", "gracias fina", "gracias por todo",
        "te agradezco", "mil gracias", "thank you", "thanks", "thank you so much",
        "many thanks", "merci", "merci beaucoup", "danke", "vielen dank",
        "ありがとう", "ありがとうございます", "ありがとうフィーナ",
        "谢谢", "谢谢你", "非常感谢", "obrigado", "obrigada", "muito obrigado",
    }
    if text.strip(" .!?¿¡") in _thanks:
        return "thanks", 0.99

    # Regla específica: afirmación/negación de una palabra.
    # Guardia anti-sueño: un fragmento suelto "no" (Vosk suele cortar así el
    # final de una frase) no debe clasificar como sleep y dormir a Fina sola
    # en plena conversación (traído de Fina Ergen).
    _clean = text.strip(" .!?¿¡")
    if _clean in {"si", "sí", "ok", "dale", "bueno", "ajá", "claro", "perfecto", "exacto"}:
        return "yes", 0.95
    if _clean in {"no", "nop", "nope", "nada"}:
        return "negative", 0.95

    # Regla específica: "noticias" vs noticias de internet
    news_words = ["noticia", "news", "nouvelles", "nachrichten", "ニュース", "新闻"]
    if any(w in text for w in news_words):
        tv_words = ["tele", "tv", "televisión", "television", "télé", "fernseher", "テレビ", "电视"]
        watch_words = ["ver", "watch", "regarder", "sehen", "見る", "看"]

        if any(w in text for w in tv_words) or any(w in text for w in watch_words):
            return "tv_set_channel", 0.99
        else:
            return "news", 0.99

    # Regla específica: Aire Acondicionado vs TV (Antena de Aire)
    ac_words = ["aire", "air", "clim", "klima", "エアコン", "空调"]
    if any(w in text for w in ac_words):
        tv_trigger = ["tele", "tv", "ver", "antena", "entrada", "entrée", "input", "テレビ", "电视"]
        if any(w in text for w in tv_trigger):
            return "tv_set_input", 0.95

        ac_trigger = ["grados", "degrees", "temp", "frío", "calor", "turbo", "cold", "heat", "温度", "冷", "热"]
        if any(w in text for w in ac_trigger):
            return "ac_control", 0.95

    # Regla específica: Timer
    timer_words = ["avísame en", "avisame en", "timer", "cronómetro", "cuenta regresiva", "minuteur", "timer", "タイマー", "计时器"]
    if any(p in text for p in timer_words):
        return "start_timer", 1.0

    # Regla específica: Aprendizaje de modismos (Idioms)
    learn_words = ["aprendé que", "aprende que", "learn that", "apprends que", "aprenda que", "lerne dass", "学んで", "学习说"]
    if any(p in text for p in learn_words):
        return "learn_idiom", 1.0

    # Regla específica: Sleep / Descanso (Prioridad absoluta para evitar MFA de 'exit')
    sleep_trigger = ["descansa", "descansá", "ponete a dormir", "vete a dormir", "duerme", "buenas noches"]
    if any(p in text for p in sleep_trigger):
        return "sleep", 0.99

    intent, top_score = _best_match(text)
    if intent is not None and top_score >= confidence_threshold:
        return intent, top_score
    logger.warning(f"Unrecognized or ambiguous command: '{text}' (score={top_score:.2f})")
    return None, top_score
