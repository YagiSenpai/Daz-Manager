# Historial de cambios

Este registro documenta las iteraciones principales, los problemas detectados y las correcciones aplicadas. Los PR enlazados son cambios de desarrollo integrados; **no representan por sí mismos Releases oficiales**.

## Versión original — Tkinter

**Snapshot:** [commit `67eae2b`](https://github.com/YagiSenpai/Daz-Manager/commit/67eae2beaaebd9574bf18d2843abfe96cc5f1f36) · 3 de diciembre de 2026.

- Primera versión del gestor con interfaz Tkinter.
- El código fuente quedó copiado en [`archive/original-tkinter/`](archive/original-tkinter/).
- El respaldo es solo de código: no debe utilizarse para distribuir datos de bibliotecas ni paquetes de assets.

## PySide6 / Dracula UI — versión visual inicial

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

## En desarrollo — DSX e instalación transaccional

**PR #7:** [DSX e instalación transaccional con respaldo y rollback](https://github.com/YagiSenpai/Daz-Manager/pull/7) · 4 de diciembre de 2026.

- Reconoce Manifest.dsx y Supplement.dsx de control solo en la raíz del ZIP; conserva DSX anidados en Runtime/Support.
- Interpreta Manifest.dsx como XML y limita el soporte a ACTION=Install con TARGET=Content. Los tipos Software, Plugin y acciones/destinos no soportados se bloquean.
- Guarda ProductName, GlobalID, ProductStoreIDX, ProductFileGuid, ProductTags e InstallTypes disponibles en el registro del producto.
- Incorpora un manifiesto propio por instalación, con hash del ZIP, hashes de origen/instalación, estados por archivo y rutas de respaldo.
- Sustituye los originales solo después de copiar y verificar todos los respaldos requeridos del paquete.
- Escribe archivos temporales y registra cada commit. Ante fallos, revierte archivos nuevos y restaura originales; preserva modificaciones externas y archivos compartidos.
- BASE permanece sin cambios durante «En prueba». Se actualiza al conservar y se ajusta al retirar un producto conservado.
- La reducción/restauración interna de texturas actualiza los hashes del diario y no adelanta BASE en productos de prueba.
- La interfaz PySide6 utiliza el nuevo flujo para instalar, conservar y desinstalar productos.

**Validación automatizada actual:** CI de Windows/Python 3.12 aprobada sobre el commit `6e2bf4e`; compilación correcta y 43/43 pruebas superadas. La suite usa ZIP sintéticos temporales y cubre análisis DSX, nombres comerciales, interfaz y pestañas reorganizables, árboles contraídos, respaldos, rollback, conflictos y archivos compartidos.

### Ajustes de interfaz y mantenimiento del repositorio

- El nombre comercial del producto se muestra en la interfaz cuando existe en `Supplement.dsx` o en `Runtime/Support/*.dsx`; los identificadores internos permanecen como claves para las operaciones.
- Los árboles quedan contraídos por defecto y se expanden manualmente.
- Las pestañas son reorganizables y el orden queda guardado en la configuración local. El orden inicial conserva la prioridad funcional de las cinco secciones.
- Productos prioriza «En prueba», luego «Conservado» y, por último, registros históricos sin estado.
- Los iconos quedan limitados a las cinco pestañas superiores; los botones de acción usan exclusivamente etiquetas de texto.
- Se adopta **Catppuccin Mocha** como tema activo y **Lucide Outline** como única familia de iconos de navegación. Los cinco iconos SVG se renderizan localmente, sin descargas ni dependencias externas adicionales; solo aparecen en las pestañas superiores y el activo usa el acento malva.
- Se retiran del repositorio archivos de estado de una biblioteca concreta, archivos de inventario, paquetes DAZ reales usados como muestras, la librería sombra, una instantánea duplicada con bytecode y lanzadores redundantes. Los tests usan paquetes sintéticos generados en memoria temporal.

Esta iteración sigue en revisión y no representa una Release oficial. Falta probar la instalación y restauración en una biblioteca DAZ real, además de validar junctions y paquetes DAZ de distintos tipos. Los respaldos se conservan vinculados al manifiesto de cada instalación.


## Criterio de mantenimiento

- `main` es la rama principal y la fuente recomendada para descargar el programa.
- Las correcciones se incorporan a `main` después de pasar las pruebas automatizadas.
- Las iteraciones con problemas se documentan aquí y en su Pull Request; no se conservan como versiones de descarga recomendadas.
- Una Release oficial se publicará solo cuando se haya validado el comportamiento de la versión estable en una biblioteca DAZ real.
