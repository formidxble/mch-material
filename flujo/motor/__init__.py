import sys
from pathlib import Path

_R = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_R / "bloques"), str(_R / "app-ordenar-material")]      # reutiliza el separador y el revisor
