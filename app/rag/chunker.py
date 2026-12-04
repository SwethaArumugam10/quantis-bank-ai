import re

def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> list[str]:
    """Paragraph-aware chunking with overlap.

    Paragraphs are packed into chunks up to chunk_size characters. A paragraph
    longer than chunk_size is split with a sliding window. When a new chunk
    starts, the tail of the previous one is repeated so a sentence cut at the
    boundary stays retrievable. Chunks may exceed chunk_size by up to `overlap`.
    """
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []

    chunks: list[str] = []
    current = ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) > chunk_size:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_split_long(para, chunk_size, overlap))
        elif current and len(current) + len(para) + 2 > chunk_size:
            chunks.append(current)
            tail = current[-overlap:]
            if " " in tail:
                tail = tail[tail.index(" ") + 1:]   # start at a word boundary
            current = f"{tail}\n\n{para}"
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks

def _split_long(text: str, size: int, overlap: int) -> list[str]:
    out, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start, end)
            if cut > start + size // 2:
                end = cut
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return out