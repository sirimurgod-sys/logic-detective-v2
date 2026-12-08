"""Signal identity used by CircuitCheck's combinational circuit model."""

from dataclasses import dataclass
import re

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True, slots=True, order=True)
class Signal:
    """A named circuit net.

    Names are case-sensitive. The initial BENCH subset supports simple
    identifiers beginning with a letter or underscore.
    """

    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _IDENTIFIER_RE.fullmatch(self.name):
            raise ValueError(
                f"Invalid signal identifier {self.name!r}; expected "
                "a letter or underscore followed by letters, digits or underscores."
            )

    def __str__(self) -> str:
        return self.name
