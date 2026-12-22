from typing import Literal

from pydantic import BaseModel, Field, model_validator

Kind = Literal["hline", "ray", "vline", "trend"]
POINTS: dict[str, int] = {"hline": 1, "ray": 1, "vline": 1, "trend": 2}  # anchor points each kind needs
COLOR = r"^#[0-9a-fA-F]{6}$"


class DrawPoint(BaseModel):
    time: int = Field(ge=0)  # UTC epoch seconds
    price: float = Field(gt=0)


class DrawingIn(BaseModel):
    symbol: str
    timeframe: Literal["1h", "1d", "1w"]
    kind: Kind
    points: list[DrawPoint]
    color: str = Field("#38bdf8", pattern=COLOR)

    @model_validator(mode="after")
    def _point_count(self) -> "DrawingIn":
        if len(self.points) != POINTS[self.kind]:
            raise ValueError(f"{self.kind} needs {POINTS[self.kind]} point(s)")
        return self


class DrawingUpdate(BaseModel):
    points: list[DrawPoint] | None = None
    color: str | None = Field(None, pattern=COLOR)
