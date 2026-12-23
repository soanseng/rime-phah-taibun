# ruff: noqa: RUF002
"""可出貨的重排語言模型: 佇有 GPU 的機器訓練、打分。依賴 torch＋transformers (毋是本專案的依賴)。

語料一逝一句 (漢字; 國教院 held-out 愛先提掉, rerank_sim 仝一批 build_candidate 句)。

  python train_rank_lm.py scratch corpus.txt out/         從零訓練細的字元 Transformer
  python train_rank_lm.py finetune corpus.txt out/ --base Qwen/Qwen2.5-0.5B   (Apache-2.0)
  python train_rank_lm.py score out/ llm-in.jsonl scores.jsonl   (scratch 的模型)
  python train_rank_lm.py export out/ phah_taibun.rank   (int8, 予 librime-phah-rank; 愛 rank_model_file.py 佇仝目錄)

finetune 的輸出用 score_llm.py --model out/ 打分。兩種攏照驗證句 (2%) 的 loss 揀最好的一版。
"""

import argparse
import json
import math
import random
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

SEED = 20261222
UNK, BOS = 0, 1


def read_corpus(path: Path) -> tuple[list[str], list[str]]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line]
    random.Random(SEED).shuffle(lines)
    held = max(1, len(lines) // 50)
    return lines[held:], lines[:held]


class CharGPT(nn.Module):
    def __init__(self, vocab: int, dim: int, layers: int, heads: int, context: int, dropout: float):
        super().__init__()
        self.token = nn.Embedding(vocab, dim)
        self.position = nn.Embedding(context, dim)
        layer = nn.TransformerEncoderLayer(
            dim, heads, 4 * dim, dropout, activation="gelu", batch_first=True, norm_first=True
        )
        self.blocks = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)
        self.head = nn.Linear(dim, vocab, bias=False)
        self.head.weight = self.token.weight
        nn.init.normal_(self.token.weight, std=0.02)
        nn.init.normal_(self.position.weight, std=0.02)

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        length = ids.shape[1]
        mask = nn.Transformer.generate_square_subsequent_mask(length, device=ids.device)
        x = self.token(ids) + self.position(torch.arange(length, device=ids.device))
        return self.head(self.norm(self.blocks(x, mask=mask, is_causal=True)))


def batches(sequences: list[list[int]], size: int, pad: int):
    """長度相倚的排做伙 (少 padding), 批的次序拍亂。"""
    order = sorted(range(len(sequences)), key=lambda i: len(sequences[i]))
    groups = [order[i : i + size] for i in range(0, len(order), size)]
    random.shuffle(groups)
    for group in groups:
        width = max(len(sequences[i]) for i in group)
        ids = torch.full((len(group), width), pad, dtype=torch.long)
        for row, i in enumerate(group):
            ids[row, : len(sequences[i])] = torch.tensor(sequences[i])
        yield ids


def loss_of(logits: torch.Tensor, ids: torch.Tensor, pad: int) -> tuple[torch.Tensor, int]:
    target = ids[:, 1:]
    loss = F.cross_entropy(logits[:, :-1].flatten(0, 1).float(), target.flatten(), ignore_index=pad, reduction="sum")
    return loss, int((target != pad).sum())


def fit(forward, params, train, valid, pad, epochs, lr, batch, save) -> None:
    """AdamW + 一擺暖身的 cosine; 逐 epoch 量驗證句, 干焦較好才存。"""
    steps = epochs * math.ceil(len(train) / batch)
    optimizer = torch.optim.AdamW(params, lr=lr, weight_decay=0.1)
    warm = max(1, steps // 20)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: s / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / (steps - warm)))
    )
    best = math.inf
    for epoch in range(epochs):
        for ids in batches(train, batch, pad):
            ids = ids.cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss, count = loss_of(forward(ids, pad), ids, pad)
            optimizer.zero_grad()
            (loss / count).backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            optimizer.step()
            schedule.step()
        total, chars = 0.0, 0
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
            for ids in batches(valid, batch, pad):
                ids = ids.cuda()
                loss, count = loss_of(forward(ids, pad), ids, pad)
                total, chars = total + float(loss), chars + count
        print(f"epoch {epoch + 1}: valid nll/token {total / chars:.4f}", flush=True)
        if total / chars < best:
            best = total / chars
            save()


