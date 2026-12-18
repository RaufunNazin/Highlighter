# Annotation-Based Evaluation & Ablation Report

## Dataset & Ground-Truth Summary
- **Total Matches:** 3
- **Total Annotated Events:** 37
- **Total Annotated Duration:** 347s
- **Primary Temporal Matching Rule:** 1-to-1 greedy maximum-overlap matching with ±15s boundary tolerance (Micro-averaged across all 37 events)
- **Efficiency Score Formula:** `utils.py` normalized `[0.0, 1.0]` (`Decision Confidence × min(1.0, Throughput / Fastest Throughput)` where fastest throughput = `79.38` subtitles/s)

## Table 2: Ground-Truth Event Annotation Table

| Match ID | Event ID | Event Category | Start Time | End Time |
| :--- | :--- | :--- | :---: | :---: |
| Match 1 | E01 | Foul leading to penalty | 00:22:25 | 00:22:35 |
| Match 1 | E02 | Penalty kick + Goal | 00:23:54 | 00:24:04 |
| Match 1 | E03 | Goal | 00:36:52 | 00:37:02 |
| Match 1 | E04 | Foul leading to penalty | 01:28:08 | 01:28:18 |
| Match 1 | E05 | Penalty kick + Goal | 01:29:18 | 01:29:28 |
| Match 1 | E06 | Goal | 01:30:52 | 01:31:02 |
| Match 1 | E07 | Goal | 02:09:46 | 02:09:56 |
| Match 1 | E08 | Foul leading to penalty | 02:17:41 | 02:17:51 |
| Match 1 | E09 | Penalty kick + Goal | 02:18:53 | 02:19:03 |
| Match 1 | E10 | Goalkeeper save | 02:24:34 | 02:24:40 |
| Match 1 | E11 | Penalty kick | 02:28:05 | 02:28:15 |
| Match 1 | E12 | Goalkeeper save | 02:28:45 | 02:28:55 |
| Match 1 | E13 | Penalty kick + Goal | 02:33:01 | 02:33:06 |
| Match 1 | E14 | End of match | 02:33:40 | 02:33:50 |
| Match 2 | E01 | Goal | 00:36:32 | 00:36:37 |
| Match 2 | E02 | Foul leading to penalty | 01:21:06 | 01:21:16 |
| Match 2 | E03 | Penalty kick + Goal | 01:23:02 | 01:23:12 |
| Match 2 | E04 | Yellow card | 01:25:29 | 01:25:39 |
| Match 2 | E05 | Goal | 01:32:40 | 01:32:50 |
| Match 2 | E06 | Goal | 01:38:24 | 01:38:34 |
| Match 2 | E07 | Yellow card | 01:50:55 | 01:51:05 |
| Match 2 | E08 | Goalkeeper save | 02:27:35 | 02:27:45 |
| Match 2 | E09 | Penalty kick | 02:28:33 | 02:28:38 |
| Match 2 | E10 | Goalkeeper save | 02:29:15 | 02:29:25 |
| Match 2 | E11 | Penalty kick + Goal | 02:35:12 | 02:35:22 |
| Match 2 | E12 | End of match | 02:35:25 | 02:35:35 |
| Match 3 | E01 | Own goal | 00:17:56 | 00:18:06 |
| Match 3 | E08 | Yellow card | 00:26:48 | 00:26:58 |
| Match 3 | E02 | Goal | 00:27:53 | 00:28:03 |
| Match 3 | E03 | Foul leading to penalty | 00:33:40 | 00:33:46 |
| Match 3 | E04 | Penalty kick + Goal | 00:37:55 | 00:38:05 |
| Match 3 | E09 | Yellow card | 00:40:05 | 00:40:15 |
| Match 3 | E05 | Goal | 01:02:43 | 01:02:53 |
| Match 3 | E06 | Goal | 01:08:45 | 01:08:55 |
| Match 3 | E07 | Goalkeeper clash / open goal | 01:12:18 | 01:12:28 |
| Match 3 | E10 | Yellow card | 01:35:44 | 01:35:54 |
| Match 3 | E11 | End of match | 01:39:13 | 01:39:23 |

