"""The input gate (ADR-047): before a delivery is served, every check runs and one report says
what was found. `Gate(Settings.from_file(), Delivery.from_datasets(...)).run()` is the one way in."""

from views_crafdapi.gate.delivery import Delivery
from views_crafdapi.gate.gate import Gate
from views_crafdapi.gate.report import Finding, Report
from views_crafdapi.gate.settings import Settings, SettingsError

__all__ = ["Delivery", "Finding", "Gate", "Report", "Settings", "SettingsError"]
