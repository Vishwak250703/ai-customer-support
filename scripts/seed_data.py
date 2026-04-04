"""
Manual seed script — run once to populate sample FAQs.
Usage: python scripts/seed_data.py
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import json
from app.database import SessionLocal, init_db
from app.models.db_models import KBFAQ
from app.services.rag_service import rag_service
from app.utils.logger import get_logger

log = get_logger("seed")


def seed_faqs():
    init_db()
    db = SessionLocal()
    try:
        if db.query(KBFAQ).count() > 0:
            log.info("FAQs already seeded — skipping")
            return

        faq_path = os.path.join(os.path.dirname(__file__), "..", "data", "sample_faqs.json")
        with open(faq_path) as f:
            faqs = json.load(f)

        for item in faqs:
            faq = KBFAQ(
                question=item["question"],
                answer=item["answer"],
                category=item.get("category", "general"),
            )
            db.add(faq)
            db.flush()
            rag_service.add_faq(faq.question, faq.answer, faq.id)

        db.commit()
        log.info("Seeded %d FAQs successfully", len(faqs))
    finally:
        db.close()


if __name__ == "__main__":
    seed_faqs()
