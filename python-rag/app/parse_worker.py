"""Isolated, bounded adapter around official LlamaIndex Readers."""

import json
import sys
from pathlib import Path


def parse(path: str, max_pages: int) -> list[dict]:
    from llama_index.core import Document
    from llama_index.readers.file import DocxReader, MarkdownReader, PDFReader
    from pypdf import PdfReader

    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".pdf":
        if len(PdfReader(path).pages) > max_pages:
            raise ValueError("page limit exceeded")
        documents = PDFReader(return_full_document=False).load_data(source)
    elif suffix == ".docx":
        from zipfile import ZipFile

        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 40 * 1024 * 1024:
                raise ValueError("uncompressed DOCX exceeds limit")
        documents = DocxReader().load_data(source)
    elif suffix == ".md":
        documents = MarkdownReader().load_data(str(source))
    elif suffix == ".txt":
        documents = [Document(text=source.read_text(encoding="utf-8"))]
    else:
        raise ValueError("unsupported file format")
    if sum(len(document.text) for document in documents) > 2_000_000:
        raise ValueError("extracted text limit exceeded")
    return [{"text": document.text, "metadata": document.metadata} for document in documents]


if __name__ == "__main__":
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (25, 25))
    try:
        print(json.dumps(parse(sys.argv[1], int(sys.argv[2]))))
    except Exception:
        # No document paths, original text, credentials or parser traceback in output.
        print(json.dumps({"error": "document parser rejected the file"}))
        sys.exit(1)
