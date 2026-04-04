"""
Knowledge base management — FAQs and document ingestion.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models.db_models import KBFAQ, KBDocument, DocSourceType
from app.models.schemas import FAQCreate, FAQUpdate, FAQOut, KBDocumentOut
from app.services.rag_service import rag_service
from app.api.auth import get_current_user
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/kb", tags=["knowledge-base"])


# ── FAQs ──────────────────────────────────────────────────────────────────────

@router.get("/faqs", response_model=List[FAQOut])
def list_faqs(active_only: bool = False, db: Session = Depends(get_db)):
    q = db.query(KBFAQ)
    if active_only:
        q = q.filter_by(is_active=True)
    return q.order_by(KBFAQ.created_at.desc()).all()


@router.post("/faqs", response_model=FAQOut)
def create_faq(
    body: FAQCreate,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    faq = KBFAQ(**body.model_dump())
    db.add(faq)
    db.commit()
    db.refresh(faq)
    # Index into vector store
    rag_service.add_faq(faq.question, faq.answer, faq.id)
    log.info("FAQ created and indexed: %s", faq.id)
    return faq


@router.put("/faqs/{faq_id}", response_model=FAQOut)
def update_faq(
    faq_id: str,
    body: FAQUpdate,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    faq = db.query(KBFAQ).filter_by(id=faq_id).first()
    if not faq:
        raise HTTPException(404, "FAQ not found")
    for field, val in body.model_dump(exclude_none=True).items():
        setattr(faq, field, val)
    db.commit()
    db.refresh(faq)
    # Re-index
    rag_service.remove_source(faq_id)
    if faq.is_active:
        rag_service.add_faq(faq.question, faq.answer, faq.id)
    return faq


@router.delete("/faqs/{faq_id}")
def delete_faq(
    faq_id: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    faq = db.query(KBFAQ).filter_by(id=faq_id).first()
    if not faq:
        raise HTTPException(404, "FAQ not found")
    rag_service.remove_source(faq_id)
    db.delete(faq)
    db.commit()
    return {"deleted": faq_id}


# ── Documents ─────────────────────────────────────────────────────────────────

@router.get("/documents", response_model=List[KBDocumentOut])
def list_documents(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return db.query(KBDocument).order_by(KBDocument.created_at.desc()).all()


@router.post("/documents/upload", response_model=KBDocumentOut)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(""),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    title = title or file.filename or "Untitled"
    content = await file.read()

    doc = KBDocument(
        title=title,
        source_type=DocSourceType.pdf if file.filename.endswith(".pdf") else DocSourceType.text,
        raw_content=content.decode("utf-8", errors="ignore") if not file.filename.endswith(".pdf") else "",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Ingest into RAG
    try:
        if file.filename.endswith(".pdf"):
            chunk_count = rag_service.ingest_pdf(content, title, doc.id)
        else:
            text = content.decode("utf-8", errors="ignore")
            chunk_count = rag_service.ingest_text(text, title, doc.id)
        doc.chunk_count = chunk_count
        doc.is_indexed = True
        db.commit()
        log.info("Document '%s' indexed: %d chunks", title, chunk_count)
    except Exception as e:
        log.error("Indexing failed for '%s': %s", title, e)

    db.refresh(doc)
    return doc


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    doc = db.query(KBDocument).filter_by(id=doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    rag_service.remove_source(doc_id)
    db.delete(doc)
    db.commit()
    return {"deleted": doc_id}
