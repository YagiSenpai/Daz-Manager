# Copia de la base estable original

**Esta carpeta está preparada para recibir el código fuente de tu copia local estable.**

Sube aquí los archivos de la versión que confirmaste que funcionaba correctamente. La usaremos como referencia para comparar el método de instalación actual y recuperar cualquier comportamiento que se haya perdido.

## Archivos que debes subir

Sube los archivos de programa que pertenezcan a esa copia, conservando sus nombres:

- Todos los archivos `.py` del programa (por ejemplo, `daz_manager.py`, `daz_manager_gui.py`, `daz_reiniciar_libreria.py` si existen en esa versión).
- Los lanzadores `.bat` que utilices.
- Los archivos de dependencias, como `requirements.txt` o `requirements-gui.txt`, si existen.
- Los módulos y carpetas de código que esos archivos importen.
- Recursos necesarios para ejecutar la aplicación (iconos, imágenes de interfaz, plantillas), siempre que formen parte del programa.

**Es importante que sea la copia completa del programa estable**, no solo el archivo de la ventana. No renombres los archivos para adaptarlos a la versión actual.

## No subas datos de tu biblioteca DAZ

No incluyas:

- `daz_manager_datos/base.json` ni `base.anterior.json`.
- `config.json` si contiene rutas de tu equipo.
- Registros reales de `productos/`, contenido de `cuarentena/`, archivos pendientes o cachés.
- Inventarios CSV/TXT generados desde tu biblioteca.
- Carpetas de contenido DAZ como `People/`, `data/`, `Runtime/` ni archivos ZIP de assets.

La copia de respaldo debe conservar **el programa**, no los datos privados ni el contenido instalado de tu biblioteca.

## Cómo subir los archivos desde GitHub

1. Abre esta carpeta en GitHub.
2. Pulsa **Add file → Upload files**.
3. Arrastra los archivos de código de tu copia estable.
4. Si el proyecto tiene subcarpetas de módulos, conserva esa estructura al subirlas.
5. Confirma la carga con un mensaje como `Archive original stable baseline`.

Cuando termines, revisaré los archivos y compararé la instalación de la versión estable con la actual antes de proponer cambios al motor.

**No borres ni sobrescribas esta carpeta después de subirla** hasta que hayamos validado el respaldo.
