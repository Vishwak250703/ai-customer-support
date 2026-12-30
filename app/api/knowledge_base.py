"""Knowledge base management. Every change is searchable immediately."""
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.auth import require
from app.database import get_db
from app.models.db_models import KBFAQ, KBDocument
from app.models.schemas import FAQCreate, FAQOut, FAQUpdate, KBDocumentOut
from app.services import kb_service

router = APIRouter(prefix="/kb", tags=["knowledge-base"])


@router.get("/faqs", response_model=List[FAQOut], dependencies=[Depends(require("viewer"))])
def list_faqs(db: Session = Depends(get_db)):
    return db.query(KBFAQ).order_by(KBFAQ.category, KBFAQ.article, KBFAQ.language).all()


@router.post("/faqs", response_model=FAQOut, dependencies=[Depends(require("agent"))])
def create_faq(body: FAQCreate, db: Session = Depends(get_db)):
    faq = KBFAQ(**body.model_dump())
    db.add(faq)
    db.commit()
    kb_service.reindex(db)
    db.refresh(faq)
    return faq


@router.put("/faqs/{faq_id}", response_model=FAQOut, dependencies=[Depends(require("agent"))])
def update_faq(faq_id: str, body: FAQUpdate, db: Session = Depends(get_db)):
    faq = db.get(KBFAQ, faq_id)
    if not faq:
        raise HTTPException(404, "FAQ not found")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(faq, key, value)
    db.commit()
    kb_service.reindex(db)
    db.refresh(faq)
    return faq


@router.delete("/faqs/{faq_id}", dependencies=[Depends(require("agent"))])
def delete_faq(faq_id: str, db: Session = Depends(get_db)):
    faq = db.get(KBFAQ, faq_id)
    if not faq:
        raise HTTPException(404, "FAQ not found")
    db.delete(faq)
    db.commit()
    kb_service.reindex(db)
    return {"deleted": faq_id}


@router.get("/documents", response_model=List[KBDocumentOut], dependencies=[Depends(require("viewer"))])
def list_documents(db: Session = Depends(get_db)):
    return db.query(KBDocument).order_by(KBDocument.created_at.desc()).all()


@router.post("/documents/upload", response_model=KBDocumentOut, dependencies=[Depends(require("agent"))])
def upload_document(file: UploadFile = File(...), title: str = Form(""), db: Session = Depends(get_db)):
    name = file.filename or "Untitled"
    try:
        text = kb_service.extract_text(name, file.file.read(kb_service.MAX_UPLOAD_BYTES + 1))
    except kb_service.UploadError as e:
        raise HTTPException(400, str(e)) from None
    doc = KBDocument(title=(title or name)[:200], source_type="pdf" if name.lower().endswith(".pdf") else "text", raw_content=text)
    db.add(doc)
    db.commit()
    kb_service.reindex(db)
    db.refresh(doc)
    return doc


@router.delete("/documents/{doc_id}", dependencies=[Depends(require("agent"))])
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    doc = db.get(KBDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    db.delete(doc)
    db.commit()
    kb_service.reindex(db)
    return {"deleted": doc_id}
