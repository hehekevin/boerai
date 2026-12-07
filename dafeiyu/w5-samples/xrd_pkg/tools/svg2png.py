#!/usr/bin/env python3
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "w5-toolkit"))
from pngkit import rasterize_to_png
if __name__ == "__main__":
    rasterize_to_png(sys.argv[1], sys.argv[2], scale=2.0)
