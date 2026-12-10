# Pruebas y validacion

[Volver al proyecto](../README.md) | [Generacion](generacion.md) | [Desarrollo](desarrollo.md)

Los comandos de este documento se ejecutan desde la raiz del proyecto.
Las pruebas con emulador se han realizado en macOS ARM64, con RetroArch y
el nucleo Beetle NeoPop/Mednafen NGP. La generacion de la ROM no los necesita.

## RetroArch interactivo

Abrir la interfaz actual desde una copia del estado de mano de referencia:

```sh
python3 -B scripts/launch_retroarch.py --hand-interface-demo
```

El lanzador usa por defecto la aplicacion instalada bajo
`$HOME/Applications/RetroArch.app` y el nucleo de
`$HOME/Library/Application Support/RetroArch/cores/mednafen_ngp_libretro.dylib`.
Admite `--retroarch` y `--core` para indicar otras rutas.

- Izquierda/derecha: carta anterior/siguiente.
- Z: A de Neo Geo Pocket, abrir y confirmar USE / CANCEL.
- Arriba/abajo: elegir opcion dentro de la confirmacion.
- X: B, cancelar o volver al combate desde el detalle.
- Enter: Option.
- F1: menu de RetroArch; F2: guardar estado; F4: cargarlo.
- F8: captura; Escape: salir.

En teclados Mac puede ser necesario mantener Fn para las teclas F.
Hacer clic en la ventana del juego para dirigirle el teclado.

La demostracion actual exporta una ROM independiente en
`build/retroarch-hand-interface-horizontal-v8/rom/cfc-hand-interface-horizontal-v8.ngc`.
Configuracion, partidas, estados, capturas y logs quedan dentro de esa carpeta
de demostracion. No se modifican el original ni el guardado fuente. Se
desactivan avisos superpuestos para no ocultar el juego en las capturas.
El lanzador rechaza sobrescribir una ROM generada con contenido inesperado.

El modo sin opciones abre una copia del juego original:

```sh
python3 -B scripts/launch_retroarch.py
```

Sus archivos quedan en `build/retroarch`. Para obtener otro caso reproducible,
guardar un estado con F2 justo antes de la secuencia que se quiera estudiar.

La prueba corta termina tras 180 fotogramas y genera una captura:

```sh
python3 -B scripts/launch_retroarch.py --hand-interface-demo --smoke-test
```

## Regresion de la interfaz

Requiere Pillow y el nucleo instalado:

```sh
python3 -B scripts/validate_hand_interface.py
```

[validate_hand_interface.py](../scripts/validate_hand_interface.py) toma el
estado fuente de `build/retroarch/states/Beetle NeoPop/cfc-original.state` y
genera estados derivados y capturas en una carpeta nueva de
`build/hand-interface-validation-*`. No edita la partida del usuario.

Comprueba:

- Los seis detalles originales, recorrido en ambos sentidos y limites.
- Posicion, flechas y contador sin fondo negro sobre el amarillo original.
- Panel superior intacto al abrir la confirmacion y cancelacion por ambas vias.
- R verde de ring y punto azul en las tres filas: mano, tablero, ambos, mezclas,
  duplicados, exclusion del rival y autoapoyo con una o dos copias.
- Uso de los seis personajes frente a los destinos del juego original.
- SP transparente y alineado a la derecha, con una y dos cifras hasta 99;
  los glifos se comparan con la fuente original para detectar recortes.
- Contadores con totales de dos cifras, sin salirse del borde derecho.
- Dos cartas de accion derivadas: marco, rechazo por SP insuficiente,
  mensaje nativo y recuperacion del detalle.
- Despliegue de Charlie, tablero, datos de mano y ganancia de 3 SP.
- Conservacion de la ROM original y del estado del usuario.

La regresion funcional de referencia esta en
`build/hand-interface-validation-rdw87eog`. Sus subcarpetas
`interface-backup-mixed` e `interface-backup-both` muestran los distintos
indicadores en estados de prueba, no en una partida real modificada.
El cambio de etiqueta a CANCEL se verifico pixel a pixel y con cancelacion
efectiva en `build/hand-cancel-label-01`.

La ROM exportada tambien se ha probado en RetroArch. Su imagen coincide con
la del nucleo salvo el redondeo de conversion de color. La comparacion entre
dos ejecuciones del mismo nucleo puede ser exacta; la comparacion con la
captura final de RetroArch admite esa pequena diferencia.

## Regresion del refresco de mano