## Table 3: System-Level Performance Metrics (BERT, ALBERT, RoBERTa)

| Metric | BERT | ALBERT | RoBERTa |
| :--- | :---: | :---: | :---: |
| Model Checkpoint | `monologg/bert-base-cased-goemotions-original` | `bhadresh-savani/albert-base-v2-emotion` | `SamLowe/roberta-base-go_emotions` |
| Execution Device | `mps:0` | `mps:0` | `mps:0` |
| Inference Latency (ms) | 12.76 | 13.09 | 12.60 |
| Throughput (subtitles/s) | 78.39 | 76.39 | 79.38 |
| Total Clip Count | 22 | 13 | 29 |
| Decision Confidence | 0.947 | 0.637 | 0.815 |
| Cold Start Time (s) | 2.38 | 2.13 | 2.28 |
| Efficiency Score | 0.9347 | 0.6131 | 0.8154 |

## Table 4: Detection Accuracy Metrics (Event-Level Temporal Overlap, ±15s Tolerance)

| Model | TP | FP | FN | Precision | Recall | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| BERT | 16 | 6 | 21 | 0.7273 | 0.4324 | 0.5424 |
| ALBERT | 9 | 4 | 28 | 0.6923 | 0.2432 | 0.3600 |
| RoBERTa | 17 | 12 | 20 | 0.5862 | 0.4595 | 0.5152 |

### Table 4b: Temporal Tolerance Sensitivity Sweep (Full Highlighter, Micro-Averaged)

| Tolerance | Model | TP | FP | FN | Precision | Recall | F1-Score |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| ±0s | BERT | 14 | 8 | 23 | 0.6364 | 0.3784 | 0.4746 |
| ±0s | ALBERT | 7 | 6 | 30 | 0.5385 | 0.1892 | 0.2800 |
| ±0s | RoBERTa | 13 | 16 | 24 | 0.4483 | 0.3514 | 0.3939 |
| ±5s | BERT | 15 | 7 | 22 | 0.6818 | 0.4054 | 0.5085 |
| ±5s | ALBERT | 8 | 5 | 29 | 0.6154 | 0.2162 | 0.3200 |
| ±5s | RoBERTa | 14 | 15 | 23 | 0.4828 | 0.3784 | 0.4242 |
| ±10s | BERT | 16 | 6 | 21 | 0.7273 | 0.4324 | 0.5424 |
| ±10s | ALBERT | 9 | 4 | 28 | 0.6923 | 0.2432 | 0.3600 |
| ±10s | RoBERTa | 16 | 13 | 21 | 0.5517 | 0.4324 | 0.4848 |
| ±15s | BERT | 16 | 6 | 21 | 0.7273 | 0.4324 | 0.5424 |
| ±15s | ALBERT | 9 | 4 | 28 | 0.6923 | 0.2432 | 0.3600 |
| ±15s | RoBERTa | 17 | 12 | 20 | 0.5862 | 0.4595 | 0.5152 |
| ±30s | BERT | 16 | 6 | 21 | 0.7273 | 0.4324 | 0.5424 |
| ±30s | ALBERT | 11 | 2 | 26 | 0.8462 | 0.2973 | 0.4400 |
| ±30s | RoBERTa | 17 | 12 | 20 | 0.5862 | 0.4595 | 0.5152 |

### Table 4c: Per-Match Breakdown (Full Highlighter, ±15s Tolerance)

