# python3 /Users/dp/project/run_topic_retrieve_pipeline.py \
#   --queries "electric dipole moment" \
#   --llm-variations \
#   --temperature 0 \
#   --out-json "/Users/dp/project/retrieved_qa.json"

# python3 /Users/dp/project/mixcall_by_problem_id.py \
#   --ids 2275 2276 2277 2278 \
#   --llm-temperature 0 \
#   --include-content \
#   --out-json "/Users/dp/project/mixcall_qa_by_problem_ids.json"

# python3 /Users/dp/project/Tutorial.py \
#   --bundle-json /Users/dp/project/mixcall_qa_by_problem_ids_reranked.json \
#   --llm-rerank-min-score 8 \
#   --out-ipynb /Users/dp/project/Tutorial_step1_bundle_pyscf_pyscf_reranked8.ipynb

# python3 /Users/dp/project/add_tutorial_illustrations.py --ipynb /Users/dp/project/Tutorial_step1_bundle_pyscf_pyscf_reranked8.ipynb --figures-per-point 1 


# python3 /Users/dp/project/Tutorial_step2.py \
#   --tool-unique-key pyscf_pyscf \
#   --problems-file /Users/dp/project/problems_2275-2278.json \
#   --retrieval-bundle-json /Users/dp/project/mixcall_qa_by_problem_ids_reranked.json \
#   --step1-ipynb /Users/dp/project/Tutorial_step1_bundle_pyscf_pyscf.ipynb \
#   --out-ipynb /Users/dp/project/Tutorial_step2_bundle_pyscf_pyscf.ipynb \
#   --temperature 0.2 \
#   --max-problems 10


# python3 /Users/dp/project/merge_step1_step2_notebooks.py --step1 /Users/dp/project/Tutorial_step1_bundle_pyscf_pyscf.ipynb --step2 /Users/dp/project/Tutorial_step2_bundle_pyscf_pyscf.ipynb --out /Users/dp/project/Tutorial_step1_step2_bundle_pyscf_pyscf.ipynb

python3 /Users/dp/project/add_tutorial_illustrations.py \
  --ipynb /Users/dp/project/Tutorial_step1_step2_bundle_pyscf_pyscf.ipynb \
  --figures-per-point 1 \
  --label-lang zh-CN \
  --out-ipynb /Users/dp/project/Tutorial_step1_step2_bundle_pyscf_pyscf_with_figures.ipynb