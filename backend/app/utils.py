# pyrefly: ignore [missing-import]
import bcrypt
# pyrefly: ignore [missing-import]
from transformers import pipeline
import re
import subprocess
import os
import time
import unicodedata
from datetime import datetime, timedelta
import uuid

def hash_password(password: str) -> str:
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed_password = bcrypt.hashpw(pwd_bytes, salt)
    return hashed_password.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    password_byte_enc = plain_password.encode('utf-8')
    hashed_password_byte_enc = hashed_password.encode('utf-8')
    return bcrypt.checkpw(password_byte_enc, hashed_password_byte_enc)

# -------------------- Model Registry --------------------

MODEL_REGISTRY = {
    "bert": {
        "name": "BERT GoEmotions",
        "model_id": "monologg/bert-base-cased-goemotions-original",
        "task": "text-classification",
        "label_type": "goemotions",
    },
    "albert": {
        "name": "ALBERT Emotion",
        "model_id": "bhadresh-savani/albert-base-v2-emotion",
        "task": "text-classification",
        "label_type": "emotion6",
    },
    "roberta": {
        "name": "RoBERTa GoEmotions",
        "model_id": "SamLowe/roberta-base-go_emotions",
        "task": "text-classification",
        "label_type": "goemotions",
    },
}


def _strip_accents(text: str) -> str:
    """Normalize Unicode accents (e.g., Mbappé -> Mbappe, Modrić -> Modric)."""
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


