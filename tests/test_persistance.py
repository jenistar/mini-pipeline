"""Tests de la persistance SQLite (étape 3).
"""

import sqlite3
from typing import cast

import pytest

from src.persistance import creer_connexion, creer_tables, inserer_fichier
from src.traitement import Transaction
from tests.test_traitement import fabriquer_transaction


def preparer_base() -> sqlite3.Connection:
    """Ouvre une base en mémoire avec les tables créées."""
    connexion = creer_connexion(":memory:")
    creer_tables(connexion)
    return connexion


def test_inserer_fichier_ecrit_transactions_et_totaux() -> None:
    connexion = preparer_base()
    transactions = [
        fabriquer_transaction(iban_origine="FR001", montant="100.50"),
        fabriquer_transaction(iban_origine="FR001", montant="6000.00"),
        fabriquer_transaction(iban_origine="FR002", montant="50.00"),
    ]
    inserer_fichier(connexion, "transactions_1.csv", "empreinte_1", transactions)

    nb_fichiers = connexion.execute("SELECT COUNT(*) FROM fichiers").fetchone()[0]
    nb_transactions = connexion.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]
    assert nb_fichiers == 1
    assert nb_transactions == 3

    # Le montant est stocké en centimes entiers
    total_fr001 = connexion.execute(
        "SELECT total_centimes FROM totaux_iban_origine WHERE iban = ?", ("FR001",)
    ).fetchone()[0]
    assert total_fr001 == 610050  # 100,50 + 6000,00 en centimes

    # Le drapeau gros_montant est posé sur la seule transaction > 5000
    nb_gros = connexion.execute(
        "SELECT COUNT(*) FROM transactions WHERE gros_montant = 1"
    ).fetchone()[0]
    assert nb_gros == 1


def test_deux_fichiers_avec_la_meme_empreinte_sont_refuses() -> None:
    connexion = preparer_base()
    inserer_fichier(connexion, "a.csv", "meme_empreinte", [fabriquer_transaction()])
    with pytest.raises(sqlite3.IntegrityError):
        inserer_fichier(
            connexion, "b.csv", "meme_empreinte", [fabriquer_transaction()]
        )
    # Rien du second fichier n'a été inséré
    nb_fichiers = connexion.execute("SELECT COUNT(*) FROM fichiers").fetchone()[0]
    nb_transactions = connexion.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]
    assert nb_fichiers == 1
    assert nb_transactions == 1


def test_insertion_atomique_rollback_en_cas_d_erreur() -> None:
    """Si une erreur survient en plein milieu, rien ne doit rester en base."""
    connexion = preparer_base()
    # On fabrique volontairement une transaction cassée (montant None).
    # cast(...) sert uniquement à tromper mypy dans ce test : c'est le genre
    # de donnée invalide qu'on veut voir échouer proprement.
    cassee = cast(Transaction, dict(fabriquer_transaction(), montant=None))
    with pytest.raises(TypeError):
        inserer_fichier(
            connexion, "c.csv", "empreinte_c", [fabriquer_transaction(), cassee]
        )
    # La ligne du fichier, insérée avant l'erreur, a bien été annulée (rollback)
    nb_fichiers = connexion.execute("SELECT COUNT(*) FROM fichiers").fetchone()[0]
    nb_transactions = connexion.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]
    assert nb_fichiers == 0
    assert nb_transactions == 0