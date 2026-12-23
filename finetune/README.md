# Solidity function classification with QLoRA

This experiment compares Qwen2.5-Coder-1.5B-Instruct before and after QLoRA on the same
Cassandra holdout. Given a function and the state declarations in its enclosing contract,
the model returns comma-separated benchmark bug classes or `none`.
Both model runs use the same 4-bit base weights.

1. From the repository root, build the chat files with the existing local cache.

   ```powershell
   uv run python finetune/build_data.py
   ```

2. Make `data/cache/finetune/train.jsonl` and `eval.jsonl` available to a private Kaggle
   notebook as a private dataset if you have permission to upload the contract text.
   Put `finetune/train.py` in `/kaggle/working`. Keep the data out of Git and public outputs.
3. Select a T4 GPU, enable internet for package and model downloads, and run these notebook commands.

   ```text
   %pip install transformers==4.55.4 peft==0.17.1 trl==0.21.0 bitsandbytes==0.48.2
   !python /kaggle/working/train.py --data /kaggle/input/YOUR-DATASET
   ```

4. Retrieve `adapter/` and `metrics.json` from `/kaggle/working/finetune`. The metrics
   include exact-match accuracy and per-class precision and recall for every benchmark label.
   The baseline always predicts the most frequent training label. Undefined rates are `null`.

Training uses `test` without `holdout`, plus `dev` and `fresh`, with normalized copies removed. The dataset
is tiny and imbalanced; the script prints the counts. The clean examples come from 12 contracts written
for this project, by the same author as the clean ones in the evaluation. Gold is limited to annotated function lines, and prompts omit
inherited declarations. Normalization catches renamed copies with the same token structure.
Structural variants can still cross splits. The base model may have seen these public contracts
during pretraining. This is a classification experiment on the available labels.
