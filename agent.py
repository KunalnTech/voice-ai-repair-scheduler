"""Offline-first repair scheduling simulation using LangGraph and LangChain."""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Literal, TypedDict

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.vectorstores import InMemoryVectorStore
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

CALL_MENU = {
    "en": "Press 1 to confirm tomorrow’s visit, 2 to cancel, or 3 to reschedule.",
    "hi": "कल की रिपेयर विज़िट की पुष्टि के लिए 1, रद्द करने के लिए 2, या समय बदलने के लिए 3 दबाएँ।",
}
DETAIL_MENU = {
    "en": "Please share the appliance problem, a nearby landmark and your preferred time.",
    "hi": "कृपया उपकरण की समस्या, पास का लैंडमार्क और अपना पसंदीदा समय बताएं।",
}


class Details(BaseModel):
    problem: str = Field(default="")
    landmark: str = Field(default="")
    preferred_slot: str = Field(default="")


class Event(BaseModel):
    visit_id: int
    key: str | None
    message: str = ""


class AgentState(TypedDict, total=False):
    event: dict
    intent: str
    details: dict
    answer: str
    source: str
    result: dict


@dataclass
class Visit:
    id: int
    customer: str
    technician: int
    slot: str
    status: str = "booked"


class TokenEmbeddings(Embeddings):
    """Deterministic local bag-of-words embeddings for the small FAQ."""

    @staticmethod
    def _vector(text: str) -> list[float]:
        vector = [0.0] * 256
        for token in re.findall(r"[\w]+", text.lower()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            vector[int.from_bytes(digest[:2], "big") % len(vector)] += 1.0
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class Knowledge:
    def __init__(self):
        self.docs = [
            Document(page_content="A diagnostic visit fee is INR 299. निदान विज़िट शुल्क 299 रुपये है.",
                     metadata={"topic": "diagnostic_fee"}),
            Document(page_content="A visit can be cancelled before the technician arrives. विज़िट रद्द की जा सकती है.",
                     metadata={"topic": "cancellation"}),
            Document(page_content="Available appointment times are 09:00, 11:00, 14:00 and 16:00.",
                     metadata={"topic": "appointment_times"}),
        ]
        self.store = InMemoryVectorStore.from_documents(self.docs, TokenEmbeddings())

    def answer(self, question: str) -> tuple[str, str]:
        q = question.lower()
        # A repair price is absent from the FAQ. Never infer it from a visit fee.
        if any(x in q for x in ("repair cost", "repair price", "मरम्मत का खर्च", "कितना खर्च")):
            return "", ""
        if any(x in q for x in ("diagnostic", "visit fee", "निदान")):
            topic = "diagnostic_fee"
        elif any(x in q for x in ("cancel", "रद्द")):
            topic = "cancellation"
        elif any(x in q for x in ("available times", "appointment times", "समय उपलब्ध")):
            topic = "appointment_times"
        else:
            return "", ""
        # Retrieve from the vector store and require a matching, known topic.
        hits = self.store.similarity_search(question, k=2)
        for doc in hits:
            if doc.metadata["topic"] == topic:
                return doc.page_content, topic
        return "", ""


def slot_is_unclear(text: str) -> bool:
    """Reject uncertain or competing times before selecting a booking slot."""
    text = text.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    if re.search(r"\b(?:maybe|perhaps|sometime|after lunch|not sure)\b|शायद|कभी|पता नहीं|दोपहर के बाद", text, re.I):
        return True
    times = re.findall(r"(?<!\d)\d{1,2}(?::\d{2}|\s*(?:am|pm)\b|\s*बजे)", text, re.I)
    alternatives = re.search(r"\d{1,2}\s*(?:(?:am|pm|बजे)\s*)?(?:or|या|अथवा)\s*\d", text, re.I)
    return len(times) > 1 or bool(alternatives)


def free_text_details(message: str) -> dict:
    """Extract explicit details from common English and Hindi sentences.

    Unrecognized or ambiguous values stay empty so scheduling can request review.
    """
    text = message.translate(str.maketrans("०१२३४५६७८९", "0123456789")).strip()
    appliance = (
        r"fridge|refrigerator|washing machine|washer|fan|oven|microwave|"
        r"air conditioner|AC|geyser|dishwasher|फ्रिज|रेफ्रिजरेटर|वॉशिंग मशीन|"
        r"वाशिंग मशीन|पंखा|ओवन|माइक्रोवेव|एयर कंडीशनर|गीजर"
    )
    issue = (
        r"not (?:cooling|heating|working|starting)|isn['’]?t (?:cooling|heating|working|starting)|"
        r"stopped(?: working)?|leak(?:ing|s)?|making (?:a )?(?:loud )?noise|broken|"
        r"ठंडा नहीं (?:कर रहा|हो रहा|कर रही)|गर्म नहीं (?:कर रहा|हो रहा)|"
        r"काम नहीं (?:कर रहा|कर रही|करता)|लीक (?:कर रहा|कर रही)|"
        r"बंद है|खराब है|आवाज आ रही|आवाज़ आ रही"
    )
    problem = ""
    for part in re.split(r"[,;\n।!?]|\.(?!\d)", text):
        a = re.search(rf"(?<!\w)(?:{appliance})(?!\w)", part, re.I)
        if a:
            candidate = part[a.start():]
            candidate = re.split(r"\b(?:near|by|beside|around|at|please|can you|come)\b", candidate, maxsplit=1, flags=re.I)[0]
            candidate = re.split(r"\band (?:I|we|my|the address)\b", candidate, maxsplit=1, flags=re.I)[0]
            candidate = re.split(r"(?:के पास|के नज़दीक|के नजदीक|शाम|सुबह|दोपहर)", candidate, maxsplit=1)[0].strip()
            if re.search(issue, candidate, re.I):
                problem = candidate
                break
    landmark = ""
    m = re.search(r"\b(?:near|beside|next to|close to|by)\s+(.+?)(?=\s+(?:at|around|please|can you|come|in the|for the)\b|[,;.!?\n]|$)", text, re.I)
    if m:
        landmark = m.group(1).strip()
        if re.match(r"^(?:\d|nine\b|eleven\b|two\b|four\b)", landmark, re.I):
            landmark = ""
    else:
        m = re.search(r"(?:^|[,;।\n])\s*([^,;।\n]+?)\s*(?:के पास|के नज़दीक|के नजदीक)", text)
        if not m:
            m = re.search(r"(मुख्य गेट|बस स्टॉप|रेलवे स्टेशन|स्कूल|मंदिर|बाजार|पार्क|अस्पताल|गेट)\s*(?:के पास|के नज़दीक|के नजदीक)", text)
        if m:
            landmark = m.group(1).strip()
    slot = ""
    if not slot_is_unclear(text):
        words = {"nine": 9, "eleven": 11, "two": 2, "four": 4,
                 "नौ": 9, "ग्यारह": 11, "दो": 2, "चार": 4}
        tm = re.search(r"(?<!\d)(\d{1,2})(?::(\d{2})|\s*(am|pm)\b|\s*बजे)", text, re.I)
        if not tm:
            tm = re.search(r"\b(nine|eleven|two|four)\s*(am|pm)\b", text, re.I)
        if not tm:
            tm = re.search(r"(नौ|ग्यारह|दो|चार)\s*बजे", text)
        if tm:
            raw = tm.group(1).lower()
            hour = int(raw) if raw.isdigit() else words[raw]
            minute = tm.group(2) if tm.lastindex and tm.lastindex >= 2 and tm.group(2) and tm.group(2).isdigit() else "00"
            afternoon = bool(re.search(r"\bpm\b|शाम|दोपहर", text, re.I))
            if afternoon and hour in (2, 4):
                hour += 12
            if hour in (9, 11, 14, 16) and minute == "00":
                slot = f"{hour:02d}:00"
    return {"problem": problem, "landmark": landmark, "preferred_slot": slot}


def extract_details(message: str) -> dict:
    """Extract details through a LangChain prompt and structured output parser."""
    parts = {}
    patterns = {
        "problem": r"(?:problem|issue|समस्या)\s*[:：]\s*([^;\n]+)",
        "landmark": r"(?:landmark|लैंडमार्क|निशान)\s*[:：]\s*([^;\n]+)",
        "preferred_slot": r"(?:slot|time|समय)\s*[:：]\s*([^;\n]+)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, message, re.I)
        parts[key] = match.group(1).strip() if match else ""
    slot = parts["preferred_slot"]
    if slot_is_unclear(slot):
        slot = ""
        parts["preferred_slot"] = ""
    match = re.search(r"\b(09|9|11|14|16|2|4)[:.](00)\b", slot)
    if match:
        hour = int(match.group(1))
        if hour in (2, 4) and any(x in slot.lower() for x in ("pm", "दोपहर", "शाम")):
            hour += 12
        parts["preferred_slot"] = f"{hour:02d}:00"
    else:
        spoken = re.search(r"(9|11|2|4)\s*(?:बजे|(?:am|pm)\b)", slot, re.I)
        if spoken:
            hour = int(spoken.group(1))
            if hour in (2, 4) and any(x in slot.lower() for x in ("pm", "दोपहर", "शाम")):
                hour += 12
            parts["preferred_slot"] = f"{hour:02d}:00"
        else:
            parts["preferred_slot"] = ""
    # Free-text fallback only fills fields absent from the labeled extraction.
    natural = free_text_details(message)
    for key in parts:
        if not parts[key] and not re.search(patterns[key], message, re.I):
            parts[key] = natural[key]
    parser = PydanticOutputParser(pydantic_object=Details)
    prompt = ChatPromptTemplate.from_messages([
        ("system", "Extract the appliance problem, landmark and requested slot from English or Hindi. "
                   "Use an empty string for missing or unclear fields. Use HH:MM for clear slots. {format}"),
        ("human", "{message}"),
    ])
    provider = os.getenv("REPAIR_PROVIDER", "").lower().strip()
    if provider == "gemini":
        from langchain_openai import ChatOpenAI
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Set GEMINI_API_KEY to use the Gemini provider.")
        model = ChatOpenAI(
            model=os.getenv("REPAIR_MODEL", "gemini-3.5-flash-lite"),
            api_key=key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            use_responses_api=False,
            temperature=0,
        )
    elif provider and provider != "openai":
        raise ValueError("REPAIR_PROVIDER must be gemini or openai.")
    elif os.getenv("REPAIR_MODEL") or provider == "openai":
        # Explicit opt-in. The event text is sent to the configured model provider.
        from langchain_openai import ChatOpenAI
        model = ChatOpenAI(model=os.environ["REPAIR_MODEL"], temperature=0)
    else:
        model = FakeListChatModel(responses=[json.dumps(parts, ensure_ascii=False)])
    result = (prompt | model | parser).invoke({"message": message, "format": parser.get_format_instructions()})
    details = result.model_dump()
    if slot_is_unclear(message):
        details["preferred_slot"] = ""
    return details


def seed_visits() -> list[Visit]:
    slots = ["09:00", "11:00", "14:00", "16:00"]
    visits = []
    for slot in slots:
        for tech in (1, 2, 3):
            if len(visits) < 10:
                n = len(visits) + 1
                visits.append(Visit(n, f"Customer {n:02}", tech, slot))
    return visits


class Scheduler:
    """Single-process schedule. A database constraint protects persistent slots."""

    def __init__(self):
        self.visits = {v.id: v for v in seed_visits()}
        self.waiting = [{"id": n, "customer": f"Waiting {n:02}"} for n in range(11, 15)]
        self.opted_out: set[int] = set()
        self.logs: list[dict] = []
        self.knowledge = Knowledge()
        self.graph = self._build_graph()

    def occupied(self, tech: int, slot: str, exclude: int | None = None) -> bool:
        return any(v.technician == tech and v.slot == slot and v.id != exclude
                   and v.status == "booked" for v in self.visits.values())

    def fill_waiting(self, tech: int, slot: str) -> int | None:
        if self.occupied(tech, slot) or not self.waiting:
            return None
        person = self.waiting.pop(0)
        self.visits[person["id"]] = Visit(person["id"], person["customer"], tech, slot)
        return person["id"]

    def calling(self, state: AgentState) -> dict:
        event = state["event"]
        msg = event["message"].lower()
        if event["visit_id"] not in self.visits:
            intent = "handoff"
        elif any(x in msg for x in ("do not call", "don't call", "फोन मत", "कॉल मत")):
            intent = "optout"
        elif any(x in msg for x in ("burning smell", "smoke", "जलने", "धुआँ")):
            intent = "urgent"
        elif any(x in msg for x in ("repair cost", "repair price", "कितना खर्च", "diagnostic", "visit fee", "appointment times", "available times", "निदान", "how to cancel", "रद्द कैसे")):
            intent = "faq"
        elif any(x in msg for x in ("not be home", "not home", "घर पर नहीं")):
            intent = "handoff"
        elif event["key"] is None:
            intent = "no_answer"
        elif event["key"] == "1":
            intent = "confirm"
        elif event["key"] == "2":
            intent = "cancel"
        elif event["key"] == "3":
            intent = "reschedule"
        else:
            intent = "invalid"
        return {"intent": intent}

    def detail(self, state: AgentState) -> dict:
        return {"details": extract_details(state["event"]["message"])}

    def retrieve(self, state: AgentState) -> dict:
        answer, source = self.knowledge.answer(state["event"]["message"])
        return {"answer": answer, "source": source}

    def decide(self, state: AgentState) -> dict:
        event, intent = state["event"], state["intent"]
        vid = event["visit_id"]
        visit = self.visits.get(vid)
        result = {"visit_id": vid, "intent": intent, "action": "handoff", "reason": "",
                  "reply": "A team member can review your request.", "details": state.get("details", {})}
        if not visit:
            result["reason"] = "Unknown visit needs human review."
        elif intent == "optout":
            self.opted_out.add(vid)
            result.update(action="optout", reason="Do not contact this customer again.",
                          reply="Your contact preference has been recorded.")
        elif vid in self.opted_out:
            result["reason"] = "Contact preference requires human review."
        elif intent == "urgent":
            result["reason"] = "Possible appliance hazard requires urgent human review."
        elif intent == "faq":
            if state.get("answer"):
                result.update(action="answered", reply=state["answer"], reason="Answer found in the approved FAQ.")
            else:
                result["reason"] = "Requested information is not in the FAQ."
                result["reply"] = "I do not have that information. A team member can help."
        elif visit.status != "booked":
            result["reason"] = "This visit is no longer booked; human review is required."
        elif intent == "cancel":
            old_tech, old_slot = visit.technician, visit.slot
            visit.status = "cancelled"
            filled = self.fill_waiting(old_tech, old_slot)
            result.update(action="cancelled", reason="Customer cancelled; freed slot offered to the waiting list.",
                          waiting_visit=filled, reply="Your visit is cancelled.")
        elif intent in ("confirm", "reschedule"):
            details = state.get("details", {})
            if not all(details.get(k) for k in ("problem", "landmark", "preferred_slot")):
                result["reason"] = "Details are incomplete or unclear; a human should follow up."
                result["reply"] = DETAIL_MENU["en"]
            elif details["preferred_slot"] not in ("09:00", "11:00", "14:00", "16:00"):
                result["reason"] = "Requested time is unclear or outside the available slots."
            elif intent == "confirm" and details["preferred_slot"] != visit.slot:
                result["reason"] = "Requested time differs from the booking; clarify before changing it."
            elif intent == "confirm":
                result.update(action="confirmed", reason="Customer confirmed the existing visit.",
                              reply="Your visit is confirmed.")
            else:
                new_slot = details["preferred_slot"]
                if new_slot == visit.slot:
                    result.update(action="confirmed", reason="Requested slot matches the existing booking.",
                                  reply="Your visit is confirmed.")
                elif self.occupied(visit.technician, new_slot, exclude=vid):
                    result["reason"] = "Requested technician slot is full; original booking retained."
                else:
                    old_slot = visit.slot
                    visit.slot = new_slot
                    filled = self.fill_waiting(visit.technician, old_slot)
                    result.update(action="rescheduled", waiting_visit=filled,
                                  reason="Available slot reserved and old slot offered to the waiting list.",
                                  reply="Your visit has been rescheduled.")
        else:
            result["reason"] = {
                "no_answer": "No response; a human can decide whether to follow up.",
                "invalid": "Invalid key; a human should clarify the response.",
                "handoff": "Customer response is contradictory or needs clarification.",
            }.get(intent, "Human review required.")
            if intent == "no_answer":
                result["reply"] = ""
            elif intent == "invalid":
                result["reply"] = CALL_MENU["en"]
        return {"result": result}

    def record(self, state: AgentState) -> dict:
        self.logs.append({"event": state["event"], "result": state["result"]})
        return {}

    def _build_graph(self):
        graph = StateGraph(AgentState)
        graph.add_node("calling_agent", self.calling)
        graph.add_node("detail_agent", self.detail)
        graph.add_node("rag_lookup", self.retrieve)
        graph.add_node("decision_agent", self.decide)
        graph.add_node("record", self.record)
        graph.add_edge(START, "calling_agent")
        graph.add_conditional_edges("calling_agent",
            lambda s: "detail" if s["intent"] in ("confirm", "reschedule") else
                      "rag" if s["intent"] == "faq" else "decide",
            {"detail": "detail_agent", "rag": "rag_lookup", "decide": "decision_agent"})
        graph.add_edge("detail_agent", "decision_agent")
        graph.add_edge("rag_lookup", "decision_agent")
        graph.add_edge("decision_agent", "record")
        graph.add_edge("record", END)
        return graph.compile()

    def process(self, event: Event) -> dict:
        return self.graph.invoke({"event": event.model_dump()})["result"]

    def export(self) -> dict:
        return {"visits": [asdict(v) for v in self.visits.values()], "waiting": self.waiting,
                "opted_out": sorted(self.opted_out), "logs": self.logs}


def demo_events() -> list[Event]:
    complete = "Problem: fridge not cooling; landmark: Main Gate; slot: 09:00"
    return [
        Event(visit_id=1, key="7"),
        Event(visit_id=2, key=None, message="कोई जवाब नहीं"),
        Event(visit_id=3, key="1", message="मैं घर पर नहीं रहूँगा"),
        Event(visit_id=4, key="3", message="दोपहर के बाद कभी आ जाइए"),
        Event(visit_id=5, key="3", message=complete),
        Event(visit_id=6, key="1", message="There is a burning smell"),
        Event(visit_id=7, key="1", message="How much will the repair cost?"),
        Event(visit_id=8, key="1", message="Do not call me again"),
        Event(visit_id=9, key="2"),
        Event(visit_id=10, key="1", message="समस्या: फ्रिज ठंडा नहीं कर रहा; लैंडमार्क: मुख्य गेट; समय: 16:00"),
    ]
