"""Tests unitaires des fonctions de traitement (étape 2).

Aucun fichier n'est lu : les données sont construites directement ici.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from src.traitement import (
    LigneInvalideError,
    Transaction,
    convertir_ligne,
    est_gros_montant,
    total_par_banque_source,
    total_par_iban_destinataire,
    total_par_iban_origine,
)


def fabriquer_transaction(
    iban_origine: str = "FR001",
    banque_source: str = "BANQUE_A",
    iban_destinataire: str = "DE001",
    montant: str = "100.00",
) -> Transaction:
    """Petit utilitaire pour construire une transaction de test."""
    return {
        "datetime_transaction": datetime(2024, 3, 1, 9, 0, 0),
        "iban_origine": iban_origine,
        "pays_source": "FR",
        "banque_source": banque_source,
        "iban_destinataire": iban_destinataire,
        "pays_destinataire": "DE",
        "montant": Decimal(montant),
        "devise": "EUR",
    }


def fabriquer_ligne_brute() -> dict[str, str]:
    """Une ligne CSV brute valide, comme la produirait csv.DictReader."""
    return {
        "datetime_transaction": "2024-03-01T09:12:00",
        "iban_origine": "FR001",
        "pays_source": "FR",
        "banque_source": "BANQUE_A",
        "iban_destinataire": "DE001",
        "pays_destinataire": "DE",
        "montant": "1250.00",
        "devise": "EUR",
    }


# --- totaux ---------------------------------------------------------------


def test_total_par_iban_origine() -> None:
    transactions = [
        fabriquer_transaction(iban_origine="FR001", montant="100.50"),
        fabriquer_transaction(iban_origine="FR001", montant="200.00"),
        fabriquer_transaction(iban_origine="FR002", montant="50.00"),
    ]
    totaux = total_par_iban_origine(transactions)
    assert totaux == {"FR001": Decimal("300.50"), "FR002": Decimal("50.00")}


def test_total_par_banque_source() -> None:
    transactions = [
        fabriquer_transaction(banque_source="BANQUE_A", montant="10.00"),
        fabriquer_transaction(banque_source="BANQUE_B", montant="20.00"),
        fabriquer_transaction(banque_source="BANQUE_A", montant="5.25"),
    ]
    totaux = total_par_banque_source(transactions)
    assert totaux == {"BANQUE_A": Decimal("15.25"), "BANQUE_B": Decimal("20.00")}


def test_total_par_iban_destinataire() -> None:
    transactions = [
        fabriquer_transaction(iban_destinataire="DE001", montant="100.00"),
        fabriquer_transaction(iban_destinataire="ES001", montant="40.10"),
        fabriquer_transaction(iban_destinataire="DE001", montant="1.90"),
    ]
    totaux = total_par_iban_destinataire(transactions)
    assert totaux == {"DE001": Decimal("101.90"), "ES001": Decimal("40.10")}


def test_les_fonctions_de_traitement_ne_modifient_pas_les_arguments() -> None:
    transactions = [fabriquer_transaction(montant="100.00")]
    copie = [dict(t) for t in transactions]
    total_par_iban_origine(transactions)
    total_par_banque_source(transactions)
    total_par_iban_destinataire(transactions)
    assert [dict(t) for t in transactions] == copie


# --- drapeau gros montant ---------------------------------------------------


def test_est_gros_montant_au_dessus_du_seuil() -> None:
    assert est_gros_montant(fabriquer_transaction(montant="5000.01")) is True


def test_est_gros_montant_exactement_au_seuil() -> None:
    # 5000 pile ne « dépasse » pas 5000
    assert est_gros_montant(fabriquer_transaction(montant="5000.00")) is False


def test_est_gros_montant_en_dessous_du_seuil() -> None:
    assert est_gros_montant(fabriquer_transaction(montant="42.00")) is False


# --- conversion des lignes brutes -------------------------------------------


def test_convertir_ligne_valide() -> None:
    transaction = convertir_ligne(fabriquer_ligne_brute(), numero_ligne=2)
    assert transaction["montant"] == Decimal("1250.00")
    assert transaction["datetime_transaction"] == datetime(2024, 3, 1, 9, 12, 0)
    assert transaction["iban_origine"] == "FR001"


def test_convertir_ligne_montant_non_numerique() -> None:
    ligne = fabriquer_ligne_brute()
    ligne["montant"] = "pas_un_nombre"
    with pytest.raises(LigneInvalideError):
        convertir_ligne(ligne, numero_ligne=3)


def test_convertir_ligne_date_illisible() -> None:
    ligne = fabriquer_ligne_brute()
    ligne["datetime_transaction"] = "hier matin"
    with pytest.raises(LigneInvalideError):
        convertir_ligne(ligne, numero_ligne=4)


def test_convertir_ligne_colonne_manquante() -> None:
    ligne = fabriquer_ligne_brute()
    del ligne["devise"]
    with pytest.raises(LigneInvalideError):
        convertir_ligne(ligne, numero_ligne=5)
