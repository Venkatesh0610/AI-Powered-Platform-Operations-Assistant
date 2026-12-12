"""FAQ knowledge base: parse the .docx FAQs into one chunk per question and search them."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

import docx
import numpy as np

from snow_connector import INSTANCE, CATALOG_ID

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
PRODUCTS = ("Claude", "NotebookLM", "Perplexity")

# ServiceNow's out-of-the-box "Create Incident" record producer; the sys_id is the same on every instance.
INCIDENT_ITEM_ID = "3f1dd0320a0a0b99000a53f7604a2ef9"
INCIDENT_URL = f"{INSTANCE}/sp?id=sc_cat_item&sys_id={INCIDENT_ITEM_ID}" if INSTANCE else None
ACCESS_REQUEST_URL = f"{INSTANCE}/sp?id=sc_cat_item&sys_id={CATALOG_ID}" if INSTANCE and CATALOG_ID else None
# FAQ text, which is sent to Groq, carries these placeholders instead of instance URLs; the chat panel
# swaps them for the real links when it shows an answer.
SNOW_LINKS = {"snow:incident": INCIDENT_URL, "snow:access-request": ACCESS_REQUEST_URL}

# The documents stay unchanged; these fixes are applied when the FAQs are loaded.
TEXT_FIXES = [(re.compile(pattern, re.M), replacement) for pattern, replacement in [
    # Dummy servicedesk.demo.net links become this instance's catalog items.
    (r"https://servicedesk\.demo\.net/raise-ticket", "[Create Incident](snow:incident)"),
    (r"https://servicedesk\.demo\.net/sr/[\w-]+", "[AI Platform Access Request](snow:access-request)"),
    # Links and addresses the documents themselves mark as dummies are not real instructions.
    (r"\s*\(dummy link: [^)]*\)", ""),
    (r"^- [^:\n]*: \S+@\S+ \(dummy address\)\n?", ""),
    (r",? or reach out to [^.\n]*?\S+@\S+ \(dummy address\)", ""),
]]
VERIFY_NOTE_RE = re.compile(r"\s*\[VERIFY[^\]]*\]")


@dataclass(frozen=True)
class Chunk:
    product: str
    source: str
    category: str
    faq_id: str
    question: str
    answer: str
    keywords: str

    @property
    def label(self):
        return f"{self.source} · {self.faq_id}"


def _clean(text):
    # An inline [VERIFY: ...] note flags the sentence before it as unconfirmed, so both are dropped.
    parts = VERIFY_NOTE_RE.split(text)
    kept = [" ".join(re.split(r"(?<=[.!?])\s+", part.strip())[:-1]) for part in parts[:-1]] + [parts[-1].strip()]
    text = " ".join(part for part in kept if part)
    for pattern, replacement in TEXT_FIXES:
        text = pattern.sub(replacement, text)
    return text.strip()


def _product(document):
    for row in document.tables[0].rows:
        field, value = (c.text.strip() for c in row.cells[:2])
        if field == "product":
            return value
    raise ValueError("FAQ document has no product in its metadata table")


def parse_faq(path):
    """One chunk per FAQ heading. FAQs marked [VERIFY] are unconfirmed and left out."""
    document = docx.Document(path)
    product = _product(document)
    source = document.paragraphs[0].text.strip()
    chunks, category, current = [], "", None

    def close():
        if current and not current["unverified"]:
            chunks.append(Chunk(product, source, category, current["id"], current["question"],
                                "\n".join(filter(None, map(_clean, current["lines"]))), current["keywords"]))

    for p in document.paragraphs:
        text, style = p.text.strip(), p.style.name
        text = text.removeprefix("Answer:").strip()
        if not text:
            continue
        if style == "Heading 2":
            close()
            current = None
            category = text.split(":", 1)[1].strip() if text.startswith("Category") else ""
        elif style == "Heading 3" and text.startswith("FAQ-") and category:
            close()
            faq_id, question = text.split(":", 1)
            current = {"id": faq_id.strip(), "question": question.replace("[VERIFY]", "").strip(),
                       "unverified": "[VERIFY]" in text, "lines": [], "keywords": ""}
        elif current is None:
            continue
        elif text.startswith("Keywords:"):
            current["keywords"] = text.split(":", 1)[1].strip()
        elif style == "List Paragraph":
            current["lines"].append(f"- {text}")
        else:
            current["lines"].append(text)
    close()
    return chunks


def docs_fingerprint(docs_dir=DOCS_DIR):
    """Changes whenever an FAQ document is added, removed or saved, so the index can be rebuilt."""
    return tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in sorted(docs_dir.glob("*.docx")))


def load_chunks(docs_dir=DOCS_DIR):
    return [chunk for path in sorted(docs_dir.glob("*.docx")) for chunk in parse_faq(path)]


class FaqIndex:
    def __init__(self, chunks, model):
        self.chunks = chunks
        self.model = model
        # Each FAQ is embedded twice and scored by the better match: the short question+keywords text
        # ranks paraphrased questions best, the full text catches questions about details in the answer.
        short = [f"{c.product}: {c.question}\nKeywords: {c.keywords}" for c in chunks]
        full = [f"{c.product}: {c.question}\n{c.answer}\nKeywords: {c.keywords}" for c in chunks]
        self.vectors = np.stack([self._embed(model.passage_embed(short)), self._embed(model.passage_embed(full))])

    @staticmethod
    def _embed(vectors):
        vectors = np.array(list(vectors))
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def search(self, query, products=None, k=4):
        """Best k (chunk, cosine score) pairs, optionally limited to the given products."""
        q = self._embed(self.model.query_embed([query]))[0]
        scores = (self.vectors @ q).max(axis=0)
        hits = [(self.chunks[i], float(scores[i])) for i in np.argsort(-scores)
                if not products or self.chunks[i].product in products]
        return hits[:k]


def build_index():
    from fastembed import TextEmbedding

    # FastEmbed's default cache is in the system temp folder, which macOS clears; the model would then be
    # downloaded again on a later start. FASTEMBED_CACHE_PATH still overrides this.
    cache_dir = os.getenv("FASTEMBED_CACHE_PATH", str(Path.home() / ".cache" / "fastembed"))
    return FaqIndex(load_chunks(), TextEmbedding(EMBED_MODEL, cache_dir=cache_dir))