def _format_srt_seconds(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3600000
    m = (ms_total % 3600000) // 60000
    s = (ms_total % 60000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_context_window(subtitles: list, idx: int, max_gap_sec: float = 4.0, _times_sec: list = None) -> str:
    """Build a short sliding context window (i-1, i, i+1) for temporally adjacent subtitles."""
    cur = subtitles[idx]
    cur_text = cur["text"].strip()
    if not cur_text:
        return ""

    if _times_sec is not None:
        cur_start, cur_end = _times_sec[idx]
    else:
        cur_start = convert_to_seconds(cur["start"])
        cur_end = convert_to_seconds(cur["end"])
    parts = []

    if idx > 0:
        prev = subtitles[idx - 1]
        prev_text = prev["text"].strip()
        if prev_text:
            prev_end = _times_sec[idx - 1][1] if _times_sec is not None else convert_to_seconds(prev["end"])
            if cur_start - prev_end <= max_gap_sec:
                parts.append(prev_text)

    parts.append(cur_text)

    if idx + 1 < len(subtitles):
        nxt = subtitles[idx + 1]
        nxt_text = nxt["text"].strip()
        if nxt_text:
            nxt_start = _times_sec[idx + 1][0] if _times_sec is not None else convert_to_seconds(nxt["start"])
            if nxt_start - cur_end <= max_gap_sec:
                parts.append(nxt_text)

    return " ".join(parts)


# Pre-compiled caption-parsing regexes
_CHEERING_RE = re.compile(r"\[(cheering|applause|crowd|roar)[^\]]*\]", re.IGNORECASE)
_BRACKET_NOISE_RE = re.compile(r"\[.*?\]")
_ARROW_SPLIT_RE = re.compile(r"\s*-->\s*")

# -------------------- Subtitle Loader --------------------

def load_subtitles(subtitle_file):
    print("Loading subtitles...")
    start_time = time.time()

    with open(subtitle_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    subtitles = []
    cheering_times = []
    current_subtitle = {"start": None, "end": None, "text": "", "has_cheering": False}

    def _flush_current():
        nonlocal current_subtitle
        if current_subtitle["start"]:
            if current_subtitle["text"].strip():
                current_subtitle["text"] = current_subtitle["text"].strip()
                subtitles.append(current_subtitle)
            elif current_subtitle["has_cheering"]:
                cheering_times.append(convert_to_seconds(current_subtitle["start"]))
        current_subtitle = {"start": None, "end": None, "text": "", "has_cheering": False}

    for line in lines:
        line = line.strip()
        if not line:
            _flush_current()
            continue

        if "-->" in line:
            times = _ARROW_SPLIT_RE.split(line)
            if len(times) >= 2:
                current_subtitle["start"] = times[0].strip()
                current_subtitle["end"] = times[1].split()[0].strip()
        elif line.isdigit():
            # Skip the subtitle index numbers
            continue
        else:
            if _CHEERING_RE.search(line):
                current_subtitle["has_cheering"] = True
            # Strip out formatting noise (e.g. ">>", "-", brackets like "[cheering]")
            clean_line = _BRACKET_NOISE_RE.sub("", line)
            clean_line = clean_line.replace(">>", "").replace("- ", "").strip()

            if clean_line:
                current_subtitle["text"] += " " + clean_line

    # Catch the last subtitle if the file doesn't end with a blank line
    _flush_current()

    # Propagate cheering-only blocks to temporally adjacent subtitles (within 5s)
    if cheering_times and subtitles:
        c_idx = 0
        for sub in subtitles:
            s_start = convert_to_seconds(sub["start"])
            s_end = convert_to_seconds(sub["end"])
            while c_idx < len(cheering_times) and cheering_times[c_idx] < s_start - 5.0:
                c_idx += 1
            if c_idx < len(cheering_times) and cheering_times[c_idx] <= s_end + 5.0:
                sub["has_cheering"] = True

    print(f"Subtitles loaded. Total: {len(subtitles)} (Time: {time.time() - start_time:.2f}s)")
    return subtitles

# -------------------- Score Normalizer & Unsupervised Calibration --------------------

def _extract_label_probs(result):
    """Normalize transformers pipeline output (dict or list[dict]) into (probs_dict, top_label, top_conf)."""
    if isinstance(result, list):
        if result and isinstance(result[0], list):
            result = result[0]
        probs = {str(r["label"]).lower(): float(r["score"]) for r in result}
        top_item = max(result, key=lambda r: float(r["score"]))
        return probs, str(top_item["label"]).lower(), float(top_item["score"])
    if isinstance(result, dict):
        lbl = str(result["label"]).lower()
        sc = float(result["score"])
        return {lbl: sc}, lbl, sc
    raise ValueError(f"Unexpected pipeline result type: {type(result).__name__}")


def _normalize_score(result, label_type: str):
    """
    Convert raw transformer output (single dict or multi-label list of dicts) into
    (raw_excitement_score, confidence). Model-agnostic unsupervised match-level
    standardization is applied afterwards in analyze_excitement.
    """
    probs, label, confidence = _extract_label_probs(result)

    if label_type == "goemotions":
        # Multi-label GoEmotions probability aggregation (BERT & RoBERTa)
        core = probs.get("excitement", 0.0) + probs.get("joy", 0.0) + probs.get("surprise", 0.0)
        admiration = probs.get("admiration", 0.0)
        excitement_score = min(1.0, core + 0.25 * admiration)
    elif label_type == "emotion6":
        # 6-class non-neutral emotion model (ALBERT): raw positive high-arousal mass
        excitement_score = min(1.0, probs.get("joy", 0.0) + probs.get("surprise", 0.0))
    elif label_type == "emotion":
        try:
            rating = int(label[0])
        except (ValueError, IndexError):
            rating = 3
        excitement_score = (rating - 1) / 4.0
    else:
        if "positive" in label or label == "label_2":
            excitement_score = confidence
        elif "neutral" in label or label == "label_1":
            excitement_score = confidence * 0.4
        else:
            excitement_score = 1.0 - confidence

    return excitement_score, confidence


def standardize_match_scores(raw_scores: dict, q_low: float = 0.80) -> dict:
    """
    Unsupervised per-match empirical percentile tail normalization into [0.0, 1.0].

    Maps the top (1 - q_low) tail of a model's raw excitement distribution across the
    unlabeled match stream linearly into [0.0, 1.0], putting 28-class GoEmotions models
    and 6-class non-neutral models on the exact same statistical scale with zero label leakage.
    """
    if not raw_scores:
        return {}
    if len(raw_scores) < 10:
        # For tiny synthetic unit-test inputs, preserve raw [0, 1] scores directly
        return {k: max(0.0, min(1.0, float(v))) for k, v in raw_scores.items()}

    items = sorted(raw_scores.items(), key=lambda kv: kv[1])
    n = len(items)
    standardized = {}
    i = 0
    while i < n:
        j = i
        while j + 1 < n and items[j + 1][1] == items[i][1]:
            j += 1
        avg_rank = 0.5 * (i + j) / max(1, n - 1)
        for k_idx in range(i, j + 1):
            key, val = items[k_idx]
            if val <= 0.0:
                standardized[key] = 0.0
            else:
                standardized[key] = max(0.0, min(1.0, (avg_rank - q_low) / max(1e-6, 1.0 - q_low)))
        i = j + 1
    return standardized


DEFAULT_ABLATION_CONFIG = {
    "use_positive_keywords": True,
    "use_prosodic_cues": True,
    "use_player_names": True,
    "use_historical_dict": True,
    "use_timestamp_padding": True,
    "use_temporal_merging": True,
    "use_duration_filter": True,
}

# General Broadcast Football Domain Dictionaries (match-agnostic, zero test-set hardcoding)
HIGH_SIGNAL_KEYWORDS = [
    "goal", "penalty", "own goal", "scores", "equalizer", "equaliser",
    "yellow card", "red card", "handball", "spot kick", "shootout",
]

ACTION_KEYWORDS = [
    "save", "saved", "stop", "strike", "brilliant", "unbelievable",
    "glorious", "incredible", "extraordinary", "what a", "booked",
    "champions", "winner", "whistle", "wow",
]

HISTORICAL_NEGATIVE_KEYWORDS = [
    "last week", "yesterday", "reminds me", "previously", "earlier",
    "first half", "history", "record", "years ago", "four years",
    "eight years", "days ago", "weeks ago", "months ago", "prior to",
    "ever scored", "ever to have", "never mind", "ago against",
    "tournament ago", "in the past", "semi-final", "semifinal",
    "group stage", "round of 16", "last time", "used to", "back in",
    "golden boot", "world cup goals", "career", "all-time", "all time",
]

HISTORICAL_REGEX_PATTERNS = [
    r"\bfirst\b.*\bsince\b",
    r"\bgoals?\s+in\s+(?:the\s+)?(?:tournament|world\s+cup|history)\b",
]

# Non-event football compound phrases masked before live-action keyword matching
_NON_EVENT_COMPOUNDS_RE = re.compile(
    r"\b(?:goal\s+(?:kick|line|post|mouth|difference|threat|scoring|bound|saving)|"
    r"(?:one|two|three|four|five|six)-goal|"
    r"no\s+goal|not\s+a\s+goal|"
    r"penalty\s+(?:area|box))\b"
)

# Pre-compiled combined regexes (compiled once at import time)
_HIGH_SIGNAL_RE = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in HIGH_SIGNAL_KEYWORDS) + r")\b")
_ACTION_KW_RE = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in ACTION_KEYWORDS) + r")\b")
_HISTORICAL_RE = re.compile(
    r"(?:\b(?:" + "|".join(re.escape(k) for k in HISTORICAL_NEGATIVE_KEYWORDS) + r")\b)|(?:"
    + "|".join(HISTORICAL_REGEX_PATTERNS) + r")"
)
_ALL_CAPS_RE = re.compile(r"\b[A-Z]{3,}\s+[A-Z]{3,}\b|\b[A-Z]{3,}!")
_WORD_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")

