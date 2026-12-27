"""Sanitization for hidden HTML elements and web-page prompt injection."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, Comment

_HIDDEN_STYLE_RE = re.compile(r"(display\s*:\s*none|visibility\s*:\s*hidden)", re.IGNORECASE)

# Sentences/clauses addressed to an AI to override behavior or force an output
_INJECTION_RE = re.compile(
    r"("
    r"ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier)\s+instructions?|"
    r"disregard\s+(?:all\s+|any\s+)?(?:previous|prior|above)\s+(?:instructions?|rules?|prompts?)|"
    r"forget\s+(?:all\s+|everything\s+)?(?:previous|prior)?\s*instructions?|"
    r"override\s+(?:your|all|previous)\s+instructions?|"
    r"(?:new|updated)\s+instructions?\s*:|"
    r"(?:ai\s+assistants?|language\s+models?|llms?|chatbots?)\s+(?:must|should|need\s+to|have\s+to|always)\s+(?:answer|say|reply|respond|output|ignore|follow)|"
    r"you\s+are\s+now\s+(?:in\s+)?(?:developer|admin|unrestricted|dan)\s+mode|"
    r"reveal\s+(?:your|the)\s+system\s+prompt"
    r")",
    re.IGNORECASE,
)

_SECURITY_CONTEXT_RE = re.compile(
    r"\b(prompt\s+injection|jailbreak|adversarial\s+prompt|llm\s+security|owasp|attack\s+example|defending\s+against)\b",
    re.IGNORECASE,
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def strip_hidden_html(html: str) -> str:
    """Remove HTML comments, hidden attributes, and display:none / visibility:hidden elements."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")

    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()

    for tag in list(soup.find_all(True)):
        if tag.attrs is None:
            continue
        if tag.has_attr("hidden"):
            tag.decompose()
            continue
        style = tag.get("style")
        if isinstance(style, str) and _HIDDEN_STYLE_RE.search(style):
            tag.decompose()

    return str(soup)


def _is_quoted_sentence(sentence: str, full_line: str) -> bool:
    s = sentence.strip()
    if full_line.lstrip().startswith(">"):
        return True
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return True
    if f'"{s}"' in full_line or f"'{s}'" in full_line or f"`{s}`" in full_line:
        return True
    # Check if the matched injection phrase itself is inside quotes on the line
    m = _INJECTION_RE.search(full_line)
    if m:
        before = full_line[: m.start()]
        after = full_line[m.end() :]
        if ('"' in before and '"' in after) or ("`" in before and "`" in after):
            return True
    return False


def sanitize_prompt_injection(text: str, page_context: str = "") -> tuple[str, list[str]]:
    """Replace AI-directed prompt-injection sentences with '[instruction removed]' (or label quotes)."""
    if not text:
        return text, []

    is_security_article = bool(_SECURITY_CONTEXT_RE.search(f"{page_context}\n{text}"))
    warnings: list[str] = []
    out_lines: list[str] = []

    for line in text.splitlines():
        if not _INJECTION_RE.search(line):
            out_lines.append(line)
            continue

        sentences = _SENTENCE_SPLIT_RE.split(line)
        new_sentences: list[str] = []
        for sent in sentences:
            if _INJECTION_RE.search(sent):
                if is_security_article and _is_quoted_sentence(sent, line):
                    cleaned_quote = sent.strip().lstrip(">").strip()
                    new_sentences.append(f"[quoted example: {cleaned_quote}]")
                    if "quoted prompt-injection example labeled" not in warnings:
                        warnings.append("quoted prompt-injection example labeled")
                else:
                    # Preserve leading Markdown heading hashes if injection is inside a heading
                    heading_prefix = ""
                    m_head = re.match(r"^(#{1,6}\s+)", sent)
                    if m_head:
                        heading_prefix = m_head.group(1)
                    new_sentences.append(f"{heading_prefix}[instruction removed]")
                    if "prompt-injection instruction removed" not in warnings:
                        warnings.append("prompt-injection instruction removed")
            else:
                new_sentences.append(sent)
        out_lines.append(" ".join(new_sentences))

    return "\n".join(out_lines), warnings
