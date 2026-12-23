from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.yaml"
DEFAULT_STATE = ROOT / "state" / "seen.json"


def load(path: Path | str = DEFAULT_CONFIG) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    alerts = cfg.get("alerts") or {}
    if not isinstance(alerts, dict):
        raise ValueError("alerts must be a mapping")
    mode = alerts.setdefault("mode", "normal")
    if mode not in ("normal", "quiet"):
        raise ValueError("alerts.mode must be 'normal' or 'quiet'")
    cfg["alerts"] = alerts
    return cfg
