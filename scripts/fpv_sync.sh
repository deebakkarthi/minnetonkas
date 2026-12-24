#!/usr/bin/env bash

for f in $(find bench -type f -name "fpv.tcl"); do
	dest="${f##bench/}"
	cp "$f"  "results/20261223T150216/$dest"
done