```sh
python3 -B scripts/validate_hand_interface.py \
  --state "$HOME/Documents/RetroArch/states/Beetle NeoPop/rom-original -1.0.0 (4).state" \
  --baseline-rom 'build/rom-original -1.0.0 (4).ngc'
```

Compara el recorrido completo y los limites con la ROM anterior, pixel a pixel,
y registra todos los fotogramas intermedios para detectar pantallas vacias.
Las dos zonas de flechas deben coincidir pixel a pixel con su estado anterior
o posterior; en los limites solo se permite una transicion de visibilidad.
Comprueba USE/CANCEL, un solo visor y los datos del combate; repite el recorrido
con personajes y acciones en un estado temporal derivado. No modifica los
guardados del usuario. Con `--rom RUTA` valida el binario exportado en vez del
generador. Las capturas quedan en `build/hand-refresh-validation-*`.

Las flechas de mano reservan la paleta 9 de ambos planos. El hook de publicacion
en `0x202277` protege sus colores en RAM y video antes de la copia nativa: una
restauracion al terminar el dibujo no basta si el raster ya ha leido otros
colores. El contexto se detecta en tareas activas del pool, no desde la tarea
interrumpida. Al salir del visor se restauran las referencias de paleta nativas
para no alterar USE, CANCEL ni las pantallas posteriores del combate.

### Integridad de la ilustracion

La referencia de reproduccion usa los slots 1 (arte corrupto) y 2 (arte
correcto) de `rom-original -1.0.0 (8)`, carta 249, COVER FIRE. El fallo era
una escritura residual de las flechas en `0x837A/0x837C/0x837E`, entradas de
la paleta 15 del segundo plano que usa la ilustracion. Estas escrituras se
retiran: las flechas ya disponen de la paleta 9 protegida.

La regresion obtiene referencias independientes ejecutando la ROM original
con copias temporales de los estados y el inicializador nativo `0x23D2A8`.
Tras navegar exige que el area `(0,0)-(72,64)` coincida pixel a pixel con el
arte nativo de cada carta; el resto conserva la comparacion estricta con la
ROM anterior. No se toma una ilustracion ya corrupta como resultado esperado.
Al cargar un estado que contiene la VRAM danada hay que cambiar de carta y
volver para recargarla; no se reescriben los guardados del usuario.

## Regresion de navegacion de tienda

```sh
python3 -B scripts/validate_shop_navigation.py
```

Usa por defecto los slots de RetroArch `rom-original -1.0.0.state` (detalle)
y `rom-original -1.0.0.state1` (TRADE), y la ROM base sin esta navegacion
`build/rom-original -1.0.0.ngc`. Los dos estados deben corresponder a la misma
tienda; el detalle debe tener al menos dos ofertas posteriores para probar
ofertas vacias. Se pueden indicar otras rutas con `--detail-state`,
`--trade-state` y `--baseline-rom`.

Sin `--rom`, valida el generador actual; con `--rom RUTA`, valida ese binario.
Requiere Pillow y el nucleo instalado. Genera capturas en una carpeta nueva
`build/shop-navigation-validation-*` sin modificar ROMs ni estados fuente.

Comprueba el recorrido repetido en ambos sentidos, los limites, un solo visor
activo y la igualdad pixel a pixel con cada carta abierta nativamente desde
TRADE. Tambien verifica A/B, la reapertura con OPTION y el salto de ofertas
vacias mediante estados derivados temporales. Las flechas blancas se comparan
con el bitmap nativo del Album, incluidos los limites y las ofertas vacias;
el resto de la pantalla debe permanecer identico. TRADE tampoco debe cambiar.
Con `--album-state RUTA` comprueba ademas que el Album permanece identico.

## Banco de pruebas aislado

[probe_state.py](../scripts/probe_state.py) restaura estados Mednafen directos,
gzip o envueltos por RetroArch en RZIP/RASTATE y simula botones reproducibles:

```sh
python3 -B scripts/probe_state.py \
  --core "$HOME/Library/Application Support/RetroArch/cores/mednafen_ngp_libretro.dylib" \
  --state "build/retroarch/states/Beetle NeoPop/cfc-original.state" \
  --interface-prototype --steps right left a down a \
  --capture-dir build/hand-probe-next
```

Los botones A/B corresponden a la consola, no al mando de RetroArch.
Se exige que coincidan la RAM y el contador de programa restaurados antes
de avanzar. Esto no certifica todos los subsistemas: revisar las imagenes.

