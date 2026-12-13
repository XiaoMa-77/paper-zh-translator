# papertrans (`paper-zh-translator`)

[![CI](https://github.com/XiaoMa-77/paper-zh-translator/actions/workflows/ci.yml/badge.svg)](https://github.com/XiaoMa-77/paper-zh-translator/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/XiaoMa-77/paper-zh-translator)](https://github.com/XiaoMa-77/paper-zh-translator/releases)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[中文](README.md) · [English](README_EN.md) · [Quick Start](#quick-start) · [MCP Server](#mcp-server-integration) · [QA Gate](#built-in-qa-gate) · [Design](DESIGN.md) · [Changelog](CHANGELOG.md)

**Translate English academic PDFs into Chinese PDFs while strictly preserving two-column layouts, figure/table placement, captions, and display formulas. Pure local CLI & MCP tool powered by PyMuPDF + Chromium printing — no server, no database.**

![Side-by-side comparison of original English paper and translated Chinese PDF](docs/compare.png)

---

## Core Design Principle

Naively stuffing translated text back onto PDF coordinates breaks two-column flows, floats figures into wrong sections, and shatters formulas. `papertrans` enforces a strict separation of concerns: **deterministic code owns the geometry and layout; the LLM owns only language translation.** The model never sees bounding boxes, and the renderer never asks the model where to place a block.

## Quick Start

Verify your local browser, CJK font, and layout pipeline offline using the bundled synthetic two-column sample [samples/toy-paper.pdf](samples/toy-paper.pdf) (no API key needed):

```bash
git clone https://github.com/XiaoMa-77/paper-zh-translator.git
cd paper-zh-translator
python -m pip install -e .
papertrans doctor
papertrans run samples/toy-paper.pdf -o build/demo --provider none --output build/demo/out.pdf
```

Inspect `build/demo/out.pdf` and `build/demo/report.json`. Set `PAPERTRANS_BROWSER` to specify a Chromium / `chrome-headless-shell` binary, or install Playwright (`pip install playwright && playwright install chromium`) as fallback.

## Configure a Translation Model

`--provider openai` works with any OpenAI-compatible API (OpenAI, DeepSeek, Qwen, local vLLM, Ollama):

```bash
export LLM_BASE_URL=https://api.deepseek.com/v1
export LLM_API_KEY=sk-xxxx
export LLM_MODEL=deepseek-chat

papertrans run paper.pdf -o build/paper --provider openai
```

## MCP Server Integration

Expose all translation and audit stages directly to Claude Desktop or any MCP client (compatible with `mcp` 1.x/2.x):

```bash
pip install "papertrans[mcp]"
```

```json
{
  "mcpServers": {
    "papertrans": {
      "command": "papertrans-mcp",
      "env": {
        "LLM_API_KEY": "sk-xxx",
        "LLM_BASE_URL": "https://api.deepseek.com/v1",
        "LLM_MODEL": "deepseek-chat"
      }
    }
  }
}
```

Tools provided: `doctor`, `extract_structure`, `translate_workdir`, `build_pdf`, `qa_report`, and `translate_paper`.

## CLI Commands & Options

| Command | Purpose |
| --- | --- |
| `papertrans run <pdf> -o <dir>` | End-to-end: extract -> translate -> paginate -> print -> QA |
| `papertrans extract <pdf> -o <dir> [--review]` | Extract `doc.json` + cropped `fig/` assets |
| `papertrans translate <dir> --provider openai` | Translate extracted blocks (re-run after editing glossary without re-extracting) |
| `papertrans build <dir>` | Layout, print, and audit PDF without re-translating |
| `papertrans report <dir>` | Print structured QA summary |
| `papertrans doctor` | Check Chromium, fonts, and dependencies |

Key flags: `--provider none|openai`, `--model`, `--glossary examples/glossary.example.yaml`, `--style academic|plain`, `--columns 1|2`, `--tables auto|image`, `--review`.

Exit codes: `0` pass · `3` manual review needed · `4` render failure.

## How It Works

![Pipeline architecture](docs/pipeline.png)

1. **Real Measured Pagination**: Measures actual browser `offsetHeight` rather than guessing character widths.
2. **LaTeX-Style Floating Spans**: Defers oversized cross-column blocks to the top of the next page to eliminate awkward half-empty CSS multi-column breaks.
3. **Formulas Preserved as Images**: Keeps display equations visually exact rather than risking subtle subscript corruption in MathML conversion.
4. **Distributable CJK Fonts**: Uses SIL OFL Noto Serif CJK (ready for Linux & Docker via [Dockerfile](Dockerfile)).

## Built-In QA Gate

Every `run` / `build` generates `report.json` across three audit stages:
- **`source_audit`**: Checks every source block, figure, table, algorithm, and numbered reference against the original PDF.
- **`translation_review`**: Evidence-backed semantic omission check with fingerprint caching and automatic retry of unusable outputs.
- **`printed_audit`**: Verifies that translated blocks actually rendered on the final PDF without overflow, missing figures, or altered formula crops; automatically falls back to image tables if reconstructed HTML drops numbers/symbols.

| Check | Threshold |
| --- | --- |
| Block translation coverage | >= 99% |
| Numeric consistency | 100% of source numbers preserved |
| Page bottom overflow | 0 pages |
| Figures / Tables / Formulas | Exact count parity with source PDF |

For tricky vector figures or multi-page tables, inspect cropped regions with `--review` and override exact coordinates in `overrides.json` before re-running.

## Development & Verification

```bash
bash scripts/verify.sh                                        # Syntax + ruff + pytest + smoke
python tests/smoke.py
PAPERTRANS_SAMPLE=samples/toy-paper.pdf python tests/smoke.py
python -m pytest -q
```

## License

[MIT License](LICENSE) © 2026 XiaoMa-77. This repository ships only the CLI tool and a self-generated synthetic sample PDF; please use translated outputs within applicable copyright terms.
