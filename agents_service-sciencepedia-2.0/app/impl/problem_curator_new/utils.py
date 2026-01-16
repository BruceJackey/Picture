import re
import os
import json
import unicodedata
from pathlib import Path
def clean_string_for_markdown(content):
    if not content:
        return "No content available."

    content = re.sub(r'\\n(?![a-z])', '\n',  content)
    content = content.replace('\\[', '\n$$')
    content = content.replace('\\]', '$$\n')
    content = content.replace('\\(', '$')
    content = content.replace('\\)', '$')
    content = re.sub(r'\n\s\n\s\n', '\n\n', content)
    return content.strip()

def load_config(config_path: str):
    """
    Load configuration from JSON file.
    
    Args:
        config_path: Path to the configuration JSON file
        
    Returns:
        Dictionary containing configuration values
    """
    try:
        with open(config_path, 'r') as config_file:
            return json.load(config_file)
    except FileNotFoundError:
        print(f"Warning: Config file '{config_path}' not found. Using default values.")
        return {}
    except json.JSONDecodeError as e:
        print(f"Error parsing config file '{config_path}': {e}")
        return {}

def safe_json_dump(data, filepath, **json_kwargs):
    filepath = Path(filepath)
    tmp_path = filepath.with_suffix(filepath.suffix + '.tmp')
    try:
        with open(tmp_path, 'w', encoding=json_kwargs.get('encoding', 'utf-8')) as f:
            json.dump(data, f, **json_kwargs)
        os.replace(tmp_path, filepath)
    except Exception as e:
        print(f"[ERROR] Failed to dump JSON to {filepath}: {e}")
        if tmp_path.exists():
            tmp_path.unlink()
        raise

def normalized_name(name: str) -> str:
    # strip '-' and space, and remove (xxx) 
    name = re.sub(r'\([^)]*\)', '', name.strip(" -")) 
    # Wick's theorem -> Wick theorem
    name = name.replace("'s", "").replace("’s", "")
    # replace mutiple spaces with a single one
    name = ' '.join(name.strip().split())
    # 1/N expansion -> 1_N_expansion
    name = name.replace(" ", "_").replace("/", "_").replace("÷", "_")
    # remove special characters
    to_remove = "'’*,.:×^%!&$#\\()[]{}\"<>|?"
    name = name.translate(str.maketrans("", "", to_remove))
    # for cross-platform compatibility
    name = unicodedata.normalize("NFC", name)
    return name