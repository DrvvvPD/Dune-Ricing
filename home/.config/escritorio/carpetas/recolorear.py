"""Recolorea las carpetas del tema WhiteSur-oscuro (#ff7f1a plano) al tono 'horizonte' (K4).
Uso: python3 recolorear.py DIR_SVG [DIR_SALIDA]"""
import os, re, sys
ORIG = '#ff7f1a'
CUERPO = ('<linearGradient id="hz" x1="0" y1="0" x2="0" y2="1">'
          '<stop offset="0" stop-color="#d26408"/><stop offset="0.172" stop-color="#d26408"/>'
          '<stop offset="0.174" stop-color="#f5a423"/><stop offset="1" stop-color="#ec7a06"/></linearGradient>')
FRENTE = ('<linearGradient id="hzf" x1="0" y1="0" x2="0" y2="1">'
          '<stop offset="0" stop-color="#f5a423"/><stop offset="1" stop-color="#ec7a06"/></linearGradient>')
src = sys.argv[1]; dst = sys.argv[2] if len(sys.argv) > 2 else src
n = 0
for f in sorted(os.listdir(src)):
    p = os.path.join(src, f)
    if not f.endswith('.svg') or os.path.islink(p):
        continue
    s = open(p, encoding='utf-8').read()
    k = s.count(f'fill="{ORIG}"')
    if k == 0:
        continue
    if k == 1:                                   # carpeta cerrada: una forma con pestana
        s = s.replace(f'fill="{ORIG}"', 'fill="url(#hz)"'); defs = CUERPO
    else:                                        # abierta: trasera tostada, frente degradado
        s = s.replace(f'fill="{ORIG}"', 'fill="#d26408"', 1)
        s = s.replace(f'fill="{ORIG}"', 'fill="url(#hzf)"'); defs = FRENTE
    if '<defs>' in s:
        s = s.replace('<defs>', '<defs>' + defs, 1)
    else:
        s = re.sub(r'(<svg[^>]*>)', r'\1<defs>' + defs + '</defs>', s, count=1)
    open(os.path.join(dst, f), 'w', encoding='utf-8').write(s); n += 1
print(n, 'archivos')