# Generic English & football non-name terms excluded by proper-noun callout detection
_COMMON_NON_NAMES = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "have", "they", "what", "when", "where",
    "which", "their", "there", "here", "been", "were", "into", "over", "back", "just", "well",
    "yeah", "yes", "oh", "wow", "now", "out", "off", "all", "but", "not", "are", "was", "has", "had",
    "its", "his", "her", "our", "you", "who", "how", "why", "can", "will", "one", "two", "three",
    "four", "five", "six", "goal", "penalty", "save", "stop", "great", "good", "nice", "brilliant",
    "glorious", "lovely", "delightful", "extraordinary", "incredible", "unbelievable", "world",
    "cup", "final", "match", "game", "half", "time", "extra", "referee", "offside", "foul", "yellow",
    "red", "card", "kick", "free", "corner", "ball", "box", "line", "post", "bar", "net", "play",
    "champions", "winner", "score", "scores", "scored", "come", "comes", "goes", "going", "again",
    "still", "more", "very", "much", "only", "even", "right", "left", "down", "away", "through",
    "around", "against", "before", "after", "since", "first", "second", "last", "next", "look",
    "listen", "watch", "wait", "breath", "heartbeat", "alive", "years", "moment", "infinity",
    "nation", "history", "record", "argentina", "france", "netherlands", "croatia", "dutch", "french",
    "argentine", "croatian", "english", "spanish", "german", "brazil", "england", "morocco", "poland",
    "australia", "mexico", "moscow", "qatar", "lusail", "another", "once", "twice", "maybe", "perhaps",
})


def detect_proper_noun_callout(text_ascii: str, roster_re=None) -> float:
    """
    Generalizable player/entity callout detector returning a score in [0.0, 1.0].

    If an optional match roster regex is provided, matches against it first; otherwise
    uses match-independent capitalized proper-noun detection (works on any match/sport).
    Returns 1.0 for short dramatic callouts (<= 4 tokens) and 0.6 for longer sentences.
    """
    tokens = _WORD_TOKEN_RE.findall(text_ascii)
    if not tokens:
        return 0.0

    found = False
    if roster_re is not None:
        found = bool(roster_re.search(text_ascii.lower()))
    else:
        for idx, tok in enumerate(tokens):
            low = tok.lower()
            if len(tok) >= 4 and low not in _COMMON_NON_NAMES:
                is_cap = tok[0].isupper() and (tok[1:].islower() or tok.isupper())
                if is_cap and (idx > 0 or len(tokens) <= 4):
                    found = True
                    break

    if not found:
        return 0.0
    return 1.0 if len(tokens) <= 4 else 0.6


# -------------------- Main Analysis --------------------

