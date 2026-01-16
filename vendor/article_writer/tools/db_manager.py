import os
import json
from typing import Dict, Optional, List
import mysql.connector
import dotenv
import logging
from pathlib import Path
from decimal import Decimal

from upload.mysql_article_schema import mysql_article_schema

dotenv.load_dotenv(override=True)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class DatabaseManager:
    """
    A manager for database operations.
    """

    def __init__(self):
        self.conn = self.mysql_conn()
    
    def mysql_conn(self):
        mysql_conn = mysql.connector.connect(
            host=os.getenv("READ_MYSQL_DB_HOST", "localhost"),
            user=os.getenv("READ_MYSQL_DB_USER", "test_user"),
            password=os.getenv("READ_MYSQL_DB_PASSWORD", "password"),
            database=os.getenv("READ_MYSQL_DB_NAME", "test_datasets"),
            charset='utf8mb4',
            connect_timeout=6000,
        )
        return mysql_conn
    
    def database_get_topics(self, field_name: str) -> Dict[str, List[Dict]]:
        """
        Get a list of topics from the database.
        Args:
            field_name: str, the field name to filter topics.
        Returns:
            A dictionary in the format of {'results': List[topic_info]}
        """
        field_name = field_name.lower().replace(" ", "_")
        field_filter_str = f" AND field_name = '{field_name}'"
        sql_query = f"""
        SELECT
            f.field_id,
            f.field_name,
            t.topic_id,
            t.topic_name
        FROM fields f
        JOIN topics t
            ON f.field_id = t.field_id
            {field_filter_str}
        """
        try:
            cursor = self.conn.cursor(dictionary=True)
            cursor.execute(sql_query)
            rows = cursor.fetchall()
            rows = [self.transform_result(row) for row in rows]
        except Exception as error:
            logger.error("Error fetching data:", error)
            return None
        results = {'results': rows}
        return results

    def transform_result(self, result: Dict) -> Dict:
        res = {}
        for key, value in result.items():
            if key in ['field_name', 'topic_name']:
                res[key] = self.proper_title_case(value.replace('_', ' '))
            elif key == 'problem':
                res[key] = value.split("Final Answer Format Requirements:")[0]
            elif isinstance(value, Decimal):
                res[key] = str(value)
            else:
                res[key] = value
        return res

    def proper_title_case(self, text):
        """
        Convert to title case with proper handling of articles and prepositions
        """
        words = text.split()
        result = []
        for j, word in enumerate(words):
            if j == 0:  # First word always capitalized
                result.append(word.capitalize())
            elif word.lower() in ['and', 'in', 'of', 'the', 'a', 'an', 'or', 'but', 'for', 'on', 'at', 'to', 'by', 'with']:
                result.append(word.lower())
            else:
                result.append(word.capitalize())
        return ' '.join(result)

if __name__ == "__main__":
    db_manager = DatabaseManager()
    result = db_manager.database_get_topics("Quantum_Information_Quantum_Computation")
    print(result)