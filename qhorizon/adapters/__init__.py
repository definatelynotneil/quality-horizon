"""Source adapters.

An adapter is a function that takes a :class:`qhorizon.config.Context` and
returns ``{"observations": DataFrame, "peers": DataFrame}``. ``peers`` is
optional and holds national numerator/denominator rows used for funnel plots.

To add a dataset: write a module here, decorate its loader with
``@register("name")``, list the name under ``adapters`` in
``config/settings.yaml`` and describe its indicators in
``config/indicators.yaml``.
"""
from __future__ import annotations

import importlib
from typing import Callable

REGISTRY: dict[str, Callable] = {}


def register(name: str):
    def wrap(fn):
        REGISTRY[name] = fn
        return fn

    return wrap


def get(name: str) -> Callable:
    if name not in REGISTRY:
        importlib.import_module(f"qhorizon.adapters.{name}")
    return REGISTRY[name]
