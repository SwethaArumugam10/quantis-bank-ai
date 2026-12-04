from io import BytesIO
from pypdf import PdfReader
from app.utils.errors import BusinessRuleError

def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith((".txt", ".md")):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BusinessRuleError("Text files must be UTF-8 encoded") from exc
    if name.endswith(".pdf"):
        if not data.startswith(b"%PDF-"):
            raise BusinessRuleError("File is not a valid PDF")
        try:
            reader = PdfReader(BytesIO(data))
            return "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # pypdf raises many exception types
            raise BusinessRuleError("Could not read the PDF (corrupt or encrypted?)") from exc
    raise BusinessRuleError("Unsupported file type. Use .pdf, .txt or .md")