# Diseno y mantenimiento

[Volver al proyecto](../README.md) | [Generacion](generacion.md) | [Pruebas](pruebas.md)

## Alcance y comportamiento

El cambio sustituye la seleccion de mano durante el combate, no todos los
visores de cartas. La referencia original es `assets/hand-1.png` y la
propuesta visual inicial es `assets/hand-selected-neo.png`.

La mano se abre directamente en el detalle. Izquierda/derecha cambia la carta
y actualiza ilustracion, nombre, BP/SP de la carta, apoyos y habilidad. El
contador muestra posicion y total sin ceros iniciales. A abre USE / CANCEL,
arriba/abajo elige la opcion y CANCEL recupera la misma carta. B desde el
detalle vuelve al combate sin jugarla.

El selector esta justo debajo del recuadro de numero y marca, alineado al
borde derecho y antes de BACK-UP. Crece hacia la izquierda con totales de
dos cifras. Reutiliza las flechas rojas originales, ocultas al alcanzar el
extremo correspondiente. El contador X/Y mantiene su alineacion horizontal
con fondo transparente, sin rectangulo negro. Sus caracteres se dibujan un
pixel mas abajo que en la disposicion anterior, sin mover las flechas.

El SP disponible del jugador, distinto del impreso en la carta, tiene fondo
transparente y se alinea al borde inferior derecho. Se reserva espacio hasta
99 y se utilizan los anchos reales de la fuente nativa. No debe insertarse el
control de espacio cero: el renderer lo interpreta como un tile de ocho
pixeles. El menu CANCEL cabe en los 32 pixeles reservados para su texto.

## Indicadores de apoyo

Se conserva el punto negro de cada nombre. A su derecha aparecen dos
indicadores independientes:

- Azul, en `x=88..90`, junto al punto negro: otra copia en la mano.
- R verde de 3x5 pixeles, en `x=92..94` y `y=66..70/74..78/82..86`: una copia de ese nombre en el ring propio.
- Ambos cuando coinciden los dos casos; ninguno cuando no hay coincidencias.

La R sustituye al punto verde, sin cambiar su condicion ni su color. El punto
azul y las letras A/D del Album permanecen iguales; D sigue indicando el deck,
no el ring.

En el Album, A y D ocupan las mismas columnas, respectivamente. Las filas
siguen en `y=64/72/80`, antes de los nombres que comienzan en `x=96`.
Esto desplaza los puntos de mano 16 pixeles y las letras del Album 19 respecto
a la disposicion anterior; se amplio el desplazamiento solicitado de 14 para
evitar el solapamiento con el punto negro nativo, que permanece intacto.

Las comparaciones usan IDs, no nombres. Se excluyen el tablero rival y la
propia carta como si fuera otra copia en la mano. Las cartas de accion no
muestran indicadores. Las listas de los 240 personajes se validan al generar la ROM.
Los puntos se recalculan al navegar para no dejar marcas de la carta anterior.

Son indicadores de presencia de las cartas enumeradas, no una garantia de
que el apoyo pueda ejecutarse en ese instante. El sentido del apoyo, fase,
huecos y otras restricciones siguen comprobados por el juego original.

## Colores de los agregados

Los hexadecimales RGB solo son comparables dentro del mismo perfil. Las
referencias Display P3 se convierten a sRGB y se cuantizan a la paleta NGPC;
no se copian directamente sus bytes como si fueran sRGB.

| Uso | Referencia Display P3 | RGB nominal sRGB en NGPC | Paleta NGPC |
| --- | --- | --- | --- |
| Azul: punto de mano y A del Album | `#2A63C7`, fondo del rango D | `#0066CC` | `0x0C60` |
| Verde: R de ring y D del Album | `#4CA730`, verde de las cartas originales | `#00AA00` | `0x00A0` |
| NEW: texto amarillo | `#FCEF50`, letra C del rango C | `#FFEE00` | `0x00EF` |
| NEW: fondo rojo | Se conserva; referencia visual del texto BP | `#FF0000` | `0x000F` |

Se adoptan referencias visuales del propio juego para integrar los agregados
con su estetica, no porque exista una prohibicion tecnica de usar otros tonos.
El verde de D y R se elige porque ya aparece en las cartas de la version original.
La NGPC admite 4 bits por canal, 4096 colores posibles, y las paletas de estos
tiles tienen cuatro entradas. Los valores se almacenan como `0x0BGR`; no todos
los colores de 24 bits o Display P3 son representables exactamente.

