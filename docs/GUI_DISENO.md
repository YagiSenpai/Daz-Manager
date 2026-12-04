# Diseño de la interfaz gráfica de Daz Manager

**Estado:** primera pantalla PySide6 implementada en `ui/qt_explorer.py`; revisión visual y pruebas de uso pendientes.  
**Fecha:** 2026-12-03

## 1. Objetivo del diseño

Daz Manager debe poder utilizarse sin conocimientos técnicos. La interfaz no debe obligar a aprender cómo funciona internamente DAZ Studio ni el motor de la aplicación.

Prioridades, en este orden:

1. Que las tareas habituales se entiendan a la primera.
2. Evitar errores y explicar claramente qué va a ocurrir antes de una operación delicada.
3. Mantener una interfaz rápida, sencilla y con bajo consumo de memoria.
4. Conservar acceso a las herramientas avanzadas sin mostrarlas todas de golpe.

La interfaz será en español. Los nombres técnicos se reservarán para detalles, informes o información secundaria cuando realmente sean necesarios.

## 2. Tecnología elegida

- **PySide6 con Qt Widgets.**
- No se utilizará Qt Quick/QML para la primera versión.
- No se añadirá un motor web a la interfaz.
- El motor de operaciones seguirá independiente de la GUI.

Qt Widgets encaja con una aplicación de escritorio con navegación, árboles, listas, tablas y paneles. Se utilizará el sistema Model/View de Qt para presentar bibliotecas grandes sin crear un widget individual para cada archivo.

## 3. Estructura propuesta

### Navegación principal

Mantener pocas secciones, con nombres de acción o propósito claros:

- **Explorar:** buscar y examinar el contenido de la biblioteca. Será la pantalla inicial.
- **Instalar:** añadir contenido desde uno o varios ZIP.
- **Contenido instalado:** consultar y administrar productos reconocidos.
- **Recuperar archivos:** revisar y restaurar elementos enviados a la zona segura.
- **Texturas:** revisar y reducir el tamaño de imágenes.
- **Ajustes:** biblioteca seleccionada, preferencias y comportamiento de la aplicación.

Los términos internos «BASE», «cuarentena» y «dependencias» no deben ser etiquetas principales. Cuando sean imprescindibles, se explicarán con palabras sencillas.

### Pantalla Explorar

Distribución inicial:

- Barra superior: ubicación de la biblioteca, botón «Cambiar» y búsqueda.
- Panel izquierdo: árbol de carpetas.
- Panel central: lista compacta de assets. Cada fila muestra una miniatura pequeña como pista visual junto al nombre; el nombre y la información textual siguen siendo lo principal. No se utilizará una galería de imágenes grandes como vista predeterminada.
- Panel de detalles: oculto hasta seleccionar un elemento; se podrá mostrar u ocultar.
- Barra inferior: estado de la tarea actual, progreso y cancelación cuando corresponda.

La pantalla debe priorizar el contenido y no los adornos. No mostrar estadísticas, gráficos o paneles vacíos que no ayuden a completar una tarea.

### Acciones y flujos

- Una acción principal claramente identificable por pantalla.
- Las acciones secundarias aparecerán solo cuando haya una selección válida.
- Las operaciones complejas se dividirán en pasos breves: elegir, revisar y ejecutar.
- Antes de mover, instalar o retirar archivos, mostrar un resumen comprensible: qué se va a tocar, cuántos elementos y dónde.
- Las acciones irreversibles deben identificarse y confirmarse con claridad.
- Los estados vacíos deben explicar qué se puede hacer a continuación.
- Los iconos importantes siempre irán acompañados de texto; no depender de iconos ambiguos.

## 4. Apariencia

- Diseño minimalista, ordenado y consistente.
- Tipografía legible y tamaños cómodos.
- Espaciado suficiente para distinguir grupos de acciones.
- Paleta neutra con un color de acento reservado a acciones principales y estados importantes.
- Contraste accesible y navegación completa con teclado.
- Evitar animaciones decorativas, fondos animados, transparencias, sombras intensas y tarjetas innecesarias.
- No se fija todavía un tema claro u oscuro obligatorio; se probará una apariencia neutral y se decidirá con el prototipo.

## 5. Rendimiento y consumo

La interfaz debe poder manejar la biblioteca de referencia, que contiene aproximadamente 12.000 archivos .duf y miles de miniaturas, sin cargar todo su contenido gráfico de una sola vez.

### Reglas técnicas

