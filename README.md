# Daz Manager

Gestor de contenido para librerías de **DAZ Studio** en Windows.

El proyecto está evolucionando desde un instalador/desinstalador basado en
comparar el contenido de la librería hacia un organizador visual que pueda
identificar productos, resolver dependencias y realizar operaciones seguras.

## Estado actual

La aplicación todavía conserva el flujo existente de instalación desde ZIP,
detección manual, registro de productos, cuarentena, búsqueda y gestión de
texturas. El explorador visual de doble panel y las transferencias con
resolución de dependencias todavía no están implementados.

Consulta [APRENDIZAJES.md](APRENDIZAJES.md) para conocer las decisiones,
hallazgos técnicos, limitaciones y próximas fases.

## Estructura

```text
core/
  manager.py       Motor y lógica de negocio, sin dependencias de Tkinter
ui/
  main_window.py   Interfaz gráfica Tkinter
tests/             Pruebas de estructura y compatibilidad
daz_manager.py     Lanzador/puente compatible del motor
daz_manager_gui.py Lanzador/puente compatible de la interfaz
daz_reiniciar_libreria.py
iniciar_ventana.bat
daz_manager_datos/ Configuración y estado local de la aplicación
```

Los dos archivos de entrada de la raíz se conservan intencionadamente. Los
accesos directos, scripts y automatizaciones existentes pueden seguir usando
los nombres anteriores; la lógica real está separada dentro de `core/` y
`ui/`.

La ruta de `daz_manager_datos/` continúa en la raíz del proyecto para no
alterar la configuración, la BASE ni los registros que ya existen.

## Requisitos

- Windows 10/11 de 64 bits.
- Python 3.8 o posterior (el entorno de desarrollo documentado usa Python 3.12).
- Tkinter, incluido en las instalaciones habituales de Python para Windows.

Dependencias opcionales:

- `tkinterdnd2`: arrastrar y soltar archivos ZIP.
- `Pillow`: lectura y reducción de imágenes/texturas.

## Ejecución

Desde la carpeta del proyecto:

```powershell
python daz_manager_gui.py
```

También puedes iniciar el motor de consola:

```powershell
python daz_manager.py
```

El lanzador `iniciar_ventana.bat` se mantiene compatible con la estructura
anterior. Si el alias `py` de Windows apunta a Microsoft Store, usa
`python` o `py -3.12` con una instalación válida de Python.

## Pruebas

```powershell
python -m compileall -q core ui daz_manager.py daz_manager_gui.py
python -m unittest discover -s tests -v
```

## Seguridad de la librería

Daz Manager debe ejecutarse fuera de la librería de contenido. No muevas ni
renombres manualmente `data/` o `Runtime/Textures/`; las rutas de esos
recursos pueden estar referenciadas por archivos DAZ. Las nuevas operaciones
de organización y transferencia se desarrollarán en fases posteriores con
vista previa y protección de dependencias.

## Muestras y contenido de terceros

Los ZIP de muestra que ya existen en el repositorio se conservan sin cambios
en esta fase. Antes de redistribuir el repositorio públicamente, revisa los
derechos y licencias de los archivos DAZ incluidos en esas muestras.
