"""Pinned corpus sources and text-only chunking."""

import re
from collections import Counter
from pathlib import Path
from unicodedata import normalize

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "data" / "cache" / "rag"
SWC_REPO = "SmartContractSecurity/SWC-registry"
SWC_REV = "1b6227074ecd180b374e4844153afdda0332f979"
AUDIT_REPO = "trailofbits/publications"
AUDIT_REV = "cede53eb08f8d71f05db125d952b2633d8187d0e"
REPORTS = {
    "uniswap-v3": "UniswapV3Core.pdf",
    "balancer": "BalancerCore.pdf",
    "aave": "aaveprotocol.pdf",
    "compound-2": "compound-2.pdf",
    "compound-3": "compound-3.pdf",
    "compound-governance": "compound-governance.pdf",
    "curve": "curve-summary.pdf",
    "dapphub": "dapphub.pdf",
    "maker-mcd": "mc-dai.pdf",
    "maker-sai": "sai.pdf",
    "set-protocol": "setprotocol.pdf",
}


class Chunk(BaseModel):
    id: str
    title: str
    text: str
    source: str


def swc_chunks(path: Path) -> list[Chunk]:
    parts = re.split(r"(?m)^#{1,2} +([^\n]+)\n", path.read_text(encoding="utf-8"))
    sections = dict(zip(parts[1::2], parts[2::2]))
    text = "\n\n".join(
        f"{heading}\n{body.strip()}" for heading in ("Description", "Remediation")
        if (body := sections.get(heading, "")).strip()
    )
    text = re.sub(r"\[([^\]]+)\]\([^\s)]+\)", r"\1", text)
    return [Chunk(id=path.stem, title=sections["Title"].strip(), text=text,
                  source=f"https://github.com/{SWC_REPO}/blob/{SWC_REV}/entries/docs/{path.name}")]


def audit_chunks(path: Path, slug: str) -> list[Chunk]:
    from pypdf import PdfReader

    chunks = []
    sections = Counter()
    section_heading = re.compile(r"(Description|Recommendations?)\s*:?", re.I)
    stop_heading = re.compile(
        r"^(Description|Recommendations?|Exploit\s+Scenario|Proof\s+of\s+Concept|Technical\s+Details|"
        r"References|Appendix|Figure\s+\d)\b", re.I,
    )
    source = f"https://raw.githubusercontent.com/{AUDIT_REPO}/{AUDIT_REV}/reviews/{path.name}"
    finding, title = "summary", slug
    for page_number, page in enumerate(PdfReader(path).pages, 1):
        text = normalize("NFKC", page.extract_text(extraction_mode="layout") or "")
        lines = [" ".join(line.split()) for line in text.replace("\x00", "").replace("\u200b", "").splitlines()]
        lines = [line for line in lines if line]
        starts = [i for i, line in enumerate(lines) if section_heading.fullmatch(line)]
        if not starts:
            continue
        for line in lines[:min(starts[0], 3)]:
            if match := re.match(r"^(\d+)\.\s+\D", line):
                finding, title = f"f{match[1]}", line
                break
        for i in starts:
            heading = lines[i].rstrip(":")
            body = []
            for line in lines[i + 1:]:
                if stop_heading.match(line) or line.startswith("©"):
                    break
                body.append(line)
            words = " ".join(body).split()
            if len(words) < 10:
                continue
            key = f"audit:{slug}:{finding}:{heading.lower().rstrip('s')}"
            for offset in range(0, len(words), 180):
                sections[key] += 1
                chunks.append(Chunk(id=f"{key}:{sections[key]}",
                                    title=title, text=f"{heading}\n{' '.join(words[offset:offset + 180])}",
                                    source=f"{source}#page={page_number}"))
    return chunks


def load_corpus(cache: Path = CACHE) -> list[Chunk]:
    corpus = cache / "corpus"
    swc = [corpus / "swc" / f"SWC-{number}.md" for number in range(100, 137)]
    audits = [corpus / name for name in REPORTS.values()]
    if any(not path.is_file() for path in [*swc, *audits]):
        raise FileNotFoundError("RAG corpus missing. Run uv run --no-sync python scripts/fetch_rag.py")
    chunks = [chunk for path in swc for chunk in swc_chunks(path)]
    for slug, name in REPORTS.items():
        chunks.extend(audit_chunks(corpus / name, slug))
    return chunks
