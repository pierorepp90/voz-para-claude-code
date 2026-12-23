"""Arranca el servicio de voz, o la preparación, desacoplado, y sale enseguida. Sólo biblioteca estándar.

    python lanzar.py --datos <carpeta de datos del plugin> --raiz <raíz del plugin>             (el servicio)
    python lanzar.py --datos <carpeta de datos del plugin> --raiz <raíz del plugin> --preparar <uv>   (la preparación)

Lo corre el plugin con el Python 3.11 de uv; lo lanzado sigue vivo aunque se cierre Claude Code. Corre en la
carpeta de datos, no en la del plugin: así una versión vieja del plugin se puede borrar aunque el servicio ande.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# Windows: sin consola, sin ventana y fuera del grupo de procesos de quien lo lanza.
_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_NO_WINDOW = 0x08000000


def _paquetes(datos: Path) -> Path:
    """La carpeta de librerías que dejó la preparación (paquetes-<huella>)."""
    try:
        valor = json.loads((datos / "preparacion.json").read_text(encoding="utf-8")).get("paquetes")
        if valor:
            return Path(valor)
    except (OSError, ValueError):
        pass
    return datos / "paquetes"


def entorno(datos: Path, raiz: Path) -> dict[str, str]:
    """Las variables con que corre el servicio: todo lo que cambia o pesa vive en la carpeta de datos."""
    return {
        "PYTHONPATH": f"{_paquetes(datos)}{os.pathsep}{raiz / 'servicio'}",
        "VOZ_CONFIG": str(datos / "config.toml"),
        "VOZ_REGISTRO": str(datos / "registro.txt"),
        "VOZ_MODELOS": str(datos / "modelos"),
        "VOZ_SIN_DESCARGA": "1",
    }


def orden(datos: Path, raiz: Path, uv: str | None) -> tuple[list[str], Path]:
    """Qué se lanza y en qué carpeta: la preparación si se pasó uv, si no el servicio."""
    if uv:
        argv = [sys.executable, str(raiz / "servicio" / "preparar.py"), "--datos", str(datos), "--raiz", str(raiz), "--uv", uv]
    else:
        argv = [sys.executable, "-m", "voz.principal"]
    return argv, datos


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--datos", required=True, type=Path)
    p.add_argument("--raiz", required=True, type=Path)
    p.add_argument("--preparar", metavar="UV")
    a = p.parse_args(argv)
    a.datos.mkdir(parents=True, exist_ok=True)
    comando, cwd = orden(a.datos, a.raiz, a.preparar)
    env = dict(os.environ) if a.preparar else {**os.environ, **entorno(a.datos, a.raiz)}
    opciones: dict = {}
    if os.name == "nt":
        opciones["creationflags"] = _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP | _CREATE_NO_WINDOW
    else:
        opciones["start_new_session"] = True
    subprocess.Popen(
        comando,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        **opciones,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
