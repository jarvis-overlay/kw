import os

DB_PATH = os.environ.get("DB_PATH", "data/app.db")
DRY_RUN = os.environ.get("DRY_RUN", "1") == "1"