El rojo sRGB `#FF0000` corresponde aproximadamente a `#EA3323` en Display P3;
no son iguales si se interpretan en un mismo perfil. El verde Display P3
`#4CA730` se convierte aproximadamente a sRGB `#05AA02`; la cuantizacion
NGPC da `#00AA00` (`0x00A0`), compartido por R y D.
Las capturas del nucleo usado en pruebas salen en RGB565: el azul `0x0C60`
aparece como `(0, 101, 205)`, mientras que el amarillo aparece como
`(255, 238, 0)`. Ese redondeo de captura no cambia la paleta de la ROM.

## Responsabilidades del codigo

- [build_rom.py](../scripts/build_rom.py): CLI de generacion, VERSION,
  nombres de salida, proteccion del original y publicacion del archivo.
- [hand_prototype.py](../scripts/hand_prototype.py): transformacion binaria
  de la ROM; contiene las instrucciones nuevas, recursos y referencias.
- [launch_retroarch.py](../scripts/launch_retroarch.py): exportacion de
  demostraciones, configuracion aislada y apertura del emulador.
- [probe_state.py](../scripts/probe_state.py): restauracion, entradas
  reproducibles y capturas sin modificar ROM ni estado fuente.
- [validate_hand_interface.py](../scripts/validate_hand_interface.py):
  regresion visual y funcional con estados de prueba derivados.
- [analyze_hand.py](../scripts/analyze_hand.py): busqueda de textos y
  referencias literales en el original.
- [disassemble.cpp](../scripts/disassemble.cpp): adaptador de solo lectura
  al desensamblador TLCS-900/H de Mednafen.

El generador verifica las instrucciones que reemplaza y que la zona de
inyeccion este rellena de `0xFF`. Las direcciones se vinculan al original
compatible; no son validas automaticamente para otra edicion.

## Flujo y decisiones

El selector original guarda el indice de mano y abre un submenu USE / DATA.
La interfaz nueva redirige su bucle al detalle y limita la interceptacion al
contexto MAIN cuya continuacion es `0x210E26`. Los demas visores mantienen
su entrada original.

La navegacion reutiliza el cierre y la creacion originales del visor.
Esto evita datos obsoletos entre cartas, aunque puede percibirse un breve
redibujado. No basta con abrir DATA automaticamente: el visor original no
recorre la mano con ninguna de las cuatro direcciones.

USE pasa por el filtro previo de disponibilidad y despacha a las rutinas
nativas de personaje o accion. Se conservan seleccion de destino, costes,
SP insuficiente y efectos de jugar cartas. Al confirmar USE se mantiene el
fondo del detalle para que los mensajes nativos no aparezcan sobre una
pantalla vacia; cancelar y salir mantienen la limpieza original del visor.

Los tiles nuevos deben evitar los marcos originales: las cartas de accion
usan al menos un tile que los personajes dejan libre. El texto y el cursor
de la confirmacion no deben alterar ilustracion, estadisticas ni apoyos.
Se usa la tipografia del juego y recursos nativos para las flechas; el cursor
de menu y los bordes negros del selector tienen patrones separados.

## Mapa de memoria identificado

La ROM de 2 MiB se analiza en la ventana CPU `0x200000`. Distinguir siempre
offset de archivo y direccion CPU.

| Direccion CPU | Funcion original |
| --- | --- |
| `0x2105A7` | Entrada de mano; comprueba el total antes de abrir el visor. |
| `0x210678` | Bucle del selector original. |
| `0x2107EF` | Bucle USE / DATA original. |
| `0x210E05` | Entrada al detalle de la carta seleccionada. |
| `0x210E26` | Continuacion al cerrar el detalle desde la mano. |
| `0x215556` | Preparacion del detalle. |
| `0x21572B` | Creacion de su tarea. |
| `0x2404EE` | Consulta de ficha de carta por ID. |
| `0x3F0000` | Controlador inyectado de navegacion. |
| `0x3F1000` | Interfaz inyectada, dibujo y confirmacion. |

La entrada de mano vacia conserva el mensaje NO CARD IN HAND y vuelve al
combate antes de alcanzar el visor modificado.

En el estado de referencia, la tarea de mano tiene base `0x4B40`:

| Desplazamiento | Direccion en ese estado | Dato |
| --- | --- | --- |
| `+0x51` | `0x4B91` | Opcion de la confirmacion. |
| `+0x56` | `0x4B96` | Indice de carta, de 0 a 5 en la mano de referencia. |
| `+0x57` | `0x4B97` | Total de cartas. |
| `+0x58` | `0x4B98` | Fila visible del cursor original. |

Las direcciones RAM absolutas no son contratos. El codigo de juego debe
partir de la tarea, no de `0x4B40` fijado para todas las partidas.

