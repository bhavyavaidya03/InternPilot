import io
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from pypdf import PdfReader

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# Broad cross-industry skill vocabulary (engineering, data, product, design, business, finance)
KNOWN_SKILLS = (
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Go", "Rust", "SQL",
    "HTML", "CSS", "React", "Next.js", "Node.js", "FastAPI", "Django", "Flask", "Spring Boot",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
    "Git", "Linux", "REST API", "GraphQL", "CI/CD", "Terraform", "PyTorch", "TensorFlow",
    "Scikit-learn", "Pandas", "NumPy", "Data Analysis", "Power BI", "Tableau", "Excel",
    "Figma", "UI/UX", "Wireframing", "Prototyping", "Product Management", "Agile", "Scrum",
    "Financial Modeling", "Accounting", "SEO", "Content Marketing", "Copywriting",
    "Communication", "Project Management", "AutoCAD", "SolidWorks", "MATLAB",
)

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_REGEX = re.compile(r"https?://[^\s<>\"')\]]+")

SECTION_KEYWORDS = ("education", "experience", "projects", "skills", "certifications", "summary")


class UnsupportedResumeFileError(ValueError):
    """Raised when an uploaded file fails extension, size, or magic-byte checks."""


@dataclass(slots=True)
class ParsedResumeResult:
    extracted_text: str
    parse_status: str
    parsed_data: dict[str, object]


def validate_resume_bytes(filename: str, content: bytes, max_bytes: int) -> str:
    """Validate file extension, size, and magic header; return normalized extension."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedResumeFileError(
            "Unsupported file type. Allowed formats: PDF, DOCX, TXT."
        )

    if len(content) == 0:
        raise UnsupportedResumeFileError("Uploaded resume file is empty.")

    if len(content) > max_bytes:
        raise UnsupportedResumeFileError(
            f"Resume exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )

    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        raise UnsupportedResumeFileError("Invalid PDF header.")

    if ext == ".docx" and not content.startswith(b"PK\x03\x04"):
        raise UnsupportedResumeFileError("Invalid DOCX archive header.")

    if ext == ".txt" and b"\x00" in content:
        raise UnsupportedResumeFileError("Binary content is not allowed in TXT resumes.")

    return ext


def _extract_pdf_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text.strip())
    return "\n\n".join(pages)


def _extract_docx_text(content: bytes) -> str:
    doc = Document(io.BytesIO(content))
    chunks: list[str] = []
    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            chunks.append(paragraph.text.strip())
    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                chunks.append(" | ".join(row_cells))
    return "\n".join(chunks)


def _extract_txt_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig").strip()
    except UnicodeDecodeError as exc:
        raise UnsupportedResumeFileError("TXT resume must be valid UTF-8 text.") from exc


def extract_resume_signals(text: str) -> dict[str, object]:
    """Extract only observable facts (skills, links, emails, sections) from resume text."""
    lowered = text.lower()
    skills_detected: list[str] = []
    for skill in KNOWN_SKILLS:
        pattern = rf"(?<![A-Za-z0-9]){re.escape(skill.lower())}(?![A-Za-z0-9])"
        if re.search(pattern, lowered):
            skills_detected.append(skill)

    emails_detected = sorted(set(EMAIL_REGEX.findall(text)))[:5]
    links_detected = sorted(set(URL_REGEX.findall(text)))[:10]
    sections_detected = [
        sec for sec in SECTION_KEYWORDS if re.search(rf"(?im)^\s*{sec}\b", text)
    ]

    warnings: list[str] = []
    if not text.strip():
        warnings.append(
            "No selectable text could be extracted. If this PDF is scanned as an image, upload a text-based PDF or DOCX."
        )

    return {
        "skills_detected": skills_detected,
        "emails_detected": emails_detected,
        "links_detected": links_detected,
        "sections_detected": sections_detected,
        "word_count": len(text.split()),
        "warnings": warnings,
    }


def parse_resume_content(ext: str, content: bytes) -> ParsedResumeResult:
    """Extract text and structured signals from validated resume bytes."""
    try:
        if ext == ".pdf":
            text = _extract_pdf_text(content)
        elif ext == ".docx":
            text = _extract_docx_text(content)
        elif ext == ".txt":
            text = _extract_txt_text(content)
        else:
            raise UnsupportedResumeFileError("Unsupported file format.")
    except UnsupportedResumeFileError:
        raise
    except Exception as exc:
        raise UnsupportedResumeFileError(f"Could not read {ext.upper()} document: {exc}") from exc

    signals = extract_resume_signals(text)
    parse_status = "parsed" if text.strip() else "needs_review"
    return ParsedResumeResult(
        extracted_text=text,
        parse_status=parse_status,
        parsed_data=signals,
    )
