"""Way-level decisions backed by local review."""
import json
from pathlib import Path

RULES_FILE = Path(__file__).with_name('road_rules.json')
RULES = json.loads(RULES_FILE.read_text(encoding='utf-8'))
EXCLUDED_WAYS = {way for rule in RULES if rule['action'] == 'exclude' for way in rule['way_ids']}
