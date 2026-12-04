# Daz Manager

Gestor de contenido para librerías de **DAZ Studio** en Windows.

El proyecto está evolucionando desde un instalador/desinstalador basado en
comparar el contenido de la librería hacia un organizador visual que pueda
identificar productos, resolver dependencias y realizar operaciones seguras.

## Estado actual

Se conservan las funciones anteriores de instalación desde ZIP, detección
manual, registro de productos, recuperación, búsqueda y gestión de texturas.
La nueva interfaz PySide6 comienza con un explorador de biblioteca; todavía
no realiza movimientos, transferencias ni desinstalaciones.

Consulta [APRENDIZAJES.md](APRENDIZAJES.md) para conocer las decisiones,
hallazgos técnicos, limitaciones y próximas fases.

## Estructura

```text
core/
  manager.py             Motor y lógica de negocio, independiente de la GUI
ui/
  main_window.py         Interfaz Tkinter anterior
  qt_explorer.py         Nuevo explorador PySide6
tests/                   Pruebas de estructura y de la GUI Qt
daz_manager.py           Adaptador compatible del motor
daz_manager_gui.py       Lanzador compatible de la GUI Tkinter
daz_manager_qt.py        Lanzador de la nueva GUI PySide6
daz_reiniciar_libreria.py
iniciar_ventana.bat      Lanzador Tkinter existente
iniciar_ventana_qt.bat   Lanzador PySide6
requirements-gui.txt     Dependencia de la nueva interfaz
daz_manager_datos/       Configuración y estado local de la aplicación
```

Los lanzadores anteriores se conservan para evitar interrupciones. La carpeta
`daz_manager_datos/` permanece en la raíz del proyecto para no cambiar las
rutas de la configuración, BASE ni los productos registrados.

## Requisitos

- Windows 10/11 de 64 bits.
- Python 3.12 recomendado para el desarrollo actual.
- Tkinter para la GUI anterior.
- PySide6 para la nueva GUI.

Dependencias opcionales de la GUI Tkinter:
- `tkinterdnd2`: arrastrar y soltar archivos ZIP.
- `Pillow`: lectura y reducción de imágenes/texturas.

## Ejecutar la GUI anterior

```powershell
python daz_manager_gui.py
```

O utiliza `iniciar_ventana.bat`.

## Ejecutar el prototipo PySide6

Instala su dependencia:

```powershell
python -m pip install -r requirements-gui.txt
```

Inicia el prototipo:

```powershell
python daz_manager_qt.py
```

O utiliza `iniciar_ventana_qt.bat`.

La pantalla Explorar permite seleccionar una biblioteca, navegar por carpetas,
filtrar el contenido de la carpeta actual y consultar los detalles de un
elemento. Las miniaturas `.duf.png` se muestran pequeñas junto al nombre del
asset; se cargan bajo demanda y la caché de memoria tiene un límite fijo.
La aplicación no hace un escaneo recursivo de toda la biblioteca al iniciar.

Esta primera entrega es de solo lectura: no mueve, renombra, instala ni elimina
archivos DAZ. La GUI Tkinter sigue disponible hasta que la nueva interfaz esté
probada y las funciones existentes se migren gradualmente.

## Pruebas

```powershell
python -m compileall -q core ui daz_manager.py daz_manager_gui.py daz_manager_qt.py
python -m unittest discover -s tests -v
```

Para ejecutar las pruebas Qt sin mostrar una ventana (por ejemplo, en CI):

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
```

## Seguridad de la librería

Daz Manager debe ejecutarse fuera de la librería de contenido. No muevas ni
renombres manualmente `data/` o `Runtime/Textures/`; las rutas de esos
recursos pueden estar referenciadas por archivos DAZ. Las futuras operaciones
de organización y transferencia se desarrollarán con vista previa y protección
de dependencias.

## Muestras y contenido de terceros

Los ZIP de muestra que ya existen en el repositorio se conservan sin cambios.
Antes de redistribuir el repositorio públicamente, revisa los derechos y
licencias de los archivos DAZ incluidos en esas muestras.
