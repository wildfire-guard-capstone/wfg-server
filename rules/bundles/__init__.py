from typing import Any

from rules.bundles.agencies import agencies_bundle
from rules.bundles.alerts import alerts_bundle
from rules.bundles.area import area_bundle
from rules.bundles.commander import commander_bundle
from rules.bundles.houses import houses_bundle
from rules.bundles.mobilization import mobilization_bundle
from rules.bundles.protected import protected_bundle
from rules.bundles.resources import resources_bundle
from rules.bundles.roads import roads_bundle
from rules.bundles.shelters import shelters_bundle
from rules.bundles.spread import spread_bundle
from rules.bundles.stage import stage_bundle
from rules.bundles.timing import time_bundle
from rules.bundles.villages import villages_bundle
from rules.bundles.vulnerable import vulnerable_bundle
from rules.bundles.weather import weather_bundle
from rules.context import Context


def build_bundles(ctx: Context) -> dict[str, Any]:
    return {
        "time": time_bundle(ctx),
        "area": area_bundle(ctx),
        "stage": stage_bundle(ctx),
        "commander": commander_bundle(ctx),
        "villages": villages_bundle(ctx),
        "vulnerable": vulnerable_bundle(ctx),
        "protected": protected_bundle(ctx),
        "houses": houses_bundle(ctx),
        "shelters": shelters_bundle(ctx),
        "roads": roads_bundle(ctx),
        "alerts": alerts_bundle(ctx),
        "mobilization": mobilization_bundle(ctx),
        "resources": resources_bundle(ctx),
        "weather": weather_bundle(ctx),
        "spread": spread_bundle(ctx),
        "agencies": agencies_bundle(ctx),
    }
