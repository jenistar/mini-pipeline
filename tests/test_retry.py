"""Tests du mécanisme de retry (étape 7).
"""

import sqlite3

import pytest

from src import persistance
from src.traitement import Transaction
from tests.test_persistance import preparer_base
from tests.test_traitement import fabriquer_transaction


def test_retry_reussit_apres_une_erreur_transitoire(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connexion = preparer_base()
    appels: list[int] = []
    insertion_reelle = persistance.inserer_fichier

    def insertion_instable(
        conn: sqlite3.Connection,
        nom: str,
        empreinte: str,
        transactions: list[Transaction],
    ) -> None:
        appels.append(1)
        if len(appels) == 1:
            # Premier appel : on simule une base momentanément verrouillée
            raise sqlite3.OperationalError("database is locked")
        insertion_reelle(conn, nom, empreinte, transactions)

    monkeypatch.setattr(persistance, "inserer_fichier", insertion_instable)

    persistance.inserer_avec_retry(
        connexion, "a.csv", "empreinte_a", [fabriquer_transaction()], delai_secondes=0
    )

    assert len(appels) == 2  # un échec transitoire, puis la réinsertion aboutit
    nb_fichiers = connexion.execute("SELECT COUNT(*) FROM fichiers").fetchone()[0]
    assert nb_fichiers == 1


def test_erreur_transitoire_persistante_finit_par_remonter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connexion = preparer_base()
    appels: list[int] = []

    def insertion_toujours_verrouillee(
        conn: sqlite3.Connection,
        nom: str,
        empreinte: str,
        transactions: list[Transaction],
    ) -> None:
        appels.append(1)
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(
        persistance, "inserer_fichier", insertion_toujours_verrouillee
    )

    with pytest.raises(sqlite3.OperationalError):
        persistance.inserer_avec_retry(
            connexion,
            "a.csv",
            "empreinte_a",
            [fabriquer_transaction()],
            tentatives=3,
            delai_secondes=0,
        )
    assert len(appels) == 3  # les 3 tentatives ont eu lieu, pas une de plus


def test_pas_de_retry_sur_violation_de_contrainte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connexion = preparer_base()
    appels: list[int] = []
    insertion_reelle = persistance.inserer_fichier

    def insertion_comptee(
        conn: sqlite3.Connection,
        nom: str,
        empreinte: str,
        transactions: list[Transaction],
    ) -> None:
        appels.append(1)
        insertion_reelle(conn, nom, empreinte, transactions)

    monkeypatch.setattr(persistance, "inserer_fichier", insertion_comptee)

    persistance.inserer_avec_retry(
        connexion, "a.csv", "meme_empreinte", [fabriquer_transaction()]
    )
    with pytest.raises(sqlite3.IntegrityError):
        persistance.inserer_avec_retry(
            connexion, "b.csv", "meme_empreinte", [fabriquer_transaction()]
        )
    # 1 appel pour a.csv, 1 seul pour b.csv : l'IntegrityError n'est pas retentée
    assert len(appels) == 2