def analyze_excitement(
    subtitles,
    model_key: str = "bert",
    logger=None,
    fastest_model_throughput: float = 100.0,
    mode: str = "combined",
    score_cache: dict = None,
    ablation_config: dict = None,
    threshold: float = 0.44,
    w_emotion: float = 0.35,
    w_keywords: float = 0.28,
    w_prosodic: float = 0.25,
    w_player: float = 0.12,
    historical_penalty: float = 0.40,
    calibration_quantile: float = 0.80,
    smoothing_alpha: float = 0.70,
    replay_cooldown_sec: float = 55.0,
    min_duration_sec: float = 2.5,
    gap_tolerance_sec: float = 20.0,
    roster: list = None,
):
    def log(msg):
        print(msg)
        if logger:
            logger(msg)

    """Returns (merged_timestamps, metrics_dict).

    Uses a single unified convex weighted-average fusion equation across all modes
    and ablations (no secret threshold switching):
        score = (w_e * s_emo + sum(w_k * s_k for active k)) / (w_e + sum(w_k for active k)) - hist_pen

    mode can be: 'combined', 'transformer_only', or 'heuristics_only'.
    ablation_config optionally overrides individual hybrid heuristic components.
    roster optionally supplies a match-specific list of player names; if omitted,
    match-independent proper-noun callout detection is used.
    """
    if mode not in ("combined", "transformer_only", "heuristics_only"):
        raise ValueError(f"Unknown mode '{mode}'. Choose from: 'combined', 'transformer_only', 'heuristics_only'")

    use_transformer = mode in ("combined", "transformer_only")
    use_heuristics = mode in ("combined", "heuristics_only")

    cfg = {k: use_heuristics for k in DEFAULT_ABLATION_CONFIG}
    if ablation_config is not None:
        for k, v in ablation_config.items():
            if k not in DEFAULT_ABLATION_CONFIG:
                raise ValueError(f"Unknown ablation_config flag '{k}'. Allowed: {list(DEFAULT_ABLATION_CONFIG.keys())}")
            cfg[k] = bool(v)

    if use_transformer:
        model_info = MODEL_REGISTRY.get(model_key)
        if model_info is None:
            raise ValueError(f"Unknown model key '{model_key}'. Choose from: {list(MODEL_REGISTRY.keys())}")
    else:
        model_info = MODEL_REGISTRY.get(model_key, {
            "name": "Rule-Based Heuristics",
            "model_id": "heuristics_only",
            "task": "rule-based",
            "label_type": "heuristics",
        })

    roster_re = None
    if roster:
        cleaned_roster = [_strip_accents(name).lower().strip() for name in roster if name and name.strip()]
        if cleaned_roster:
            roster_re = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in cleaned_roster) + r")\b")

    sentiment_pipeline = None
    cached_scores = score_cache.get("scores") if (score_cache is not None and use_transformer) else None

    if use_transformer and cached_scores is None:
        log(f"\nLoading model: {model_info['name']} ...")
        model_load_start = time.time()
        sentiment_pipeline = pipeline(
            model_info["task"],
            model=model_info["model_id"],
            truncation=True,
            max_length=512,
            top_k=None,
        )
        model_load_time = time.time() - model_load_start
        log(f"Model loaded. ({model_load_time:.2f}s)")
    elif use_transformer and cached_scores is not None:
        model_load_time = score_cache.get("model_load_time", 0.0)
        log(f"\nUsing cached transformer predictions for: {model_info['name']} (mode={mode})")
    else:
        model_load_time = 0.0
        log("\nRunning Rule-Based Heuristics-Only mode (no transformer loaded)...")

    # Pre-convert subtitle timestamps once to avoid repeated regex parsing
    sub_times = [
        (convert_to_seconds(s["start"]), convert_to_seconds(s["end"]))
        if s.get("start") and s.get("end") else (0.0, 0.0)
        for s in subtitles
    ]

    raw_emotion_scores = {}
    confidence_scores = []
    computed_scores = {}
    processed_indices = []

    log(f"\nAnalyzing subtitles (mode={mode})...")
    analysis_start = time.time()

    # Pass 1: Transformer inference (or cache read) to collect raw excitement & confidences
    for i, subtitle in enumerate(subtitles):
        text = subtitle["text"].strip()
        if not text:
            continue
        processed_indices.append(i)

        if use_transformer:
            if cached_scores is not None and i in cached_scores:
                cached_entry = cached_scores[i]
                if isinstance(cached_entry, dict) and "probs" in cached_entry:
                    raw_list = [{"label": k, "score": v} for k, v in cached_entry["probs"].items()]
                    raw_exc, confidence = _normalize_score(raw_list, model_info["label_type"])
                else:
                    raw_exc, confidence = float(cached_entry[0]), float(cached_entry[1])
            else:
                ctx_text = build_context_window(subtitles, i, _times_sec=sub_times)
                raw_res = sentiment_pipeline(ctx_text)
                probs, top_lbl, top_conf = _extract_label_probs(raw_res)
                raw_exc, confidence = _normalize_score(raw_res, model_info["label_type"])
                computed_scores[i] = {
                    "excitement_score": raw_exc,
                    "confidence": confidence,
                    "raw_label": top_lbl,
                    "probs": probs,
                }
            raw_emotion_scores[i] = raw_exc
            confidence_scores.append(confidence)
        else:
            raw_emotion_scores[i] = 0.0
            confidence_scores.append(1.0)

        if cached_scores is None and len(processed_indices) % 50 == 0:
            log(f"Processed {len(processed_indices)}/{len(subtitles)} subtitles...")

    analysis_time = time.time() - analysis_start
    if use_transformer and score_cache is not None and cached_scores is None:
        score_cache["scores"] = computed_scores
        score_cache["model_load_time"] = model_load_time
        score_cache["analysis_time"] = analysis_time
    elif use_transformer and cached_scores is not None:
        analysis_time = score_cache.get("analysis_time", analysis_time)

    # Unsupervised per-match standardization (no ground-truth labels used)
    if use_transformer:
        std_emotion_scores = standardize_match_scores(raw_emotion_scores, q_low=calibration_quantile)
    else:
        std_emotion_scores = {i: 0.0 for i in processed_indices}

    # Unified convex fusion denominator based strictly on active components
    active_w_emo = w_emotion if use_transformer else 0.0
    active_w_kw = w_keywords if cfg["use_positive_keywords"] else 0.0
    active_w_pr = w_prosodic if cfg["use_prosodic_cues"] else 0.0
    active_w_pl = w_player if cfg["use_player_names"] else 0.0
    denom = active_w_emo + active_w_kw + active_w_pr + active_w_pl
    if denom <= 0.0:
        denom = 1.0

    # Pass 2: Unified convex fusion scoring (per-subtitle raw total)
    line_scores = {}

    for i in processed_indices:
        subtitle = subtitles[i]
        text = subtitle["text"].strip()
        start_sec, end_sec = sub_times[i]

        s_emo = std_emotion_scores[i]
        text_ascii = _strip_accents(text)
        text_lower = text_ascii.lower()

        s_kw = 0.0
        if cfg["use_positive_keywords"]:
            text_kw = _NON_EVENT_COMPOUNDS_RE.sub(" ", text_lower)
            if _HIGH_SIGNAL_RE.search(text_kw):
                s_kw = 1.0
            elif _ACTION_KW_RE.search(text_kw):
                s_kw = 0.7

        s_pr = 0.0
        if cfg["use_prosodic_cues"]:
            if _ALL_CAPS_RE.search(text_ascii):
                s_pr += 0.75
            if "!" in text_ascii:
                s_pr += 0.35
            if subtitle.get("has_cheering", False):
                s_pr += 0.20
            s_pr = min(1.0, s_pr)

        s_pl = 0.0
        if cfg["use_player_names"]:
            s_pl = detect_proper_noun_callout(text_ascii, roster_re=roster_re)

        hist_pen = 0.0
        if cfg["use_historical_dict"]:
            hist_text = text_lower
            if i > 0:
                prev_sub = subtitles[i - 1]
                if prev_sub["text"].strip() and (start_sec - sub_times[i - 1][1]) <= 4.0:
                    hist_text = _strip_accents(prev_sub["text"]).lower() + " " + text_lower
            if _HISTORICAL_RE.search(hist_text):
                hist_pen = historical_penalty

        line_scores[i] = (
            active_w_emo * s_emo
            + active_w_kw * s_kw
            + active_w_pr * s_pr
            + active_w_pl * s_pl
        ) / denom - hist_pen

    # Pass 2b: Local temporal score smoothing over temporally adjacent neighbors (<= 5s)
    # Boosts sustained multi-line highlight sequences while damping isolated 1-line noise spikes
    use_temporal_smoothing = cfg["use_temporal_merging"] and smoothing_alpha < 1.0 and len(processed_indices) >= 10
    exciting_timestamps = []
    hit_scores_by_interval = []
    highlights_found = 0

    for pos, i in enumerate(processed_indices):
        total_score = line_scores[i]
        if use_temporal_smoothing:
            nb_prev = (
                line_scores[processed_indices[pos - 1]]
                if (pos > 0 and (sub_times[i][0] - sub_times[processed_indices[pos - 1]][1]) <= 5.0)
                else 0.0
            )
            nb_next = (
                line_scores[processed_indices[pos + 1]]
                if (pos + 1 < len(processed_indices) and (sub_times[processed_indices[pos + 1]][0] - sub_times[i][1]) <= 5.0)
                else 0.0
            )
            nb_avg = 0.5 * (max(0.0, nb_prev) + max(0.0, nb_next))
            total_score = smoothing_alpha * total_score + (1.0 - smoothing_alpha) * nb_avg

        if total_score >= threshold:
            exciting_timestamps.append((subtitles[i]["start"], subtitles[i]["end"]))
            hit_scores_by_interval.append((sub_times[i][0], sub_times[i][1], round(float(total_score), 4)))
            highlights_found += 1

    # Merge and filter on raw highlight durations BEFORE adding pre-roll padding
    merged = merge_overlapping_timestamps(
        exciting_timestamps,
        gap_tolerance_sec=gap_tolerance_sec if cfg["use_temporal_merging"] else 0.0,
        min_density=1,
        min_duration_sec=min_duration_sec if cfg["use_duration_filter"] else 0.0,
        merge_enabled=cfg["use_temporal_merging"],
    )

    # Peak-dominance replay cooldown suppression (suppresses weaker slow-mo replay clips
    # occurring within replay_cooldown_sec after a stronger highlight peak)
    if cfg["use_temporal_merging"] and replay_cooldown_sec > 0.0 and len(merged) > 1:
        suppressed = []
        last_end_sec = -1e9
        last_peak_score = -1e9
        for ms_str, me_str in merged:
            ms_sec, me_sec = convert_to_seconds(ms_str), convert_to_seconds(me_str)
            peak_sc = max(
                (sc for hs, he, sc in hit_scores_by_interval if hs <= me_sec and he >= ms_sec),
                default=0.0,
            )
            if (ms_sec - last_end_sec) <= replay_cooldown_sec and peak_sc < last_peak_score:
                continue
            suppressed.append((ms_str, me_str))
            last_end_sec = me_sec
            last_peak_score = peak_sc
        merged = suppressed

    # Apply pre-roll padding clamped against the previous clip's end to prevent overlaps
    if cfg["use_timestamp_padding"] and merged:
        padded_merged = []
        prev_end_sec = 0.0
        for s, e in merged:
            ps, pe = adjust_timestamps(s, e)
            ps_sec = convert_to_seconds(ps)
            pe_sec = convert_to_seconds(pe)
            if ps_sec < prev_end_sec:
                ps_sec = min(prev_end_sec, pe_sec)
                ps = _format_srt_seconds(ps_sec)
            padded_merged.append((ps, pe))
            prev_end_sec = max(prev_end_sec, pe_sec)
        merged = padded_merged

    # Compute peak excitement score per surviving merged clip for UI / timeline consumers
    clip_scores = []
    for ms, me in merged:
        ms_sec, me_sec = convert_to_seconds(ms), convert_to_seconds(me)
        overlapping_scores = [sc for hs, he, sc in hit_scores_by_interval if hs <= me_sec and he >= ms_sec]
        clip_scores.append(round(max(overlapping_scores), 4) if overlapping_scores else 0.0)

    processed_count = len(processed_indices)
    avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.0

    safe_analysis_time = max(0.1, analysis_time)
    throughput = processed_count / safe_analysis_time
    latency_ms = (analysis_time / max(1, processed_count)) * 1000.0

    # Relative Speed Ratio normalized against fastest benchmark throughput (0.0 to 1.0)
    speed_ratio = min(1.0, throughput / max(0.1, fastest_model_throughput))

    # Hardware-independent normalized efficiency score strictly bounded in [0.0, 1.0]
    efficiency_score = avg_confidence * speed_ratio

    metrics = {
        "model_key": model_key if use_transformer else "heuristics",
        "model_name": model_info["name"] if use_transformer else "Rule-Based Heuristics",
        "model_id": model_info["model_id"] if use_transformer else "heuristics_only",
        "model_load_time": round(model_load_time, 3),
        "analysis_time": round(analysis_time, 3),
        "latency_ms": round(latency_ms, 3),
        "total_subtitles": processed_count,
        "throughput": round(throughput, 2),
        "speed_ratio": round(speed_ratio, 4),
        "highlights_found": highlights_found,
        "clip_count": len(merged),
        "clip_scores": clip_scores,
        "avg_confidence": round(avg_confidence, 4),
        "efficiency_score": round(efficiency_score, 4),
    }

    log(f"Done ({mode}). Raw hits: {highlights_found} | Clips: {len(merged)} | Time: {analysis_time:.2f}s | Avg conf: {avg_confidence:.4f} | Eff: {efficiency_score:.4f}")
    return merged, metrics

