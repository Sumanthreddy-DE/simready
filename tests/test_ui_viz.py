from simready.ui.viz import build_face_overlay_payload, face_score_color, ml_heatmap_color


def test_face_score_color_thresholds():
    assert face_score_color(0.8) == "#ef4444"
    assert face_score_color(0.5) == "#f59e0b"
    assert face_score_color(0.1) == "#22c55e"


def test_ml_heatmap_color_thresholds():
    assert ml_heatmap_color(0.8) == "#fb923c"
    assert ml_heatmap_color(0.5) == "#60a5fa"
    assert ml_heatmap_color(0.1) == "#1d4ed8"


def test_build_face_overlay_payload():
    report = {
        "combined_per_face_scores": {1: 0.2, 2: 0.9},
        "ml": {"per_face_scores": {1: 0.3, 2: 0.8}},
    }
    payload = build_face_overlay_payload(report)
    assert len(payload) == 2
    assert payload[1]["combined_color"] == "#ef4444"


def test_face_score_color_flagged_face_is_never_green():
    # Same rule as the copilot PNG: a face a rule check flagged is not "clean".
    assert face_score_color(0.32, rule=0.333) == "#f59e0b"
    assert face_score_color(0.32) == "#22c55e"
    assert face_score_color(0.9, rule=0.3) == "#ef4444"


def test_build_face_overlay_payload_uses_rule_scores():
    report = {
        "per_face_scores": {6: 0.333},
        "combined_per_face_scores": {0: 0.18, 6: 0.32},
        "ml": {"per_face_scores": {0: 0.3, 6: 0.3}},
    }
    payload = {entry["face_index"]: entry for entry in build_face_overlay_payload(report)}
    assert payload[0]["combined_color"] == "#22c55e"
    assert payload[6]["combined_color"] == "#f59e0b"
    assert payload[6]["rule_score"] == 0.333
