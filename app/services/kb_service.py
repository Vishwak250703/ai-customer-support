"""Knowledge base storage. Every change rebuilds the search index from the database."""
import io

from sqlalchemy.orm import Session

from app.core.retrieval import Entry, knowledge, split_text
from app.models.db_models import KBFAQ, KBDocument
from app.shop import get_shop

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 200


class UploadError(ValueError):
    pass


def reindex(db: Session) -> None:
    entries = [Entry(id=f.id, article=f.article or f.id, title=f.question, text=f.answer, keywords=f.keywords or "",
                     language=f.language, category=f.category)
               for f in db.query(KBFAQ).filter_by(is_active=True).order_by(KBFAQ.created_at, KBFAQ.id)]
    for doc in db.query(KBDocument).order_by(KBDocument.created_at):
        chunks = split_text(doc.raw_content or "")
        doc.chunk_count, doc.is_indexed = len(chunks), bool(chunks)
        entries += [Entry(id=f"{doc.id}:{n}", article=doc.id, title=doc.title, text=chunk, kind="document")
                    for n, chunk in enumerate(chunks)]
    db.commit()
    knowledge.rebuild(entries)


def seed_faqs(db: Session) -> int:
    if db.query(KBFAQ).count():
        return 0
    articles = get_shop().load_json("kb.json")
    for a in articles:
        for lang in ("de", "en"):
            if lang in a:
                db.add(KBFAQ(article=a["id"], language=lang, category=a["category"], question=a[lang]["q"],
                             answer=a[lang]["a"], keywords=a[lang].get("alt", "")))
    db.commit()
    return len(articles)


def extract_text(filename: str, content: bytes) -> str:
    """Checks the content, not just the file name."""
    if len(content) > MAX_UPLOAD_BYTES:
        raise UploadError("File is larger than 5 MB")
    if filename.lower().endswith(".pdf"):
        if not content.startswith(b"%PDF"):
            raise UploadError("This is not a valid PDF")
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(content))
            if len(reader.pages) > MAX_PDF_PAGES:
                raise UploadError(f"PDF has more than {MAX_PDF_PAGES} pages")
            text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except UploadError:
            raise
        except Exception as e:
            raise UploadError("The PDF could not be read") from e
        if len(text.strip()) < 20:
            raise UploadError("No text found. Scanned PDFs need OCR first")
        return text
    if filename.lower().endswith((".txt", ".md")):
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError:
            return content.decode("cp1252", errors="replace")
    raise UploadError("Only PDF, TXT and MD files are supported")
