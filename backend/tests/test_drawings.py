import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.schemas.drawing import DrawingIn, DrawingUpdate

P = {"time": 1765800000, "price": 101.5}


def test_each_kind_needs_its_anchor_points():
    for kind in ("hline", "ray", "vline"):
        assert DrawingIn(symbol="DEMO", timeframe="1d", kind=kind, points=[P]).color == "#38bdf8"
    assert len(DrawingIn(symbol="DEMO", timeframe="1h", kind="trend", points=[P, P]).points) == 2
    with pytest.raises(ValidationError):
        DrawingIn(symbol="DEMO", timeframe="1d", kind="trend", points=[P])
    with pytest.raises(ValidationError):
        DrawingIn(symbol="DEMO", timeframe="1d", kind="hline", points=[P, P])


def test_rejects_bad_values():
    with pytest.raises(ValidationError):
        DrawingIn(symbol="DEMO", timeframe="5m", kind="hline", points=[P])
    with pytest.raises(ValidationError):
        DrawingIn(symbol="DEMO", timeframe="1d", kind="circle", points=[P])
    with pytest.raises(ValidationError):
        DrawingIn(symbol="DEMO", timeframe="1d", kind="hline", points=[{"time": 1, "price": -1}])
    with pytest.raises(ValidationError):
        DrawingUpdate(color="red")
