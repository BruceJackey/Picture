import os  
import json  
from typing import Any  


def save_to_json(data: Any, filepath: str, ensure_dir: bool = True):  
    """  
    Save data to JSON file  
    
    Args:  
        data: Data to save  
        filepath: File path  
        ensure_dir: Whether to automatically create directory  
    """  
    if not filepath.endswith('.json'):  
        filepath = f"{filepath}.json"  
    
    if ensure_dir:  
        directory = os.path.dirname(filepath)  
        if directory:  
            os.makedirs(directory, exist_ok=True)  
    with open(filepath, 'w', encoding='utf-8') as f:  
        json.dump(data, f, ensure_ascii=False, indent=2)  
    
    print(f"Saved to: {filepath}")  
    return filepath  


def load_from_json(filepath: str) -> Any:  
    """  
    Load data from JSON file  
    
    Args:  
        filepath: File path  
        
    Returns:  
        Loaded data  
    """  
    with open(filepath, 'r', encoding='utf-8') as f:  
        return json.load(f)  