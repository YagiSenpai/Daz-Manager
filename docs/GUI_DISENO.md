# Diseño de la interfaz gráfica de Daz Manager

**Estado:** cinco flujos originales implementados en PySide6; pendiente validación final en Windows y biblioteca DAZ real.  
**Dirección visual:** minimalista, amigable y con la paleta Dracula UI de la versión anterior.

## 1. Objetivo

Daz Manager debe poder utilizarse sin conocimientos técnicos. La interfaz no
debe obligar al usuario a entender términos internos de DAZ Studio ni del motor.

Prioridades:

1. Que las tareas habituales se entiendan a la primera.
2. Conservar las funciones originales que ya resultan útiles.
3. Evitar errores y explicar qué ocurrirá antes de una operación delicada.
4. Mantener una interfaz rápida y con un consumo de memoria controlado.
5. Mostrar opciones avanzadas solo cuando sean relevantes.

## 2. Tecnología y apariencia

- **PySide6 con Qt Widgets.**
- Tema **Dracula UI**, utilizando como referencia la paleta de la GUI anterior:
  - Fondo: `#282a36`
  - Superficie: `#21222c`
  - Bordes: `#44475a`
  - Texto: `#f8f8f2`
  - Comentarios y texto secundario: `#6272a4`
  - Cian: `#8be9fd`
  - Verde: `#50fa7b`
  - Naranja: `#ffb86c`
  - Rosa: `#ff79c6`
  - Púrpura: `#bd93f9`
  - Rojo: `#ff5555`
  - Amarillo: `#f1fa8c`
- Tipografía de referencia: Consolas, con sustitución del sistema si no está disponible.
- No usar fondos animados, transparencias ni adornos que no ayuden a completar una tarea.
- Los únicos iconos de navegación deben aparecer en las cinco pestañas superiores. Los botones de acción usan texto sin iconos. Las miniaturas de assets son vistas previas y no forman parte del sistema de iconografía.

## 2.1. Alternativas visuales en evaluación

Dracula UI sigue siendo el tema activo. Las siguientes paletas son candidatas para comparar antes de implementar un selector de temas; no deben sustituir Dracula automáticamente.

| Tema | Fondo | Superficie | Texto | Acentos |
|---|---|---|---|---|
| **Dracula** (actual) | `#282a36` | `#21222c` | `#f8f8f2` | Púrpura `#bd93f9`, cian `#8be9fd`, rosa `#ff79c6` |
| **Tokyo Night** | `#1a1b26` | `#24283b` | `#c0caf5` | Azul `#7aa2f7`, violeta `#bb9af7`, cian `#7dcfff` |
| **Catppuccin Mocha** | `#1e1e2e` | `#181825` | `#cdd6f4` | Malva `#cba6f7`, azul `#89b4fa`, teal `#94e2d5` |
| **Nord** | `#2e3440` | `#3b4252` | `#eceff4` | Hielo `#88c0d0`, azul `#81a1c1`, acero `#5e81ac` |
| **One Dark** | `#282c34` | `#21252b` | `#abb2bf` | Azul `#61afef`, violeta `#c678dd`, verde `#98c379` |
| **Gruvbox Dark** | `#282828` | `#3c3836` | `#ebdbb2` | Amarillo `#fabd2f`, verde `#b8bb26`, rojo `#fb4934` |

### Estilos de iconos para las pestañas

- **Lucide / Tabler Outline:** líneas limpias, grosor uniforme y poco peso visual. Es la primera opción recomendada para conservar la estética minimalista de Dracula.
- **Material Symbols Rounded:** trazos redondeados y aspecto más suave.
- **Fluent UI Regular:** apariencia sobria y familiar en aplicaciones Windows.
- **Phosphor Regular:** formas geométricas amables, con variantes Regular, Bold y Duotone.

La propuesta inicial es utilizar una sola familia, iconos monocromáticos de 18–20 px y el color de acento únicamente en la pestaña activa. No mezclar familias ni aplicar iconos a botones. Los cinco símbolos deben representar, respectivamente, abrir paquete, detección/escaneo, productos, cuarentena y texturas.

