from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette


@dataclass
class TargetResult:
    name: str
    applied: bool
    message: str
    warnings: list[str] = field(default_factory=list)


class Target(ABC):
    name: str

    @abstractmethod
    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        raise NotImplementedError
