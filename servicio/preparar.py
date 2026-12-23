"""Prepara la voz la primera vez y después de una actualización. Sólo biblioteca estándar.

    python preparar.py --datos <carpeta de datos del plugin> --raiz <raíz del plugin> --uv <ruta de uv>

Corre desacoplado (lo lanza lanzar.py --preparar), sin tope de tiempo. Cada paso es idempotente y deja su
estado en <datos>/preparacion.json:
    {"paso": "paquetes" | "voz" | "lista" | "error", "detalle": str, "requisitos": <sha256 de requirements.txt>,
     "paquetes": <carpeta de librerías>, "python": <python que las usa>, "version": <versión del plugin>,
     "latido": <segundos epoch; mientras corre se renueva cada 15 s>}
Las librerías van en paquetes-<huella>: una actualización no pisa las que usa un servicio todavía andando.
La voz (Daniela, la de siempre) se baja de Hugging Face con huella fijada (voces.json), retomando lo ya bajado; un archivo a medias
nunca queda con su nombre final.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LATIDO_S = 15


def _huella(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


class _Estado:
    """preparacion.json, escrito entero cada vez (con un latido mientras la preparación corre)."""

    def __init__(self, datos: Path, base: dict):
        self.datos = datos
        self.valores = dict(base)
        self._candado = threading.Lock()

    def poner(self, **cambios) -> None:
        with self._candado:
            self.valores.update(cambios)
            self.valores["latido"] = time.time()
            temporal = self.datos / "preparacion.json.parte"
            temporal.write_text(json.dumps(self.valores, ensure_ascii=False), encoding="utf-8")
            os.replace(temporal, self.datos / "preparacion.json")


def _leer_estado(datos: Path) -> dict:
    try:
        return json.loads((datos / "preparacion.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _manifiesto_voz() -> dict:
    """Daniela, de voces.json: la que se prepara siempre; las demás se bajan al elegirlas."""
    ruta = Path(os.environ.get("VOZ_VOCES") or AQUI / "voces.json")
    manifiesto = json.loads(ruta.read_text(encoding="utf-8"))
    daniela = manifiesto["voces"]["daniela"]
    return {"base": f"{manifiesto['base']}/{daniela['ruta']}", "archivos": daniela["archivos"]}


def _version_plugin(raiz: Path) -> str:
    try:
        return str(json.loads((raiz / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return ""


def _bajar(url: str, destino: Path, huella: str) -> None:
    """Baja a <destino>.parte (retomando lo que ya haya), verifica la huella y recién ahí le pone el nombre final.
    Si se corta, lo bajado queda en .parte para retomar la próxima vez."""
    parte = destino.with_name(destino.name + ".parte")
    ya = parte.stat().st_size if parte.exists() else 0
    if ya and _huella(parte) == huella:
        os.replace(parte, destino)  # ya estaba entero (se cortó antes de ponerle el nombre)
        return
    pedido = urllib.request.Request(url, headers={"Range": f"bytes={ya}-"} if ya else {})
    with urllib.request.urlopen(pedido, timeout=60) as r:
        modo = "ab" if ya and r.status == 206 else "wb"  # sin 206, el servidor manda todo de nuevo
        with open(parte, modo) as f:
            shutil.copyfileobj(r, f, 1 << 20)
    if _huella(parte) != huella:
        parte.unlink(missing_ok=True)
        raise ValueError(f"la huella de {destino.name} no coincide")
    os.replace(parte, destino)


def _limpiar_paquetes_viejos(datos: Path, actual: Path) -> None:
    """Borra librerías de versiones anteriores; las que usa un servicio andando (en Windows) quedan para otra vez."""
    for vieja in datos.glob("paquetes*"):
        if vieja != actual and vieja.is_dir():
            shutil.rmtree(vieja, ignore_errors=True)


def preparar(datos: Path, raiz: Path, uv: list[str]) -> bool:
    """Deja todo listo en <datos>. Devuelve True si quedó lista."""
    datos.mkdir(parents=True, exist_ok=True)
    servicio = raiz / "servicio"
    requisitos = _huella(servicio / "requirements.txt")
    anterior = _leer_estado(datos)
    estado = _Estado(datos, {
        "requisitos": anterior.get("requisitos"),
        "paquetes": anterior.get("paquetes"),
        "python": sys.executable,
        "version": _version_plugin(raiz),
    })
    corriendo = threading.Event()
    corriendo.set()

    def latir() -> None:
        while corriendo.is_set():
            time.sleep(LATIDO_S)
            if corriendo.is_set():
                estado.poner()

    threading.Thread(target=latir, daemon=True).start()
    try:
        if not (datos / "config.toml").exists():
            shutil.copyfile(servicio / "config.toml", datos / "config.toml")

        paquetes = datos / f"paquetes-{requisitos[:12]}"
        if anterior.get("requisitos") != requisitos or not paquetes.exists():
            estado.poner(paso="paquetes", detalle="instalando las librerías de la voz")
            r = subprocess.run(
                [*uv, "pip", "install", "--no-config", "--quiet", "--python", sys.executable, "--target", str(paquetes),
                 "--require-hashes", "-r", str(servicio / "requirements.txt")],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="replace",
            )
            if r.returncode != 0:
                raise RuntimeError(f"uv no pudo instalar las librerías: {r.stderr.strip()[-300:]}")
            estado.poner(requisitos=requisitos, paquetes=str(paquetes))
        _limpiar_paquetes_viejos(datos, paquetes)

        voz = _manifiesto_voz()
        carpeta = datos / "modelos" / "piper"
        carpeta.mkdir(parents=True, exist_ok=True)
        for nombre, huella in voz["archivos"].items():
            destino = carpeta / nombre
            if destino.exists() and _huella(destino) == huella:
                continue
            estado.poner(paso="voz", detalle=f"bajando la voz ({nombre})")
            _bajar(f"{voz['base']}/{nombre}", destino, huella)

        estado.poner(paso="lista", detalle="")
        return True
    except Exception as e:  # el estado dice qué pasó; el plugin vuelve a intentar más tarde
        estado.poner(paso="error", detalle=str(e)[:400])
        return False
    finally:
        corriendo.clear()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--datos", required=True, type=Path)
    p.add_argument("--raiz", required=True, type=Path)
    p.add_argument("--uv", required=True)
    a = p.parse_args(argv)
    return 0 if preparar(a.datos, a.raiz, [a.uv]) else 1


if __name__ == "__main__":
    sys.exit(main())