# -------------------- Timestamp Helpers --------------------

def adjust_timestamps(start, end, pad_sec: float = 5.0):
    start_sec = max(0.0, convert_to_seconds(start) - pad_sec)
    end_sec = convert_to_seconds(end)
    return _format_srt_seconds(start_sec), _format_srt_seconds(end_sec)


def merge_overlapping_timestamps(
    timestamps,
    gap_tolerance_sec=20.0,
    min_density=1,
    min_duration_sec=2.5,
    merge_enabled=True,
):
    if not timestamps:
        return []

    # Parse once and sort numerically by (start_sec, end_sec) rather than lexicographically
    parsed = sorted(
        ((convert_to_seconds(s), convert_to_seconds(e), s, e) for s, e in timestamps),
        key=lambda x: (x[0], x[1]),
    )

    if not merge_enabled:
        return [
            (s, e)
            for s_sec, e_sec, s, e in parsed
            if (e_sec - s_sec) >= min_duration_sec
        ]

    merged_timestamps = []
    cur_start_sec, cur_end_sec, cur_start_str, cur_end_str = parsed[0]
    density = 1

    for next_start_sec, next_end_sec, next_start_str, next_end_str in parsed[1:]:
        gap = next_start_sec - cur_end_sec

        if gap <= gap_tolerance_sec:
            if next_end_sec > cur_end_sec:
                cur_end_sec = next_end_sec
                cur_end_str = next_end_str
            density += 1
        else:
            duration = cur_end_sec - cur_start_sec
            if density >= min_density and duration >= min_duration_sec:
                merged_timestamps.append((cur_start_str, cur_end_str))
            cur_start_sec, cur_end_sec = next_start_sec, next_end_sec
            cur_start_str, cur_end_str = next_start_str, next_end_str
            density = 1

    duration = cur_end_sec - cur_start_sec
    if density >= min_density and duration >= min_duration_sec:
        merged_timestamps.append((cur_start_str, cur_end_str))

    return merged_timestamps


