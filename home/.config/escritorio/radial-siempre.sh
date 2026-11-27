#!/bin/sh
# Mantiene vivo el menu circular: si radial.py se cae (errores X asincronos de GDK), se relanza.
[ -r /tmp/radial-siempre.pid ] && grep -qa radial-siempre "/proc/$(cat /tmp/radial-siempre.pid)/cmdline" 2>/dev/null && exit 0
echo $$ > /tmp/radial-siempre.pid
cd @HOME@/.config/escritorio
while true; do
  python3 -X faulthandler radial.py >>@HOME@/.cache/radial.log 2>&1
  echo "radial-siempre: radial.py salio ($?) $(date +%H:%M:%S), relanzando" >>@HOME@/.cache/radial.log
  pkill -f 'radial.py --vigia'
  sleep 1
done
