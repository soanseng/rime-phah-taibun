"""Build all Rime dictionary files from downloaded data sources.

Orchestrates the full preprocessing pipeline:
1. Extract word frequencies + sentences from iCorpus corpus
1b. Extract per-identity frequencies from iCorpus parallel files
2. Extract word frequencies + sentences from Ungian corpus
2b. Extract word frequencies + sentences from 康軒 textbooks
2c. Extract word frequencies + sentences from 900例句
2d. Extract nmtl literary corpus sentences + frequencies
2e. Extract KipSutian example sentences
2f. Extract TL frequencies, identity pairs + counts from NAER example sentences
3. Convert ChhoeTaigi CSVs → Rime dict.yaml (with corpus frequency boost).
   All corpus extraction runs BEFORE this step so a single fresh run
   carries every corpus into the dictionary weights — no dependency on
   stale TSVs from a previous run.
3b. Build and append Taigi input method dictionary supplement
3c. Append curated reading variants
3d. Parse + append MOE STTI terminology and placename entries (+ NAER-reviewed readings/words)
4. Parse LKK rules → hanlo_rules.yaml
4b. Parse light-tone rules → lighttone_rules.json
4c. Parse MOE 700字 → moe700.yaml
5. Build Mandarin→Taiwanese mapping
6. Validate generated dictionary
7. Build light-tone entries from corpus frequencies + append
8. Build bigram phrases from all corpora + append
9. Enforce long-word-first weight invariant
10. Re-validate dictionary (final artifact, with known-keys gate)
11. Generate homograph hints, octagram grammar + word-boundary counts, wordlist, word-key snapshot

Usage:
    uv run python scripts/build_all.py
    uv run python scripts/build_all.py --data-dir /path/to/data --output-dir /path/to/schema
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def run_step(description: str, cmd: list[str]) -> bool:
    """Run a pipeline step, printing status."""
    print(f"\n{'=' * 60}")
    print(f"  {description}")
    print(f"{'=' * 60}")
    result = subprocess.run(cmd, capture_output=False)
    if result.returncode != 0:
        print(f"  FAILED: {description}")
        return False
    return True


def main(argv: list[str] | None = None) -> None:
    """Run the full build pipeline."""
    parser = argparse.ArgumentParser(description="Build all Rime dictionary files")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Path to downloaded data directory (default: data/)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("schema"),
        help="Output directory for generated files (default: schema/)",
    )
    args = parser.parse_args(argv)

    data = args.data_dir
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)

    python = sys.executable
    steps_ok = True

    # Pre-define output paths for corpus extractors (used in Steps 2-3, 7-8)
    nmtl_freq = data / "nmtl_freq.tsv"
    nmtl_sentences = data / "nmtl_sentences.txt"
    kipsutian_sent_freq = data / "kipsutian_sent_freq.tsv"
    kipsutian_sentences = data / "kipsutian_sentences.txt"
    kok4hau7_freq = data / "kok4hau7_freq.tsv"
    kok4hau7_sentences = data / "kok4hau7_sentences.txt"
    leku900_freq = data / "900leku_freq.tsv"
    leku900_sentences = data / "900leku_sentences.txt"
    naer_xlsx = data / "naer" / "apply-template.xlsx"
    naer_identity = data / "naer_identity.tsv"
    naer_freq = data / "naer_freq.tsv"
    naer_bigrams = data / "naer_bigrams.tsv"
    supplement_dir = data / "Taigi-Input-method-dictionary-supplement"
    supplement_entries = data / "dictionary_supplement_entries.tsv"
    supplement_report = data / "dictionary_supplement_report.tsv"
    # Curated 書面語 supplement; repo-root-relative because build_all runs
    # from the repo root (as do all child script invocations below).
    written_supplement = Path("scripts/data/written_supplement.tsv")
    # MOE STTI terminology + placename source TSVs (Step 3d). STTI ships
    # with source attribution: the program page states results are
    # 提供一般大眾參考運用 even though the site copyright line reads
    # "All rights reserved" (user-confirmed open-use intent).
    stti_ods = data / "stti_ttg" / "ttg_20241219.ods"
    stti_entries = data / "stti_entries.tsv"
    placename_odt_dir = data / "moe_placenames" / "odt"
    placename_entries = data / "placename_entries.tsv"
    # MOE《讀文章蓋趣味》01/02 官方讀音 (Step 3e 尾手接入 3d append): 來源是
    # committed roman.json, 無 data/ 相依; 著作權屬教育部, 佮讀文章頁面
    # 仝款標示出處 (AGENTS.md 外部資料來源表)。
    article_roman_json = Path("docs/read/data/roman.json")
    article_official_entries = data / "moe_article_official_entries.tsv"
    # 台語台「台語新詞辭庫」(CC BY 4.0): committed 快照 → 來源 TSV。快照由
    # `scripts/taigitv_words.py fetch` 更新 (發版前先 `check`); 建字典免網路。
    taigitv_snapshot = Path("scripts/taigitv_words.tsv")
    taigitv_entries = data / "taigitv_entries.tsv"
    lighttone_output = data / "lighttone_entries.tsv"
    # True only when Step 3 rebuilt the dictionary THIS run. Every tail
    # step that reads or append-writes the dict gates on it, so a failed
    # or skipped conversion can never layer appends onto the previous
    # build's stale artifact.
    dict_rebuilt = False

    # Step 1: Extract iCorpus frequencies + sentences
    icorpus_file = data / "icorpus_ka1_han3-ji7" / "語料" / "自動標人工改音標.txt"
    icorpus_freq = data / "icorpus_freq.tsv"
    icorpus_sentences = data / "icorpus_sentences.txt"
    if icorpus_file.exists():
        steps_ok &= run_step(
            "Extract iCorpus word frequencies",
            [
                python,
                "scripts/extract_icorpus_freq.py",
                "--input",
                str(icorpus_file),
                "--output",
                str(icorpus_freq),
                "--sentences",
                str(icorpus_sentences),
            ],
        )
    else:
        print(f"SKIP: iCorpus not found at {icorpus_file}")

    # Step 1b: Extract per-identity (han, TL) counts from iCorpus parallel files
    icorpus_han = data / "icorpus_ka1_han3-ji7" / "語料" / "自動標人工改漢字.txt"
    identity_freq = data / "identity_freq.tsv"
    identity_bigrams = data / "identity_bigrams.tsv"
    if icorpus_han.exists() and icorpus_file.exists():
        steps_ok &= run_step(
            "Extract iCorpus per-identity frequencies",
            [
                python,
                "scripts/extract_identity_freq.py",
                "--han",
                str(icorpus_han),
                "--tl",
                str(icorpus_file),
                "--output",
                str(identity_freq),
                "--bigram-output",
                str(identity_bigrams),
            ],
        )
    else:
        print(f"SKIP: iCorpus parallel hanzi file not found at {icorpus_han}")

    # Step 2: Extract Ungian frequencies + sentences
    ungian_dir = data / "Ungian_2009_KIPsupin"
    ungian_freq = data / "ungian_freq.tsv"
    ungian_sentences = data / "ungian_sentences.txt"
    if ungian_dir.exists():
        steps_ok &= run_step(
            "Extract Ungian literary corpus frequencies",
            [
                python,
                "scripts/extract_ungian_freq.py",
                "--input",
                str(ungian_dir),
                "--output",
                str(ungian_freq),
                "--sentences",
                str(ungian_sentences),
            ],
        )
    else:
        print(f"SKIP: Ungian data not found at {ungian_dir}")

    # Step 2b: Extract 康軒 textbook frequencies + sentences
    kok4hau7_dir = data / "kok4hau7-kho3pun2"
    if kok4hau7_dir.exists():
        steps_ok &= run_step(
            "Extract 康軒 textbook frequencies",
            [
                python,
                "scripts/extract_kok4hau7_freq.py",
                "--input",
                str(kok4hau7_dir),
                "--output",
                str(kok4hau7_freq),
                "--sentences",
                str(kok4hau7_sentences),
            ],
        )
    else:
        print(f"SKIP: 康軒 textbook data not found at {kok4hau7_dir}")

    # Step 2c: Extract 900例句 frequencies + sentences
    leku900_json = data / "Sin1pak8tshi7_2015_900-le7ku3" / "minnan900.json"
    if leku900_json.exists():
        steps_ok &= run_step(
            "Extract 常用900例句 frequencies",
            [
                python,
                "scripts/extract_900leku_freq.py",
                "--input",
                str(leku900_json),
                "--output",
                str(leku900_freq),
                "--sentences",
                str(leku900_sentences),
            ],
        )
    else:
        print(f"SKIP: 900例句 not found at {leku900_json}")

    # Step 2f: NAER (國教院 TAT_MOE) example sentences, hanzi + TL pairs.
    # The TL word counts join the corpus boost and the adjacent identity
    # pairs join phrase mining. The identity counts stay out of the weight
    # stage: a code with any identity data demotes its unseen homophones
    # (compute_weights), and 149K tokens are too sparse for that — 圳 lost to
    # 俊 under tsun3 and phrase picks lost their margin (sentence ratchet
    # 0.7 → 0.6, 11 article words gone; real-librime run 2026-12-15). They
    # rank the homograph hint examples instead.
    if naer_xlsx.exists():
        steps_ok &= run_step(
            "Extract NAER per-identity frequencies",
            [
                python,
                "scripts/extract_naer_freq.py",
                "--input",
                str(naer_xlsx),
                "--identity-output",
                str(naer_identity),
                "--freq-output",
                str(naer_freq),
                "--bigram-output",
                str(naer_bigrams),
            ],
        )
    else:
        print(f"SKIP: NAER workbook not found at {naer_xlsx}")

    # KipSutian CSV is nested: public/<date>/bunji/kautian.csv
    kipsutian_base = data / "KipSutianDataMirror" / "public"
    kipsutian_csv = None
    if kipsutian_base.exists():
        for candidate in sorted(kipsutian_base.iterdir(), reverse=True):
            csv_path = candidate / "bunji" / "kautian.csv"
            if csv_path.exists():
                kipsutian_csv = csv_path
                break

    # Step 2d: Extract nmtl literary corpus sentences + frequencies
    nmtl_dir = data / "nmtl_2006_dadwt"
    if nmtl_dir.exists():
        steps_ok &= run_step(
            "Extract nmtl literary corpus",
            [
                python,
                "scripts/extract_nmtl.py",
                "--input",
                str(nmtl_dir),
                "--output",
                str(nmtl_freq),
                "--sentences",
                str(nmtl_sentences),
            ],
        )
    else:
        print(f"SKIP: nmtl data not found at {nmtl_dir}")

    # Step 2e: Extract KipSutian example sentences
    if kipsutian_csv and kipsutian_csv.exists():
        steps_ok &= run_step(
            "Extract KipSutian example sentences",
            [
                python,
                "scripts/extract_kipsutian_sentences.py",
                "--input",
                str(kipsutian_csv),
                "--output",
                str(kipsutian_sent_freq),
                "--sentences",
                str(kipsutian_sentences),
            ],
        )

    # Step 3: Convert ChhoeTaigi → dict.yaml (with corpus frequency boost)
    chhoetaigi_dir = data / "ChhoeTaigiDatabase"
    if chhoetaigi_dir.exists():
        convert_cmd = [
            python,
            "scripts/convert_chhoetaigi.py",
            "--input",
            str(chhoetaigi_dir),
            "--output",
            str(out),
        ]
        # Attach extracted corpus frequency TSVs if available
        freq_files = [
            f
            for f in [
                icorpus_freq,
                ungian_freq,
                kok4hau7_freq,
                leku900_freq,
                naer_freq,
                nmtl_freq,
                kipsutian_sent_freq,
            ]
            if f.exists()
        ]
        if freq_files:
            convert_cmd.append("--corpus-freq")
            convert_cmd.extend(str(f) for f in freq_files)
        if identity_freq.exists():
            convert_cmd.extend(["--identity-freq", str(identity_freq)])
        if kipsutian_csv and kipsutian_csv.exists():
            convert_cmd.extend(["--kipsutian-csv", str(kipsutian_csv)])
        convert_cmd.extend(["--weight-overrides", "scripts/weight_overrides.tsv"])
        if run_step(
            "Convert ChhoeTaigi CSVs to Rime dictionary",
            convert_cmd,
        ):
            dict_rebuilt = True
        else:
            steps_ok = False
    else:
        print(f"SKIP: ChhoeTaigi not found at {chhoetaigi_dir}")

    # Step 3b: Build third-party dictionary supplement entries
    if supplement_dir.exists() and dict_rebuilt:
        supplement_cmd = [
            python,
            "scripts/build_dictionary_supplement.py",
            "--input",
            str(supplement_dir),
            "--output",
            str(supplement_entries),
            "--report",
            str(supplement_report),
        ]
        if written_supplement.exists():
            supplement_cmd.extend(["--extra-file", str(written_supplement)])
        steps_ok &= run_step(
            "Build Taigi input method dictionary supplement",
            supplement_cmd,
        )
        dict_yaml = out / "phah_taibun.dict.yaml"
        if dict_yaml.exists() and supplement_entries.exists() and supplement_entries.stat().st_size > 0:
            # The supplement curates words the core dictionaries miss; a
            # (text, code) row already in the freshly built dictionary is a
            # fatal duplicate-entry gate, so those rows are skipped here.
            existing: set[tuple[str, str]] = set()
            with open(dict_yaml, encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 2:
                        existing.add((parts[0], parts[1]))
            appended = skipped = 0
            with open(supplement_entries, encoding="utf-8") as in_f, open(dict_yaml, "a", encoding="utf-8") as out_f:
                for line in in_f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 2 and (parts[0], parts[1]) in existing:
                        skipped += 1
                        continue
                    out_f.write(line)
                    appended += 1
            print(
                f"  Appended {appended} supplement entries ({skipped} duplicate rows skipped) from {supplement_entries}"
            )
            print(f"  Supplement report: {supplement_report}")
    else:
        print("SKIP: Dictionary supplement not run (source or dictionary build missing)")

    # Step 3c: Append curated reading variants (word, variant key) that
    # upstream sources only record under the canonical reading. Weights are
    # copied from the canonical entry so ordering stays source-driven.
    dict_yaml = out / "phah_taibun.dict.yaml"
    if dict_rebuilt and dict_yaml.exists():
        reading_variants = [
            # 教典 records 袂記得 as bē-kì--tit (tit); common writing also
            # uses tsit (e.g. funbiochampion 漢羅文章 "bē-kì-tsit").
            ("袂記得", "be7 ki3 tit4", "be7 ki3 tsit8"),
        ]
        appended = 0
        with open(dict_yaml, encoding="utf-8") as f:
            rows = {}
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 3:
                    rows[(parts[0], parts[1])] = int(parts[2])
        with open(dict_yaml, "a", encoding="utf-8") as f:
            for word, canon_key, variant_key in reading_variants:
                if (word, variant_key) in rows:
                    continue
                weight = rows.get((word, canon_key))
                if weight is None:
                    print(f"  WARNING: variant source missing: {word} {canon_key}")
                    continue
                f.write(f"{word}\t{variant_key}\t{weight}\n")
                appended += 1
        print(f"  Appended {appended} reading-variant entries")

    # Step 3d: Parse MOE STTI terminology + placename lists, then append
    # entries to the freshly built dictionary. STTI terms share the
    # supplement tier (600); placenames carry their own weight column
    # (第一優勢腔 700, 第二優勢腔 650) with 700 as fallback. Only TSVs
    # produced by a successful parse THIS run are consumed — a stale
    # artifact from a previous run must never leak into a new build.
    stti_parsed = False
    if stti_ods.exists():
        stti_parsed = run_step(
            "Parse MOE STTI terminology ODS",
            [
                python,
                "scripts/parse_stti.py",
                "--input",
                str(stti_ods),
                "--output",
                str(stti_entries),
                "--syllabary",
                str(out / "phah_taibun.dict.yaml"),
            ],
        )
        steps_ok &= stti_parsed
    else:
        print(f"SKIP: STTI ODS not found at {stti_ods}")
    placename_parsed = False
    if placename_odt_dir.exists() and any(placename_odt_dir.glob("*.odt")):
        placename_parsed = run_step(
            "Parse MOE placename ODT lists",
            [
                python,
                "scripts/parse_placenames.py",
                "--input",
                str(placename_odt_dir),
                "--output",
                str(placename_entries),
            ],
        )
        steps_ok &= placename_parsed
    else:
        print(f"SKIP: placename ODT dir not found at {placename_odt_dir}")
    taigitv_parsed = False
    if taigitv_snapshot.exists():
        taigitv_parsed = run_step(
            "Parse 台語台台語新詞辭庫 snapshot",
            [
                python,
                "scripts/taigitv_words.py",
                "entries",
                "--snapshot",
                str(taigitv_snapshot),
                "--output",
                str(taigitv_entries),
            ],
        )
        steps_ok &= taigitv_parsed
    else:
        print(f"SKIP: taigitv snapshot not found at {taigitv_snapshot}")
    article_parsed = False
    if article_roman_json.exists():
        article_parsed = run_step(
            "Parse MOE 讀文章蓋趣味 official readings",
            [
                python,
                "scripts/parse_moe_articles.py",
                "--input",
                str(article_roman_json),
                "--output",
                str(article_official_entries),
                "--syllabary",
                str(out / "phah_taibun.dict.yaml"),
            ],
        )
        steps_ok &= article_parsed
    else:
        print(f"SKIP: article roman.json not found at {article_roman_json}")

    dict_yaml = out / "phah_taibun.dict.yaml"
    # 國教院 TAT_MOE 審核表 apply 列 (欠的讀音、新詞) 做仝一个附加來源
    naer_review = Path("scripts/naer_lexicon_review.tsv")
    naer_lexicon_entries = data / "naer_lexicon_entries.tsv"
    naer_reviewed = dict_rebuilt and naer_review.exists()
    if naer_reviewed:
        naer_reviewed = run_step(
            "Collect reviewed NAER readings + new words",
            [
                python,
                "scripts/build_naer_review.py",
                "entries",
                "--review",
                str(naer_review),
                "--output",
                str(naer_lexicon_entries),
            ],
        )
        steps_ok &= naer_reviewed
    if dict_rebuilt and dict_yaml.exists():
        moe_sources = []
        if stti_parsed and stti_entries.exists() and stti_entries.stat().st_size > 0:
            moe_sources.append((stti_entries, 600))
        if placename_parsed and placename_entries.exists() and placename_entries.stat().st_size > 0:
            moe_sources.append((placename_entries, 700))
        if article_parsed and article_official_entries.exists() and article_official_entries.stat().st_size > 0:
            moe_sources.append((article_official_entries, 600))
        if naer_reviewed and naer_lexicon_entries.exists() and naer_lexicon_entries.stat().st_size > 0:
            moe_sources.append((naer_lexicon_entries, 600))
        if taigitv_parsed and taigitv_entries.exists() and taigitv_entries.stat().st_size > 0:
            moe_sources.append((taigitv_entries, 600))
        if moe_sources:
            # Same duplicate-entry gate as the supplement: a (text, code)
            # row already in the dictionary must never be appended twice.
            existing_moe: set[tuple[str, str]] = set()
            with open(dict_yaml, encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 2:
                        existing_moe.add((parts[0], parts[1]))
            appended = skipped = 0
            with open(dict_yaml, "a", encoding="utf-8") as out_f:
                for path, default_weight in moe_sources:
                    with open(path, encoding="utf-8") as in_f:
                        for line in in_f:
                            parts = line.rstrip("\n").split("\t")
                            if len(parts) < 3:
                                continue
                            han, code = parts[1], parts[2]
                            if (han, code) in existing_moe:
                                skipped += 1
                                continue
                            existing_moe.add((han, code))
                            weight = int(parts[3]) if len(parts) >= 4 else default_weight
                            out_f.write(f"{han}\t{code}\t{weight}\n")
                            appended += 1
            print(
                f"  Appended {appended} MOE terminology/placename/article-official/NAER-reviewed/taigitv"
                f" entries ({skipped} duplicate rows skipped)"
            )

    # Step 4: Parse LKK rules
    lkk_csv = data / "lkk_yongji.csv"
    if lkk_csv.exists():
        lkk_cmd = [
            python,
            "scripts/parse_lkk_rules.py",
            "--input",
            str(lkk_csv),
            "--output",
            str(out / "hanlo_rules.yaml"),
        ]
        # 教典 words holding an LKK roman word (毋免, 會曉) stay whole in 自動漢羅
        kautian_words_csv = next(chhoetaigi_dir.rglob("ChhoeTaigi_KauiokpooTaigiSutian.csv"), None)
        if kautian_words_csv:
            lkk_cmd.extend(["--kautian-csv", str(kautian_words_csv)])
        steps_ok &= run_step("Parse LKK rules → hanlo_rules.yaml", lkk_cmd)
    else:
        print(f"SKIP: LKK CSV not found at {lkk_csv}")

    # Step 4b: Parse light-tone rules
    lighttone_csv = data / "khin1siann1-hun1sik4" / "輕聲詞資料" / "全部輕聲詞.csv"
    if lighttone_csv.exists():
        steps_ok &= run_step(
            "Parse light-tone rules → lighttone_rules.json",
            [
                python,
                "scripts/parse_lighttone.py",
                "--input",
                str(lighttone_csv),
                "--output",
                str(out / "lighttone_rules.json"),
            ],
        )
    else:
        print(f"SKIP: Light-tone CSV not found at {lighttone_csv}")

    # Step 4c: Parse MOE 700 recommended characters (+ 常用900例句詞條)
    moe700_csv = data / "700iongji.csv"
    if moe700_csv.exists():
        moe700_cmd = [
            python,
            "scripts/parse_moe700.py",
            "--input",
            str(moe700_csv),
            "--output",
            str(out / "moe700.yaml"),
        ]
        if leku900_json.exists():
            moe700_cmd.extend(["--leku900", str(leku900_json)])
        label = "Parse MOE 700字 + 900例句 → moe700.yaml" if leku900_json.exists() else "Parse MOE 700字 → moe700.yaml"
        steps_ok &= run_step(label, moe700_cmd)
    else:
        print("SKIP: 700iongji.csv not found (run download_resources.sh)")

    # Step 5: Build Mandarin→Taiwanese mapping (hoabun_map.txt)
    if chhoetaigi_dir.exists():
        hoabun_cmd = [
            python,
            "scripts/build_hoabun_map.py",
            "--input",
            str(chhoetaigi_dir),
            "--output",
            str(out / "hoabun_map.txt"),
        ]
        for parsed, extra_tsv in (
            (stti_parsed, stti_entries),
            (placename_parsed, placename_entries),
            (taigitv_parsed, taigitv_entries),
        ):
            if parsed and extra_tsv.exists() and extra_tsv.stat().st_size > 0:
                hoabun_cmd.extend(["--extra-tsv", str(extra_tsv)])
        steps_ok &= run_step(
            "Build Mandarin→Taiwanese mapping (hoabun_map.txt)",
            hoabun_cmd,
        )

    # Step 6: Validate
    dict_yaml = out / "phah_taibun.dict.yaml"
    if dict_rebuilt and dict_yaml.exists():
        steps_ok &= run_step(
            "Validate generated dictionary",
            [python, "scripts/validate_dict.py", str(dict_yaml)],
        )

    # Step 7: Build light-tone entries from corpus frequencies
    dict_yaml = out / "phah_taibun.dict.yaml"
    lighttone_json = out / "lighttone_rules.json"
    all_freq_files = [
        f
        for f in [
            icorpus_freq,
            ungian_freq,
            kok4hau7_freq,
            leku900_freq,
            naer_freq,
            nmtl_freq,
            kipsutian_sent_freq,
        ]
        if f.exists()
    ]
    if dict_rebuilt and dict_yaml.exists() and lighttone_json.exists() and all_freq_files:
        steps_ok &= run_step(
            "Build light-tone entries from corpus frequencies",
            [
                python,
                "scripts/build_lighttone_entries.py",
                "--dict",
                str(dict_yaml),
                "--rules",
                str(lighttone_json),
                "--corpus-freq",
            ]
            + [str(f) for f in all_freq_files]
            + ["--output", str(lighttone_output)],
        )

    # Step 8: Build bigram phrases from all corpora
    sentence_files = [
        f
        for f in [
            icorpus_sentences,
            ungian_sentences,
            kok4hau7_sentences,
            leku900_sentences,
            nmtl_sentences,
            kipsutian_sentences,
        ]
        if f.exists()
    ]
    dict_yaml = out / "phah_taibun.dict.yaml"
    if sentence_files and dict_rebuilt and dict_yaml.exists():
        phrase_output = data / "new_phrases.txt"
        phrase_cmd = (
            [python, "scripts/build_phrases.py", "--dict", str(dict_yaml), "--sentences"]
            + [str(f) for f in sentence_files]
            + ["--output", str(phrase_output), "--min-count", "5"]
        )
        bigram_files = [f for f in (identity_bigrams, naer_bigrams) if f.exists()]
        if bigram_files:
            phrase_cmd.extend(["--identity-bigrams", *map(str, bigram_files)])
        steps_ok &= run_step("Build bigram phrases from all corpora", phrase_cmd)
        # Append new phrases to dict.yaml
        if phrase_output.exists() and phrase_output.stat().st_size > 0:
            with open(dict_yaml, "a", encoding="utf-8") as out_f, open(phrase_output, encoding="utf-8") as in_f:
                out_f.write(in_f.read())
            print(f"  Appended phrases from {phrase_output}")
        # Append new light-tone entries to dict.yaml. Phrases and light-tone
        # rows are both mined against the pre-append dictionary, so the same
        # identity can come out of both (好矣 ho2 ah4): the phrase row wins.
        if lighttone_output.exists() and lighttone_output.stat().st_size > 0:
            appended = set()
            if phrase_output.exists():
                with open(phrase_output, encoding="utf-8") as f:
                    appended = {tuple(line.split("\t")[:2]) for line in f}
            with open(dict_yaml, "a", encoding="utf-8") as out_f, open(lighttone_output, encoding="utf-8") as in_f:
                out_f.writelines(line for line in in_f if tuple(line.split("\t")[:2]) not in appended)
            print(f"  Appended light-tone entries from {lighttone_output}")

    # Step 8b: Orthography normalization (recommended spellings first).
    # Runs after phrases/light-tone so their weight-margin picks keep
    # seeing pre-normalization rows (a +1 sibling would break the margin
    # and silently drop generated rows).
    if dict_rebuilt and dict_yaml.exists():
        normalize_cmd = [python, "scripts/convert_chhoetaigi.py", "--normalize-dict", str(dict_yaml)]
        if kipsutian_csv and kipsutian_csv.exists():
            normalize_cmd.extend(["--kipsutian-csv", str(kipsutian_csv)])
        if identity_freq.exists():
            normalize_cmd.extend(["--identity-freq", str(identity_freq)])
        normalize_cmd.extend(["--pairs-out", str(data / "orthography_pairs.tsv")])
        normalize_cmd.extend(["--weight-overrides", "scripts/weight_overrides.tsv"])
        steps_ok &= run_step("Normalize orthography (教典 recommended spellings)", normalize_cmd)

    # Step 9: Enforce long-word-first weight invariant (PLAN section 9-1A)
    if dict_rebuilt and dict_yaml.exists():
        try:
            from scripts.build_frequency import enforce_dict_file_invariant
        except ModuleNotFoundError:
            from build_frequency import enforce_dict_file_invariant
        raised = enforce_dict_file_invariant(dict_yaml)
        print(f"  Long-word invariant raised {raised} entries")

    # Step 10: Re-validate dictionary (final artifact, after all rewrites)
    if dict_rebuilt and dict_yaml.exists():
        steps_ok &= run_step(
            "Re-validate dictionary (with new phrases)",
            [
                python,
                "scripts/validate_dict.py",
                str(dict_yaml),
                "--known-keys",
                "tests/fixtures/known_keys.yaml",
            ],
        )

    # Step 11a: Homograph hints (同字異音: 文白 + 例詞) for the candidate window
    if dict_rebuilt and dict_yaml.exists():
        hints_cmd = [
            python,
            "scripts/build_homograph_hints.py",
            "--dict",
            str(dict_yaml),
            "--output",
            str(out / "homograph_hints.txt"),
        ]
        wenbai_csv = next(chhoetaigi_dir.rglob("ChhoeTaigi_KauiokpooTaigiSutian.csv"), None)
        if wenbai_csv:
            hints_cmd.extend(["--wenbai-csv", str(wenbai_csv)])
        hint_identity = [f for f in (identity_freq, naer_identity) if f.exists()]
        if hint_identity:
            hints_cmd.extend(["--identity-freq", *map(str, hint_identity)])
        steps_ok &= run_step("Build homograph hints (homograph_hints.txt)", hints_cmd)
    # Step 11a2: word boundaries. The corpus pass counts, per dictionary text, how
    # often the corpora write it as one hyphenated word vs across a word
    # boundary (word_boundaries.tsv).
    word_boundaries = data / "word_boundaries.tsv"
    boundaries_fresh = False
    if dict_rebuilt and dict_yaml.exists():
        boundaries_fresh = run_step(
            "Count corpus word boundaries",
            [
                python,
                "scripts/build_grammar.py",
                "--data-dir",
                str(data),
                "--dict",
                str(dict_yaml),
                "--orthography",
                str(data / "orthography_pairs.tsv"),
                "--boundaries-out",
                str(word_boundaries),
            ],
        )
        steps_ok &= boundaries_fresh
    # Step 11a4: Wordlist for whole-sentence romanization boundaries: words get
    # a hyphen inside, corpus phrases (我欲, 真好) are marked and never joined.
    # Texts the curated sources write as one hyphenated word always count as
    # words, whatever the corpora do (curated_words.py).
    joined_words = data / "joined_words.tsv"
    if dict_rebuilt and dict_yaml.exists():
        curated_cmd = [python, "scripts/curated_words.py", "--output", str(joined_words)]
        if kipsutian_csv and kipsutian_csv.exists():
            curated_cmd.extend(["--kipsutian-csv", str(kipsutian_csv)])
        if stti_ods.exists():
            curated_cmd.extend(["--stti-ods", str(stti_ods)])
        if placename_odt_dir.exists():
            curated_cmd.extend(["--placename-dir", str(placename_odt_dir)])
        if taigitv_snapshot.exists():
            curated_cmd.extend(["--taigitv-snapshot", str(taigitv_snapshot)])
        if supplement_dir.exists():
            curated_cmd.extend(["--supplement-dir", str(supplement_dir)])
        steps_ok &= run_step("Collect words the curated sources write hyphenated", curated_cmd)
        wordlist_cmd = [
            python,
            "scripts/build_wordlist.py",
            "--dict",
            str(dict_yaml),
            "--output",
            str(out / "phah_taibun.wordlist"),
        ]
        # stale counts from an earlier run would mark the wrong phrases
        if boundaries_fresh and word_boundaries.exists():
            wordlist_cmd.extend(["--boundaries", str(word_boundaries)])
        if joined_words.exists():
            wordlist_cmd.extend(["--joined-words", str(joined_words)])
        steps_ok &= run_step("Generate wordlist for sentence word boundaries", wordlist_cmd)
    # Step 11a3: next-word prediction db (librime-predict). The db is written by
    # librime-predict's own build_predict tool; without it the step is skipped
    # and the shipped phah_taibun_predict.db stays as it is; the summary says so,
    # because that db was built from the previous dictionary's spellings.
    predict_stale = False
    predict_tool = shutil.which("build_predict")
    if dict_rebuilt and dict_yaml.exists() and predict_tool:
        steps_ok &= run_step(
            "Build next-word prediction db (phah_taibun_predict.db)",
            [
                python,
                "scripts/build_predict.py",
                "--data-dir",
                str(data),
                "--dict",
                str(dict_yaml),
                "--orthography",
                str(data / "orthography_pairs.tsv"),
                "--tool",
                predict_tool,
                "--output",
                str(out / "phah_taibun_predict.db"),
            ],
        )
    elif dict_rebuilt:
        predict_stale = True
        print("  [skip] phah_taibun_predict.db: build_predict (librime-predict) not on PATH")
    # Step 11b: Snapshot the dictionary key set for release diffing (PLAN 9-2H)
    if dict_rebuilt and dict_yaml.exists():
        try:
            from scripts.build_frequency import write_word_keys
        except ModuleNotFoundError:
            from build_frequency import write_word_keys
        snapshot = write_word_keys(dict_yaml, Path("dist"))
        print(f"  Word-key snapshot: {snapshot}")
    # Step 11c: ranking model — dictionary weights become corpus word
    # probabilities and phah_taibun.gram their collocation lift. Last on
    # purpose: homograph hints, the wordlist and the long-word / light-tone
    # passes above read the curated weights this step replaces.
    if dict_rebuilt and dict_yaml.exists():
        steps_ok &= run_step(
            "Build language-model weights + octagram grammar (phah_taibun.gram)",
            [
                python,
                "scripts/build_language_weights.py",
                "--data-dir",
                str(data),
                "--dict",
                str(dict_yaml),
                "--output-dir",
                str(out),
            ],
        )
        steps_ok &= run_step("Validate ranked dictionary", [python, "scripts/validate_dict.py", str(dict_yaml)])
    # Summary
    print(f"\n{'=' * 60}")
    if steps_ok and dict_rebuilt:
        print("  BUILD COMPLETE")
        if predict_stale:
            print("  WARNING: phah_taibun_predict.db was NOT rebuilt (build_predict not on PATH);")
            print("           the shipped db still reflects the previous dictionary. Install the")
            print("           librime-predict tools and re-run before releasing.")
        print(f"  Output: {out}/")
        print("  Install: ./install.sh")
    else:
        if steps_ok:
            print("  BUILD FAILED — core dictionary was not rebuilt this run")
        else:
            print("  BUILD FAILED — check errors above")
        sys.exit(1)
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
