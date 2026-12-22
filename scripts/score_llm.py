# ruff: noqa: RUF002
"""LLM 參考點 (第 2 階段): 佇有 GPU 的機器跑, 算 log P(候選 | 前一句)。干焦量, 毋出貨。

  python score_llm.py --model Bohanlu/Taigi-Llama-2-7B llm-in.jsonl llm-scores.jsonl

輸入逐列 {"id", "context", "cands": [文字]}; 輸出 {"id", "scores": {文字: log P}}。
前文直接接佇候選頭前 (無加提示詞)。依賴 torch＋transformers (毋是本專案的依賴)。
"""

import argparse
import json

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.bfloat16).to("cuda").eval()
    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id

    with open(args.input, encoding="utf-8") as src, open(args.output, "w", encoding="utf-8") as out:
        for line in src:
            row = json.loads(line)
            prefix = [tokenizer.bos_token_id, *tokenizer.encode(row["context"], add_special_tokens=False)]
            # 逐个候選: 前文接候選, 干焦加總候選部份的 log P
            sequences = [prefix + tokenizer.encode(text, add_special_tokens=False) for text in row["cands"]]
            scores = {}
            for start in range(0, len(sequences), args.batch):
                chunk = sequences[start : start + args.batch]
                width = max(map(len, chunk))
                ids = torch.full((len(chunk), width), pad, dtype=torch.long)
                mask = torch.zeros((len(chunk), width), dtype=torch.long)
                for i, seq in enumerate(chunk):
                    ids[i, : len(seq)] = torch.tensor(seq)
                    mask[i, : len(seq)] = 1
                with torch.no_grad():
                    logits = model(input_ids=ids.cuda(), attention_mask=mask.cuda()).logits
                logp = torch.log_softmax(logits[:, :-1].float(), dim=-1)
                token = logp.gather(2, ids[:, 1:].cuda().unsqueeze(2)).squeeze(2).cpu()
                for i, seq in enumerate(chunk):
                    text = row["cands"][start + i]
                    scores[text] = float(token[i, len(prefix) - 1 : len(seq) - 1].sum())
            out.write(json.dumps({"id": row["id"], "scores": scores}, ensure_ascii=False) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
