from app.rag.chunker import chunk_text

def test_empty_text():
    assert chunk_text("   ") == []

def test_short_text_is_one_chunk():
    assert chunk_text("Settlement is T+2.") == ["Settlement is T+2."]

def test_long_paragraph_respects_size():
    chunks = chunk_text("word " * 1000, chunk_size=200, overlap=40)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)

def test_paragraphs_are_grouped_with_overlap():
    paras = [f"Paragraph {i}. " + "x" * 100 for i in range(10)]
    chunks = chunk_text("\n\n".join(paras), chunk_size=300, overlap=40)
    assert len(chunks) > 1
    assert all(len(c) <= 300 + 40 + 2 for c in chunks)
    assert "Paragraph 0." in chunks[0]
    assert "Paragraph 9." in chunks[-1]

def test_chunk_text_preserves_content_and_respects_overlap():
    text = "A" * 20
    chunks = chunk_text(text, chunk_size=10, overlap=2)

    assert chunks == ["A" * 10, "A" * 10, "A" * 4]
