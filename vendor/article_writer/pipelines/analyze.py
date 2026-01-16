import os
import json
from re import sub
import pandas as pd

source_folder_path = "article_writer/keyword_articles/Chinese"
folder_path = "article_writer/keyword_articles/Chinese/proofread"
source_count_map = {}
for dir in os.listdir(source_folder_path):
    if not dir.startswith('batch'):
        continue
    if os.path.isdir(os.path.join(source_folder_path, dir)):
        count = 0
        for topic in os.listdir(os.path.join(source_folder_path, dir)):
            if os.path.isdir(os.path.join(source_folder_path, dir, topic)):
                count += 1
        source_count_map[dir] = count


records = []
for dir in os.listdir(folder_path):
    # batch 1
    if os.path.isdir(os.path.join(folder_path, dir)):
        # course
        invalid_count = 0
        valid_count = 0
        score_map = {}
        for topic in os.listdir(os.path.join(folder_path, dir)):
            if not os.path.isdir(os.path.join(folder_path, dir, topic)):
                continue
            json_file_name = f"{topic}.json"
            if os.path.exists(os.path.join(folder_path, dir, topic, json_file_name)):
                with open(os.path.join(folder_path, dir, topic, json_file_name), "r", encoding="utf-8") as f:
                    json_data = json.load(f)
                    score = json_data.get("quality_score")
                    valid_count += 1
                    score_map[int(score)] = score_map.get(int(score), 0) + 1
            else:
                invalid_count += 1
        if valid_count + invalid_count != source_count_map[dir]:
            print(f"{source_folder_path}/{dir}")
            print("delta count: ", valid_count + invalid_count - source_count_map[dir])
        records.append({
            "batch": dir,
            "total_count": source_count_map[dir],
            "invalid_count": invalid_count,
            "valid_count": valid_count,
            "score_below_3": score_map.get(0, 0) + score_map.get(1, 0) + score_map.get(2, 0),
            "score_4_5": score_map.get(4, 0) + score_map.get(5, 0),
            "score_6_7": score_map.get(6, 0) + score_map.get(7, 0),
            "score_8_9": score_map.get(8, 0) + score_map.get(9, 0),
            "score_10": score_map.get(10, 0),
        })

print(sum(source_count_map.values()))
print(sum(r['total_count'] for r in records))

df = pd.DataFrame(records)
df['good'] = df['score_10'] + df['score_8_9'] + df['score_6_7']
df['good_ratio'] = df['good'] * 100.0 / df['total_count']
print(df['good_ratio'].describe())
print(df.groupby('batch')['good_ratio'].describe())