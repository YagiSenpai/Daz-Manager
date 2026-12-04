# Daz Manager

Gestor de contenido para librerías de **DAZ Studio** en Windows.

Daz Manager conserva el flujo original de instalación y administración de assets
y está migrando su interfaz desde Tkinter hacia PySide6.

## Estado de la interfaz

La nueva GUI PySide6 conserva las cinco secciones de la aplicación original:

- **Instalar ZIP:** análisis de uno o varios ZIP, comparación con archivos existentes, opción de sobrescritura segura y registro de productos.
- **Detección manual:** crear una base de la librería, detectar archivos añadidos manualmente y conservarlos o enviarlos a cuarentena.
- **Productos:** conservar o desinstalar productos, ver ubicación en Daz Studio, verificar restos, buscar archivos, limpiar carpetas pendientes y reducir/restaurar texturas.
- **Cuarentena:** restaurar archivos, eliminar carpetas definitivamente o vaciar elementos antiguos.
- **Texturas:** escanear imágenes grandes, estimar ahorro y reducirlas con opción de cancelar.

Se conserva la lógica de negocio en `core/manager.py`. La interfaz Tkinter anterior
sigue disponible mientras se valida la migración Qt.

## Estructura

```text
core/
  manager.py             Motor de lógica y operaciones
ui/
  main_window.py         GUI Tkinter anterior
  qt_main_window.py      Nueva GUI PySide6 con las cinco secciones originales
tests/                   Pruebas de estructura y GUI Qt
daz_manager.py           Adaptador compatible del motor
daz_manager_gui.py       Lanzador Tkinter anterior
daz_manager_qt.py        Lanzador de la nueva GUI PySide6
daz_reiniciar_libreria.py
iniciar_ventana.bat      Lanzador Tkinter
iniciar_ventana_qt.bat   Lanzador PySide6
requirements-gui.txt     Qt Essentials
daz_manager_datos/       Configuración y estado local
```

La carpeta `daz_manager_datos/` permanece en la raíz para conservar las rutas
actuales de configuración, BASE y productos registrados.

## Requisitos

- Windows 10/11 de 64 bits.
- Python 3.12 recomendado.
- PySide6 Essentials para la nueva GUI.
- Pillow es opcional y habilita el análisis y la reducción de texturas.
- Tkinter sigue siendo necesario únicamente para la GUI antigua.

## Ejecutar la GUI PySide6

Instala Qt Essentials:

```powershell
python -m pip install -r requirements-gui.txt
```

Inicia la aplicación completa:

```powershell
python daz_manager_qt.py
```

También puedes utilizar `iniciar_ventana_qt.bat`.

Para habilitar la reducción y restauración de texturas:

```powershell
python -m pip install Pillow
```

## Ejecutar la GUI Tkinter anterior

```powershell
python daz_manager_gui.py
```

O utiliza `iniciar_ventana.bat`.

## Pruebas

```powershell
python -m compileall -q core ui daz_manager.py daz_manager_gui.py daz_manager_qt.py
python -m unittest discover -s tests -v
```

Las pruebas de Qt pueden ejecutarse sin mostrar ventanas configurando:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
```

## Seguridad

Daz Manager debe ejecutarse fuera de la librería de contenido. No muevas ni
renombres manualmente `data/` ni `Runtime/Textures/`; las rutas de esos
recursos pueden estar referenciadas por archivos DAZ. La nueva GUI conserva
la protección de archivos compartidos y las operaciones reversibles mediante
cuarentena presentes en la versión original.

## Muestras y contenido de terceros

Los ZIP de muestra existentes se conservan. Antes de redistribuir públicamente
el repositorio, revisa los derechos y licencias de los archivos DAZ incluidos.