1. **Model/View de Qt:** utilizar modelos y vistas como QTreeView, QListView y, cuando sea apropiado, QTableView. No crear miles de widgets individuales.
2. **Carga diferida:** explorar carpetas bajo demanda. No recorrer recursivamente toda la biblioteca al abrir la ventana si la tarea actual no lo requiere.
3. **Miniaturas discretas:** cada asset puede mostrar una imagen pequeña (tamaño inicial a evaluar: unos 40–48 px) junto a su nombre, suficiente para reconocer ropa, pelo, poses o figuras. No deben ocupar tarjetas grandes ni reducir innecesariamente la cantidad de resultados visibles. El nombre siempre permanece legible.
4. **Miniaturas bajo demanda:** cargar solo las imágenes visibles o próximas a mostrarse. Leer versiones escaladas y no decodificar originales grandes cuando no sea necesario. No recorrer los archivos buscando miniaturas de toda la librería al abrir la aplicación.
5. **Caché limitada:** utilizar una caché de miniaturas con límite de memoria y política de expulsión; no acumular todas las imágenes vistas durante la sesión.
6. **Fallback sencillo:** cuando un archivo no tenga miniatura, mostrar un icono neutro según el tipo de archivo. La ausencia de imagen no debe impedir ver o utilizar el asset.
7. **Trabajo en segundo plano:** exploraciones, lectura de metadatos y operaciones de archivos se ejecutarán fuera del hilo de la interfaz. Usar un grupo de hilos con concurrencia limitada y permitir cancelar tareas largas.
8. **Actualizaciones seguras:** los resultados se enviarán al hilo principal para actualizar los modelos y controles gráficos.
9. **Búsqueda eficiente:** filtrar los datos disponibles sin reconstruir toda la interfaz en cada pulsación.
10. **Sin trabajo duplicado:** reutilizar resultados de exploraciones mientras sigan vigentes y refrescar solo cuando sea necesario.

No se asumirá que PySide6 consume menos memoria que Tkinter. La migración tiene un coste inicial de runtime; se medirá el consumo real del prototipo y se optimizará antes de sustituir la GUI anterior.

## 6. Límites de la primera entrega GUI

La primera entrega debe ser un prototipo funcional de la estructura visual:

- Ventana principal PySide6 y pantalla Explorar implementadas en `ui/qt_explorer.py`.
- Árbol lateral de carpetas y lista de contenido mediante `QFileSystemModel`.
- Búsqueda limitada a la carpeta abierta.
- Panel de detalles oculto hasta seleccionar un elemento.
- Miniaturas `.duf.png` de 44 px cargadas en segundo plano, con dos trabajadores y caché acotada.
- Lanzador independiente `daz_manager_qt.py` y acceso rápido `iniciar_ventana_qt.bat`.
- Pruebas iniciales añadidas; ejecución en CI pendiente para el nuevo prototipo.
- Revisión visual y pruebas de uso con la librería real todavía pendientes.

No se conectarán todavía operaciones nuevas de organización, transferencia ni resolución de dependencias. Las operaciones existentes se migrarán gradualmente, sin retirar la GUI Tkinter hasta que la alternativa esté probada.

## 7. Criterios de aceptación

- Una persona que no conozca el código puede identificar dónde explorar e instalar contenido.
- Las acciones principales tienen nombres claros y no requieren interpretar iconos.
- La ventana sigue respondiendo mientras se realizan exploraciones largas.
- Las miniaturas se cargan progresivamente y la memoria de caché permanece acotada.
- El árbol no obliga a escanear toda la librería para abrir una carpeta.
- Los errores explican qué sucedió y qué puede hacer la persona usuaria.
- El consumo de memoria, tiempo de inicio y fluidez se miden con la biblioteca de referencia antes de dar por terminada la migración.

## 8. Orden de trabajo acordado

1. Completar y revisar la separación de core/ y ui/ en el PR de base.
2. Construir el prototipo de GUI PySide6 con estos principios.
3. Migrar las funciones existentes que se decida conservar.
4. Después continuar con el lector de dependencias .duf/.dsf y las siguientes fases del motor.


## 9. Revisión de la GUI anterior

Se revisaron las cinco capturas de `App Screenshot/` (Instalar ZIP, Detección manual, Productos, Cuarentena y Texturas).

Elementos que conviene conservar:
- Barra superior con la ubicación de la librería y opción para cambiarla.
- Secciones separadas por tarea, evitando mezclar instalación, productos y recuperación.
- Área central amplia para listas y resultados.
- Panel lateral para detalles y ubicación, pero plegable o contextual.
- Barra inferior con estado, progreso y cancelación cuando exista una tarea activa.
- Apariencia oscura sobria como referencia inicial, sin asumir que el tema Dracula actual deba copiarse exactamente.

Oportunidades de simplificación:
- Reducir el espacio que ocupan las instrucciones permanentes; usar una frase breve de orientación y ayuda contextual cuando se necesite.
- Evitar que el panel de detalles reserve espacio si no hay una selección.
- Agrupar las acciones principales y mostrar las acciones contextuales solo cuando correspondan.
- Mantener nombres de tareas claros, evitando términos internos como «BASE» en los controles principales.

## 10. Política visual de miniaturas

Las miniaturas son **ayudas de identificación**, no contenido protagonista.

- La vista inicial será una lista detallada compacta, con miniatura pequeña y nombre en cada fila.
- El tamaño inicial a probar será aproximadamente 40–48 px, sujeto a pruebas de legibilidad y densidad.
- Mostrar la imagen junto al nombre para que nombres parecidos o poco descriptivos puedan distinguirse visualmente.
- No convertir la vista predeterminada en una cuadrícula de tarjetas grandes.
- Mantener visibles muchos resultados a la vez, sin hacer que el usuario tenga que desplazarse continuamente.
- Utilizar las miniaturas existentes de los assets cuando estén disponibles. La convención `.duf.png` es candidata natural para la vista principal; las imágenes `.tip.png` se podrán reservar para ayuda contextual u otros usos que se confirmen más adelante.
- Si no existe miniatura, mostrar un icono neutro por tipo de archivo.
- La miniatura nunca reemplaza el nombre, la ruta ni la información textual.
- Cargar miniaturas en segundo plano y solo cuando la fila vaya a mostrarse. Mantener una caché limitada.

