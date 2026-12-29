#!/bin/bash
cd "$(dirname "$0")" || exit 1
python3 spolszczenie.py zainstaluj
echo
read -r -p "Naciśnij Enter, aby zamknąć."
