"""Named thresholds used by context interpretation and adaptation rules."""
from pathlib import Path

EXIT_SATURATION_ENTER = 0.80
EXIT_SATURATION_LEAVE = 0.60
BATTERY_ECO_ENTER = 15
BATTERY_ECO_LEAVE = 20
SMOKE_TEMPERATURE_C = 60
POSITION_CONFIDENCE_MIN = 0.5
RSSI_HIGH_DBM = -70
RSSI_MEDIUM_DBM = -85
POSITION_SOURCE_MAX_AGE_SECONDS = 30

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_ROOT = PROJECT_ROOT / "frontend"
SCENARIOS_ROOT = PROJECT_ROOT / "data" / "scenarios"
