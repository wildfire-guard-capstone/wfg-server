from pathlib import Path
from typing import Any

from app.predict.base import PredictionRequest, PredictionResult, Predictor
from app.predict.file import FilePredictor

PREDICTORS = {
    "file": FilePredictor,
    "elmfire": None,
}


def get_predictor(name: str, **options: Any) -> Predictor:
    if name not in PREDICTORS:
        raise ValueError(f"모르는 예측: {name} (가능: {', '.join(PREDICTORS)})")
    if name == "file":
        options["path"] = Path(options["path"])
        if options.get("weather_path"):
            options["weather_path"] = Path(options["weather_path"])
    if name == "elmfire":
        from app.predict.elmfire import ElmfirePredictor

        options["deck"] = Path(options["deck"])
        if options.get("work_dir"):
            options["work_dir"] = Path(options["work_dir"])
        return ElmfirePredictor(**options)
    return PREDICTORS[name](**options)


__all__ = ["PREDICTORS", "PredictionRequest", "PredictionResult", "Predictor", "get_predictor"]