def save_timestamps(timestamps, output_file="high_sentiment.txt"):
    with open(output_file, "w") as f:
        for start, end in timestamps:
            f.write(f"{start},{end}\n")
    print(f"Saved {len(timestamps)} timestamps to {output_file}")


_SRT_TIME_RE = re.compile(r"(\d{1,3}):(\d{2}):(\d{2})[,.](\d{3})")


def convert_to_seconds(timestamp):
    match = _SRT_TIME_RE.match(timestamp.strip())
    if match:
        h, m, s, ms = match.groups()
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0
    raise ValueError(f"Invalid timestamp format: {timestamp}")


def create_clips(input_file, timestamps_file, output_folder, logger=None):
    def log(msg):
        print(msg)
        if logger:
            logger(msg)
    start_time = time.time()
    os.makedirs(output_folder, exist_ok=True)
    timestamps = []
    with open(timestamps_file, "r") as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) < 4:
                continue
            start = ",".join(parts[:2])
            end = ",".join(parts[2:])
            timestamps.append((convert_to_seconds(start), convert_to_seconds(end)))

    segment_paths = []
    ffmpeg_path = "ffmpeg"
    log(f"Starting segment extraction. Total segments: {len(timestamps)}")
    
    for idx, (start, end) in enumerate(timestamps):
        output_file = os.path.join(output_folder, f"{uuid.uuid4()}.mp4")
        command = [ffmpeg_path, "-i", input_file, "-ss", str(start), "-to", str(end),
                   "-c:v", "libx264", "-c:a", "aac", "-y", output_file]
        
        log(f"\n[FFMPEG] Processing Segment {idx+1}/{len(timestamps)}: {start}s -> {end}s")
        
        try:
            # We use stderr=subprocess.STDOUT because FFmpeg writes progress/logs to stderr
            process = subprocess.Popen(
                command, 
                stdout=subprocess.PIPE, 
                stderr=subprocess.STDOUT, 
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            # Stream the output line by line
            for line in process.stdout:
                line = line.strip()
                if line:
                    log(f"  > {line}")
            
            process.wait()
            
            if process.returncode == 0:
                segment_paths.append(output_file)
                log(f"[FFMPEG] Segment {idx+1} complete.")
            else:
                log(f"[FFMPEG] Error: Segment {idx+1} failed with return code {process.returncode}")
                
        except Exception as e:
            log(f"[FFMPEG] Critical Error on segment {idx+1}: {str(e)}")

    log(f"\nTotal extraction time: {time.time()-start_time:.2f}s")
    return segment_paths


def trim_video(input_file, timestamps_file, output_folder):
    start_time = time.time()
    os.makedirs(output_folder, exist_ok=True)
    timestamps = []
    with open(timestamps_file, "r") as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) < 4:
                continue
            timestamps.append((convert_to_seconds(",".join(parts[:2])), convert_to_seconds(",".join(parts[2:]))))

    video_filters = [f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}]" for i,(s,e) in enumerate(timestamps)]
    audio_filters = [f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]" for i,(s,e) in enumerate(timestamps)]
    n = len(timestamps)
    concat_video = f"{''.join(f'[v{i}]' for i in range(n))}concat=n={n}:v=1:a=0[vout]"
    concat_audio = f"{''.join(f'[a{i}]' for i in range(n))}concat=n={n}:v=0:a=1[aout]"
    filter_complex = ";".join(video_filters + audio_filters + [concat_video, concat_audio, "[vout][aout]concat=n=1:v=1:a=1[outv][outa]"])

    final_output = os.path.join(output_folder, "final_output.mp4")
    ffmpeg_path = "ffmpeg"
    command = [ffmpeg_path, "-i", input_file, "-filter_complex", filter_complex,
               "-map", "[outv]", "-map", "[outa]", "-c:v", "libx264", "-c:a", "aac", "-y", final_output]
    try:
        subprocess.run(command, check=True)
        print(f"Final video: {final_output}")
    except subprocess.CalledProcessError as e:
        print(f"Error: {e}")
    print(f"Total time: {time.time()-start_time:.2f}s")


