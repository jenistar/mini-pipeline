"""Étape 1 : génération de fichiers CSV de transactions financières.

Les données sont reproductibles grâce à une graine (seed) fixée.
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

# Chaque compte : (iban, pays, banque)
COMPTES: list[tuple[str, str, str]] = [
    ("FR7630006000011234567890189", "FR", "BNPPARIBAS"),
    ("FR7630004000031234567890143", "FR", "SOCIETEGENERALE"),
    ("DE89370400440532013000", "DE", "COMMERZBANK"),
    ("ES9121000418450200051332", "ES", "CAIXABANK"),
    ("IT60X0542811101000000123456", "IT", "UNICREDIT"),
]

ENTETE: list[str] = [
    "datetime_transaction",
    "iban_origine",
    "pays_source",
    "banque_source",
    "iban_destinataire",
    "pays_destinataire",
    "montant",
    "devise",
]

DEVISE: str = "EUR"


def generer_lignes(
    rng: random.Random, nb: int, nb_gros_montants: int, debut: datetime
) -> list[list[str]]:
    """Génère nb transactions. Les nb_gros_montants premières dépassent 5000."""
    lignes: list[list[str]] = []
    for i in range(nb):
        origine = rng.choice(COMPTES)
        candidats = [c for c in COMPTES if c != origine]
        destinataire = rng.choice(candidats)
        if i < nb_gros_montants:
            # montant entre 5000,01 et 20000,00 euros (exprimé en centimes)
            centimes = rng.randint(500_001, 2_000_000)
        else:
            # montant entre 1,00 et 4999,99 euros (exprimé en centimes)
            centimes = rng.randint(100, 499_999)
        montant = f"{centimes // 100}.{centimes % 100:02d}"
        horodatage = debut + timedelta(minutes=17 * i)
        lignes.append(
            [
                horodatage.isoformat(),
                origine[0],
                origine[1],
                origine[2],
                destinataire[0],
                destinataire[1],
                montant,
                DEVISE,
            ]
        )
    return lignes


def ecrire_csv(chemin: Path, lignes: list[list[str]]) -> None:
    """Écrit l'en-tête puis les lignes dans un fichier CSV."""
    with chemin.open("w", newline="", encoding="utf-8") as fichier:
        writer = csv.writer(fichier)
        writer.writerow(ENTETE)
        writer.writerows(lignes)


def generer_fichiers(dossier: Path, graine: int = 42) -> list[Path]:
    """Génère 3 fichiers CSV de 5 à 10 transactions chacun dans le dossier donné."""
    rng = random.Random(graine)
    dossier.mkdir(parents=True, exist_ok=True)
    chemins: list[Path] = []
    debut = datetime(2024, 3, 1, 9, 0, 0)
    for numero in range(1, 4):
        nb = rng.randint(5, 10)
        # On force 2 gros montants dans le premier fichier
        nb_gros = 2 if numero == 1 else 0
        lignes = generer_lignes(rng, nb, nb_gros, debut)
        chemin = dossier / f"transactions_{numero}.csv"
        ecrire_csv(chemin, lignes)
        chemins.append(chemin)
        debut = debut + timedelta(days=1)
    return chemins


if __name__ == "__main__":
    fichiers = generer_fichiers(Path("data"))
    for f in fichiers:
        print(f"Fichier généré : {f}")
