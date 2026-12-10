# Generacion de la ROM

[Volver al proyecto](../README.md) | [Pruebas](pruebas.md) | [Desarrollo](desarrollo.md)

## Original compatible

- Juego: SNK vs. Capcom - Card Fighters' Clash, version Capcom USA/Europe.
- Tamano: 2097152 bytes.
- SHA-256: `e59e0ebf810200a634c6063fcbdf3489635d7d3521b43e569f7251236a4548f6`.

La ROM original es exclusivamente una entrada de lectura. El generador
comprueba su identidad antes de aplicar cambios. No basta con que el nombre
o la extension coincidan; otra edicion necesita un analisis independiente.

## Ejecutar

Con Python 3, desde la raiz del proyecto:

```sh
python3 -B scripts/build_rom.py "assets/rom-original.ngc"
```

La ruta es obligatoria y puede apuntar a otra copia del original compatible.
No se necesitan RetroArch, un guardado, Pillow ni un desensamblador.
Se utiliza el mismo generador que la demostracion de la interfaz.
El proyecto produce una ROM `.ngc`; no produce un parche `.ips`.

Si el terminal ya esta dentro de la carpeta de scripts:

```sh
python3 -B build_rom.py "../assets/rom-original.ngc"
```

El script imprime la ruta de salida y su SHA-256.

## Version y nombre

[VERSION](../VERSION) contiene solo un valor numerico `MAJOR.MINOR.PATCH`,
por ejemplo `1.0.0`. Se conserva el nombre y la extension de entrada y se
agrega ` -version` antes de la extension.

Cada ejecucion crea un archivo nuevo en la carpeta de build del proyecto,
incluso si los bytes y la version no han cambiado:

```text
build/rom-original -1.0.0.ngc
build/rom-original -1.0.0 (2).ngc
build/rom-original -1.0.0 (3).ngc
```

Cambiar VERSION a `1.0.1` inicia otra serie de nombres. No cambia por si
solo el contenido binario del parche.

VERSION y la carpeta de salida predeterminada se resuelven desde el proyecto.
La entrada y una carpeta de salida relativa se resuelven desde el directorio
actual del terminal.

## Opciones y protecciones

Otra carpeta de salida, manteniendo el nombre versionado:

```sh
python3 -B scripts/build_rom.py "/ruta/a/la/rom-original.ngc" --output-dir build/roms
```

Reemplazar expresamente el archivo versionado principal en lugar de crear
una copia numerada:

```sh
python3 -B scripts/build_rom.py "/ruta/a/la/rom-original.ngc" --force
```

La salida nunca puede reemplazar el original ni escribirse dentro de assets,
tampoco con `--force`. Se rechazan enlaces de salida al original. El archivo
se publica de forma atomica y queda marcado como solo lectura; las ejecuciones
simultaneas sin `--force` no sobrescriben otras salidas.

La implementacion esta en [build_rom.py](../scripts/build_rom.py) y reutiliza
[hand_prototype.py](../scripts/hand_prototype.py). Las ROM de demostraciones
anteriores se conservan por separado y no representan automaticamente el
resultado de una modificacion futura del generador.