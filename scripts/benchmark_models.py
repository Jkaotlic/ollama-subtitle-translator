#!/usr/bin/env python3
"""Reproducible EN->RU subtitle benchmark across local LLM models."""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subforge.config import ProviderConfig
from subforge.providers import create_provider
import translate_srt as ts

_TAG_RE = re.compile(r"<[^>]+>|\{\\[^}]+\}")


def _tag_count(text: str) -> int:
    return len(_TAG_RE.findall(text or ""))


def benchmark_model(
    model: str,
    originals: list[str],
    provider_kind: str,
    base_url: str,
    api_key: str,
    target_lang: str,
    num_ctx: int,
    max_chars: int,
) -> dict:
    cfg = ProviderConfig(
        kind=provider_kind,
        base_url=base_url,
        model=model,
        api_key=api_key,
        num_ctx=num_ctx,
    )
    provider = create_provider(cfg)
    translator = ts.Translator(
        model=model,
        aux_model=model,
        target_lang=target_lang,
        main_provider=provider,
        aux_provider=provider,
        unload_between_stages=False,
        num_ctx=num_ctx,
    )
    t0 = time.perf_counter()
    try:
        translations = translator.translate_batch(
            originals,
            max_chars=max_chars,
            parallel_chunks=1,
        )
        elapsed = time.perf_counter() - t0
    finally:
        provider.unload(model)
        translator.close()

    total = len(originals)
    untranslated = sum(
        1 for o, tr in zip(originals, translations)
        if not tr or not tr.strip() or ts.seems_untranslated(o, tr, target_lang)
    )
    src_tags = sum(_tag_count(o) for o in originals)
    kept_tags = sum(min(_tag_count(o), _tag_count(tr)) for o, tr in zip(originals, translations))
    tag_pct = (100.0 * kept_tags / src_tags) if src_tags else 100.0
    lps = total / max(0.001, elapsed)
    eta_1000 = 1000.0 / max(0.001, lps)

    samples = []
    for o, tr in zip(originals, translations):
        if len(o.strip()) >= 16:
            samples.append((o.strip().replace("\n", " "), (tr or "").strip().replace("\n", " ")))
        if len(samples) >= 5:
            break

    return {
        "model": model,
        "lines": total,
        "elapsed_s": elapsed,
        "lines_per_sec": lps,
        "eta_1000_s": eta_1000,
        "untranslated": untranslated,
        "tag_pct": tag_pct,
        "samples": samples,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark local LLM models on an SRT sample.")
    parser.add_argument("--srt", required=True, help="Path to source .srt file")
    parser.add_argument("--models", nargs="+", required=True, help="Model IDs to test")
    parser.add_argument("--provider", choices=["ollama", "openai_compat"], default="ollama")
    parser.add_argument("--url", default="http://127.0.0.1:11434", help="LLM base URL")
    parser.add_argument("--api-key", default="", help="Optional API key for openai_compat")
    parser.add_argument("--target-lang", default="Russian")
    parser.add_argument("--limit", type=int, default=120, help="Max subtitle blocks to test")
    parser.add_argument("--num-ctx", type=int, default=8192)
    parser.add_argument("--max-chars", type=int, default=1800)
    args = parser.parse_args()

    text, enc = ts.read_srt_file(Path(args.srt))
    blocks = ts.parse_srt(text)[: args.limit]
    originals = [b.text() for b in blocks]
    print(f"Loaded {len(originals)} blocks from {args.srt} ({enc})")
    print("-" * 72)

    results = []
    for model in args.models:
        print(f"Benchmarking {model} ...")
        try:
            res = benchmark_model(
                model=model,
                originals=originals,
                provider_kind=args.provider,
                base_url=args.url,
                api_key=args.api_key,
                target_lang=args.target_lang,
                num_ctx=args.num_ctx,
                max_chars=args.max_chars,
            )
            results.append(res)
            print(
                f"  time={res['elapsed_s']:.1f}s | {res['lines_per_sec']:.2f} lines/s | "
                f"ETA(1000)={res['eta_1000_s']:.0f}s | untrans={res['untranslated']}/{res['lines']} | "
                f"tags={res['tag_pct']:.0f}%"
            )
            for src, tgt in res["samples"]:
                print(f"    EN: {src}")
                print(f"    TR: {tgt}")
        except Exception as exc:
            print(f"  FAILED: {exc}")
        print("-" * 72)

    if results:
        print("SUMMARY:")
        print(f"{'Model':<32} {'lines/s':>8} {'ETA1000':>8} {'untrans':>9} {'tags%':>7}")
        for r in results:
            print(
                f"{r['model']:<32} {r['lines_per_sec']:>8.2f} {r['eta_1000_s']:>7.0f}s "
                f"{r['untranslated']:>4}/{r['lines']:<4} {r['tag_pct']:>6.0f}%"
            )


if __name__ == "__main__":
    main()