def scratch(args) -> None:
    train_lines, valid_lines = read_corpus(args.corpus)
    counts: dict[str, int] = {}
    for line in train_lines:
        for ch in line:
            counts[ch] = counts.get(ch, 0) + 1
    vocab = {ch: i + 2 for i, ch in enumerate(sorted(c for c, n in counts.items() if n >= 2))}
    pad = len(vocab) + 2
    config = dict(vocab=pad + 1, dim=args.dim, layers=args.layers, heads=args.heads, context=args.context, dropout=0.1)
    model = CharGPT(**config).cuda()
    print(f"params {sum(p.numel() for p in model.parameters()) / 1e6:.2f}M, vocab {pad + 1}", flush=True)

    def encode(line: str) -> list[int]:
        return [BOS] + [vocab.get(ch, UNK) for ch in line[: args.context - 1]]

    args.out.mkdir(parents=True, exist_ok=True)

    def save() -> None:
        torch.save({"config": config, "vocab": vocab, "state": model.state_dict()}, args.out / "model.pt")

    def forward(ids, _pad):
        model.train(torch.is_grad_enabled())
        return model(ids)

    fit(
        forward,
        list(model.parameters()),
        [encode(x) for x in train_lines],
        [encode(x) for x in valid_lines],
        pad,
        args.epochs,
        args.lr,
        args.batch,
        save,
    )


def finetune(args) -> None:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.base)
    tokenizer.bos_token = tokenizer.bos_token or tokenizer.eos_token  # score_llm 愛 BOS
    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=torch.float32).cuda()
    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
    train_lines, valid_lines = read_corpus(args.corpus)

    def encode(line: str) -> list[int]:
        return [tokenizer.bos_token_id, *tokenizer.encode(line, add_special_tokens=False)[: args.context - 1]]

    def forward(ids, pad_id):
        model.train(torch.is_grad_enabled())
        return model(input_ids=ids, attention_mask=(ids != pad_id).long(), use_cache=False).logits

    def save() -> None:
        model.save_pretrained(args.out)
        tokenizer.save_pretrained(args.out)

    fit(
        forward,
        list(model.parameters()),
        [encode(x) for x in train_lines],
        [encode(x) for x in valid_lines],
        pad,
        args.epochs,
        args.lr,
        args.batch,
        save,
    )


def read_items(args) -> list[tuple[list[str], list[float]]]:
    """(候選, 目標分配)。目標 = alpha × 正解 + (1 - alpha) × softmax(老師分數 / temperature)。"""
    teacher = {}
    if args.teacher:
        with open(args.teacher, encoding="utf-8") as fh:
            teacher = {row["id"]: row["scores"] for row in map(json.loads, fh)}
    alpha = args.alpha if args.teacher else 1.0
    items = []
    with open(args.items, encoding="utf-8") as fh:
        for row in map(json.loads, fh):
            cands = row["cands"]
            gold = [float(text == row["gold"]) for text in cands]
            if (alpha == 1.0 and not any(gold)) or (args.teacher and row["id"] not in teacher):
                continue  # 無正解通學 (抑是老師猶未打分)
            share = alpha if any(gold) else 0.0
            target = [share * g for g in gold]
            if share < 1.0:
                soft = torch.softmax(torch.tensor([teacher[row["id"]][c] for c in cands]) / args.temperature, 0)
                target = [t + (1 - share) * s for t, s in zip(target, soft.tolist(), strict=True)]
            items.append((cands, target))
    random.Random(SEED).shuffle(items)
    return items


def rank(args) -> None:
    saved = torch.load(args.init / "model.pt", weights_only=True)
    config, vocab = saved["config"], saved["vocab"]
    model = CharGPT(**config).cuda()
    model.load_state_dict(saved["state"])
    pad, context = config["vocab"] - 1, config["context"]
    train_lines, valid_lines = read_corpus(args.corpus)

    def encode(line: str) -> list[int]:
        return [BOS] + [vocab.get(ch, UNK) for ch in line[: context - 1]]

    items = read_items(args)
    held = max(1, len(items) // 50)
    valid_items, train_items = items[:held], items[held:]
    lm_train, lm_valid = [encode(x) for x in train_lines], [encode(x) for x in valid_lines]
    print(f"items {len(train_items)} train / {held} valid", flush=True)

    def rank_loss(batch) -> torch.Tensor:
        """候選 log P 的 softmax 對目標分配的 cross-entropy (逐項平均)。"""
        sequences = [encode(text) for cands, _ in batch for text in cands]
        width = max(map(len, sequences))
        ids = torch.full((len(sequences), width), pad, dtype=torch.long)
        for i, seq in enumerate(sequences):
            ids[i, : len(seq)] = torch.tensor(seq)
        ids = ids.cuda()
        logp = torch.log_softmax(model(ids)[:, :-1].float(), dim=-1)
        token = logp.gather(2, ids[:, 1:].unsqueeze(2)).squeeze(2)
        total = (token * (ids[:, 1:] != pad)).sum(1)
        counts = [len(cands) for cands, _ in batch]
        scores = nn.utils.rnn.pad_sequence(total.split(counts), batch_first=True, padding_value=-1e30)
        target = nn.utils.rnn.pad_sequence([torch.tensor(t) for _, t in batch], batch_first=True).cuda()
        return -(target * torch.log_softmax(scores, 1)).sum(1).mean()

    steps = args.epochs * math.ceil(len(train_items) / args.batch)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.1)
    warm = max(1, steps // 20)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: s / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / (steps - warm)))
    )
    lm_order = random.Random(SEED)
    args.out.mkdir(parents=True, exist_ok=True)
    best = math.inf
    for epoch in range(args.epochs):
        model.train()
        random.shuffle(train_items)
        for start in range(0, len(train_items), args.batch):
            lm = lm_order.sample(lm_train, args.lm_batch)
            width = max(map(len, lm))
            ids = torch.tensor([seq + [pad] * (width - len(seq)) for seq in lm]).cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss, count = loss_of(model(ids), ids, pad)
                loss = loss / count + args.weight * rank_loss(train_items[start : start + args.batch])
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
        model.eval()
        total, chars, ranked = 0.0, 0, 0.0
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
            for ids in batches(lm_valid, 256, pad):
                ids = ids.cuda()
                loss, count = loss_of(model(ids), ids, pad)
                total, chars = total + float(loss), chars + count
            for start in range(0, held, args.batch):
                chunk = valid_items[start : start + args.batch]
                ranked += float(rank_loss(chunk)) * len(chunk)
        value = total / chars + args.weight * ranked / held
        print(f"epoch {epoch + 1}: lm {total / chars:.4f} rank {ranked / held:.4f}", flush=True)
        if value < best:
            best = value
            torch.save({"config": config, "vocab": vocab, "state": model.state_dict()}, args.out / "model.pt")


