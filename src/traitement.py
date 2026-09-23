"""Étape 2 : chargement des CSV et traitement des transactions.

Stratégie pour les lignes invalides : REJET GLOBAL.
La moindre ligne invalide (colonne manquante, montant non numérique,
date illisible) lève une exception et fait échouer tout le fichier.
"""

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TypedDict

from src.generation import ENTETE

SEUIL_GROS_MONTANT: Decimal = Decimal("5000")


class Transaction(TypedDict):
    """Une transaction financière, telle que décrite dans les CSV."""

    datetime_transaction: datetime
    iban_origine: str
    pays_source: str
    banque_source: str
    iban_destinataire: str
    pays_destinataire: str
    montant: Decimal
    devise: str


class LigneInvalideError(Exception):
    """Levée quand une ligne du CSV est invalide (rejet global du fichier)."""


# ---------------------------------------------------------------------------
# Chargement (lit les fichiers)
# ---------------------------------------------------------------------------


def convertir_ligne(ligne: dict[str, str], numero_ligne: int) -> Transaction:
    """Convertit une ligne brute du CSV en Transaction typée.

    Lève LigneInvalideError si une colonne manque ou si une valeur est illisible.
    """
    for colonne in ENTETE:
        if ligne.get(colonne) in (None, ""):
            raise LigneInvalideError(
                f"ligne {numero_ligne} : colonne '{colonne}' manquante ou vide"
            )
    try:
        horodatage = datetime.fromisoformat(ligne["datetime_transaction"])
        montant = Decimal(ligne["montant"])
    except (ValueError, InvalidOperation) as erreur:
        raise LigneInvalideError(
            f"ligne {numero_ligne} : valeur illisible ({erreur})"
        ) from erreur
    return {
        "datetime_transaction": horodatage,
        "iban_origine": ligne["iban_origine"],
        "pays_source": ligne["pays_source"],
        "banque_source": ligne["banque_source"],
        "iban_destinataire": ligne["iban_destinataire"],
        "pays_destinataire": ligne["pays_destinataire"],
        "montant": montant,
        "devise": ligne["devise"],
    }


def charger_fichier(chemin: Path) -> list[Transaction]:
    """Charge un fichier CSV entier et retourne la liste des transactions.

    Rejet global : la première ligne invalide interrompt tout le chargement.
    """
    transactions: list[Transaction] = []
    with chemin.open("r", newline="", encoding="utf-8") as fichier:
        lecteur = csv.DictReader(fichier)
        # start=2 car la ligne 1 du fichier est l'en-tête
        for numero_ligne, ligne in enumerate(lecteur, start=2):
            transactions.append(convertir_ligne(ligne, numero_ligne))
    return transactions


# ---------------------------------------------------------------------------
# Traitement (fonctions pures : pas de fichier, pas de print,
# pas de modification des arguments)
# ---------------------------------------------------------------------------


def total_par_iban_origine(transactions: list[Transaction]) -> dict[str, Decimal]:
    """Somme des montants envoyés, par iban d'origine."""
    totaux: dict[str, Decimal] = {}
    for transaction in transactions:
        iban = transaction["iban_origine"]
        totaux[iban] = totaux.get(iban, Decimal("0")) + transaction["montant"]
    return totaux


def total_par_banque_source(transactions: list[Transaction]) -> dict[str, Decimal]:
    """Somme des montants envoyés, par banque source."""
    totaux: dict[str, Decimal] = {}
    for transaction in transactions:
        banque = transaction["banque_source"]
        totaux[banque] = totaux.get(banque, Decimal("0")) + transaction["montant"]
    return totaux


def total_par_iban_destinataire(transactions: list[Transaction]) -> dict[str, Decimal]:
    """Somme des montants reçus, par iban destinataire."""
    totaux: dict[str, Decimal] = {}
    for transaction in transactions:
        iban = transaction["iban_destinataire"]
        totaux[iban] = totaux.get(iban, Decimal("0")) + transaction["montant"]
    return totaux


def est_gros_montant(transaction: Transaction) -> bool:
    """Drapeau : True si le montant dépasse strictement 5000."""
    return transaction["montant"] > SEUIL_GROS_MONTANT

