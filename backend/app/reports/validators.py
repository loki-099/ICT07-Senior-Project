"""Report PDF upload validation pipeline (FR-W2, BR-14).

Validation order (strict):
  1. Extension must be .pdf
  2. Size ≤ 5 MB (MAX_REPORT_SIZE_BYTES)
  3. Magic bytes start with b"%PDF-" AND filetype MIME == "application/pdf"
  4. pypdf can parse it: ≥ 1 page, not encrypted
  5. Week-number validity is checked in the service layer (BR-11, BR-13)

Never trust the browser-supplied Content-Type header.
Never echo exception details to the client.
"""
import filetype
from django.core.exceptions import ValidationError
from django.conf import settings
from pypdf import PdfReader


def validate_report_pdf(f):
    """Validate an UploadedFile as a safe, parseable PDF.

    Raises django.core.exceptions.ValidationError with a list of messages
    on the first group of failures (extension + size are checked together
    before the more expensive MIME/parse steps).
    """
    # --- Step 1 & 2: cheap checks first --------------------------------
    errors = []
    if not f.name.lower().endswith(".pdf"):
        errors.append("File must have a .pdf extension.")
    if f.size > settings.MAX_REPORT_SIZE_BYTES:
        errors.append("File exceeds the 5 MB limit.")
    if errors:
        raise ValidationError(errors)

    # --- Step 3: magic bytes + MIME detection --------------------------
    head = f.read(2048)
    f.seek(0)
    kind = filetype.guess(head)
    if not head.startswith(b"%PDF-") or kind is None or kind.mime != "application/pdf":
        raise ValidationError("Only valid PDF files are accepted.")

    # --- Step 4: structural parse with pypdf ---------------------------
    try:
        reader = PdfReader(f)
        if reader.is_encrypted or len(reader.pages) < 1:
            raise ValueError("empty or encrypted")
    except Exception:
        raise ValidationError("The PDF is corrupted, encrypted, or empty.")
    finally:
        f.seek(0)