| Match | Model | Clips | GT Events | TP | FP | FN | Precision | Recall | F1-Score |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Match 1 | BERT | 10 | 14 | 7 | 3 | 7 | 0.7000 | 0.5000 | 0.5833 |
| Match 1 | ALBERT | 7 | 14 | 4 | 3 | 10 | 0.5714 | 0.2857 | 0.3810 |
| Match 1 | RoBERTa | 13 | 14 | 8 | 5 | 6 | 0.6154 | 0.5714 | 0.5926 |
| Match 2 | BERT | 7 | 12 | 5 | 2 | 7 | 0.7143 | 0.4167 | 0.5263 |
| Match 2 | ALBERT | 4 | 12 | 3 | 1 | 9 | 0.7500 | 0.2500 | 0.3750 |
| Match 2 | RoBERTa | 11 | 12 | 6 | 5 | 6 | 0.5455 | 0.5000 | 0.5217 |
| Match 3 | BERT | 5 | 11 | 4 | 1 | 7 | 0.8000 | 0.3636 | 0.5000 |
| Match 3 | ALBERT | 2 | 11 | 2 | 0 | 9 | 1.0000 | 0.1818 | 0.3077 |
| Match 3 | RoBERTa | 5 | 11 | 3 | 2 | 8 | 0.6000 | 0.2727 | 0.3750 |

### Table 4d: Leave-One-Match-Out Cross-Validation (LOMO-CV, ±15s Tolerance)

| Model | Held-Out TP | Held-Out FP | Held-Out FN | Precision | Recall | F1-Score | Fold Thresholds |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| BERT | 15 | 6 | 22 | 0.7143 | 0.4054 | 0.5172 | [0.44, 0.44, 0.46] |
| ALBERT | 13 | 15 | 24 | 0.4643 | 0.3514 | 0.4000 | [0.38, 0.40, 0.38] |
| RoBERTa | 17 | 16 | 20 | 0.5152 | 0.4595 | 0.4857 | [0.42, 0.43, 0.43] |

## Table 5: Ablation Study (BERT, ±15s Tolerance)

| Configuration | Clips | TP | FP | FN | Precision | Recall | F1-score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Full Highlighter | 22 | 16 | 6 | 21 | 0.7273 | 0.4324 | 0.5424 |
| Without player-name heuristics | 25 | 15 | 10 | 22 | 0.6000 | 0.4054 | 0.4839 |
| Without historical dictionary | 27 | 16 | 11 | 21 | 0.5926 | 0.4324 | 0.5000 |
| Without prosodic cues | 60 | 12 | 48 | 25 | 0.2000 | 0.3243 | 0.2474 |
| Without duration filter | 26 | 17 | 9 | 20 | 0.6538 | 0.4595 | 0.5397 |
| Without temporal merging | 65 | 20 | 45 | 17 | 0.3077 | 0.5405 | 0.3922 |
| Without all hybrid heuristics | 704 | 26 | 678 | 11 | 0.0369 | 0.7027 | 0.0702 |

### Table 5b: Ablation Comparison Across All 3 Models (±15s Tolerance)

| Model | Configuration | Clips | TP | FP | FN | Precision | Recall | F1-score |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BERT | Full Highlighter | 22 | 16 | 6 | 21 | 0.7273 | 0.4324 | 0.5424 |
| BERT | Without player-name heuristics | 25 | 15 | 10 | 22 | 0.6000 | 0.4054 | 0.4839 |
| BERT | Without historical dictionary | 27 | 16 | 11 | 21 | 0.5926 | 0.4324 | 0.5000 |
| BERT | Without prosodic cues | 60 | 12 | 48 | 25 | 0.2000 | 0.3243 | 0.2474 |
| BERT | Without duration filter | 26 | 17 | 9 | 20 | 0.6538 | 0.4595 | 0.5397 |
| BERT | Without temporal merging | 65 | 20 | 45 | 17 | 0.3077 | 0.5405 | 0.3922 |
| BERT | Without all hybrid heuristics | 704 | 26 | 678 | 11 | 0.0369 | 0.7027 | 0.0702 |
| ALBERT | Full Highlighter | 13 | 9 | 4 | 28 | 0.6923 | 0.2432 | 0.3600 |
| ALBERT | Without player-name heuristics | 18 | 9 | 9 | 28 | 0.5000 | 0.2432 | 0.3273 |
| ALBERT | Without historical dictionary | 16 | 9 | 7 | 28 | 0.5625 | 0.2432 | 0.3396 |
| ALBERT | Without prosodic cues | 53 | 9 | 44 | 28 | 0.1698 | 0.2432 | 0.2000 |
| ALBERT | Without duration filter | 16 | 10 | 6 | 27 | 0.6250 | 0.2703 | 0.3774 |
| ALBERT | Without temporal merging | 46 | 15 | 31 | 22 | 0.3261 | 0.4054 | 0.3614 |
| ALBERT | Without all hybrid heuristics | 704 | 19 | 685 | 18 | 0.0270 | 0.5135 | 0.0513 |
| RoBERTa | Full Highlighter | 29 | 17 | 12 | 20 | 0.5862 | 0.4595 | 0.5152 |
| RoBERTa | Without player-name heuristics | 30 | 17 | 13 | 20 | 0.5667 | 0.4595 | 0.5075 |
| RoBERTa | Without historical dictionary | 32 | 17 | 15 | 20 | 0.5312 | 0.4595 | 0.4928 |
| RoBERTa | Without prosodic cues | 58 | 12 | 46 | 25 | 0.2069 | 0.3243 | 0.2526 |
| RoBERTa | Without duration filter | 34 | 17 | 17 | 20 | 0.5000 | 0.4595 | 0.4789 |
| RoBERTa | Without temporal merging | 71 | 20 | 51 | 17 | 0.2817 | 0.5405 | 0.3704 |
| RoBERTa | Without all hybrid heuristics | 704 | 19 | 685 | 18 | 0.0270 | 0.5135 | 0.0513 |

