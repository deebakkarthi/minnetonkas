#!/usr/bin/env python3
#
# This module handles everything related to `results`
# A `result` is a dir under `./results`
# It should contain each design as its own dir underneath it
import pathlib


def most_recent(results_dir=pathlib.Path("./results")):
    if not results_dir.is_dir():
        raise FileNotFoundError(f"{results_dir} couldn't be accessed")

    results = list(results_dir.iterdir())

    # If the result dir exists but is empty then return None
    if not results:
        return None

    return sorted(results_dir.iterdir(), reverse=True)[0]
