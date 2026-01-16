import logging  
import sys  
from typing import Optional  


def setup_logger(  
    name: Optional[str] = None,  
    level: int = logging.INFO,  
    log_file: Optional[str] = None  
) -> logging.Logger:  
    """  
    Configure logger  
    
    Args:  
        name: Logger name  
        level: Log level  
        log_file: Log file path (optional)  
        
    Returns:  
        Configured logger  
    """  
    logger = logging.getLogger(name)  
    logger.setLevel(level)  
    
    # Clear existing handlers  
    logger.handlers.clear()  
    
    # Console handler  
    console_handler = logging.StreamHandler(sys.stdout)  
    console_handler.setLevel(level)  
    
    formatter = logging.Formatter(  
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',  
        datefmt='%Y-%m-%d %H:%M:%S'  
    )  
    console_handler.setFormatter(formatter)  
    logger.addHandler(console_handler)  
    
    # File handler (optional)  
    if log_file:  
        file_handler = logging.FileHandler(log_file, encoding='utf-8')  
        file_handler.setLevel(level)  
        file_handler.setFormatter(formatter)  
        logger.addHandler(file_handler)  
    
    return logger  