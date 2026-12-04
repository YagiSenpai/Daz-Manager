# Daz Manager — Aprendizajes del proyecto

*Documento vivo. Última actualización: 2026-12-03. Basado en el repositorio en el commit `04af802`.*

**Cómo leer las etiquetas de este documento**

| Etiqueta | Significado |
|---|---|
| **[Verificado]** | Comprobado leyendo archivos reales de las muestras del repositorio. |
| **[Aportado]** | Información que dio la persona que lleva el proyecto; no comprobada contra archivos o documentación de Daz. |
| **[Por verificar]** | Hipótesis o duda abierta. No debe darse por cierta. |

---

## 1. Objetivo

Convertir Daz Manager, hoy un instalador/desinstalador de assets basado en comparar fotos de la librería, en un **organizador y transferidor visual de librerías de Daz Studio** para Windows 10/11 (64 bits), portable y sin instalación.

Capacidades pedidas en la especificación:

- **Organizar y transferir:** explorador visual con miniaturas ajustables y árboles de carpetas de origen y destino. Mover o duplicar por lotes (arrastrar y soltar, o etiquetar y «Send to Target»). Transferir productos completos entre librerías, incluyendo Data, Textures y registros de instalación, y conservando las dependencias compartidas en la librería original. Soporta otros discos y recursos de red. Crear y renombrar carpetas y productos manteniendo las miniaturas asociadas.
- **Soporte de Smart Content de DAZ (opcional):** actualizar las rutas registradas tras mover o renombrar, para luego re-importar metadatos en Daz Studio. Copias de seguridad automáticas de los registros, con restauración individual o total.
- **Compatibilidad:** contenido instalado a mano o de terceros. Las operaciones básicas leen los archivos directamente, sin depender de la base de datos de DAZ. Aplicación portable, con la configuración junto al programa.
- **Desinstalar y limpiar:** desinstalación inteligente (archivos del producto, Data, Textures y metadatos), revisión detallada con tamaños y conteos, protección de archivos compartidos con escaneo opcional de toda la librería, quitar juntas otras versiones de una figura, limpieza de carpetas vacías y borrado estándar que deja Data y Textures intactos.
- **Buscar y verificar:** búsqueda por nombre, verificación de productos (dependencias que faltan o que están en otra librería), «Identify Figure» (para qué figura se hizo un contenido, con evidencia) y «Find Online».
- **Recuperación y control:** deshacer el último movimiento o duplicado (incluso tras reabrir el programa) y las etiquetas paso a paso, Papelera de Windows, historial de actividad, atajos configurables, interfaz ajustable con cuatro temas y accesibilidad de Windows.
- **Ayuda:** ayuda contextual con clic derecho y manual extenso (tutorial, referencia, guía de Smart Content, solución de problemas).

---

## 2. Estado actual del código

### 2.1 Archivos del repositorio

| Archivo | Qué es |
|---|---|
| `core/manager.py` (≈1.130 líneas) | Motor de lógica, sin depender de la interfaz. |
| `ui/main_window.py` (≈2.100 líneas) | GUI Tkinter anterior, trasladada durante la fase de separación. |
| `daz_manager.py` | Adaptador de compatibilidad que conserva el punto de entrada del motor. |
| `daz_manager_gui.py` | Adaptador que conserva el lanzador gráfico Tkinter anterior. |
| `ui/qt_main_window.py` | Nueva GUI PySide6 que migra las cinco secciones y operaciones originales con tema Dracula. |
| `daz_reiniciar_libreria.py` | Genera un inventario leyendo `Runtime/Support/*.dsx` y, de forma opcional, mueve todo el contenido de la librería a una carpeta de respaldo. |
| `iniciar_ventana.bat` | Lanzador. Intenta instalar `tkinterdnd2` y `pillow`. |
| `daz_manager_datos/` | Configuración (`config.json`), foto de la librería (`base.json`, `base.anterior.json`), un JSON por producto registrado (4 hoy) y el último informe. |
| `inventario_productos_20261123_…` (`.csv` y `.txt`) | Inventario de productos generado el 2026-11-23. |
| `App Screenshot/` | 5 capturas de la interfaz actual. |

### 2.2 Cómo funciona hoy

1. Se guarda una **foto (BASE)** de todos los archivos de la librería.
2. El usuario instala un asset a mano (copiando el ZIP).
3. El programa **compara** contra la BASE: lo nuevo es el asset. Se **conserva** (queda registrado como producto) o va a **cuarentena** (no se borra, se puede restaurar).
4. También desinstala desde el ZIP original o desde el producto registrado.

