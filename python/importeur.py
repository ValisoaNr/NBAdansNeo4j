import os
import pandas as pd
from neo4j import GraphDatabase
from tqdm import tqdm


# CONFIGURATION
URI_BASE_DE_DONNEES = "neo4j://localhost:7687"
UTILISATEUR = "neo4j"
MOT_DE_PASSE = "test@123"
DOSSIER_DONNEES = "../NBAcsv"
TAILLE_LOT = 500


# CONNEXION
pilote = GraphDatabase.driver(URI_BASE_DE_DONNEES, auth=(UTILISATEUR, MOT_DE_PASSE))


def executer_requete(requete: str, parametres: dict = None):
    with pilote.session() as session:
        session.run(requete, parametres or {})


def executer_lot(requete: str, lignes: list):
    with pilote.session() as session:
        session.run(requete, {"rows": lignes})


def verifier_connexion() -> bool:
    try:
        pilote.verify_connectivity()
        return True
    except Exception as erreur:
        print(f"[ERREUR] Connexion Neo4j impossible : {erreur}")
        return False


def fermer_connexion():
    pilote.close()

CONTRAINTES = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Team)   REQUIRE e.team_id   IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (j:Player) REQUIRE j.player_id IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (m:Game)   REQUIRE m.game_id   IS UNIQUE",
]

INDEX = [
    "CREATE INDEX IF NOT EXISTS FOR (m:Game) ON (m.date_match)",
    "CREATE INDEX IF NOT EXISTS FOR (m:Game) ON (m.saison)",
]


def creer_schema():
    print("Creation du schéma (contraintes + index)...")
    for contrainte in CONTRAINTES:
        executer_requete(contrainte)
    for index in INDEX:
        executer_requete(index)
    print("--> Schema pret\n")


# REQUÊTES CYPHER

REQUETE_EQUIPES = """
UNWIND $rows AS row
MERGE (e:Team {team_id: row.TEAM_ID})
SET
  e.abbreviation = row.ABBREVIATION,
  e.surnom = row.NICKNAME,
  e.annee_fondation = toInteger(row.YEARFOUNDED),
  e.ville = row.CITY,
  e.arena = row.ARENA,
  e.capacite_arena = toInteger(row.ARENACAPACITY),
  e.proprietaire = row.OWNER,
  e.directeur_general = row.GENERALMANAGER,
  e.entraineur_chef = row.HEADCOACH,
  e.affiliation_ligue_d = row.DLEAGUEAFFILIATION
"""

REQUETE_JOUEURS = """
UNWIND $rows AS row
MERGE (j:Player {player_id: row.PLAYER_ID})
SET
  j.nom_joueur = row.PLAYER_NAME,
  j.saison = row.SEASON,
  j.team_id = row.TEAM_ID
WITH j, row
MATCH (e:Team {team_id: row.TEAM_ID})
MERGE (j)-[:PLAYS_FOR {saison: row.SEASON}]->(e)
"""

REQUETE_MATCHS = """
UNWIND $rows AS row
MERGE (m:Game {game_id: row.GAME_ID})
SET
  m.date_match = row.GAME_DATE_EST,
  m.statut = row.GAME_STATUS_TEXT,
  m.saison = toInteger(row.SEASON),
  m.pts_domicile = toFloat(row.PTS_HOME),
  m.pts_visiteur = toFloat(row.PTS_AWAY),
  m.victoire_domicile = toInteger(row.HOME_TEAM_WINS),
  m.fg_pct_domicile = toFloat(row.FG_PCT_HOME),
  m.ft_pct_domicile = toFloat(row.FT_PCT_HOME),
  m.fg3_pct_domicile = toFloat(row.FG3_PCT_HOME),
  m.reb_domicile = toFloat(row.REB_HOME),
  m.ast_domicile = toFloat(row.AST_HOME),
  m.fg_pct_visiteur = toFloat(row.FG_PCT_AWAY),
  m.ft_pct_visiteur = toFloat(row.FT_PCT_AWAY),
  m.fg3_pct_visiteur = toFloat(row.FG3_PCT_AWAY),
  m.reb_visiteur = toFloat(row.REB_AWAY),
  m.ast_visiteur = toFloat(row.AST_AWAY)
WITH m, row
MATCH (domicile:Team {team_id: row.HOME_TEAM_ID})
MATCH (visiteur:Team {team_id: row.VISITOR_TEAM_ID})
MERGE (domicile)-[:PLAYED_HOME]->(m)
MERGE (visiteur)-[:PLAYED_AWAY]->(m)
"""

