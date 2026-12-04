#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lanzador compatible de la interfaz gráfica.

La implementación vive en :mod:`ui.main_window`. Este archivo se mantiene
para conservar el acceso directo y el lanzador BAT existentes.
"""
from ui.main_window import *  # noqa: F401,F403
from ui.main_window import main as _main


if __name__ == "__main__":
    _main()