Cada pulsacion dura dos fotogramas, seguida por treinta sin entrada; antes
de la primera captura se avanza treinta. `--settle-frames` permite aumentar
la espera cuando hay animaciones nativas que deben terminar.

El nucleo recibe una copia en memoria de la ROM y directorios temporales para
BIOS y guardados. No se carga el guardado de bateria del usuario ni se
sobrescribe el estado fuente. La carpeta de capturas debe ser nueva y estar
fuera de los directorios de la ROM y del estado. Contiene PNG y volcados de
RAM y memoria grafica; el informe JSON sale por la salida estandar.

## Evidencia y limites

El estado de referencia contiene a Charlie seleccionado y seis cartas.
SHA-256 del estado comprimido:
`789e5cd41f3cee4f3083bd0cfa1c970e2e83be09f709fc1285ba58209afd54b0`.

La primera prueba con un estado automatico de OpenEmu restauro 16 KiB de RAM
y renderizo a 160x152, pero su captura original mostraba la introduccion.
Esos cambios de RAM no se usaron como evidencia del selector. Las pruebas
posteriores se hicieron con el estado de mano de RetroArch.

La mano vacia se probo por separado en `build/hand-empty-validation-01`:
se conserva NO CARD IN HAND y el retorno al menu de combate, sin abrir el
visor ni mostrar un contador invalido. Coincide con el juego original.

Queda ampliar cobertura a otras partidas, tamanos de mano, todos los tipos
de carta y otros visores compartidos. Las pruebas dirigidas no equivalen a
haber validado una partida completa.

## Marcadores del Album: reentrada y fondo

La disposicion actual coloca A en `x=88..90` y D en `x=92..94`, despues
del punto negro nativo y antes del nombre. Mano y Album quedan alineados;
se comprueba una traslacion exacta de sus pixeles sin cambios en nombres,
punto negro ni colores. La referencia de posicion usa los slots 0 (mano)
y 40 (Album) de `rom-original -1.0.0 (7)`. Los apartados siguientes conservan
el historial de correcciones previas de estos marcadores.

La ROM (7) comprobaba el task del detalle en una direccion fija. Al salir
y volver a entrar, el task pasa de `0x46C0` a `0x4940`, por lo que dejaba
de dibujar. El hook ahora pertenece al controlador `0x23D499` y usa su
`XIZ`, sin modificar el bucle global ni los hooks de la mano.

Los tiles usan fondo opaco `0x00AD`, igual al amarillo original, y la
paleta 1 de su capa. La transparencia anterior mostraba la capa inferior
como un rectangulo claro. No se modifican las paletas de los retratos.

Guardado de reproduccion: slot 0 de la ROM (7), SHA-256
`630f19b13be68763fbc016ebd71712b1b9f47b8080adc14de6d5c6d92b41118f`.
En `build/album-fixed-reentry-01` se probo
`down/up/b/a/down/up/b/a`: nueve capturas, dos reentradas, A+D al volver
a Ken y cero diferencias fuera de los tres tiles de markers respecto
al juego original. El fondo coincide pixel a pixel con el tile vecino.
El guardado no se modifica.

### Alineacion AD

El slot 0 de la ROM (8), SHA-256
`d80219603585da70b5efe31470cef945c18c30364cb584772f41e2c3d95e0373`,
reproduce el orden DA y el desplazamiento vertical anterior. Se corrige
el orden de bytes de los tiles y se colocan las filas en `y=64/72/80`,
ocho pixeles mas arriba, con A en `x=68` y D en `x=73`, cuatro pixeles
mas a la izquierda. A usa la capa delantera transparente y D la trasera
amarilla para conservar el marco. Se limpia tambien la fila sobrante
que pudiera conservar un state de la ROM anterior.

En `build/album-alignment-regression-fixed-01`, tras dos reentradas,
solo cambian los pixeles `x=68..75`, `y=64..87` respecto al original;
el area `x=76..95` de los indicadores y la estrella queda intacta.
`build/album-alignment-three-active-01` comprueba A+D en las tres filas
con una copia temporal del state, sin escribir en el guardado del usuario.

### Supports desconocidos

El slot 0 de T. Hawk en la ROM (10), SHA-256
`7565c536cb2f034afc939fa135cbf35b4daf6340bab7cc70a847ebccbf9a9b65`,
reproduce una D junto a un support `?`. Los markers ahora se omiten si
el support no tiene activo el bit de conocimiento del Album, aunque
aparezca en el deck. La busqueda del deck compara el ID de 12 bits de
la entrada, descartando el nibble de cantidad, no solo el byte bajo.
Asi, `0x110E` no coincide con el support `0x000E`.

