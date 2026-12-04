# Daz Manager — acuerdos funcionales y plan técnico

**Fecha de consolidación:** 4 de diciembre de 2026  
**Documento de referencia para continuar el desarrollo**  
**Repositorio:** [YagiSenpai/Daz-Manager](https://github.com/YagiSenpai/Daz-Manager)  
**Rama revisada:** main  
**Commit de referencia del código revisado:** 6c4dea9faada41600db77da0a71fe74be76c4e74

> Este documento consolida las decisiones y criterios acordados durante la conversación. No significa que las mejoras descritas ya estén implementadas. Las secciones de diseño expresan el comportamiento esperado; los hallazgos técnicos describen el estado observado en el código revisado.

---

## 1. Objetivo principal del programa

Daz Manager debe seguir siendo una aplicación sencilla, ligera y fiable para instalar y administrar assets de DAZ Studio.

Su función prioritaria es tomar un paquete ZIP, identificar su contenido, colocarlo en las rutas correctas de la biblioteca DAZ y llevar un registro preciso de los cambios realizados. Después, el usuario debe poder probar el asset en DAZ Studio y decidir si lo conserva o lo descarta.

**La prioridad no es crear un organizador avanzado de bibliotecas.** La clasificación, reorganización y administración avanzada de grandes colecciones quedan fuera del alcance inmediato. Se podrán estudiar más adelante, sin complicar el instalador actual.

### Principios que deben guiar el desarrollo

- Simplicidad: cada función debe resolver una necesidad real del flujo de instalación.
- Seguridad: nunca sobrescribir o eliminar un archivo sin conocer y proteger previamente su estado.
- Trazabilidad: registrar qué archivos se instalaron, reemplazaron, conservaron o restauraron.
- Reversibilidad: una instalación en prueba debe poder deshacerse de forma fiable.
- Integridad: un fallo de respaldo o de instalación no debe dejar una operación parcialmente aplicada sin control.
- Rapidez: evitar lecturas y recorridos innecesarios de toda la biblioteca.
- Transparencia: mostrar al usuario qué se va a modificar antes de hacerlo.

## 2. Alcance de la interfaz

La interfaz gráfica debe permitir probar la experiencia completa de instalación, no ser una demostración reducida. Se quiere conservar la funcionalidad que ya existía en la aplicación original y mantener un estilo visual coherente; en la iteración actual se adopta **Catppuccin Mocha** con iconos **Lucide Outline**.

Los flujos que ya contempla la interfaz actual son:

1. Instalación y análisis de paquetes ZIP.
2. Detección manual de cambios en la biblioteca mediante la base.
3. Consulta, verificación y administración de productos registrados.
4. Cuarentena, restauración y eliminación definitiva de elementos.
5. Análisis y reducción de texturas.

La prioridad funcional sigue siendo la instalación segura de assets. No se deben añadir sistemas de organización complejos durante esta fase.

La interfaz debe mantener su capacidad de respuesta durante los análisis y operaciones largas e informar del progreso. La incidencia de carga indefinida de la biblioteca reportada durante el desarrollo fue corregida; no se considera una tarea pendiente ni debe reabrirse sin una regresión reproducible. Se conserva la prueba de aceptación con una biblioteca grande para vigilar que no reaparezca.

## 3. Flujo de instalación esperado

La instalación debe tratarse como una operación controlada, con una fase de análisis previa y un registro por paquete.

### 3.1. Análisis y planificación

Al seleccionar un ZIP, Daz Manager debe:

1. Abrir y validar el archivo.
2. Leer los metadatos disponibles del paquete.
3. Analizar su estructura y determinar qué archivos pertenecen realmente al contenido instalable.
4. Resolver la ruta final de cada archivo dentro de la biblioteca.
5. Comparar cada destino con el archivo que ya existe, si lo hay.
6. Mostrar un resumen antes de modificar la biblioteca.

Cada archivo debe clasificarse, como mínimo, en uno de estos estados:

| Estado | Significado | Comportamiento |
|---|---|---|
| Nuevo | No existe en el destino | Se puede instalar |
| Idéntico | Ya existe y su contenido coincide | No se vuelve a copiar ni se considera propiedad nueva del producto |
| Diferente | Existe, pero su contenido no coincide | Solo se reemplaza con autorización y respaldo previo |
| No compatible / ambiguo | No se puede determinar un destino seguro | Se informa y no se instala automáticamente |

Si todos los archivos son idénticos, no hay nada que instalar. El botón de instalación debe permanecer desactivado y la interfaz debe explicar por qué.

Si se seleccionan varios ZIP, el análisis también debe detectar rutas de destino duplicadas entre paquetes. No debe dejar que el orden accidental de los trabajos determine qué producto sobrescribe al otro.

### 3.2. Ubicación de los archivos

Daz Manager debe respetar la estructura de contenido de DAZ Studio:

- Una carpeta contenedora llamada Content debe tratarse como envoltorio cuando corresponda; no debe terminar instalada como una carpeta Content dentro de la biblioteca.
- Las rutas de People deben quedar bajo People.
- Las rutas de Runtime deben quedar bajo Runtime.
- Las rutas de data deben quedar bajo data.
- Los demás directorios reconocidos deben conservar su ruta relativa correcta.
- Las carpetas desconocidas o ambiguas no deben copiarse a la raíz de la biblioteca por defecto. Deben mostrarse para revisión.

Ejemplos conceptuales:

- Content/People/... → People/...
- Content/Runtime/... → Runtime/...
- Content/data/... → data/...
- People/... → People/...
- Runtime/... → Runtime/...

El instalador debe preservar las rutas internas de los archivos. No debe aplanar carpetas ni mover elementos basándose únicamente en el nombre del archivo.

### 3.3. Respaldo de archivos reemplazados

Cuando un destino ya exista y tenga contenido diferente:

1. Crear una **copia** del archivo original en el área de respaldos de la instalación.
2. Mantener su ruta relativa para poder restaurarlo sin ambigüedad.
3. Verificar que la copia se haya creado correctamente y que coincida con el original.
4. Solo después de verificar el respaldo permitir el reemplazo.

El respaldo debe ser selectivo: **solo se respaldan los archivos que esa instalación vaya a reemplazar**. No se debe copiar la biblioteca entera.

Si falla la copia o la verificación de un solo respaldo requerido, se debe detener la operación antes de sobrescribir cualquier archivo afectado. No basta con informar del error y continuar.

La cuarentena existente puede seguir siendo útil para retirar archivos o gestionar elementos descartados, pero no debe confundirse con este respaldo de reemplazo. Para poder restaurar el estado anterior de una instalación, el original debe permanecer protegido como copia vinculada a su manifiesto.

### 3.4. Escritura y verificación

Una vez preparados y verificados todos los respaldos:

1. Copiar los archivos previstos.
2. Escribir primero en archivos temporales y sustituir el destino de forma controlada.
3. Verificar los archivos resultantes.
4. Registrar los resultados por archivo.
5. Si falla una parte de la instalación, ejecutar una reversión controlada de los cambios de esa operación.

La reversión de una instalación incompleta debe retirar los archivos nuevos que sí se hayan escrito y restaurar los originales reemplazados, siempre comprobando que no hayan sido modificados externamente durante la operación.

La verificación debe considerar que algunas opciones pueden transformar una textura durante la instalación. Por ello, cuando se aplique compresión o reducción, deben distinguirse el hash del archivo original del ZIP y el hash real del archivo instalado.

### 3.5. Estado «En prueba»

Después de una instalación satisfactoria, el producto queda en estado **En prueba**. El usuario debe poder abrir DAZ Studio y comprobar que el asset funciona correctamente.

La duración debe ser configurable. La interfaz actual usa siete días como valor predeterminado, pero el período no debe convertirse en una decisión irreversible: el usuario decide cuándo conservar o descartar el asset.

**Conservar:** registra el producto como instalado y aceptado, y actualiza la base únicamente en ese momento cuando corresponda.

**Descartar:** desinstala los archivos que pertenecen a esa instalación y restaura las versiones anteriores de los archivos reemplazados.

No se debe actualizar la base de la biblioteca inmediatamente después de copiar un ZIP en estado de prueba. Hacerlo puede ocultar los cambios que precisamente deben poder revertirse.

## 4. Registros y modelo de datos

Deben distinguirse tres responsabilidades:

### 4.1. Manifiesto de una instalación

Cada intento de instalación debe tener un registro propio, incluso mientras el producto esté en prueba. Puede almacenarse en una estructura equivalente a:

- Identidad de la instalación.
- Nombre comercial y metadatos del paquete.
- Nombre y ubicación del ZIP de origen.
- Fecha de instalación y estado actual.
- Huella del ZIP.
- Lista de archivos y rutas relativas.
- Resultado de cada archivo: nuevo, idéntico, reemplazado, omitido o fallido.
- Hash y tamaño del archivo de origen.
- Hash y tamaño del archivo instalado.
- Ubicación del respaldo del archivo previo, cuando exista.
- Información de otros productos que compartan ese archivo.

El manifiesto es la referencia principal para saber qué hizo exactamente una instalación y cómo revertirla.

### 4.2. Registro de productos

El registro de productos debe identificar los assets que el usuario ha decidido conservar, además de los que estén temporalmente en prueba si la interfaz necesita mostrarlos.

No debe inferirse que un producto está correctamente instalado solo porque algunos archivos del ZIP ya estén presentes en la biblioteca. Debe existir una identidad y un registro de instalación que permitan saber qué paquete se gestionó.

### 4.3. BASE

BASE mantiene su función de fotografía o referencia de la biblioteca y sirve para la detección manual de cambios.

No debe sustituir al manifiesto de cada instalación ni utilizarse como único mecanismo de respaldo y desinstalación. Tampoco debe modificarse antes de que el usuario confirme que conserva el asset.

## 5. Archivos DSX: tratamiento acordado

Los archivos DSX no deben tratarse todos de la misma manera. Es fundamental distinguir los archivos de control del paquete de los metadatos que forman parte del contenido de DAZ Studio.

### 5.1. Manifest.dsx en la raíz del paquete

El Manifest.dsx del paquete es un manifiesto de instalación de DAZ Install Manager. Puede contener:

- GlobalID.
- Entradas File.
- Rutas y destinos mediante atributos como TARGET.
- Acciones mediante ACTION.
- Valores mediante VALUE.

No es simplemente un archivo descriptivo. Puede indicar cómo debe instalarse cada elemento.

Para una primera implementación segura, se propone interpretar las entradas de instalación de contenido que se puedan resolver y validar. Como alcance inicial:

- Admitir ACTION=Install con TARGET=Content, mapeando el contenido a la raíz de la biblioteca.
- Comprobar que las rutas referenciadas existan realmente en el ZIP.
- Validar y normalizar las rutas antes de permitir su escritura.
- Rechazar rutas que escapen de la biblioteca.
- Si el paquete contiene acciones o destinos que la aplicación todavía no soporta, informar y bloquear la instalación de ese paquete hasta que exista un tratamiento seguro.

No se deben ejecutar comandos ni reproducir acciones arbitrarias de DIM. En particular, acciones como Execute o SetVariable y destinos como Application o Temp quedan fuera del soporte inicial. No deben ignorarse silenciosamente si su presencia puede cambiar el significado de la instalación.

La lectura debe centrarse en el Manifest.dsx de la raíz del ZIP, no en cualquier archivo que casualmente tenga ese nombre dentro de una subcarpeta.

### 5.2. Supplement.dsx en la raíz del paquete

El Supplement.dsx complementa la identidad y los metadatos del producto. Puede aportar campos como:

- ProductName.
- ProductStoreIDX.
- ProductFileGuid.
- ProductTags.
- InstallTypes.

El programa actual obtiene ProductName de forma limitada, pero todavía no interpreta todos estos campos.

La identidad no debe depender únicamente del nombre comercial. Se deben considerar conjuntamente los identificadores disponibles:

- GlobalID del Manifest.dsx.
- ProductStoreIDX del Supplement.dsx, cuando exista.
- SKU y número de parte derivados del nombre del paquete IM, cuando proceda.
- ProductFileGuid como dato auxiliar de identificación de paquete o revisión, teniendo en cuenta que DAZ indica que este campo se ignora en Supplement.dsx embebidos. Daz Manager lo conserva como metadato, pero no lo trata por sí solo como identidad definitiva.
- SHA-256 del ZIP para identificar exactamente el archivo de paquete recibido.

Un campo ausente no debe invalidar automáticamente un paquete. Se debe usar la información disponible y dejar explícito cuándo la identidad es incompleta o ambigua.

### 5.3. Runtime/Support/*.dsx

Los DSX que se encuentren dentro de Runtime/Support son diferentes: son metadatos de DAZ Studio, usados, entre otras cosas, para productos, assets y Smart Content.

**Estos archivos sí forman parte del contenido que debe instalarse y conservarse.** No se deben descartar por tener extensión DSX ni por llamarse Manifest.dsx o Supplement.dsx dentro de otra ruta.

La exclusión de los manifiestos de control debe limitarse a sus ubicaciones de control en la raíz del paquete y no aplicarse indiscriminadamente por nombre base.

### 5.4. Manifest.dsx del paquete frente al Install Manifest de DIM

Hay dos conceptos distintos:

- El Manifest.dsx que viene dentro del ZIP describe instrucciones de instalación del paquete.
- El Install Manifest que DIM genera después de instalar un paquete se guarda en su archivo/archivo de manifiestos configurado y registra datos de la instalación realizada, como ubicación, fechas y archivos.

Daz Manager no necesita imitar el formato interno del Install Manifest de DIM. Puede mantener su propio manifiesto, siempre que registre de forma fiable los archivos instalados, sus destinos, los respaldos y el estado de la operación.

## 6. Identidad del producto, reparación y actualizaciones

La comparación de archivos debe complementarse con la identidad del producto:

- **Producto registrado y contenido intacto:** ofrecer acciones como verificar, reparar, reinstalar o desinstalar según corresponda.
- **Producto registrado, pero con archivos ausentes:** ofrecer reparar los archivos que faltan desde el ZIP original.
- **Producto registrado, pero con archivos modificados:** mostrar los cambios y respaldar el estado actual antes de reparar o reemplazar.
- **Archivos presentes pero sin producto registrado:** no asumir que pertenecen a un producto gestionado. Se puede ofrecer registrar el producto sin copiar los archivos, o presentar una instalación normal con revisión de conflictos. No se debe habilitar una desinstalación automática como si Daz Manager conociera su origen.
- **Paquete con identidad coincidente y versión/huella diferente:** tratarlo como posible actualización y mostrar una vista previa de las diferencias antes de aplicar cambios.

Un registro de producto debe poder distinguir los archivos realmente instalados por él de los archivos que ya eran idénticos en la biblioteca antes de la operación.

## 7. Desinstalación, restauración y archivos compartidos

La desinstalación no debe borrar indiscriminadamente todas las rutas listadas en un ZIP.

- Los archivos nuevos instalados por el producto pueden retirarse si siguen siendo la versión que Daz Manager instaló.
- Los archivos reemplazados deben recuperar su versión anterior desde el respaldo asociado.
- Los archivos que ya existían idénticos antes de la instalación no deben considerarse propiedad exclusiva del nuevo producto.
- Si otro producto registrado comparte un archivo, no se debe retirar mientras siga siendo necesario para ese otro producto.
- Si un archivo fue modificado por el usuario, por DAZ Studio o por otro proceso después de la instalación, no se debe borrar ni reemplazar silenciosamente. Se debe detectar la diferencia y solicitar una decisión o conservarlo.
- Las carpetas solo deben eliminarse cuando queden vacías y se pueda demostrar que la operación las dejó vacías. Nunca se deben borrar carpetas preexistentes ajenas.

El uso de hash o de una verificación equivalente permite comprobar si el archivo actual sigue coincidiendo con la versión que el programa instaló.

## 8. Hallazgos técnicos en el código revisado

Los siguientes puntos se observaron al revisar la rama main indicada al inicio del documento. Deben tenerse presentes al planificar la siguiente modificación.

### 8.1. Tratamiento de DSX

La implementación inicial tenía dos defectos: excluía por nombre base cualquier archivo llamado Manifest.dsx o Supplement.dsx, incluso dentro de Runtime/Support, y buscaba metadatos DSX en cualquier subcarpeta.

En la rama de trabajo `fix/dsx-root-manifest-handling` se incorporó una primera corrección:

- Los archivos de control se reconocen únicamente cuando Manifest.dsx o Supplement.dsx están en la raíz del ZIP.
- Los DSX anidados, incluidos Runtime/Support/Manifest.dsx y Runtime/Support/Supplement.dsx, se conservan como contenido instalable.
- Si existe Manifest.dsx en la raíz, se lee como XML y las entradas File se resuelven explícitamente. El soporte inicial admite ACTION=Install y TARGET=Content.
- Supplement.dsx con InstallTypes ausente o Content puede continuar. Los tipos Software, Plugin y cualquier valor desconocido bloquean el paquete, porque requieren una ruta de instalación que todavía no está soportada.
- Se comprueba que las rutas sean relativas, no contengan traversal, correspondan a archivos existentes en el ZIP y no creen destinos duplicados.
- Acciones, destinos, elementos o atributos de plataforma/arquitectura no soportados bloquean el análisis del paquete. No se ejecutan comandos ni se emulan acciones de DIM.
- Supplement.dsx se lee solo desde la raíz y se extraen ProductName, ProductStoreIDX, ProductFileGuid, InstallTypes y ProductTags. Manifest.dsx aporta GlobalID.
- Los campos suplementarios obtenidos se guardan junto al registro del producto instalado.
- La suite genera ZIP sintéticos temporales para cubrir las estructuras de paquetes Character, Clothing, Hair y Pose. No se versionan ni redistribuyen paquetes reales de terceros.

La documentación de Package Manifest de DAZ está marcada como WIP. Esta implementación es deliberadamente limitada: no representa compatibilidad completa con DIM y todavía debe verificarse con paquetes DAZ reales de distintas estructuras antes de ampliar su soporte.
### 8.2. Respaldo antes de reemplazar

El flujo transaccional ya sustituye la cuarentena como mecanismo de protección de sobrescrituras:

- Solo se respaldan archivos cuyo destino existe y fue clasificado como diferente, y cuya sobrescritura fue autorizada.
- Los originales se copian a `daz_manager_datos/instalaciones/<id>/backups/<ruta_relativa>`.
- Cada copia se verifica mediante tamaño y SHA-256, y se comprueba que el original no haya cambiado durante el respaldo.
- La aplicación prepara y verifica todos los respaldos del paquete antes de escribir el primer archivo en la biblioteca.
- Si falla cualquier respaldo requerido, la operación se detiene sin sobrescribir archivos del paquete.

La cuarentena permanece para sus funciones existentes de retirada y restauración manual. No se utiliza como sustituto del respaldo vinculado al manifiesto de una instalación.

### 8.3. Instalación transaccional y reversión

La rama de trabajo incorpora `install_package_transaction`, que procesa cada ZIP como una operación independiente:

- Crea un identificador y un manifiesto JSON por instalación.
- Registra la huella SHA-256 del ZIP, las entradas, sus estados, el hash de origen, el hash instalado y los respaldos.
- Escribe cada archivo en un temporal junto al destino, calcula tamaño y hash, registra el estado `committing` y realiza una sustitución atómica.
- Verifica el archivo después de publicarlo y persiste el resultado en el manifiesto.
- Ante un error, revierte los cambios que ya se aplicaron: elimina archivos nuevos que sigan coincidiendo con el hash instalado y restaura los originales reemplazados desde respaldos verificados.
- No elimina ni sustituye silenciosamente archivos modificados externamente después de la instalación. Los conflictos quedan en el manifiesto y el registro del producto se conserva para revisión.
- Los archivos que también pertenecen a otros productos registrados se respetan. Las carpetas creadas por la operación solo se retiran si quedan vacías.

El rollback es deliberadamente conservador: cuando el hash actual no coincide con la versión que Daz Manager instaló, se preserva el archivo y se informa del conflicto. El diario queda guardado en la carpeta de datos para poder revisar la operación.

### 8.4. Actualización de BASE y estado «En prueba»

El flujo de instalación ya no modifica BASE. Los productos nuevos se registran en estado `prueba` con su identificador de instalación, y el usuario decide cuándo conservarlos.

Al utilizar «Conservar», `accept_product` actualiza BASE con los archivos propios que siguen presentes y cambia el estado del producto y de su manifiesto a `conservado`.

Al descartar un producto en prueba, se ejecuta el rollback sin incorporar los archivos de prueba a BASE. Al retirar un producto ya conservado, BASE se ajusta al estado restaurado: conserva las rutas originales recuperadas y deja de registrar los archivos nuevos retirados.

### 8.5. Protección de rutas

`target()` conserva la comprobación de que el destino quede dentro de la biblioteca. El nuevo flujo añade `_validated_install_target()`, que normaliza la ruta y rechaza enlaces simbólicos y junctions en los componentes del destino antes de respaldar, escribir o restaurar.

La protección reduce el riesgo de escapar de la biblioteca mediante puntos de reanálisis, pero todavía debe probarse expresamente con junctions y enlaces reales en Windows y con subdirectorios de bibliotecas DAZ. No se debe relajar esta validación.

### 8.6. Carga de la biblioteca y estabilidad de la GUI

La incidencia por la que la interfaz permanecía cargando la biblioteca indefinidamente fue corregida durante la iteración anterior, según la validación del usuario. No se considera un defecto abierto en el estado actual del proyecto.

Se mantiene el caso 18 de las pruebas de aceptación como protección contra regresiones: una biblioteca grande debe terminar el análisis o comunicar un estado útil, sin bloquear indefinidamente la interfaz. No se debe volver a investigar el problema antiguo sin evidencia de que haya reaparecido.
### 8.7. Reducción de texturas

La reducción y restauración de texturas siguen siendo operaciones distintas de una instalación nueva. Ahora, cuando Daz Manager modifica internamente una textura de un producto con manifiesto, actualiza el hash instalado en ese diario y en el registro del producto. Así, la desinstalación puede distinguir una transformación realizada por el propio programa de una modificación externa.

El refresco de BASE por reducción/restauración se limita a productos ya aceptados. Los productos en prueba no adelantan cambios a BASE. La reducción continúa sin crear una copia original adicional propia; el ZIP de origen sigue siendo la fuente para restaurar la textura a su versión original.

## 9. Pruebas de aceptación antes de una Release

La siguiente fase debe cubrir al menos estos casos:

1. ZIP con Content/People, Content/Runtime y Content/data: las rutas finales deben quedar correctamente mapeadas.
2. ZIP sin carpeta Content, pero con raíces conocidas: debe conservarse la estructura relativa.
3. ZIP con Manifest.dsx y Supplement.dsx en la raíz: se deben analizar como archivos de control y no copiar como contenido.
4. ZIP con Runtime/Support/*.dsx: esos archivos deben instalarse y conservarse.
5. ZIP con acciones o destinos no soportados: debe bloquearse la instalación de forma clara, sin modificar la biblioteca.
6. ZIP con rutas inválidas, traversal, nombres absolutos o destinos fuera de la biblioteca: debe rechazarse.
7. Archivo nuevo: debe instalarse y quedar registrado como propiedad de esa instalación.
8. Archivo idéntico: no debe copiarse ni eliminarse al desinstalar el producto.
9. Archivo diferente: debe crearse y verificarse el respaldo antes de reemplazarlo.
10. Fallo al respaldar un archivo: no debe reemplazarse ningún archivo protegido por esa operación.
11. Fallo durante la copia: la operación debe revertirse de forma controlada, sin dejar cambios parciales sin registro.
12. Desinstalación de un archivo sin modificaciones: debe retirarlo y restaurar el original si existía.
13. Archivo modificado después de instalar: debe detectarse y preservarse, sin eliminación silenciosa.
14. Archivo compartido por dos productos registrados: retirar uno no debe perjudicar al otro.
15. Confirmar producto en prueba: solo entonces debe actualizarse el registro definitivo y la BASE correspondiente.
16. Descartar producto en prueba: debe restaurarse el estado anterior de los archivos reemplazados.
17. Todos los archivos idénticos: botón de instalación desactivado y mensaje explicativo.
18. Biblioteca grande: el análisis y la GUI deben terminar o informar de forma útil; no debe existir una carga indefinida.
19. Rutas con enlaces o puntos de reanálisis: deben respetar la política de seguridad de rutas.
20. ZIP duplicados en una selección múltiple: los conflictos de destino deben mostrarse antes de copiar.
21. Manifest.dsx y Supplement.dsx en la raíz: deben extraerse GlobalID, ProductName, ProductStoreIDX, ProductFileGuid, ProductTags e InstallTypes cuando existan.
22. Manifiestos raíz duplicados, XML malformado, DTD/ENTITY, rutas ausentes o destinos duplicados: debe bloquearse el análisis sin modificar la biblioteca.
23. Manifest.dsx con referencias relativas a Content, con o sin carpeta envoltorio: cada referencia válida debe resolverse a la ruta final correcta.
24. Supplement.dsx con InstallTypes=Software, Plugin o un tipo desconocido: debe bloquearse antes de instalar contenido en la biblioteca.
25. Los ZIP sintéticos de prueba deben poder analizarse sin extraer archivos ni modificar una biblioteca.
26. Fallo en la creación/verificación de un respaldo: ningún archivo del paquete debe haberse escrito en la biblioteca.
27. Fallo al publicar un archivo después de instalar otros del mismo ZIP: debe revertirse la operación completa.
28. Archivo modificado externamente después de instalar: el rollback debe conservarlo, informar del conflicto y mantener el registro.
29. Archivos compartidos: desinstalar un producto no debe retirar archivos necesarios para otro producto registrado.
30. Producto en prueba: instalar y reducir/restaurar texturas no debe cambiar BASE; solo «Conservar» actualiza BASE.
31. Producto ya conservado: al desinstalar, deben restaurarse originales y ajustarse BASE al estado recuperado.
32. Transformación de textura realizada por Daz Manager: debe actualizar el hash del diario para que siga siendo reversible.
33. Nombre comercial disponible en Supplement.dsx raíz: debe ser el nombre visible en la lista de productos y sus acciones, sin sustituir la clave interna del registro.
34. Si falta Supplement.dsx o ProductName, debe intentarse recuperar el nombre desde Runtime/Support/*.dsx, dentro de Content/Runtime/Support o Runtime/Support.
35. Producto registrado sin nombre comercial: debe mantener el nombre histórico como alternativa legible.
36. Árbol de productos: todos los nodos deben iniciar contraídos y permanecer así hasta la expansión manual.
37. Pestañas: deben poder moverse, recordar el orden elegido y mantener las acciones funcionales aunque cambien de posición.
38. Lista Productos: el estado «En prueba» debe tener prioridad sobre «Conservado» y los registros antiguos sin estado; dentro de cada grupo se usa el nombre comercial.
39. Iconos: deben limitarse a las cinco pestañas superiores; los botones de acción permanecen sin iconos y conservan sus etiquetas. Las miniaturas de assets siguen siendo vistas previas.
40. Instalación manual: el nombre comercial se debe extraer de los metadatos DSX de Runtime/Support cuando estén disponibles.

## 10. Ajustes recientes de interfaz y mantenimiento

- La lista Productos usa `nombre_comercial` como etiqueta visible, con fallback al nombre histórico. La clave interna del producto permanece intacta para conservar compatibilidad con registros y manifiestos existentes.
- El nombre se obtiene primero de Supplement.dsx de la raíz del ZIP y, cuando no está disponible, de los metadatos DSX instalados bajo Runtime/Support. La detección manual utiliza el mismo extractor.
- Los árboles ya no ejecutan una expansión automática al cargarse. Los productos y carpetas permanecen contraídos hasta la intervención del usuario.
- Las pestañas admiten arrastrar y soltar; el orden se conserva en la configuración local. La navegación interna utiliza la referencia a cada pestaña, no una posición fija.
- La prioridad predeterminada de Productos es: En prueba, Conservado y registros históricos sin estado. Cada grupo se ordena por nombre comercial.
- Los iconos de navegación se limitan a las cinco pestañas superiores. Se retiraron de los botones de acción.
- Se cambió el tema activo a Catppuccin Mocha y se adoptó Lucide Outline para las cinco pestañas superiores. Los iconos SVG están embebidos, con malva para la pestaña activa y texto secundario para las inactivas; los botones de acción siguen sin iconos.
- Se retiraron del repositorio las bases, los registros de una biblioteca particular, informes, paquetes DAZ de muestra, copia de la biblioteca sombra y una instantánea duplicada/compilada. La carpeta `daz_manager_datos/` se genera localmente y está excluida de Git. Las pruebas usan ZIP sintéticos temporales.
- Se conserva el código histórico Tkinter, los tests, los documentos técnicos y el lanzador actual de respaldo. No se elimina código que siga requerido por compatibilidad.

## 11. Orden recomendado para la siguiente fase

El análisis DSX, el respaldo selectivo, el diario por instalación, la reversión y la conexión básica con la GUI están implementados en la rama de trabajo y pasan las pruebas automatizadas actuales. Antes de considerar Release, el trabajo pendiente es:

1. **Validar paquetes DAZ reales de distintas generaciones y tipos.** Comprobar la estructura real de Manifest.dsx/Supplement.dsx y confirmar qué casos deben aceptarse o bloquearse.
2. **Probar el flujo completo en una biblioteca DAZ real.** Instalar archivos nuevos y reemplazar archivos diferentes; conservar un producto, descartarlo y desinstalar uno ya aceptado.
3. **Validar restauración y conflictos reales.** Modificar un archivo fuera de Daz Manager, usar archivos compartidos y confirmar que se preserven las modificaciones y dependencias.
4. **Probar junctions y otros puntos de reanálisis de Windows.** Confirmar la protección de rutas con ejemplos reales de la biblioteca.
5. **Revisar recuperación y mantenimiento de los diarios.** Definir más adelante cómo se consultarán y limpiarán respaldos antiguos, sin borrar respaldos necesarios para productos registrados.
6. **Ejecutar todas las pruebas de aceptación y revisar el proyecto antes de publicar una Release.**

No se deben realizar refactorizaciones extensas ni cambios cosméticos sin necesidad. Cada modificación debe estar justificada por uno de los requisitos anteriores, tener pruebas y conservar las funciones que ya se acordó mantener.

## 12. Documentación oficial DAZ consultada

Estas páginas se utilizaron para establecer la distinción entre manifiestos de paquete, suplementos, manifiestos generados por DIM y metadatos de DAZ Studio. Algunas páginas oficiales se presentan como documentación en desarrollo; los ejemplos de paquetes reales también deben verificarse durante la implementación.

- [Package Manifest — DAZ Install Manager](https://docs.daz3d.com/public/software/install_manager/referenceguide/tech_articles/package_manifest/start)
- [Package Supplement — DAZ Install Manager](https://docs.daz3d.com/public/software/install_manager/referenceguide/tech_articles/package_supplement_file/start)
- [Package Naming — DAZ Install Manager](https://docs.daz3d.com/public/software/install_manager/referenceguide/tech_articles/package_naming/start)
- [Install Manifest — DAZ Install Manager](https://docs.daz3d.com/public/software/install_manager/referenceguide/tech_articles/install_manifest/start)
- [Metadata — DAZ Studio](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/tech_articles/metadata/start)
- [Adding Metadata to Products — DAZ Studio](https://docs.daz3d.com/public/software/dazstudio/4/userguide/creating_content/packaging/tutorials/adding_metadata/start)

---

## 13. Notas para continuar en otro chat

- Este documento es el punto de partida funcional y técnico. Debe leerse antes de proponer cambios.
- El objetivo inmediato sigue siendo un instalador fiable y simple, no un organizador avanzado de assets.
- La GUI debe conservar las funciones originales que se quieren probar y usar Catppuccin Mocha con Lucide Outline, manteniendo los iconos solo en las cinco pestañas superiores.
- El código debe examinarse con cuidado antes de cambiarlo; no se deben asumir causas de errores que todavía no se hayan reproducido.
- El usuario descarga el proyecto desde GitHub mediante **Code → Download ZIP** y no utiliza Git localmente. En cada iteración se debe proporcionar un enlace ZIP actualizado de la rama de trabajo y recordar que `daz_manager_datos/` local no debe sobrescribirse.
- Cuando se alcance una versión candidata a Release, debe revisarse el conjunto completo, ejecutar las pruebas y publicar únicamente lo que sea necesario y esté verificado.