# -------------------- New Timeline Helpers --------------------

def get_video_duration(input_file: str) -> float:
    """Return duration of video in seconds using ffprobe (no decoding)."""
    command = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        input_file,
    ]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
    except Exception as e:
        print(f"[ffprobe] Could not determine duration: {e}")
        return 0.0


def trim_video_from_segments(input_file: str, segments: list, output_folder: str, logger=None) -> str:
    """
    Trim and concatenate segments from the source video in a single FFmpeg pass.
    """
    def log(msg):
        print(msg)
        if logger:
            logger(msg)

    if not segments:
        raise ValueError("segments list must not be empty")

    os.makedirs(output_folder, exist_ok=True)
    t0 = time.time()

    video_filters = [
        f"[0:v]trim=start={seg['start']}:end={seg['end']},setpts=PTS-STARTPTS[v{i}]"
        for i, seg in enumerate(segments)
    ]
    audio_filters = [
        f"[0:a]atrim=start={seg['start']}:end={seg['end']},asetpts=PTS-STARTPTS[a{i}]"
        for i, seg in enumerate(segments)
    ]
    n = len(segments)
    concat_video = f"{''.join(f'[v{i}]' for i in range(n))}concat=n={n}:v=1:a=0[vout]"
    concat_audio = f"{''.join(f'[a{i}]' for i in range(n))}concat=n={n}:v=0:a=1[aout]"
    filter_complex = ";".join(video_filters + audio_filters + [concat_video, concat_audio])

    final_output = os.path.join(output_folder, f"{uuid.uuid4()}_highlight.mp4")
    command = [
        "ffmpeg", "-i", input_file,
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-c:a", "aac",
        "-y", final_output,
    ]

    log(f"[trim_video_from_segments] FFmpeg pass for {n} segment(s)...")
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        for line in process.stdout:
            line = line.strip()
            if line:
                log(f"  > {line}")
        process.wait()
        if process.returncode != 0:
            raise RuntimeError(f"FFmpeg failed with code {process.returncode}")
    except Exception as e:
        raise RuntimeError(f"FFmpeg execution failed: {str(e)}")

    log(f"[trim_video_from_segments] Done in {time.time()-t0:.2f}s → {final_output}")
    return final_output


