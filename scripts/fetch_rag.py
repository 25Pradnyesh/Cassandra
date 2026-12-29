"""Download the pinned RAG source documents and build the search index in the ignored cache."""

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

from cassandra_audit.rag.corpus import AUDIT_REPO, AUDIT_REV, CACHE, REPORTS, SWC_REPO, SWC_REV


def download(url: str, path: Path) -> None:
    if path.is_file():
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
    try:
        with urlopen(url, timeout=60) as response, pending.open("wb") as output:
            copyfileobj(response, output)
        size = response.headers["Content-Length"]
        if size and pending.stat().st_size != int(size):  # urllib does not report a cut-off download
            raise OSError(f"the download of {path.name} was cut off")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def main() -> None:
    corpus = CACHE / "corpus"
    swc = corpus / "swc"
    swc.mkdir(parents=True, exist_ok=True)
    archive = corpus / "swc.zip"
    download(f"https://codeload.github.com/{SWC_REPO}/zip/{SWC_REV}", archive)
    with ZipFile(archive) as registry:
        entries = [name for name in registry.namelist() if re.fullmatch(r"[^/]+/entries/docs/SWC-\d+\.md", name)]
        for name in entries:
            path = swc / Path(name).name
            if not path.is_file():
                with NamedTemporaryFile(dir=swc, delete=False) as output:
                    output.write(registry.read(name))
                Path(output.name).replace(path)
    base = f"https://raw.githubusercontent.com/{AUDIT_REPO}/{AUDIT_REV}/reviews"
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(lambda name: download(f"{base}/{name}", corpus / name), REPORTS.values()))
    print(f"Cached {len(entries)} SWC Markdown entries and {len(REPORTS)} audit PDFs in {corpus}")
    # Otherwise the first audit downloads the embedding model and spends minutes on this, without a word.
    print("Building the search index, a few minutes the first time...", flush=True)
    from cassandra_audit.rag import search
    search("reentrancy", rerank=False)
    print("Search index ready")


if __name__ == "__main__":
    main()
