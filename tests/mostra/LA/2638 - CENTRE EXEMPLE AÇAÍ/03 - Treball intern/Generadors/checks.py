# -*- coding: utf-8 -*-
"""MOSTRA PER A LES PROVES: comprovacions geomètriques senzilles."""
import math

import dades as D


def ruixadors():
    out = []
    for r in D.RUIXADORS:
        altres = [o for o in D.RUIXADORS if o is not r]
        dmin = min((math.dist(r["pos"], o["pos"]) for o in altres), default=None)
        out.append(dict(id=r["id"], area=8.0, dmin=dmin))
    return out


if __name__ == "__main__":
    print(ruixadors())