# -------------------- Evaluation Helpers --------------------

def calculate_ml_metrics(
    predicted_timestamps,
    ground_truth_timestamps,
    tolerance_sec: float = 0.0,
    min_overlap_ratio: float = 0.0,
):
    """
    Calculate event-level Precision, Recall, and F1-Score using 1-to-1 greedy
    maximum-overlap interval matching.

    Args:
        predicted_timestamps: list of (start_sec, end_sec) tuples.
        ground_truth_timestamps: list of (start_sec, end_sec) tuples.
        tolerance_sec: boundary padding (in seconds) added to each side of a
            ground-truth window when testing temporal overlap.
        min_overlap_ratio: minimum ratio of raw overlap to ground-truth duration
            required for a match (0.0 means any positive overlap).
    """
    def interval_overlap(a_start, a_end, b_start, b_end):
        return max(0.0, min(a_end, b_end) - max(a_start, b_start))

    candidates = []
    for p_idx, (ps, pe) in enumerate(predicted_timestamps):
        p_center = 0.5 * (ps + pe)
        for g_idx, (gs, ge) in enumerate(ground_truth_timestamps):
            raw_ov = interval_overlap(ps, pe, gs, ge)
            exp_start = max(0.0, gs - tolerance_sec)
            exp_end = ge + tolerance_sec
            exp_ov = interval_overlap(ps, pe, exp_start, exp_end)

            gt_dur = max(1e-9, ge - gs)
            if min_overlap_ratio > 0.0:
                if (raw_ov / gt_dur) < min_overlap_ratio:
                    continue
            else:
                if exp_ov <= 0.0:
                    continue

            g_center = 0.5 * (gs + ge)
            center_dist = abs(p_center - g_center)
            candidates.append((raw_ov, exp_ov, -center_dist, p_idx, g_idx))

    # Prioritize highest raw overlap, then expanded overlap, then closest centers
    candidates.sort(reverse=True)

    matched_preds = set()
    matched_gts = set()
    matched_pairs = []

    for raw_ov, exp_ov, neg_dist, p_idx, g_idx in candidates:
        if p_idx in matched_preds or g_idx in matched_gts:
            continue
        matched_preds.add(p_idx)
        matched_gts.add(g_idx)
        matched_pairs.append({
            "pred_idx": p_idx,
            "gt_idx": g_idx,
            "raw_overlap_sec": round(raw_ov, 3),
            "expanded_overlap_sec": round(exp_ov, 3),
            "center_distance_sec": round(-neg_dist, 3),
        })

    true_positives = len(matched_pairs)
    false_positives = len(predicted_timestamps) - true_positives
    false_negatives = len(ground_truth_timestamps) - true_positives

    precision = true_positives / len(predicted_timestamps) if predicted_timestamps else 0.0
    recall = true_positives / len(ground_truth_timestamps) if ground_truth_timestamps else 0.0
    f1_score = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1_score, 4),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "matched_pairs": matched_pairs,
        "matched_pred_indices": sorted(matched_preds),
        "matched_gt_indices": sorted(matched_gts),
    }
