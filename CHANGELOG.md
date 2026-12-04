# Historial de cambios

Este registro documenta las iteraciones principales, los problemas detectados y las correcciones aplicadas. Los PR enlazados son cambios de desarrollo integrados; **no representan por sí mismos Releases oficiales**.

## Versión original — Tkinter

**Snapshot:** [commit `67eae2b`](https://github.com/YagiSenpai/Daz-Manager/commit/67eae2beaaebd9574bf18d2843abfe96cc5f1f36) · 3 de diciembre de 2026.

- Primera versión del gestor con interfaz Tkinter.
- El código fuente quedó copiado en [`archive/original-tkinter/`](archive/original-tkinter/).
- El respaldo es solo de código: no debe utilizarse para distribuir datos de bibliotecas ni paquetes de assets.

## PySide6 / Dracula UI — rama principal

**Integración inicial:** [PR #1](https://github.com/YagiSenpai/Daz-Manager/pull/1) · 4 de diciembre de 2026.

- Migración de la interfaz a PySide6 manteniendo los cinco flujos originales: Instalar ZIP, Detección manual, Productos, Cuarentena y Texturas.
- Se mantuvo `core/manager.py` como motor de operaciones.
- Se corrigió la comprobación inicial de cuarentena para evitar calcular recursivamente el tamaño de todos sus archivos durante el arranque.

### Correcciones posteriores

| Fecha | Iteración | Problema observado | Corrección |
|---|---|---|---|
| 4 dic 2026 | [PR #2](https://github.com/YagiSenpai/Daz-Manager/pull/2) | Análisis ZIP repetía lecturas completas de CRC y leía dimensiones de texturas incluso en modo Originales. | Caché de CRC validada por metadatos del archivo y análisis de texturas bajo demanda. Se normalizó la llamada de callbacks Qt. |
| 4 dic 2026 | [PR #3](https://github.com/YagiSenpai/Daz-Manager/pull/3) | La caché local de CRC podía quedar dentro del repositorio. | Se añadieron patrones de exclusión para los archivos temporales de caché. |
| 4 dic 2026 | [PR #4](https://github.com/YagiSenpai/Daz-Manager/pull/4) | Con ZIP totalmente instalado, el botón parecía activo aunque no hubiera nada que copiar. | Estilo deshabilitado explícito y mensaje que explica que todos los archivos ya existen iguales. |
| 4 dic 2026 | [PR #5](https://github.com/YagiSenpai/Daz-Manager/pull/5) | Los botones no daban respuesta contextual al pasar el puntero. | Cursor de mano en botones habilitados y cursor normal en controles deshabilitados. |

## En desarrollo — tratamiento de paquetes DSX

**PR #7:** [Handle DAZ package Manifest and Supplement DSX files safely](https://github.com/YagiSenpai/Daz-Manager/pull/7) · 4 de diciembre de 2026.

- Se limita el reconocimiento de Manifest.dsx y Supplement.dsx de control a la raíz del ZIP; los archivos homónimos en Runtime/Support se conservan como contenido.
- Se interpreta el Manifest.dsx raíz como XML y se admite únicamente ACTION=Install con TARGET=Content, con validación de rutas y referencias.
- Se leen los campos de identidad del Supplement.dsx raíz. Los tipos Software, Plugin y desconocidos se bloquean porque todavía requieren flujos de instalación no soportados.
- Se añadieron pruebas de regresión para manifiestos y suplementos. CI de Windows/Python 3.12: 28 pruebas correctas, incluidos cuatro ZIP de assets versionados que se analizan en modo de solo lectura.
- La incidencia anterior de carga indefinida de la biblioteca queda documentada como corregida; se mantiene como prueba de regresión.

Esta iteración sigue en revisión y no representa una Release oficial. Falta validación con ZIP DAZ reales y una biblioteca DAZ real; el respaldo selectivo, la instalación transaccional y el rollback continúan pendientes.

## Criterio de mantenimiento

- `main` es la rama principal y la fuente recomendada para descargar el programa.
- Las correcciones se incorporan a `main` después de pasar las pruebas automatizadas.
- Las iteraciones con problemas se documentan aquí y en su Pull Request; no se conservan como versiones de descarga recomendadas.
- Una Release oficial se publicará solo cuando se haya validado el comportamiento de la versión estable en una biblioteca DAZ real.