## Per-Event Audit Log (BERT Full Highlighter, ±15s Tolerance)

### Match 1: FIFA World Cup 2022 Final (Argentina vs France)

| Event | Category | Ground Truth | Status | Matched / Nearest Clip | Raw Overlap (s) | Nearest Dist (s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| E01 | Foul leading to penalty | 00:22:25-00:22:35 | MISS (FN) | nearest: 00:24:06-00:24:14 | 0.0 | 91.48 |
| E02 | Penalty kick + Goal | 00:23:54-00:24:04 | HIT (TP) | 00:24:06-00:24:14 | 0.0 | 2.48 |
| E03 | Goal | 00:36:52-00:37:02 | HIT (TP) | 00:36:54-00:37:06 | 8.24 | 0.0 |
| E04 | Foul leading to penalty | 01:28:08-01:28:18 | MISS (FN) | nearest: 01:30:49-01:31:26 | 0.0 | 151.24 |
| E05 | Penalty kick + Goal | 01:29:18-01:29:28 | MISS (FN) | nearest: 01:30:49-01:31:26 | 0.0 | 81.24 |
| E06 | Goal | 01:30:52-01:31:02 | HIT (TP) | 01:30:49-01:31:26 | 10.0 | 0.0 |
| E07 | Goal | 02:09:46-02:09:56 | HIT (TP) | 02:09:56-02:10:06 | 0.36 | 0.0 |
| E08 | Foul leading to penalty | 02:17:41-02:17:51 | MISS (FN) | nearest: 02:24:31-02:24:44 | 0.0 | 400.04 |
| E09 | Penalty kick + Goal | 02:18:53-02:19:03 | MISS (FN) | nearest: 02:24:31-02:24:44 | 0.0 | 328.04 |
| E10 | Goalkeeper save | 02:24:34-02:24:40 | HIT (TP) | 02:24:31-02:24:44 | 6.0 | 0.0 |
| E11 | Penalty kick | 02:28:05-02:28:15 | MISS (FN) | nearest: 02:28:46-02:28:57 | 0.0 | 30.96 |
| E12 | Goalkeeper save | 02:28:45-02:28:55 | HIT (TP) | 02:28:46-02:28:57 | 9.04 | 0.0 |
| E13 | Penalty kick + Goal | 02:33:01-02:33:06 | MISS (FN) | nearest: 02:33:34-02:33:53 | 0.0 | 28.2 |
| E14 | End of match | 02:33:40-02:33:50 | HIT (TP) | 02:33:34-02:33:53 | 10.0 | 0.0 |

### Match 2: FIFA World Cup 2022 Quarter-Final (Argentina vs Netherlands)

| Event | Category | Ground Truth | Status | Matched / Nearest Clip | Raw Overlap (s) | Nearest Dist (s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| E01 | Goal | 00:36:32-00:36:37 | HIT (TP) | 00:36:33-00:36:45 | 4.161 | 0.0 |
| E02 | Foul leading to penalty | 01:21:06-01:21:16 | MISS (FN) | nearest: 01:51:13-01:51:32 | 0.0 | 1796.92 |
| E03 | Penalty kick + Goal | 01:23:02-01:23:12 | MISS (FN) | nearest: 01:51:13-01:51:32 | 0.0 | 1680.92 |
| E04 | Yellow card | 01:25:29-01:25:39 | MISS (FN) | nearest: 01:51:13-01:51:32 | 0.0 | 1533.92 |
| E05 | Goal | 01:32:40-01:32:50 | MISS (FN) | nearest: 01:51:13-01:51:32 | 0.0 | 1102.92 |
| E06 | Goal | 01:38:24-01:38:34 | MISS (FN) | nearest: 01:51:13-01:51:32 | 0.0 | 758.92 |
| E07 | Yellow card | 01:50:55-01:51:05 | HIT (TP) | 01:51:13-01:51:32 | 0.0 | 7.92 |
| E08 | Goalkeeper save | 02:27:35-02:27:45 | HIT (TP) | 02:27:36-02:27:44 | 7.88 | 0.0 |
| E09 | Penalty kick | 02:28:33-02:28:38 | MISS (FN) | nearest: 02:29:24-02:29:39 | 0.0 | 45.88 |
| E10 | Goalkeeper save | 02:29:15-02:29:25 | HIT (TP) | 02:29:24-02:29:39 | 1.12 | 0.0 |
| E11 | Penalty kick + Goal | 02:35:12-02:35:22 | MISS (FN) | nearest: 02:35:25-02:35:38 | 0.0 | 3.24 |
| E12 | End of match | 02:35:25-02:35:35 | HIT (TP) | 02:35:25-02:35:38 | 9.76 | 0.0 |

### Match 3: FIFA World Cup 2018 Final (France vs Croatia)

| Event | Category | Ground Truth | Status | Matched / Nearest Clip | Raw Overlap (s) | Nearest Dist (s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| E01 | Own goal | 00:17:56-00:18:06 | HIT (TP) | 00:18:06-00:18:15 | 0.48 | 0.0 |
| E08 | Yellow card | 00:26:48-00:26:58 | MISS (FN) | nearest: 00:28:01-00:28:11 | 0.0 | 63.2 |
| E02 | Goal | 00:27:53-00:28:03 | HIT (TP) | 00:28:01-00:28:11 | 1.8 | 0.0 |
| E03 | Foul leading to penalty | 00:33:40-00:33:46 | MISS (FN) | nearest: 00:35:50-00:35:57 | 0.0 | 123.52 |
| E04 | Penalty kick + Goal | 00:37:55-00:38:05 | HIT (TP) | 00:38:02-00:38:15 | 2.76 | 0.0 |
| E09 | Yellow card | 00:40:05-00:40:15 | MISS (FN) | nearest: 00:38:02-00:38:15 | 0.0 | 110.48 |
| E05 | Goal | 01:02:43-01:02:53 | MISS (FN) | nearest: 01:08:49-01:09:19 | 0.0 | 356.44 |
| E06 | Goal | 01:08:45-01:08:55 | HIT (TP) | 01:08:49-01:09:19 | 5.56 | 0.0 |
| E07 | Goalkeeper clash / open goal | 01:12:18-01:12:28 | MISS (FN) | nearest: 01:08:49-01:09:19 | 0.0 | 178.68 |
| E10 | Yellow card | 01:35:44-01:35:54 | MISS (FN) | nearest: 01:08:49-01:09:19 | 0.0 | 1584.68 |
| E11 | End of match | 01:39:13-01:39:23 | MISS (FN) | nearest: 01:08:49-01:09:19 | 0.0 | 1793.68 |
