"""Étape 3 : persistance des transactions et des résultats dans SQLite.
"""

import sqlite3
import time
from decimal import Decimal
from pathlib import Path

from src.traitement import (
    Transaction,
    est_gros_montant,
    total_par_banque_source,
    total_par_iban_destinataire,
    total_par_iban_origine,
)

SCHEMA: str = """
CREATE TABLE IF NOT EXISTS fichiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    empreinte TEXT NOT NULL UNIQUE,
    date_traitement TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fichier_id INTEGER NOT NULL REFERENCES fichiers(id),
    datetime_transaction TEXT NOT NULL,
    iban_origine TEXT NOT NULL,
    pays_source TEXT NOT NULL,
    banque_source TEXT NOT NULL,
    iban_destinataire TEXT NOT NULL,
    pays_destinataire TEXT NOT NULL,
    montant_centimes INTEGER NOT NULL,
    devise TEXT NOT NULL,
    gros_montant INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS totaux_iban_origine (
    fichier_id INTEGER NOT NULL REFERENCES fichiers(id),
    iban TEXT NOT NULL,
    total_centimes INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS totaux_banque_source (
    fichier_id INTEGER NOT NULL REFERENCES fichiers(id),
    banque TEXT NOT NULL,
    total_centimes INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS totaux_iban_destinataire (
    fichier_id INTEGER NOT NULL REFERENCES fichiers(id),
    iban TEXT NOT NULL,
    total_centimes INTEGER NOT NULL
);
"""


def en_centimes(montant: Decimal) -> int:
    """Convertit un montant Decimal en centimes entiers pour le stockage."""
    return int(montant * 100)


def creer_connexion(chemin: Path | str) -> sqlite3.Connection:
    """Ouvre une connexion SQLite avec les clés étrangères activées."""
    connexion = sqlite3.connect(chemin)
    connexion.execute("PRAGMA foreign_keys = ON")
    return connexion


def creer_tables(connexion: sqlite3.Connection) -> None:
    """Crée les tables si elles n'existent pas déjà."""
    connexion.executescript(SCHEMA)


def inserer_fichier(
    connexion: sqlite3.Connection,
    nom_fichier: str,
    empreinte: str,
    transactions: list[Transaction],
) -> None:
    """Insère un fichier, ses transactions et ses totaux, de façon atomique."""
    with connexion:
        curseur = connexion.execute(
            "INSERT INTO fichiers (nom, empreinte) VALUES (?, ?)",
            (nom_fichier, empreinte),
        )
        fichier_id = curseur.lastrowid
        assert fichier_id is not None  # toujours défini après un INSERT réussi
        connexion.executemany(
            """
            INSERT INTO transactions (
                fichier_id, datetime_transaction, iban_origine, pays_source,
                banque_source, iban_destinataire, pays_destinataire,
                montant_centimes, devise, gros_montant
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    fichier_id,
                    transaction["datetime_transaction"].isoformat(),
                    transaction["iban_origine"],
                    transaction["pays_source"],
                    transaction["banque_source"],
                    transaction["iban_destinataire"],
                    transaction["pays_destinataire"],
                    en_centimes(transaction["montant"]),
                    transaction["devise"],
                    1 if est_gros_montant(transaction) else 0,
                )
                for transaction in transactions
            ],
        )
        connexion.executemany(
            "INSERT INTO totaux_iban_origine (fichier_id, iban, total_centimes)"
            " VALUES (?, ?, ?)",
            [
                (fichier_id, iban, en_centimes(total))
                for iban, total in total_par_iban_origine(transactions).items()
            ],
        )
        connexion.executemany(
            "INSERT INTO totaux_banque_source (fichier_id, banque, total_centimes)"
            " VALUES (?, ?, ?)",
            [
                (fichier_id, banque, en_centimes(total))
                for banque, total in total_par_banque_source(transactions).items()
            ],
        )
        connexion.executemany(
            "INSERT INTO totaux_iban_destinataire (fichier_id, iban, total_centimes)"
            " VALUES (?, ?, ?)",
            [
                (fichier_id, iban, en_centimes(total))
                for iban, total in total_par_iban_destinataire(transactions).items()
            ],
        )

def inserer_avec_retry(
    connexion: sqlite3.Connection,
    nom_fichier: str,
    empreinte: str,
    transactions: list[Transaction],
    tentatives: int = 3,
    delai_secondes: float = 0.1,
) -> None:
    """Insertion avec retry sur les erreurs transitoires uniquement.

    sqlite3.OperationalError signale un problème d'environnement (base
    momentanément verrouillée par un autre processus, par exemple) : la
    même insertion peut réussir un instant plus tard, donc on retente.
    sqlite3.IntegrityError signale des données qui violent une contrainte :
    rejouer la même insertion échouera toujours pareil, donc on ne retente
    jamais et l'erreur remonte immédiatement.
    """
    derniere_erreur: sqlite3.OperationalError | None = None
    for _ in range(tentatives):
        try:
            inserer_fichier(connexion, nom_fichier, empreinte, transactions)
            return
        except sqlite3.OperationalError as erreur:
            derniere_erreur = erreur
            time.sleep(delai_secondes)
    assert derniere_erreur is not None
    raise derniere_erreur