def score(args) -> None:
    saved = torch.load(args.model / "model.pt", weights_only=True)
    model = CharGPT(**saved["config"]).cuda().eval()
    model.load_state_dict(saved["state"])
    vocab, context = saved["vocab"], saved["config"]["context"]
    with open(args.input, encoding="utf-8") as src, open(args.output, "w", encoding="utf-8") as out, torch.no_grad():
        for line in src:
            row = json.loads(line)
            scores = {}
            prefix = [BOS] + [vocab.get(ch, UNK) for ch in row["context"]]
            for text in row["cands"]:
                ids = prefix + [vocab.get(ch, UNK) for ch in text]
                cut = max(0, len(ids) - context)  # 前文傷長就對頭切
                ids = [BOS, *ids[cut + 1 :]] if cut else ids
                tensor = torch.tensor([ids]).cuda()
                logp = torch.log_softmax(model(tensor)[0, :-1].float(), dim=-1)
                token = logp.gather(1, tensor[0, 1:].unsqueeze(1)).squeeze(1)
                scores[text] = float(token[-len(text) :].sum())
            out.write(json.dumps({"id": row["id"], "scores": scores}, ensure_ascii=False) + "\n")


def export(args) -> None:
    from rank_model_file import write_model

    saved = torch.load(args.model / "model.pt", weights_only=True, map_location="cpu")
    state = {name: tensor.float().tolist() for name, tensor in saved["state"].items() if name != "head.weight"}
    write_model(args.output, saved["config"], saved["vocab"], state)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("scratch")
    p.add_argument("corpus", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--dim", type=int, default=256)
    p.add_argument("--layers", type=int, default=4)
    p.add_argument("--heads", type=int, default=4)
    p.add_argument("--context", type=int, default=96)
    p.add_argument("--epochs", type=int, default=12)
    p.add_argument("--batch", type=int, default=256)
    p.add_argument("--lr", type=float, default=1e-3)
    p.set_defaults(run=scratch)
    p = sub.add_parser("finetune")
    p.add_argument("corpus", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--base", required=True)
    p.add_argument("--context", type=int, default=128)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--lr", type=float, default=3e-5)
    p.set_defaults(run=finetune)
    p = sub.add_parser("rank")
    p.add_argument("corpus", type=Path)
    p.add_argument("items", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--init", type=Path, required=True, help="scratch 的輸出目錄")
    p.add_argument("--teacher", type=Path)
    p.add_argument("--alpha", type=float, default=0.5, help="有 --teacher 時正解佔偌濟")
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--weight", type=float, default=1.0, help="排序 loss 的加權")
    p.add_argument("--epochs", type=int, default=4)
    p.add_argument("--batch", type=int, default=64, help="逐步偌濟項 (一項上濟 32 候選)")
    p.add_argument("--lm-batch", type=int, default=256)
    p.add_argument("--lr", type=float, default=2e-4)
    p.set_defaults(run=rank)
    p = sub.add_parser("score")
    p.add_argument("model", type=Path)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    p.set_defaults(run=score)
    p = sub.add_parser("export")
    p.add_argument("model", type=Path)
    p.add_argument("output", type=Path)
    p.set_defaults(run=export)
    args = parser.parse_args()
    torch.manual_seed(SEED)
    random.seed(SEED)
    args.run(args)


if __name__ == "__main__":
    main()
