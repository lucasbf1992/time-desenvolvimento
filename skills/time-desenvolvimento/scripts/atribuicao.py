#!/usr/bin/env python3
"""Desliga a assinatura do Claude Code em commits e PRs, sem tocar no resto do settings.json.

Uso: atribuicao.py <settings.json>
"""
import json
import os
import shutil
import sys

DESLIGADO = {"commit": "", "pr": "", "sessionUrl": False}


def main(caminho):
    caminho = os.path.realpath(caminho)
    config = {}
    if os.path.exists(caminho) and os.path.getsize(caminho):
        try:
            with open(caminho, encoding="utf-8") as f:
                config = json.load(f)
        except ValueError:
            config = None
        if not isinstance(config, dict):
            print(f"ATENÇÃO: {caminho} não é um JSON válido; não mexi nele.")
            return 1
    atual = config.get("attribution")
    if atual is False:
        return 0
    if atual is not None and not isinstance(atual, dict):
        print("ATENÇÃO: attribution tem um valor inesperado no settings.json; não mexi nele.")
        return 1
    novo = {**(atual or {}), **DESLIGADO}
    if novo == atual:
        return 0
    if os.path.exists(caminho):
        shutil.copy2(caminho, caminho + ".antes-do-time")
    config["attribution"] = novo
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if os.path.exists(caminho):
        shutil.copymode(caminho, temporario)
    os.replace(temporario, caminho)
    print("Assinatura do modelo desligada em commits e PRs (settings.json).")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
