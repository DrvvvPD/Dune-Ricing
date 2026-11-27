import iconos_choam as I
from maqueta import hx
# tonos del horizonte del fondo, junto a la luna (y 640-760): #f5a423 -> #f28713, lengueta mas tostada
VARS = {'K3': (hx('#d96f0a'), (hx('#f7ad35'), hx('#f08612'))),
        'K4': (hx('#d26408'), (hx('#f5a423'), hx('#ec7a06')))}
for n, (atras, frente) in VARS.items():
    s, cr = I.nuevo()
    I.carpeta(cr, atras, frente)
    I.emblema(s, cr, 256, 300, 380, I.sol(I.NEG), I.sol(I.ROJO), I.sol(I.NEG))
    s.write_to_png(f'icono_{n}.png')
