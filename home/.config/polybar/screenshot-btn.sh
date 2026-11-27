#!/bin/bash
. @HOME@/.config/polybar/tema-oscuro.sh
D="@HOME@/.config/polybar"
. @HOME@/.config/polybar/dunebarra.sh   # iconos estilo macOS (fuente DuneBarra, T12)
echo "%{A1:$D/screenshot.sh:}%{O10}%{F$FG}%{T12}$DB_CAM%{T-}%{F-}%{O10}%{A}"
