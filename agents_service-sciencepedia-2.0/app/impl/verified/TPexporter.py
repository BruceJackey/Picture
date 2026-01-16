import argparse
from pathlib import Path
from typing import Dict, List, Any

from physics_llm_datasets.backend.core.unified_format import load_dataset

def convert_to_verl_format(dataset: Dict[str, Any], split: str) -> List[Dict[str, Any]]:
    """Convert a unified format dataset to the VERL format.
    
    Args:
        dataset: Dataset in unified format
        split: Dataset split ("train" or "test")
        
    Returns:
        List[Dict]: List of problems in VERL format
    """
    verl_problems = []
    
    for idx, problem in enumerate(dataset["problems"]):
        
        # Create the final format matching VERL format with all required keys
        final_problem = {
            # Data source information
            "data_source": "theoretical_physics",
            # Prompt format for training
            "prompt": [
                {
                    "role": "user",
                    "content": problem["question"],
                }
            ],
            # Ability and reward model
            "hint": problem["generator_solution"],
            "ability": "logic",
            "reward_model": {"style": "rule", "ground_truth": problem["answer"]},
            # Additional information
            "extra_info": {
                "split": split,
                "index": idx,
                "field": problem["extra_info"]["tags"],
            },
        }
        
        verl_problems.append(final_problem)
    
    return verl_problems

def export_dataset(input_path: Path, output_dir: Path, split: str) -> None:
    """Export a dataset from unified format to VERL format.
    
    Args:
        input_path: Path to input dataset file (JSON or Parquet)
        output_dir: Directory to save exported dataset
        split: Dataset split ("train" or "test")
    """
    # Load dataset
    format = "parquet" if input_path.suffix == ".parquet" else "json"
    dataset = load_dataset(input_path, format=format)
    
    # Convert to VERL format
    verl_problems = convert_to_verl_format(dataset, split)
    
    # Save as parquet
    import pandas as pd
    df = pd.DataFrame.from_records(verl_problems)
    output_path = output_dir / f"{split}.parquet"
    df.to_parquet(output_path)
    
    print(f"Exported {len(verl_problems)} problems to {output_path}")

def main():
    parser = argparse.ArgumentParser(description='Export unified format datasets to VERL format')
    parser.add_argument('--input_dir', type=str, required=True,
                        help='Directory containing unified format datasets')
    parser.add_argument('--output_dir', type=str, required=True,
                        help='Directory to save exported datasets')
    args = parser.parse_args()
    
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Export train dataset
    train_path = input_dir / "theoretical_physics_train.parquet"
    if train_path.exists():
        export_dataset(train_path, output_dir, "train")
    else:
        train_path = input_dir / "theoretical_physics_train.json"
        if train_path.exists():
            export_dataset(train_path, output_dir, "train")
        else:
            print(f"Warning: Could not find train dataset in {input_dir}")
    
    # Export test dataset
    test_path = input_dir / "theoretical_physics_test.parquet"
    if test_path.exists():
        export_dataset(test_path, output_dir, "test")
    else:
        test_path = input_dir / "theoretical_physics_test.json"
        if test_path.exists():
            export_dataset(test_path, output_dir, "test")
        else:
            print(f"Warning: Could not find test dataset in {input_dir}")

if __name__ == "__main__":
    main() 