Pestañas de la ventana: *Instalar ZIP*, *Detección manual*, *Productos*, *Cuarentena*, *Texturas*. Otras funciones: arrastrar y soltar ZIP (con `tkinterdnd2`), reducción de texturas (con `pillow`), búsqueda de archivos, verificar restos, carpetas vacías y rutas largas de Windows (`\\?\`).

### 2.3 Distancia respecto a la especificación

| Especificación | Estado actual |
|---|---|
| Desinstalación inteligente y protección de archivos compartidos | Parcial: hay registro de productos y detección de archivos compartidos. |
| Limpiar carpetas vacías, buscar, verificar | Existen versiones básicas. |
| Leer archivos sin la base de datos de DAZ | Sí. |
| Rutas largas y movimiento entre discos | Sí. |
| Copia de seguridad de registros | Parcial (`base.anterior.json`). |
| Deshacer | Parcial (solo restaurar de la cuarentena). |
| Explorador visual con miniaturas y doble panel | No existe. |
| Transferir un producto con sus dependencias | No existe: falta leer qué Data y Textures usa cada `.duf`. |
| Actualizar Smart Content | No existe. |
| Identify Figure, Find Online, historial, atajos, temas, ayuda, manual | Casi nada (solo un enlace de búsqueda en el CSV). |
| Portable, sin instalación | Parcial: hoy requiere Python. |

---

## 3. Entorno de la persona usuaria

- **[Aportado]** Windows (el Explorador está en inglés y, por el aspecto, parece Windows 11). Usa **Python 3.12**.
- **[Verificado]** Una sola librería: `C:\Users\Public\Documents\My DAZ 3D Library`. Dice que no usa varias.
- **[Verificado]** Predomina el contenido instalado a mano: de unos 12.000 `.duf` solo hay 54 recibos `.dsx` en `Runtime/Support`.
- **Problema ya visto:** `py script.py` falló con *«The process has no package identity»* porque el lanzador `py` apuntó al acceso directo de la Microsoft Store (`WindowsApps\python3.exe`). Alternativas: `python script.py`, `py -3.12 script.py` o la ruta directa a `python.exe`. Si persiste, desactivar los alias de ejecución de aplicaciones de `python.exe` y `python3.exe`.
- **[Por verificar]** Versión de Daz Studio y si instala con DIM (Daz Install Manager).

---

## 4. Hallazgos a partir de las muestras

### 4.1 Qué muestras existen

- `Character_ligero.zip`, `Cloth_ligero.zip`, `Hair_ligero.zip`, `Pose_ligero.zip`: cuatro productos reales con los archivos pesados vaciados (0 bytes).
- `libreria_sombra.zip`: toda la estructura de la librería real (53.883 archivos, todos a 0 bytes) más `_listado.txt` con `ruta | bytes | fecha`.
- Se generaron con `crear_muestras_ligeras.py`. Regla de conservación: `.duf` y `.dsx` completos hasta 20 MB, `.dsf` hasta 3 MB y todo lo demás hasta 400 KB. Lo que supera el límite queda vacío con la misma ruta.

### 4.2 Los ZIP de productos no tienen un formato único **[Verificado]**

| Muestra | Carpeta contenedora | Raíz del contenido | Notas |
|---|---|---|---|
| Character | `Scarlett Toddler for Genesis 8 Female/` | `data/`, `People/`, `Runtime/`, `Documentation/` | Incluye un `Hair.rar` anidado (30 KB). |
| Cloth | ninguna | `Data/` (con **D** mayúscula), `People/`, `Runtime/`, `Documentation/` | Trae variantes para Genesis 3 y Genesis 8. |
| Hair | ninguna | `data/`, `People/`, `Documentation/` | **No incluye `Runtime/Textures`.** La persona usuaria lo confirmó. |
| Pose | `selfies-for-him-pose-pack/My Library/` | `People/Genesis 8 Female/Poses/…` y `People/Genesis 9/Poses/…` | Solo `.duf` y miniaturas. |

Consecuencias de diseño:

- Hay que **detectar la raíz de contenido** de cada ZIP (puede estar bajo una o dos carpetas contenedoras).
- Las rutas deben compararse **sin distinguir mayúsculas** (`Data` y `data`).
- Los archivos comprimidos anidados (`.rar` dentro de un ZIP) existen. Hay que decidir si se abren o se informan como «archivo anidado».

### 4.3 Formato de `.duf` y `.dsf` **[Verificado]**

- Son JSON, a menudo **comprimidos con gzip** (se reconocen por los bytes `1f 8b`). Proporción en las muestras: Cloth 49 de 49, Pose 41 de 41, Character 5 de 38 y Hair 0 de 51.
- Claves de primer nivel de un `.duf` de ropa: `file_version`, `asset_info`, `image_library`, `material_library`, `scene`.
- `asset_info.id` guarda la **ruta original** del archivo, codificada: `/People/Genesis%208%20Female/Clothing/EdArt3D/Fundoshi/Japanese_Fundoshi.duf`.
- Las dependencias están en los campos `url`, `image_file` y `uv_set`. Las rutas:
  - están codificadas (`%20` para el espacio),
  - empiezan por `/`,
  - pueden terminar en `#identificador`, que hay que quitar para obtener el archivo.
- Todas las referencias encontradas apuntan a **`/data/**.dsf`** y a **`/Runtime/Textures/**`**. No se halló ningún `.duf` que haga referencia a otro `.duf` ni a un script (`.dsa`).

### 4.4 Resolución de dependencias sobre las 4 muestras **[Verificado]**

Rutas únicas referidas, normalizadas a minúsculas y sin `#id`.

| ZIP | Referidas | Dentro del ZIP | Fuera del ZIP | Qué hay fuera |
|---|---|---|---|---|
| Cloth | 7 | 7 | 0 | Producto autocontenido. |
| Pose | 0 | 0 | 0 | Las poses no apuntan a archivos. |
| Character | 59 | 31 | 28 | Figura base Genesis 8 Female (DAZ 3D) y otros productos (Classic Bob Hair y OOT Hairblending, de outoftouch). |
| Hair | 50 | 2 | 48 | Texturas `Runtime/Textures/Prae/MiaHair/*.jpg` que no vienen en el ZIP. |

Esto demuestra que **leer los `.duf` y `.dsf` basta para saber qué Data y Textures usa un producto**, y para detectar dependencias que faltan o que pertenecen a otro producto.

### 4.5 Cómo es la librería real **[Verificado]**

- **53.883 archivos.** Por tipo: 20.014 `.png`, 17.457 `.dsf`, 12.092 `.duf`, 2.951 `.jpg`, 573 `.dhdm`, 274 `.dsa`, 148 `.dse`, 56 `.dsx` (54 de ellos en `Runtime/Support`), 42 `.ds`.
- **Carpetas de primer nivel** (archivos): `People` 26.673, `data` 19.039, `Runtime` 5.084, `Props` 1.905, `Shader Presets` 384, `Light Presets` 180, `aniBlocks` 156, `My Library` 102, `Scripts` 100, `Render Settings` 93, `Scenes` 80, `Documentation` 42, `Presets` 15, `ReadMe's` 9, `Scene Subsets` 9, `Render Presets` 4, `Scene Builder` 4, `Readme` 2, `Documents` 1.
  Nota: la librería **no** tiene carpetas llamadas `Environments`, `Lights` o `Shaders`; usa `Light Presets` y `Shader Presets`.
- **Contenido dentro de `Runtime`:** `Textures` 3.745, `People` 927, `data` 221, `Support` 162, `Runtime` 25 y `geometries` 4. No hay `Runtime/Libraries` (contenido Poser).
- **`Runtime/Support`:** 162 archivos: 54 `.dsx`, 53 `.dsa`, 50 `.jpg` y 5 `.png`. No hay `Manifest.dsx` ni `Supplement.dsx` allí; esos nombres aparecen en los ZIP de DIM, no en la librería ya instalada.
- **Instalaciones irregulares** que un organizador debe saber detectar:
  - una carpeta `My Library/` dentro de la propia librería (102 archivos),
  - `Runtime/Runtime/Support` (25 archivos),
  - `Runtime/People` con **425 `.duf` y 500 `.png`**,
  - `Runtime/data` con 221 `.dsf`,
  - varios nombres de documentación sueltos (`Readme`, `ReadMe's`, `ReadMe.txt`, `Documents`).

### 4.6 Miniaturas **[Verificado]**

Hay **dos convenciones** a la vez:

- `Nombre.duf.png`: 4.209 archivos.
- `Nombre.tip.png`: 5.985 archivos (imagen de ayuda emergente).
- Además hay miniaturas de carpeta, como `People/Genesis 8 Female/Hair/Prae.png` junto a la carpeta `Prae/`.

Al mover o renombrar un `.duf` hay que acompañar **todas** sus miniaturas. Cambiar `Nombre.duf` a `Otro.duf` implica renombrar también `Nombre.duf.png` a `Otro.duf.png` y `Nombre.tip.png` a `Otro.tip.png`.

### 4.7 Nombres y rutas **[Verificado]**

- 540 rutas contienen `&` y 6 contienen corchetes `[ ]`. Ninguna contiene `#` ni `%`.
- Ruta relativa más larga: 158 caracteres. Con el prefijo de la librería (≈43) quedan por debajo de 260, pero un destino con ruta más larga sí podría pasarse. Se mantiene el prefijo `\\?\`.

---

## 5. Reglas sobre qué carpetas se pueden tocar

### 5.1 Regla aportada **[Aportado]**

- **Intocables:** `data` y `Runtime`.
- **Libres:** el resto de carpetas visibles de la librería (`People`, `Props`, `Presets`, etc.). Son contenedores de los archivos de usuario (`.duf` y sus miniaturas), que se pueden mover, renombrar o agrupar.
- Libertades concretas: mover carpetas de productos (por ejemplo, sacar una prenda de `People\Genesis 8 Female\Clothing\AutorX\Vestido` y ponerla en `…\Clothing\Mis_Vestidos`), renombrar `.duf` junto con su miniatura y borrar archivos que no se usan (Readme, plantillas).
- Dos excepciones: la carpeta `Scripts` es mejor dejarla en su ruta original (un `.duf` puede ejecutar código que apunta a ella), y el contenido Poser antiguo (`.cr2`, `.pp2`, `.pz2`) vive en `Runtime\Libraries`, donde se pueden reorganizar `Character`, `Props` y `Pose` pero **no** `Runtime\Textures` ni `Runtime\Geometries`.

### 5.2 Lo que respaldan las muestras **[Verificado]**

En los 4 productos analizados, todo lo que un archivo de usuario referencia está en `/data/**.dsf` o en `/Runtime/Textures/**`. Eso coincide con la regla: *esas rutas se escriben dentro de los archivos y por eso no se pueden cambiar*. Muestra pequeña (4 productos, unos 180 archivos leídos): confirma la regla para estos casos, no la demuestra en general.

### 5.3 Matices y riesgos **[Por verificar]**

1. **`Runtime` no es homogéneo.** En esta librería `Runtime/People` contiene 425 `.duf` y 500 `.png`, y `Runtime/data` contiene 221 `.dsf`. Antes de aplicar «Runtime es intocable» hay que decidir qué subcarpetas lo son. Propuesta de partida: `Textures`, `geometries` y `Support` intocables; `People` y `data` dentro de `Runtime`, a investigar.
2. **`asset_info.id` guarda la ruta original.** No se sabe qué hace Daz Studio al encontrar un `.duf` movido cuyo `id` apunta a otra ubicación. Probar en Daz Studio con un archivo movido.
3. **Smart Content guarda rutas.** Tras mover o renombrar habrá que actualizar los registros y re-importar metadatos en Daz Studio (según la especificación). No se sabe todavía en qué archivos exactos viven esos registros más allá de `Runtime/Support`.
4. **Archivos que referencian a otros por ruta.** En las muestras no apareció ninguno. No se puede descartar en `Scripts` (23 `.dsa`, 10 `.dse`, 12 `.duf`), `Scene Subsets`, `Scenes` y `Presets`. El motor debe leer y avisar.
5. **Contenido Poser:** en esta librería hay 0 archivos en `Runtime/Libraries`, así que es prioridad baja.
6. **`data` y `Runtime/Textures` no se reorganizan nunca archivo por archivo.** Solo se tocan mediante operaciones de producto completo (transferir, desinstalar) que preserven la ruta relativa.

### 5.4 Reglas de seguridad propuestas para el programa

- Conjunto protegido: `/data/**`, `/Runtime/Textures/**`, `/Runtime/geometries/**`, `/Runtime/Support/**`. Nunca se renombran ni se mueven por separado.
- Todo lo demás es libre, con estas salvaguardas: mover o renombrar siempre acompaña **todas** las miniaturas, y antes de mover se avisa si el archivo está referenciado por otro.
- Las comparaciones de rutas no distinguen mayúsculas.

---

## 6. Decisiones

| Tema | Decisión | Estado |
|---|---|---|
| Lenguaje | Python. | Acordado. |
| Interfaz | **PySide6 con Qt Widgets**. Diseño minimalista, en español, fácil para usuarios no técnicos y con prioridad en bajo consumo. | Decisión confirmada el 2026-12-03. Principios en `docs/GUI_DISENO.md`; prototipo pendiente. |
| Estructura del código | Separar lógica (`core/`, sin interfaz) y ventana (`ui/`). | Implementada en `refactor/fase-1-estructura`; los archivos de la raíz se conservan como adaptadores compatibles. |
| Número de librerías | Una sola en el uso real; la transferencia entre librerías sigue en la especificación. | Acordado. |
| Organización y personalización | **En pausa** por petición de la persona usuaria (2026-12-03). No implementar todavía. | Acordado. |
| Muestras | Subir ZIP ligeros al repositorio (en una carpeta `muestras/`). | Acordado. |

---

## 7. Plan por fases

1. **Base del repositorio:** implementada en el PR de base `refactor/fase-1-estructura`: separación `core/` y `ui/`, adaptadores de compatibilidad, README, `.gitignore`, pruebas y CI. Pendiente de integrar en `main`.
2. **Nueva GUI PySide6:** prioridad actual. La dirección acordada es migrar los cinco flujos originales (Instalar ZIP, Detección manual, Productos, Cuarentena y Texturas), conservando el tema Dracula UI y las operaciones existentes. La primera implementación está en `ui/qt_main_window.py`; debe probarse y corregirse en el equipo real. Mantener Tkinter hasta validar la nueva GUI. Principios en `docs/GUI_DISENO.md`.
3. **Modelo de librería y resolución de dependencias:** leer `.duf`/`.dsf` (gzip o JSON), extraer referencias y clasificarlas (propias, de otro producto, ausentes).
4. **Motor de operaciones:** plan → vista previa → ejecución → diario persistente. De aquí salen deshacer, historial y Papelera.
5. **Desinstalación inteligente** sobre el motor, con escaneo opcional de toda la librería.
6. **Smart Content:** actualización opcional de registros con copia previa y restauración.
7. **Buscar, verificar, Identify Figure y Find Online.**
8. **Acabado:** atajos, temas, ayuda contextual, manual y empaquetado portable.

---

## 8. Pendientes y preguntas abiertas

1. Dos o tres `.dsx` reales de `Runtime/Support` (por ejemplo, el de `DAZ_3D_102030_dForce_SU_Towels…`), porque en la librería sombra están vacíos.
2. Validación visual y funcional de la GUI PySide6 completa en Windows, incluyendo las cinco secciones originales.
3. Versión de Daz Studio, uso de DIM y tamaño en GB de la librería.
4. Dónde guarda Daz Studio los datos de Smart Content y cómo se re-importan (verificar con archivos reales).
5. Qué es `Runtime/People` (425 `.duf`): ¿contenido mal instalado, o lo que corresponde a esa carpeta?
6. Efecto real de mover un `.duf` sobre `asset_info.id` y sobre Smart Content (probar en Daz Studio).
7. Hair (`Prae Mia Hair`): confirmar si las texturas vienen en otro paquete.
8. Idioma de la interfaz (hoy español; la especificación está en inglés).
9. Qué hacer con el flujo actual de ZIP, base y cuarentena: mantenerlo como pestaña secundaria o retirarlo.

---

## 9. Derechos de las muestras y limpieza del repositorio

- El repositorio es público. Los ZIP ligeros contienen **archivos reales de productos de terceros** (los `.duf`, los `.dsf` y miniaturas pequeños, y los textos de licencia). Se recomienda hacer el repositorio privado o retirarlos cuando ya no hagan falta.
- Mover las muestras a `muestras/` y quitar del repositorio `__pycache__/` y `daz_manager_gui.zip`.
- Límites de GitHub: la subida por web admite hasta 25 MB por archivo; desde Git, hasta 100 MB. No hace falta subir texturas ni los ZIP originales (de unos 250 MB).

---

## 10. Glosario

- **`.duf`:** archivo de usuario de Daz (escena, ropa, pelo, pose, material…). Es JSON, a menudo con gzip.
- **`.dsf`:** archivo de datos (geometría, morfs, UV…) que vive en `data`. También JSON, a menudo con gzip.
- **`.dsx`:** metadatos de producto en `Runtime/Support`. Formato exacto por verificar.
- **`.dsa`:** script de Daz.
- **Smart Content:** sistema de base de contenido de Daz Studio.
- **DIM:** Daz Install Manager.
- **`.tip.png`:** miniatura de ayuda emergente junto a un `.duf`.
- **Producto instalado a mano:** copiado a la librería sin pasar por DIM, por lo que no deja recibo.
