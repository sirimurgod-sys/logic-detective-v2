
"""Translate real AFTS backend events into JSON-friendly UI payloads."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from queue import Empty, Queue
from typing import Any


def event_to_dict(event: Any) -> dict[str, Any]:
    """Serialize real AdaptiveEvent instances or compatible dictionaries."""

    if isinstance(event, Mapping):
        payload = dict(event)

        # Preserve compatibility with the original generic event format.
        payload["remaining_labels"] = list(
            payload.get("remaining_labels", ())
        )
        payload["eliminated_labels"] = list(
            payload.get("eliminated_labels", ())
        )
        payload["actual_outputs"] = dict(
            payload.get("actual_outputs", ())
        )
        payload["predicted_partition_sizes"] = list(
            payload.get("predicted_partition_sizes", ())
        )
        return payload

    if not is_dataclass(event) or isinstance(event, type):
        raise TypeError(
            "event must be a dataclass instance or a mapping"
        )

    payload: dict[str, Any] = {}

    for item in fields(event):
        value = getattr(event, item.name)

        if item.name == "vector" and value is not None:
            payload["vector"] = {
                signal.name: int(bit)
                for signal, bit in value.assignments
            }

        elif item.name == "predicted_signatures":
            payload[item.name] = [
                {
                    "hypothesis": label,
                    "outputs": {
                        signal_name: int(bit)
                        for signal_name, bit in signature
                    },
                }
                for label, signature in value
            ]

        elif item.name == "actual_signature":
            payload[item.name] = {
                signal_name: int(bit)
                for signal_name, bit in value
            }

        else:
            payload[item.name] = value

    return payload


class AFTSEventQueue:
    """Thread-safe bridge between AFTS callbacks and browser polling."""

    def __init__(self) -> None:
        self._queue: Queue[dict[str, Any]] = Queue()

    def publish(self, event: Any) -> None:
        self._queue.put(event_to_dict(event))

    def get_nowait(self) -> dict[str, Any]:
        return self._queue.get_nowait()

    def empty(self) -> bool:
        return self._queue.empty()

    def drain(self) -> list[dict[str, Any]]:
        """Return all currently queued events without blocking."""
        events = []
        while True:
            try:
                events.append(self._queue.get_nowait())
            except Empty:
                break
        return events
