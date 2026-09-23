"""Point d'entrée de la pipeline : python main.py"""

import sys

from src.pipeline import lancer_pipeline

if __name__ == "__main__":
    sys.exit(lancer_pipeline())