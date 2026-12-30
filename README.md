# OpenClicker

Autoclicker de codigo abierto para Minecraft en Windows. Interfaz oscura, bordes rectos, sin dependencias externas.

## Caracteristicas

- Rango de CPS configurable (minimo y maximo) con intervalos aleatorios
- Boton izquierdo o derecho
- Modo alternar o mantener
- Tecla de activacion configurable, incluye botones laterales del mouse
- Funciona solo con la ventana de Minecraft enfocada
- Pausa automatica en menus e inventario
- Configuracion guardada en `%APPDATA%\OpenClicker\config.json`

## Uso

Descarga `OpenClicker.exe` desde Releases o desde Actions, abrelo y configura. Por defecto la tecla es F6.

## Ejecutar desde el codigo

```
python main.py
```

Requiere Python 3.9 o superior en Windows. No necesita instalar paquetes.

## Compilar

```
pip install pyinstaller
pyinstaller --onefile --noconsole --name OpenClicker main.py
```

Al subir una etiqueta `v*` a GitHub, el workflow publica el `.exe` en Releases.

## Aviso

Muchos servidores prohiben los autoclickers. Usalo en mundos propios o donde este permitido.

## Licencia

MIT
