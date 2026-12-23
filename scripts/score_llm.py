# ruff: noqa: RUF002
"""LLM 參考點 (第 2 階段): 佇有 GPU 的機器跑, 算 log P(候選 | 前一句)。干焦量, 毋出貨。

  python score_llm.py --model Bohanlu/Taigi-Llama-2-7B llm-in.jsonl llm-scores.jsonl

輸入逐列 {"id", "context", "cands": [文字]}; 輸出 {"id", "scores": {文字: log P}}。
前文直接接佇候選頭前 (無加提示詞)。依賴 torch＋transformers (毋是本專案的依賴)。
"""

import argparse
import json

import torch
from transformers import AutoConfig, AutoModelForCausalLM, AutoModelForImageTextToText, AutoTokenizer

BLOCK = 2000  # 逐擺讀偌濟列做伙排長度
GEMMA3_KEYS = {
    r"^language_model\.model": "model.language_model",
    r"^language_model\.lm_head": "lm_head",
    r"^vision_tower": "model.vision_tower",
    r"^multi_modal_projector": "model.multi_modal_projector",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter", help="LoRA adapter (--model 是底模), 需要 peft")
    parser.add_argument("--batch", type=int, default=256)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    # device_map 予 4-bit 的底模直接囥入 GPU (4-bit 模型袂使閣 .to())
    # 多模態架構 (gemma-3) 愛用 ImageTextToText, 權重名佮 adapter 才對會著
    multimodal = hasattr(AutoConfig.from_pretrained(args.model), "vision_config")
    loader = AutoModelForImageTextToText if multimodal else AutoModelForCausalLM
    # 舊版 transformers 存的 gemma-3 (親像預先量化的底模) 權重名較舊
    mapping = {"key_mapping": GEMMA3_KEYS} if multimodal else {}
    model = loader.from_pretrained(args.model, dtype=torch.bfloat16, device_map="cuda", **mapping)
    if args.adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()
    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
    # 有的分詞器 (Qwen) 無 BOS: 用 EOS 當起頭 (佮 train_rank_lm finetune 仝款)
    bos = tokenizer.bos_token_id if tokenizer.bos_token_id is not None else tokenizer.eos_token_id

    def score(sequences: list[list[int]], skip: list[int]) -> list[float]:
        """逐條的 log P 總和, 頭前 skip 个 token (前文) 毋算。"""
        width = max(map(len, sequences))
        ids = torch.full((len(sequences), width), pad, dtype=torch.long)
        mask = torch.zeros((len(sequences), width), dtype=torch.long)
        for i, seq in enumerate(sequences):
            ids[i, : len(seq)] = torch.tensor(seq)
            mask[i, : len(seq)] = 1
        with torch.no_grad():
            logits = model(input_ids=ids.cuda(), attention_mask=mask.cuda()).logits
        logp = torch.log_softmax(logits[:, :-1].float(), dim=-1)
        token = logp.gather(2, ids[:, 1:].cuda().unsqueeze(2)).squeeze(2).cpu()
        return [float(token[i, skip[i] - 1 : len(seq) - 1].sum()) for i, seq in enumerate(sequences)]

    with open(args.input, encoding="utf-8") as src:
        rows = [json.loads(line) for line in src]
    with open(args.output, "w", encoding="utf-8") as out:
        for first in range(0, len(rows), BLOCK):
            block = rows[first : first + BLOCK]
            flat = []  # (列, 候選, token, 前文長度)
            for r, row in enumerate(block):
                prefix = [bos, *tokenizer.encode(row["context"], add_special_tokens=False)]
                for text in row["cands"]:
                    flat.append((r, text, prefix + tokenizer.encode(text, add_special_tokens=False), len(prefix)))
            flat.sort(key=lambda x: len(x[2]))  # 長度相倚的做一批, 減少 padding
            results: list[dict[str, float]] = [{} for _ in block]
            for start in range(0, len(flat), args.batch):
                chunk = flat[start : start + args.batch]
                values = score([c[2] for c in chunk], [c[3] for c in chunk])
                for (r, text, _, _), value in zip(chunk, values, strict=True):
                    results[r][text] = value
            for row, scores in zip(block, results, strict=True):
                out.write(json.dumps({"id": row["id"], "scores": scores}, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{first + len(block)}/{len(rows)}", flush=True)


if __name__ == "__main__":
    main()
