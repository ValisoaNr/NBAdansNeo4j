from importeur import (
    verifier_connexion,
    fermer_connexion,
    creer_schema,
    importer_equipes,
    importer_joueurs,
    importer_matchs,
    importer_details_matchs,
    importer_classements,
)

def main():
    if not verifier_connexion():
        exit(1)
    print("Connexion Neo4j OK\n")

    creer_schema()
    importer_equipes()
    importer_joueurs()
    importer_matchs()
    importer_details_matchs()
    importer_classements()
    fermer_connexion()


if __name__ == "__main__":
    main()
