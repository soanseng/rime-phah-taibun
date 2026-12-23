# ruff: noqa: RUF001
"""蒸餾用的生成語料: 台語 LLM (Taigi-Llama-2-7B, CC BY-NC-SA 4.0) 續寫, 收全漢字短句。

佇有 GPU 的機器, corpus.txt 佇仝目錄; 輸出 synthetic.txt:

  python distill_generate.py 1500000     (欲愛偌濟字)

用進前照 distill_nbest.py --clean-synthetic 濾掉佮 held-out 句仝款的。
GPU 記憶體佮別的服務共用的機器, 愛先算好賰偌濟 (本程序上濟約 20 GB)。
"""

import random
import re
import sys
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

want = int(sys.argv[1])
name = "Bohanlu/Taigi-Llama-2-7B"
tok = AutoTokenizer.from_pretrained(name)
tok.padding_side = "left"
tok.pad_token = tok.pad_token or tok.eos_token
model = AutoModelForCausalLM.from_pretrained(name, dtype=torch.bfloat16).cuda().eval()
lines = [line for line in Path("corpus.txt").read_text(encoding="utf-8").splitlines() if line]
rng = random.Random(20261223)
torch.manual_seed(20261223)
han = re.compile(r"[\u3400-\u9fff\U00020000-\U0003ffff]{3,24}")
seen, chars = set(), 0
with open("synthetic.txt", "w", encoding="utf-8") as out, torch.no_grad():
    batch_no = 0
    while chars < want:
        prompts = ["。".join(rng.sample(lines, 4)) + "。" for _ in range(32)]
        enc = tok(prompts, return_tensors="pt", padding=True).to("cuda")
        gen = model.generate(
            **enc,
            min_new_tokens=150,
            max_new_tokens=200,
            do_sample=True,
            temperature=0.8,
            top_p=0.95,
            repetition_penalty=1.05,
            pad_token_id=tok.pad_token_id,
        )
        for text in tok.batch_decode(gen[:, enc.input_ids.shape[1] :], skip_special_tokens=True):
            # 尾一段定定斷佇半中途, 擲捒
            for part in re.split(r"[。！？，、；：,.!?;:\s「」『』（）()《》\"…—－-]+", text)[:-1]:
                if han.fullmatch(part) and part not in seen:
                    seen.add(part)
                    chars += len(part)
                    out.write(part + "\n")
        out.flush()
        torch.cuda.empty_cache()
        batch_no += 1
        if batch_no % 10 == 0:
            print(batch_no, len(seen), chars, flush=True)
print("GENDONE", len(seen), chars)
