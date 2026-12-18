import os

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
EVAL_DATA_DIR = os.path.join(BACKEND_DIR, "data", "evaluation")
ARTIFACTS_DIR = os.path.join(EVAL_DATA_DIR, "artifacts")
CACHE_DIR = os.path.join(ARTIFACTS_DIR, "step2_cache")
CLIPS_DIR = os.path.join(ARTIFACTS_DIR, "step3_clips")

MODELS = ["bert", "albert", "roberta"]

MODEL_DISPLAY_NAMES = {
    "bert": "BERT",
    "albert": "ALBERT",
    "roberta": "RoBERTa",
}

MATCH_MANIFEST = [
    {
        "match_id": "match_01_france_argentina",
        "paper_match_id": "Match 1",
        "title": "FIFA World Cup 2022 Final (Argentina vs France)",
        "annotation_xlsx": os.path.join(
            PROJECT_ROOT, "Annotation_Match1_2022_WC_Final_ARG_v_FRA (1).xlsx"
        ),
        "full_match_srt": os.path.join(
            EVAL_DATA_DIR, "match_01_france_argentina", "full_match.srt"
        ),
        "raw_footage_length": "2h 37' 00\"",
    },
    {
        "match_id": "match_02_argentina_netherlands",
        "paper_match_id": "Match 2",
        "title": "FIFA World Cup 2022 Quarter-Final (Argentina vs Netherlands)",
        "annotation_xlsx": os.path.join(
            PROJECT_ROOT, "Annotation_Match2_2022_WC_QF_NED_v_ARG (1).xlsx"
        ),
        "full_match_srt": os.path.join(
            EVAL_DATA_DIR, "match_02_argentina_netherlands", "full_match.srt"
        ),
        "raw_footage_length": "2h 37' 40\"",
    },
    {
        "match_id": "match_03_france_croatia",
        "paper_match_id": "Match 3",
        "title": "FIFA World Cup 2018 Final (France vs Croatia)",
        "annotation_xlsx": os.path.join(
            PROJECT_ROOT, "Annotation_Match3_2018_WC_Final_FRA_v_CRO.xlsx"
        ),
        "full_match_srt": os.path.join(
            EVAL_DATA_DIR, "match_03_france_croatia", "full_match.srt"
        ),
        "raw_footage_length": "1h 41' 55\"",
    },
]

ABLATION_CONFIGS = [
    (
        "full_highlighter",
        "Full Highlighter",
        {
            "use_positive_keywords": True,
            "use_prosodic_cues": True,
            "use_player_names": True,
            "use_historical_dict": True,
            "use_timestamp_padding": True,
            "use_temporal_merging": True,
            "use_duration_filter": True,
        },
    ),
    (
        "without_player_names",
        "Without player-name heuristics",
        {
            "use_positive_keywords": True,
            "use_prosodic_cues": True,
            "use_player_names": False,
            "use_historical_dict": True,
            "use_timestamp_padding": True,
            "use_temporal_merging": True,
            "use_duration_filter": True,
        },
    ),
    (
        "without_historical_dict",
        "Without historical dictionary",
        {
            "use_positive_keywords": True,
            "use_prosodic_cues": True,
            "use_player_names": True,
            "use_historical_dict": False,
            "use_timestamp_padding": True,
            "use_temporal_merging": True,
            "use_duration_filter": True,
        },
    ),
    (
        "without_prosodic_cues",
        "Without prosodic cues",
        {
            "use_positive_keywords": True,
            "use_prosodic_cues": False,
            "use_player_names": True,
            "use_historical_dict": True,
            "use_timestamp_padding": True,
            "use_temporal_merging": True,
            "use_duration_filter": True,
        },
    ),
    (
        "without_duration_filter",
        "Without duration filter",
        {
            "use_positive_keywords": True,
            "use_prosodic_cues": True,
            "use_player_names": True,
            "use_historical_dict": True,
            "use_timestamp_padding": True,
            "use_temporal_merging": True,
            "use_duration_filter": False,
        },
    ),
    (
        "without_temporal_merging",
        "Without temporal merging",
        {
            "use_positive_keywords": True,
            "use_prosodic_cues": True,
            "use_player_names": True,
            "use_historical_dict": True,
            "use_timestamp_padding": True,
            "use_temporal_merging": False,
            "use_duration_filter": True,
        },
    ),
    (
        "without_all_heuristics",
        "Without all hybrid heuristics",
        {
            "use_positive_keywords": False,
            "use_prosodic_cues": False,
            "use_player_names": False,
            "use_historical_dict": False,
            "use_timestamp_padding": False,
            "use_temporal_merging": False,
            "use_duration_filter": False,
        },
    ),
]

DEFAULT_TOLERANCE_SWEEP = [0.0, 5.0, 10.0, 15.0, 30.0]


def format_seconds_hms(seconds: float) -> str:
    total = int(round(seconds))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def format_seconds_srt(seconds: float) -> str:
    ms_total = int(round(seconds * 1000))
    h = ms_total // 3600000
    m = (ms_total % 3600000) // 60000
    s = (ms_total % 60000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
