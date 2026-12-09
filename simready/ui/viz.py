"""Visualization helpers for the future Streamlit UI."""

from __future__ import annotations

from typing import Any


def face_score_color(score: float, rule: float = 0.0) -> str:
    """Colour for a face's combined score; a face a rule check flagged is never green.

    Matches ``simready.copilot.png_render.color_for_face``: the fused score can
    sit under the 0.4 amber cut for a face with a Minor finding, and green
    means clean.
    """
    if score >= 0.75:
        return "#ef4444"
    if score >= 0.4 or rule > 0.0:
        return "#f59e0b"
    return "#22c55e"


def ml_heatmap_color(score: float) -> str:
    if score >= 0.75:
        return "#fb923c"
    if score >= 0.4:
        return "#60a5fa"
    return "#1d4ed8"


def _lookup(scores: dict[Any, float], face_index: Any) -> float:
    return float(scores.get(face_index, scores.get(str(face_index), 0.0)))


def build_face_overlay_payload(report: dict[str, Any]) -> list[dict[str, Any]]:
    combined = report.get("combined_per_face_scores", {})
    rule_scores = report.get("per_face_scores", {}) or {}
    ml_scores = report.get("ml", {}).get("per_face_scores", {}) if isinstance(report.get("ml"), dict) else {}
    payload: list[dict[str, Any]] = []
    for face_index, score in combined.items():
        ml_score = _lookup(ml_scores, face_index)
        rule_score = _lookup(rule_scores, face_index)
        payload.append(
            {
                "face_index": int(face_index),
                "combined_score": float(score),
                "combined_color": face_score_color(float(score), rule_score),
                "rule_score": rule_score,
                "ml_score": ml_score,
                "ml_color": ml_heatmap_color(ml_score),
            }
        )
    return payload