`build/album-unknown-fixed-02` comprueba el guardado real de T. Hawk;
`build/album-known-fixed-02` conserva los A+D de Ken pixel a pixel.
Las copias temporales en `build/album-unknown-regression-*` prueban
support desconocido presente en deck, conocido con colision de byte
bajo y conocido con coincidencia real: ninguno, A y AD, respectivamente.

## Badge NEW de tienda

El detalle compartido reconoce la tienda por el controlador de su task
padre (`0x20B033`), no por una direccion fija de RAM. Solo en ese contexto
se dibuja NEW si el bit `0x80` de `0x54CA + card_id` esta desactivado.
Se interpreta como carta nunca conseguida, no como cantidad actual cero.
En el Album no se dibuja ni se modifica la zona del badge.

El badge ocupa `x=128..151`, `y=48..55`, debajo del ID y encima de BACK-UP:
texto amarillo sRGB nominal `#FFEE00` sobre rojo `#FF0000`. El amarillo usa
`0x00EF`, cuantizado desde la referencia Display P3 `#FCEF50`; ver la tabla de
colores en [Diseno y mantenimiento](desarrollo.md#colores-de-los-agregados).
Usa tres tiles de la capa
delantera y dos entradas libres de la misma paleta que A, sin modificar
su azul. En tienda se limpian esos tres tiles antes de comprobar propiedad
para que NEW no persista al cambiar a una carta ya conseguida.

Ejecutar `python3 -B scripts/validate_shop_new.py` desde la raiz.
Acepta `--rom`, `--baseline-rom`, `--shop-state`, `--album-state` y
`--hand-state` para validar una ROM exportada u otros guardados.
Los valores por defecto usan el slot 0 de tienda de la ROM (11),
el slot 0 de Album de la ROM (10) y el slot 3 de combate documentado.

La prueba exige que solo cambie el rectangulo del badge; verifica colores,
una carta conseguida con NEW residual mediante copia temporal, ausencia
en el Album, dos reentradas con `b/down/option/b/up/option`, y uso y
cancelacion de mano identicos a la ROM (11). Comprueba tambien que la ROM
original y los tres guardados permanecen intactos. Las capturas y reportes
se guardan en `build/shop-new-validation-*`.

## Badge NEW de recompensa

La pantalla YOU GOT usa su propio controlador `0x20C514`, no el visor
de Album/tienda. El badge se dibuja junto a la parte inferior derecha
de la carta, en `x=112..135`, `y=88..95`, con los mismos colores.
Utiliza los tiles `0x1E0..0x1E2`: los de tienda, `0x14F..0x151`,
coinciden con partes del retrato en esta pantalla y no deben reutilizarse.

La ruta de recompensa `0x2058CB` suma la carta con `0x206199` antes
de mostrarla. Se conserva el bit de conocimiento previo y se guarda
en el byte libre `task+66` del premio: `0x40` para nueva y `0xC0` para
conocida. Se mantiene la misma suma y el mismo constructor originales.
Esto distingue una carta nueva de otra ya conseguida aunque antes
tuviera cero copias. El hook de dibujo conserva la lectura de entrada
original y no altera confirmacion ni entrega.

El slot 0 de la ROM (12), SHA-256
`aa86e9bbf987494492dece8c9e6ef164aaf05985072d1b6d64d17616947a2ba3`,
ya esta despues de sumar Chun-Li y no contiene la marca nueva. Para
states anteriores sin ese dato se muestra NEW con byte de Album `0`
o `0x81`. Esta compatibilidad de primera copia no puede distinguir
una primera obtencion de una carta que se tuvo antes y quedo a cero;
las entregas iniciadas con la ROM nueva si conservan el dato exacto.

`scripts/validate_shop_new.py` acepta ahora `--reward-state`, cuyo valor
por defecto es ese slot de la ROM (12). Comprueba el state antiguo,
marca previa nueva/conocida, duplicados, limpieza de badge residual,
apertura/cierre del detalle y tres adquisiciones desde antes de sumar
la carta: desconocida, conocida con cero copias y duplicada. Compara
la coleccion completa con la ROM base y exige que solo cambie el
rectangulo del badge, ademas de las regresiones de tienda, Album y mano.