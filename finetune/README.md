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

## Result

One run on a Kaggle T4 on 24 December 2026, seed 42, 7 minutes in total. Scores are on the same 52 functions,
37 of them with no labelled bug. Full numbers: [fine-tune.json](../results/fine-tune.json).

| | Exact answers | 95% range |
|---|---|---|
| Always answering `none` | 37 of 52 (71%) | 58–82% |
| Fine-tuned model | 30 of 52 (58%) | 44–70% |
| Model before training | 7 of 52 (13%) | 7–25% |

Training helped, but the model still scores below always answering `none`, so Cassandra does not use it.

- It gave some bug class to 13 of the 15 buggy functions, and the right class to 11.
- It also gave a bug class to 18 of the 37 functions with no labelled bug.
- Nine of the 11 right answers are unchecked low-level calls. The other classes have one to three examples each,
  too few to say anything about them.
- Before training, the model answered `access_control` for 47 of the 52 functions.
