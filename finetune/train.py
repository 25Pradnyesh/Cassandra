"""Run QLoRA and score the base model, adapter, and baseline on Kaggle."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

# Kaggle API targets: transformers 4.55.4, peft 0.17.1, trl 0.21.0, bitsandbytes 0.48.2.
# One GPU only: on T4 x2 the Trainer would wrap the 4-bit model in DataParallel.
os.environ["CUDA_VISIBLE_DEVICES"] = "0"
import torch
from datasets import Dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed
from trl import SFTConfig, SFTTrainer

MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
SEED = 42


def read_chat(path: Path) -> list[list[dict[str, str]]]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line)["messages"] for line in file if line.strip()]


def labels(answer: str) -> set[str]:
    return {label.strip().lower() for label in answer.split(",")}


def score(expected: list[set[str]], predicted: list[set[str]], classes: list[str]) -> dict:
    pairs = list(zip(expected, predicted, strict=True))
    per_class = {}
    for label in classes:
        support = sum(label in gold for gold in expected)
        guesses = sum(label in guess for guess in predicted)
        correct = sum(label in gold and label in guess for gold, guess in pairs)
        per_class[label] = {"support": support, "predicted": guesses,
                            "precision": correct / guesses if guesses else None,
                            "recall": correct / support if support else None}
    return {"exact_match": sum(gold == guess for gold, guess in pairs) / len(pairs),
            "per_class": per_class}


@torch.inference_mode()
def predict(model, tokenizer, chats: list[list[dict[str, str]]]) -> list[set[str]]:
    model.eval()
    predictions = []
    for messages in chats:
        inputs = tokenizer.apply_chat_template(messages[:-1], add_generation_prompt=True,
                                               return_dict=True, return_tensors="pt").to(model.device)
        generated = model.generate(**inputs, max_new_tokens=96, do_sample=False, use_cache=True,
                                   repetition_penalty=1.0)  # the model default 1.1 penalises label names in the prompt
        answer = tokenizer.decode(generated[0, inputs.input_ids.shape[1]:], skip_special_tokens=True)
        predictions.append(labels(answer))
    return predictions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=Path("/kaggle/working/finetune"))
    parser.add_argument("--max-length", type=int, default=2048)
    args = parser.parse_args()
    train = read_chat(args.data / "train.jsonl")
    evaluation = read_chat(args.data / "eval.jsonl")
    if not train or not evaluation:
        parser.error("train.jsonl and eval.jsonl must both contain examples")
    if not torch.cuda.is_available():
        parser.error("enable a CUDA GPU in Kaggle")

    set_seed(SEED)
    bf16 = torch.cuda.get_device_capability()[0] >= 8
    dtype = torch.bfloat16 if bf16 else torch.float16
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    longest = max(len(tokenizer.apply_chat_template(chat, tokenize=True)) for chat in train)
    if longest > args.max_length:
        parser.error(f"set --max-length to at least {longest} to keep every training answer")
    model = AutoModelForCausalLM.from_pretrained(
        MODEL, device_map={"": 0}, torch_dtype=dtype,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype),
    )

    expected = [labels(chat[-1]["content"]) for chat in evaluation]
    frequencies = Counter(label for chat in train for label in labels(chat[-1]["content"]))
    allowed = train[0][0]["content"].split("Allowed classes: ", 1)[1].removesuffix(".")
    classes = sorted(labels(allowed))
    majority = min(frequencies, key=lambda label: (-frequencies[label], label))
    baseline = score(expected, [{majority}] * len(expected), classes)
    base = score(expected, predict(model, tokenizer, evaluation), classes)

    model.config.use_cache = False
    # SFTTrainer must apply LoRA itself: given a ready PeftModel, trl 0.21.0 freezes the adapter too.
    trainer = SFTTrainer(
        model=model, processing_class=tokenizer,
        peft_config=LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05,
                               target_modules="all-linear", task_type="CAUSAL_LM"),
        train_dataset=Dataset.from_list([{"prompt": chat[:-1], "completion": chat[-1:]} for chat in train]),
        args=SFTConfig(output_dir=str(args.output), seed=SEED, data_seed=SEED, max_length=args.max_length,
                       completion_only_loss=True, num_train_epochs=3, learning_rate=2e-4,
                       per_device_train_batch_size=1, gradient_accumulation_steps=8,
                       gradient_checkpointing=True, bf16=bf16, fp16=not bf16,
                       optim="adamw_torch", save_strategy="no", report_to="none"),
    )
    if not any(parameter.requires_grad for parameter in trainer.model.parameters()):
        raise RuntimeError("no trainable parameters: the LoRA adapter is frozen")
    trainer.train()
    trainer.save_model(str(args.output / "adapter"))  # before scoring, so a scoring error keeps the adapter
    tuned = score(expected, predict(trainer.model, tokenizer, evaluation), classes)
    metrics = {"model": MODEL, "seed": SEED, "train_examples": len(train), "eval_examples": len(evaluation),
               "majority_class": majority, "majority_baseline": baseline, "base": base, "tuned": tuned}
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
