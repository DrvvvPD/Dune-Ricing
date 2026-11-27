#!/bin/bash
export LC_ALL=C
pactl set-sink-mute @DEFAULT_SINK@ 0
cur=$(pactl get-sink-volume @DEFAULT_SINK@ | grep -oP '\d+(?=%)' | head -1)
cur=${cur:-0}
if [ "$1" = "up" ]; then
  [ "$cur" -lt 100 ] && pactl set-sink-volume @DEFAULT_SINK@ +5%
  new=$(pactl get-sink-volume @DEFAULT_SINK@ | grep -oP '\d+(?=%)' | head -1)
  [ "${new:-0}" -gt 100 ] && pactl set-sink-volume @DEFAULT_SINK@ 100%
else
  pactl set-sink-volume @DEFAULT_SINK@ -5%
fi
