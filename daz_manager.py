#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Punto de entrada compatible para el motor de Daz Manager.

La implementación vive en :mod:`core.manager`. Se conserva este archivo
para no romper los comandos, accesos directos ni importaciones existentes.
"""
from core import manager as _manager

__all__ = [name for name in vars(_manager) if not name.startswith("_")]
globals().update({name: getattr(_manager, name) for name in __all__})


if __name__ == "__main__":
    _manager.main()
