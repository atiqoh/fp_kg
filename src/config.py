import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
CONFIG = yaml.safe_load((ROOT / "configs/config.yaml").read_text())


def get_driver():
    cfg = CONFIG["neo4j"]
    return GraphDatabase.driver(
        cfg["uri"], auth=(cfg["user"], os.environ["NEO4J_PASSWORD"]),
        notifications_disabled_classifications=["DEPRECATION"])