REQUETE_DETAILS = """
UNWIND $rows AS row
MATCH (j:Player {player_id: row.PLAYER_ID})
MATCH (m:Game   {game_id:   row.GAME_ID})
MERGE (j)-[r:PLAYED_IN]->(m)
SET
  r.team_id = row.TEAM_ID,
  r.poste_depart = row.START_POSITION,
  r.commentaire = row.COMMENT,
  r.minutes = row.MIN,
  r.tirs_reussis = toFloat(row.FGM),
  r.tirs_tentes = toFloat(row.FGA),
  r.pct_tirs = toFloat(row.FG_PCT),
  r.tirs3_reussis = toFloat(row.FG3M),
  r.tirs3_tentes = toFloat(row.FG3A),
  r.pct_tirs3 = toFloat(row.FG3_PCT),
  r.lf_reussis = toFloat(row.FTM),
  r.lf_tentes = toFloat(row.FTA),
  r.pct_lf = toFloat(row.FT_PCT),
  r.rebonds_offensifs = toFloat(row.OREB),
  r.rebonds_defensifs = toFloat(row.DREB),
  r.rebonds_totaux = toFloat(row.REB),
  r.passes_decisives = toFloat(row.AST),
  r.interceptions = toFloat(row.STL),
  r.contres = toFloat(row.BLK),
  r.ballons_perdus = toFloat(row.TO),
  r.fautes = toFloat(row.PF),
  r.points = toFloat(row.PTS),
  r.plus_minus = toFloat(row.PLUS_MINUS)
"""

REQUETE_CLASSEMENT = """
UNWIND $rows AS row
MATCH (e:Team {team_id: row.TEAM_ID})
MERGE (c:Ranking {
  team_id:         row.TEAM_ID,
  saison_id:       row.SEASON_ID,
  date_classement: row.STANDINGSDATE
})
SET
  c.conference = row.CONFERENCE,
  c.matchs_joues = toInteger(row.G),
  c.victoires = toInteger(row.W),
  c.defaites = toInteger(row.L),
  c.pct_victoires = toFloat(row.W_PCT),
  c.bilan_domicile = row.HOME_RECORD,
  c.bilan_exterieur = row.ROAD_RECORD
MERGE (e)-[:HAS_RANKING]->(c)
"""


# UTILITAIRES INTERNES

def lire_csv(nom_fichier: str) -> pd.DataFrame:
    chemin = os.path.join(DOSSIER_DONNEES, nom_fichier)
    return pd.read_csv(chemin).fillna("")


def envoyer_par_lots(trame: pd.DataFrame, requete: str, description: str):
    for debut in tqdm(range(0, len(trame), TAILLE_LOT), desc=f"   {description}"):
        lot = (
            trame.iloc[debut : debut + TAILLE_LOT]
            .rename(columns=str.upper)
            .to_dict("records")
        )
        executer_lot(requete, lot)


# FONCTIONS D'IMPORT

def importer_equipes():
    trame = lire_csv("teams.csv")
    lignes = trame.rename(columns=str.upper).to_dict("records")
    executer_lot(REQUETE_EQUIPES, lignes)
    print(f"--> {len(lignes)} équipes importées\n")


def importer_joueurs():
    trame = lire_csv("players.csv")
    envoyer_par_lots(trame, REQUETE_JOUEURS, "Joueurs")
    print(f"--> {len(trame)} joueurs importés\n")


def importer_matchs():
    trame = lire_csv("games.csv")
    envoyer_par_lots(trame, REQUETE_MATCHS, "Matchs")
    print(f"--> {len(trame)} matchs importés\n")


def importer_details_matchs() -> None:
    trame = lire_csv("games_details.csv")
    envoyer_par_lots(trame, REQUETE_DETAILS, "Détails")
    print(f"--> {len(trame)} performances importées\n")


def importer_classements():
    trame = lire_csv("ranking.csv")
    envoyer_par_lots(trame, REQUETE_CLASSEMENT, "Classements")
    print(f"--> {len(trame)} classements importés\n")
