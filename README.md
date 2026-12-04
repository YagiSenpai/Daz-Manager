# Daz Manager

Gestor de contenido para librerías de **DAZ Studio** en Windows.

Daz Manager conserva el flujo original de instalación y administración de assets.
La interfaz principal utiliza PySide6 con el tema Catppuccin Mocha y la familia de iconos Lucide Outline; la versión Tkinter se mantiene como respaldo histórico.

## Estado de la interfaz

La nueva GUI PySide6 conserva las cinco secciones de la aplicación original:

- **Instalar ZIP:** análisis de uno o varios ZIP, comparación con archivos existentes, opción de sobrescritura segura y registro de productos.
- **Detección manual:** crear una base de la librería, detectar archivos añadidos manualmente y conservarlos o enviarlos a cuarentena.
- **Productos:** conservar o desinstalar productos, ver ubicación en Daz Studio, verificar restos, buscar archivos, limpiar carpetas pendientes y reducir/restaurar texturas.
- **Cuarentena:** restaurar archivos, eliminar carpetas definitivamente o vaciar elementos antiguos.
- **Texturas:** escanear imágenes grandes, estimar ahorro y reducirlas con opción de cancelar.

La nueva GUI utiliza la paleta **Catppuccin Mocha** y cinco iconos **Lucide Outline** en las pestañas superiores. Los botones de acción conservan solo sus etiquetas de texto. Las pestañas se pueden reorganizar y el orden elegido queda guardado. En Productos, los nombres comerciales tienen prioridad y los elementos se ordenan primero por estado (En prueba antes que Conservado). Los árboles permanecen contraídos hasta que se expanden manualmente.
La lógica de negocio se conserva en `core/manager.py`. El código original Tkinter se mantiene como respaldo histórico en `archive/original-tkinter/`.

## Estructura

```text
core/
  manager.py             Motor de lógica y operaciones
ui/
  main_window.py         GUI Tkinter anterior
  qt_main_window.py      GUI PySide6 con Catppuccin Mocha y Lucide Outline
tests/                   Pruebas de estructura y GUI Qt
daz_manager.py           Adaptador compatible del motor
daz_manager_gui.py       Lanzador Tkinter anterior
daz_manager_qt.py        Lanzador de la nueva GUI PySide6
iniciar_ventana.bat      Lanzador principal PySide6
iniciar_ventana_tk.bat   Lanzador de respaldo Tkinter
requirements-gui.txt     Qt Essentials
daz_manager_datos/       Configuración y estado local
```

La carpeta local `daz_manager_datos/` se crea automáticamente al iniciar el programa. Contiene configuración, BASE, productos, diarios y respaldos; está excluida de Git y no debe copiarse desde el repositorio para actualizar la aplicación.

## Requisitos

- Windows 10/11 de 64 bits.
- Python 3.12 recomendado.
- PySide6 Essentials para la nueva GUI.
- Pillow es opcional y habilita el análisis y la reducción/restauración de texturas.
- Tkinter solo es necesario para la GUI antigua.

## Ejecutar la nueva GUI PySide6 (principal)

Puedes iniciar Daz Manager haciendo doble clic en:

```text
iniciar_ventana.bat
```

El lanzador comprueba si PySide6 está disponible y, si hace falta, instala
`requirements-gui.txt` antes de abrir la aplicación.

También puedes iniciarla manualmente:

```powershell
python -m pip install -r requirements-gui.txt
python daz_manager_qt.py
```

Para habilitar la reducción y restauración de texturas:

```powershell
python -m pip install Pillow
```

## Ejecutar la GUI Tkinter anterior

La versión anterior se conserva como respaldo. Inicia:

```text
iniciar_ventana_tk.bat
```

O ejecuta `python daz_manager_gui.py`.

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

## Descargar y actualizar sin instalar Git

No necesitas Git para utilizar Daz Manager.

1. Abre la [página principal del proyecto](https://github.com/YagiSenpai/Daz-Manager).
2. Pulsa el botón verde **Code**.
3. Selecciona **Download ZIP**.
4. Extrae el ZIP en una carpeta normal de Windows, fuera de tu biblioteca DAZ.
5. Ejecuta `iniciar_ventana.bat`.

Durante el desarrollo, descarga el ZIP de la rama de trabajo indicada en el Pull Request. `main` sigue siendo la rama principal; no uses una rama de desarrollo como versión definitiva hasta que se integre y se publique una Release.

Para actualizar, descarga el ZIP de la rama o Release que se indique. Extrae el código en la carpeta de la aplicación y conserva intacta tu carpeta local `daz_manager_datos`: nunca la reemplaces por una carpeta incluida en un ZIP de código.

## Respaldo e historial

- **Código original Tkinter:** copia histórica de solo código en [`archive/original-tkinter/`](archive/original-tkinter/). No es la versión recomendada para el uso diario.
- **Historial de cambios:** consulta [`CHANGELOG.md`](CHANGELOG.md) para ver problemas detectados, correcciones y Pull Requests asociados.
- **Versión de uso normal:** descarga siempre el ZIP de la rama `main`.

Las iteraciones problemáticas se documentan en el historial y en sus Pull Requests; no se presentan como versiones estables de descarga.

## Seguridad

Daz Manager debe ejecutarse fuera de la librería de contenido. No muevas ni
renombres manualmente `data/` ni `Runtime/Textures/`; las rutas de esos
recursos pueden estar referenciadas por archivos DAZ. La nueva GUI conserva
la protección de archivos compartidos y las operaciones reversibles mediante
cuarentena presentes en la versión original.

## Pruebas y contenido de terceros

Las pruebas generan ZIP sintéticos de forma temporal. El repositorio no distribuye bibliotecas DAZ, inventarios personales ni paquetes de productos de terceros.