Las fichas de personaje contienen tres IDs de apoyo en `+42`, `+44` y `+46`.
El bloque de jugador separa la lista de mano y las tres posiciones de tablero.
Consultar el generador para los accesos y la asignacion grafica exactos;
las pruebas derivadas usan los offsets del estado de referencia.

## Analisis y herramientas

```sh
python3 -B scripts/analyze_hand.py
```

El analizador solo lee la ROM, comprueba su huella y emite JSON. Una
coincidencia de bytes es un candidato, no prueba de una referencia de codigo.

Hallazgos que sirvieron de entrada a la investigacion:

- USE y DATA comparten el bloque del offset `0x08D058`, con codigos de control.
- Un puntero de 32 bits en `0x07032C` contiene `0x0028D058`; los vecinos
  tambien apuntan a textos del combate, lo que identifica una tabla de textos.
- HEALING esta en `0x052CE4`, junto a ELENA. Localiza datos, no la rutina de dibujo.
- No se encontraron punteros absolutos directos a los caracteres de esos
  rotulos; fue necesario seguir bloques, tablas y contextos de tarea.

El adaptador de desensamblado usa una copia externa de
[OpenEmu/Mednafen-Core](https://github.com/OpenEmu/Mednafen-Core) en el commit
`a02bb7b1ad8a79ca0abf3a888ef51c0e3c45a4bd`. No ejecuta instrucciones ni
escribe en el cartucho. Establecer SOURCE a la carpeta de esa dependencia:

```sh
clang++ -std=c++11 -DLSB_FIRST -DMDFN_PSS_STYLE=1 \
  -Wno-deprecated-declarations -Wno-format-security -I "$SOURCE" \
  scripts/disassemble.cpp \
  "$SOURCE"/mednafen/ngp/TLCS-900h/TLCS900h_disassemble*.cpp \
  -o build/disassemble
build/disassemble assets/*.ngc 0x210678 40
```

## Prototipos conservados

Son referencias historicas, no alternativas a la interfaz actual:

| Etapa | Como abrirla | Evidencia generada |
| --- | --- | --- |
| Seleccion original | Lanzador sin opciones | `build/hand-probe-01`, `build/hand-index-01`, `build/hand-detail-input-01`. |
| Detalle directo, sin navegar ni usar | `--direct-detail-demo` | `build/direct-detail-01`, `build/retroarch-direct-detail`. |
| Navegacion vertical, sin confirmacion ni HUD | `--hand-navigation-demo` | `build/hand-original-details-01`, `build/hand-navigation-cycle-01`, `build/retroarch-hand-navigation`. |
| Interfaz actual | `--hand-interface-demo` | Ver [pruebas](pruebas.md). |

Las opciones de demostracion se pasan a Python con el lanzador:

```sh
python3 -B scripts/launch_retroarch.py --direct-detail-demo
python3 -B scripts/launch_retroarch.py --hand-navigation-demo
```

El detalle directo tambien puede probarse solo en memoria con
`--direct-detail-prototype` en el banco de pruebas. Redirige `0x210678` a
`0x210E05` y cambia el retorno para volver al combate. Su primera captura
coincide con DATA original; B vuelve al combate.

Las carpetas de versiones de interfaz anteriores, incluida la vertical y
las primeras horizontales, se conservan dentro de build. No mezclar sus
limitaciones historicas con el comportamiento actual USE / CANCEL.

## Modificaciones futuras

1. Partir del original cuyo SHA-256 figura en [generacion](generacion.md),
   nunca de una ROM ya parcheada.
2. Conseguir un estado reproducible antes de la secuencia y comparar primero
   el comportamiento nativo. Ver [pruebas](pruebas.md).
3. Cambiar solo el controlador o recurso identificado, con comprobacion de
   bytes originales y limites del espacio inyectado.
4. Desensamblar instrucciones nuevas antes de ejecutarlas. Al mover textos,
   comprobar anchura real, limites de pantalla, transparencia, tiles y paletas.
5. Ejecutar la prueba mas cercana y la regresion pertinente. Verificar efectos
   de juego, RAM y capturas, no solo que aparezca una pantalla.
6. Actualizar VERSION cuando se decida publicar otra version y generar una
   salida separada. Conservar originales, guardados y evidencia anterior.

Riesgos pendientes: otras partidas y tamanos de mano, todos los personajes y
acciones, y visores compartidos que no pertenecen a la mano de combate.
No se han aplicado cambios de velocidad a la asignacion de turno ni al robo
de carta; requeririan estados previos y validacion independiente de sus
animaciones y efectos logicos.