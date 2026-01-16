from typing import Tuple  


def truncate_by_words(text: str, max_words: int = 30000) -> Tuple[str, bool]:  
    """  
    Truncate text by word count  
    
    Args:  
        text: Original text  
        max_words: Maximum word count  
        
    Returns:  
        (Truncated text, whether it was truncated)  
    """  
    words = text.split()  
    if len(words) <= max_words:  
        return text, False  
    
    snippet = " ".join(words[:max_words])  
    return snippet, True  


def count_tokens_estimate(text: str) -> int:  
    """  
    Estimate token count (rough estimate: 1 token ≈ 4 characters)  
    
    Args:  
        text: Text content  
        
    Returns:  
        Estimated token count  
    """  
    return len(text) // 4  
