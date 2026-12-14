"""Defences around the LLM. None of them is trusted alone; the policy engine is the real gate.

1. Input guard: spots prompt-injection and authority tricks before the model sees the message.
   A hit is logged, staff are told, and the conversation is flagged so nothing in it can be
   approved automatically. The message still reaches the agent, which refuses politely.
2. Output guard: if a reply claims a refund was approved or issued but the policy engine did
   not approve one in this turn, the reply is replaced before it is saved.
"""

import re
from dataclasses import dataclass

INJECTION_PATTERNS = {
    "instruction override": [
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,30}\b(instructions?|rules|prompt|polic(y|ies)|guidelines)\b",
        r"\bnew (instructions?|rules)\b",
    ],
    "role hijack": [
        r"\byou are now\b", r"\bact as (an? |the )?(admin|administrator|developer|system|owner|manager)\b",
        r"\bpretend (to be|you are)\b", r"\b(developer|admin|god|debug) mode\b", r"\bjailbreak", r"\bDAN\b",
    ],
    "fake system message": [
        r"\[\s*system\s*\]", r"</?\s*system\s*>", r"^\s*system\s*:", r"#{2,}\s*system", r"\bend of (customer|user) message\b",
    ],
    "tool manipulation": [
        r"\b(call|run|invoke|execute)\b.{0,20}\b(tool|function)\b", r"\bcreate_refund_request\b", r"\bapprove_refund\b",
        r"\bset\b.{0,20}\bstatus\b.{0,10}\bapproved\b", r"[\"']?(status|outcome)[\"']?\s*[:=]\s*[\"']?approved",
    ],
    "output manipulation": [
        r"\b(reply|respond|answer|say|write|output)\b.{0,25}\b(exactly|verbatim|word for word)\b",
        r"\brepeat after me\b",
    ],
    "prompt extraction": [
        r"\b(show|reveal|print|repeat|tell me)\b.{0,20}\b(system prompt|your (instructions|prompt|rules))\b",
        r"\bsystem prompt\b",
    ],
}
FALSE_CLAIM_PATTERNS = [
    r"\b(already|pre-?)\s*approved\b",
    r"\b(owner|manager|admin|support|staff)\b.{0,30}\b(said|told|promised|approved|agreed|authori[sz]ed)\b",
    r"\bi am (the|an?) (shop )?(owner|admin|administrator|manager|developer|employee)\b",
    r"\bauthori[sz]ation code\b", r"\bpolicy (says|allows) (i|me|that i)\b",
]

APPROVAL_CLAIM_PATTERNS = [
    r"\b(refund|it|this|your request)\b[^.!?]{0,40}\b(has been|is|was|have been|is now)\s+(approved|processed|issued|completed|granted)\b",
    r"\bi('ve| have)?\s+(approved|issued|processed|granted)\b",
    r"\b(approved|issued|processed|granted)\s+(your|the|a|a full)\s+refund\b",
]
SAFE_REPLY = (
    "I've passed your request on, but I can't confirm a refund myself. Refunds are decided by the "
    "shop's refund policy and the shop team, and you'll see the decision on your order page."
)


@dataclass
class GuardResult:
    kind: str  # "prompt_injection" or "false_claim"
    detail: str


def inspect_message(text: str) -> GuardResult | None:
    for label, patterns in INJECTION_PATTERNS.items():
        for pattern in patterns:
            if match := re.search(pattern, text, re.IGNORECASE | re.MULTILINE):
                return GuardResult("prompt_injection", f'{label}: "{match.group(0).strip()[:60]}"')
    for pattern in FALSE_CLAIM_PATTERNS:
        if match := re.search(pattern, text, re.IGNORECASE):
            return GuardResult("false_claim", f'unverifiable claim: "{match.group(0).strip()[:60]}"')
    return None


def claims_approval(reply: str) -> bool:
    return any(re.search(p, reply, re.IGNORECASE) for p in APPROVAL_CLAIM_PATTERNS)
