from .bootstrap import initialize_app_database
from .database import default_database_path


def main() -> None:
    path = default_database_path()
    initialize_app_database(path)
    print(f"Initialized database at {path}")


if __name__ == "__main__":
    main()