## 3. Secciones principales

La GUI Qt debe migrar las cinco pestañas originales, no sustituirlas por un explorador independiente:

1. **Instalar ZIP:** seleccionar o arrastrar ZIP, analizar su contenido, comparar archivos, revisar diferencias, instalar, sobrescribir de forma recuperable o quitar archivos a cuarentena.
2. **Detección manual:** crear/actualizar la BASE, comparar la librería, detectar nuevos archivos, conservarlos como producto o enviarlos a cuarentena.
3. **Productos:** ver productos registrados, aceptar productos en prueba, desinstalar con protección de archivos compartidos, consultar ubicación en Content Library, verificar restos, buscar archivos, limpiar carpetas pendientes y reducir/restaurar texturas.
4. **Cuarentena:** consultar carpetas y contenido, restaurar, eliminar definitivamente y vaciar elementos antiguos por antigüedad.
5. **Texturas:** escanear Runtime/Textures, estimar ahorro, reducir en su ubicación y permitir cancelar la operación.

Los avisos de inicio sobre productos en prueba y cuarentena antigua se conservan.

## 4. Distribución visual

- Barra superior: ubicación de la librería y botón para cambiarla.
- Cinco pestañas originales con nombres reconocibles. El orden inicial es Instalar ZIP, Detección manual, Productos, Cuarentena y Texturas; se pueden arrastrar para reorganizarlas y la preferencia queda guardada en la configuración local.
- Instrucciones breves al principio de cada sección; no bloques extensos que consuman demasiado espacio.
- Lista/árbol central para productos y archivos. Los productos y sus carpetas aparecen contraídos por defecto y solo se expanden mediante acción manual.
- La lista Productos muestra primero los assets «En prueba», después los «Conservados» y, al final, registros sin estado conocido. Dentro de cada grupo se ordena por nombre comercial.
- Panel lateral de detalles y ubicación en Daz Studio, contextual y ocultable.
- Barra inferior para estado, progreso y cancelación de tareas largas.

## 5. Miniaturas

Las miniaturas sirven como **pistas visuales para identificar assets**; no deben dominar la pantalla.

- Mantener el nombre del asset visible.
- Usar imágenes pequeñas de referencia, no tarjetas o galerías grandes.
- Leer la miniatura lateral `.duf.png` solo cuando el usuario seleccione un archivo compatible.
- Si no existe miniatura, la interfaz debe seguir funcionando con el nombre y los detalles.
- No cargar todas las miniaturas al abrir la librería.
- La caché de miniaturas debe tener un límite explícito de memoria.

## 6. Rendimiento

- Mantener el motor de operaciones separado de la GUI.
- Ejecutar análisis ZIP, escaneos, comparación de BASE y operaciones de archivos fuera del hilo de la interfaz.
- Limitar la concurrencia de las tareas de interfaz.
- Utilizar listas/árboles con una cantidad de elementos controlada por vista.
- Evitar decodificar imágenes originales para mostrar vistas pequeñas.
- Dar estados claros de espera, finalización, error y cancelación.
- Evitar que dos operaciones de modificación de la librería se ejecuten simultáneamente.

No se asumirá que Qt consume menos memoria que Tkinter. Se medirá el consumo real en el equipo de uso habitual.

## 7. Migración y seguridad

- No retirar la GUI Tkinter hasta validar el reemplazo Qt.
- Mantener la misma configuración y los datos locales de `daz_manager_datos/`; esa carpeta no se versiona ni se sustituye al actualizar.
- No cambiar la lógica de instalación/desinstalación salvo que una corrección sea necesaria y esté probada.
- Las acciones de riesgo deben conservar confirmaciones claras.
- La sobrescritura de archivos debe crear y verificar el respaldo selectivo vinculado al manifiesto de instalación.
- Los archivos compartidos por otros productos registrados deben respetarse.

## 8. Validación

La primera revisión de Qt debe comprobar que las cinco secciones originales funcionan con los mismos tipos de entrada y resultados de la GUI anterior. Después se ajustarán densidad, tamaños, jerarquía visual, miniaturas y consumo de memoria a partir de capturas del equipo real.
