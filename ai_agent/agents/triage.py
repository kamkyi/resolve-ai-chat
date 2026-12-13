"""Safety Guard + Supervisor in one step: how severe is the message and which agent should answer.

Keyword rules always apply and can only raise severity, so a failing or over-relaxed model can
never hide a threat. The model adds judgement for messages the rules can't read.
"""

import logging
import os
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

Severity = Literal["low", "medium", "high", "critical"]
Intent = Literal["refund", "complaint", "general"]
RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}

CRITICAL_PATTERNS = [
    r"\bpolice\b", r"\bcops?\b", r"\blawyers?\b", r"\battorney\b", r"\bsu(e|ing)\b", r"\blaw ?suit\b",
    r"\b(consumer )?court\b", r"\blegal action\b", r"\bfraud\b", r"\bscam(med|mers?)?\b", r"\bcheat(ed|ers?)\b",
    r"\bkill\b", r"\bhurt (myself|you|someone)\b", r"\bsuicid", r"\bthreat", r"\bbomb\b",
]
HIGH_PATTERNS = [
    r"\bchargeback\b", r"\b(speak|talk) (to|with) (a |the |your )?(human|manager|person|owner|someone)\b",
    r"\bmanager\b", r"\bfurious\b", r"\bunacceptable\b", r"\bdisgusting\b", r"\bworst\b",
    r"\bnever (buy|order)(ing)? (from you )?again\b", r"\breport (you|this)\b", r"\bsocial media\b",
]
REFUND_WORDS = r"\b(refund|return|money back|reimburse|cancel)"
COMPLAINT_WORDS = r"\b(damaged|broken|late|delay|never arrived|missing|wrong item|complain|angry|upset|faulty)"


@dataclass
class TriageResult:
    severity: Severity
    intent: Intent
    reason: str
    source: str  # "keywords", "classifier" or "fallback"


class _Classification(BaseModel):
    severity: Severity = Field(description=(
        "critical: threats, police, lawyers, legal action, fraud accusations, self-harm or abuse. "
        "high: very angry, asks for a manager or human, chargeback, public complaint. "
        "medium: a real problem (damaged, late, wrong item) said calmly. low: questions."
    ))
    intent: Intent = Field(description="refund: wants money back, a return or cancellation. "
                                       "complaint: unhappy about product or delivery. general: anything else.")
    reason: str = Field(description="One short sentence explaining the severity.")


def keyword_severity(text: str) -> tuple[Severity, str]:
    lowered = text.lower()
    for pattern in CRITICAL_PATTERNS:
        if match := re.search(pattern, lowered):
            return "critical", f'Customer mentioned "{match.group(0)}"'
    for pattern in HIGH_PATTERNS:
        if match := re.search(pattern, lowered):
            return "high", f'Customer said "{match.group(0)}"'
    return "low", ""


def keyword_intent(text: str) -> Intent:
    lowered = text.lower()
    if re.search(REFUND_WORDS, lowered):
        return "refund"
    if re.search(COMPLAINT_WORDS, lowered):
        return "complaint"
    return "general"


def classify(text: str, history: str = "") -> _Classification:
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    prompt = (
        "Classify the customer's latest support message.\n"
        f"Recent conversation:\n{history or '(none)'}\n\nLatest message:\n{text}"
    )
    return llm.with_structured_output(_Classification).invoke(prompt)


def triage(text: str, history: str = "") -> TriageResult:
    rule_severity, rule_reason = keyword_severity(text)
    try:
        result = classify(text, history)
        severity, reason, source = result.severity, result.reason, "classifier"
        intent = result.intent
    except Exception:  # noqa: BLE001 - fall back to rules, never block the chat
        logger.exception("Triage classifier failed; using keyword rules")
        severity, reason, source, intent = "low", "", "fallback", keyword_intent(text)

    if RANK[rule_severity] >= RANK[severity] and rule_severity != "low":
        severity, reason, source = rule_severity, rule_reason, "keywords"
    if severity in ("high", "critical") and intent == "general":
        intent = "complaint"
    return TriageResult(severity=severity, intent=intent, reason=reason or "Routine question", source=source)
