"""Three-layer triage engine (PRD §6, §8).

    L1  red-flag rules (rules/redflags.v1.json)  -> instant RED, nothing else runs
    L2  hand-written decision trees for 5 common complaints -> concludes only
        when every complaint it recognises lands on a confident leaf
    L3  LLM forced to answer with exactly one of RED/YELLOW/GREEN/BLUE

Safety invariants (PRD §17): L1 runs first on the full text and cannot be
overridden; `floor` only ever rises, so no later layer can lower a level an
earlier layer set; malformed LLM output twice -> max(YELLOW, floor).

Every result carries a `trace` (which rule / which tree path / the LLM's
rationale) so the urgency can be explained to the patient and the doctor.

The engine is transport-agnostic: the /api/ai/triage/ view and the vignette
evaluation (ai/eval/run_eval.py) both drive `TriageSession.turn()`.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

LEVELS = ("BLUE", "GREEN", "YELLOW", "RED")  # ascending urgency
RANK = {lvl: i for i, lvl in enumerate(LEVELS)}
ADVICE = {  # PRD §6 patient-facing text
    "RED": "This may be an emergency. Seek immediate medical care or call for help now.",
    "YELLOW": "You should see a doctor today or as soon as possible.",
    "GREEN": "You should see a doctor in the next few days.",
    "BLUE": "This looks safe to manage at home for now. See a doctor if it gets worse.",
}
SPECIALTIES = (
    "General Physician", "Cardiologist", "Neurologist", "Pediatrician", "Dermatologist",
    "Orthopedic", "Gastroenterologist", "Pulmonologist", "ENT", "Gynecologist",
)
MAX_QUESTIONS = 5
L2_CONFIDENCE = 0.8


def max_level(a: str | None, b: str | None) -> str | None:
    if a is None:
        return b
    if b is None:
        return a
    return a if RANK[a] >= RANK[b] else b


def _norm(text: str) -> str:
    return text.lower().replace("’", "'")


# ---------------------------------------------------------------------------
# L1 — red flags
# ---------------------------------------------------------------------------

RULES_PATH = Path(__file__).parent / "rules" / "redflags.v1.json"


def load_rules(path: Path = RULES_PATH) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1 or not all(r.get("id") and r.get("any") for r in data["rules"]):
        raise ValueError(f"malformed red-flag file: {path}")  # never silently match nothing
    return data["rules"]


RULES = load_rules()


def scan_red_flags(text: str, rules: list[dict] = RULES) -> str | None:
    """First rule (file order) whose `any` AND (optional) `with_any` phrase occurs."""
    t = _norm(text)
    for rule in rules:
        if any(p in t for p in rule["any"]) and (
            "with_any" not in rule or any(p in t for p in rule["with_any"])
        ):
            return rule["id"]
    return None


# ---------------------------------------------------------------------------
# L2 — feature extraction + decision trees
# ---------------------------------------------------------------------------

_NEGATORS = re.compile(r"\b(no|not|without|denies|never|nor|neither)\b(?:(?!\bbut\b)[^.,;]){0,25}$")
_NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "few": 3, "couple of": 2,
}


def has(t: str, *phrases: str) -> bool:
    """True if any phrase occurs and is not negated just before ("no fever")."""
    for p in phrases:
        for m in re.finditer(re.escape(p), t):
            if not _NEGATORS.search(t[: m.start()]):
                return True
    return False


def extract_features(text: str) -> dict:
    """Map free text onto the features the trees use. Unknown -> key absent."""
    t = _norm(text)
    f: dict = {}

    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|\s)?(year|yr|month|week)s?(?:\s|-)*old", t) or re.search(
        r"\b(?:aged|age)\s*(\d+)()", t)
    if m:
        n, unit = float(m.group(1)), m.group(2)
        f["age_years"] = n if unit in ("year", "yr", "") else n / 12 if unit == "month" else n / 52
    elif has(t, "newborn", "infant", "my baby", "baby is", "baby has"):
        f["age_years"] = 0.5

    for m in re.finditer(r"(\d{2,3}(?:\.\d)?)\s*(°|degrees?|deg)?\s*([fc])?\b", t):
        v = float(m.group(1))
        near_fever = re.search(r"(fever|temperature|temp)\D{0,20}$", t[: m.start()])
        if not (m.group(2) or m.group(3) or near_fever):
            continue
        if 34 <= v <= 43:
            f["temp_c"] = v
        elif 93 <= v <= 110:
            f["temp_c"] = round((v - 32) * 5 / 9, 1)

    num = r"\b(\d+|" + "|".join(_NUMBER_WORDS) + r")"
    m = re.search(num + r"\s*(hour|day|week|month)s?\b(?![\s-]*old)", t)
    if m:
        n = _NUMBER_WORDS.get(m.group(1)) or float(m.group(1))
        f["duration_days"] = n * {"hour": 1 / 24, "day": 1, "week": 7, "month": 30}[m.group(2)]
    elif has(t, "since yesterday", "last night", "yesterday"):
        f["duration_days"] = 1
    elif has(t, "this morning", "today", "just now", "an hour ago", "since morning"):
        f["duration_days"] = 0.3

    flags = {
        "fever": ("fever", "temperature", "feverish", "high temp", "chills", "bukhar"),
        "cough": ("cough", "cold", "runny nose", "sore throat", "sneez", "blocked nose", "khansi"),
        "headache": ("headache", "head ache", "head is paining", "migraine", "head pain", "sar dard"),
        "abdominal_pain": ("stomach pain", "abdominal pain", "abdomen", "tummy", "belly",
                           "stomach ache", "stomachache", "pain in my stomach", "pet dard"),
        "gastro": ("diarrh", "loose motion", "loose stool", "watery stool", "vomit", "throwing up"),
        "vomiting": ("vomit", "throwing up"),
        "neck_stiffness": ("stiff neck", "neck stiffness", "neck is stiff", "cannot bend my neck",
                           "can't bend my neck", "can't touch chin", "cannot touch chin"),
        "confusion": ("confused", "confusion", "drowsy", "hard to wake", "not responding",
                      "lethargic", "floppy", "not waking"),
        "rash": ("rash", "spots", "purple dots"),
        "breathless": ("breathless", "short of breath", "shortness of breath", "breathing fast",
                       "fast breathing", "wheez", "chest indrawing", "out of breath"),
        "chest_pain": ("chest pain",),
        "dehydration": ("no urine", "not passed urine", "not urinated", "very thirsty",
                        "sunken eyes", "dry mouth", "can't keep", "cannot keep", "unable to drink",
                        "not drinking", "dizzy when standing", "very weak"),
        "blood_stool": ("blood in stool", "bloody stool", "blood in my stool", "black stool",
                        "blood in the stool", "bloody diarrh", "blood with stool"),
        "severe": ("severe", "unbearable", "very bad pain", "excruciating", "10/10", "can't stand"),
        "sudden": ("sudden", "suddenly", "thunderclap", "came on all at once"),
        "right_lower": ("lower right", "right lower", "right side of my lower", "right lower abdomen"),
        "pregnant": ("pregnant", "pregnancy", "months pregnant", "weeks pregnant"),
        "vaginal_bleeding": ("vaginal bleeding", "bleeding from vagina", "spotting"),
        "head_injury": ("hit my head", "head injury", "fell on my head", "banged my head",
                        "hit his head", "hit her head", "head hit"),
        "vision": ("blurred vision", "blurry vision", "double vision", "vision", "seeing spots"),
        "weakness": ("weakness on one side", "one side weak", "numb on one side", "can't move my"),
        "weight_loss": ("weight loss", "losing weight", "lost weight"),
        "night_sweats": ("night sweats", "sweating at night"),
        "recurrent": ("recurrent", "keeps coming back", "every month", "on and off", "often get"),
        "mild": ("mild", "slight", "little bit", "minor"),
        "food_related": ("after eating", "spicy", "oily food", "gas", "bloat", "acidity", "indigestion"),
    }
    for key, phrases in flags.items():
        if has(t, *phrases):
            f[key] = True
    if f.get("temp_c", 0) >= 38:
        f["fever"] = True
    return f


# (level, confidence, explanation). Leaves below L2_CONFIDENCE mean "not enough
# detail" and carry BLUE, so they never raise the floor beyond what is justified.
Leaf = tuple[str, float, str]


def _fever(f: dict) -> Leaf:
    age, temp, days = f.get("age_years"), f.get("temp_c"), f.get("duration_days")
    if age is not None and age < 0.25:
        return "RED", 0.9, "fever in an infant under 3 months"
    if f.get("neck_stiffness") or f.get("confusion"):
        return "RED", 0.9, "fever with neck stiffness or reduced alertness"
    if f.get("rash") or f.get("dehydration") or f.get("breathless"):
        return "YELLOW", 0.85, "fever with rash, dehydration or breathlessness"
    if temp is not None and temp >= 40:
        return "YELLOW", 0.85, "temperature 40 C or higher"
    if days is not None and days >= 5:
        return "YELLOW", 0.85, "fever lasting 5 days or more"
    if age is not None and age < 1:
        return "YELLOW", 0.8, "fever in an infant under 1 year"
    if days is not None and days >= 3:
        return "GREEN", 0.8, "fever for 3-4 days without danger signs"
    if age is not None and age >= 65:
        return "GREEN", 0.8, "fever in an adult aged 65 or over"
    if days is not None and (temp is None or temp < 39):
        return "BLUE", 0.85, "short fever under 39 C without danger signs"
    return "BLUE", 0.5, "fever without danger signs, duration unknown"


def _cough(f: dict) -> Leaf:
    days = f.get("duration_days")
    if f.get("breathless") or f.get("chest_pain"):
        return "YELLOW", 0.85, "cough with breathlessness or chest pain"
    if f.get("weight_loss") or f.get("night_sweats"):
        return "GREEN", 0.85, "cough with weight loss or night sweats (TB screening)"
    if days is not None and days >= 14:
        return "GREEN", 0.85, "cough lasting 2 weeks or more (TB screening)"
    if days is not None:
        return "BLUE", 0.85, "short cough/cold without warning signs"
    return "BLUE", 0.5, "cough/cold without warning signs, duration unknown"


def _headache(f: dict) -> Leaf:
    days, age = f.get("duration_days"), f.get("age_years")
    if f.get("head_injury") and (f.get("vomiting") or f.get("confusion")):
        return "RED", 0.9, "head injury with vomiting or confusion"
    if f.get("sudden") and f.get("severe"):
        return "RED", 0.9, "sudden severe (thunderclap) headache"
    if f.get("fever") and f.get("neck_stiffness"):
        return "RED", 0.9, "headache with fever and stiff neck"
    if f.get("head_injury") or f.get("vision") or f.get("weakness") or f.get("pregnant"):
        return "YELLOW", 0.85, "headache with injury, visual change, weakness or pregnancy"
    if age is not None and age >= 50 and not f.get("recurrent"):
        return "GREEN", 0.8, "new headache after age 50"
    if f.get("recurrent") or (days is not None and days > 7):
        return "GREEN", 0.8, "recurrent or persistent headache"
    if days is not None:
        return "BLUE", 0.85, "short headache without warning signs"
    return "BLUE", 0.5, "headache without warning signs, duration unknown"


def _abdominal(f: dict) -> Leaf:
    days = f.get("duration_days")
    if f.get("pregnant") and (f.get("vaginal_bleeding") or f.get("confusion")):
        return "RED", 0.9, "abdominal pain in pregnancy with bleeding or fainting"
    if f.get("pregnant") or f.get("severe") or f.get("right_lower") or f.get("blood_stool"):
        return "YELLOW", 0.85, "abdominal pain that is severe, right-lower, in pregnancy or with blood in stool"
    if f.get("vomiting") and f.get("fever"):
        return "YELLOW", 0.8, "abdominal pain with fever and vomiting"
    if f.get("recurrent") or (days is not None and days > 7):
        return "GREEN", 0.8, "recurrent or persistent abdominal pain"
    if days is not None and days <= 2 and (f.get("mild") or f.get("food_related")):
        return "BLUE", 0.8, "mild short abdominal discomfort related to food"
    return "BLUE", 0.5, "abdominal pain, not enough detail"


def _gastro(f: dict) -> Leaf:
    days, age = f.get("duration_days"), f.get("age_years")
    if f.get("confusion") and f.get("dehydration"):
        return "RED", 0.9, "dehydration with lethargy"
    if f.get("dehydration") or f.get("blood_stool"):
        return "YELLOW", 0.85, "diarrhoea/vomiting with dehydration or blood in stool"
    if age is not None and age < 1:
        return "YELLOW", 0.8, "diarrhoea/vomiting in an infant under 1 year"
    if days is not None and days >= 14:
        return "GREEN", 0.85, "persistent diarrhoea (2 weeks or more)"
    if days is not None and days <= 3:
        return "BLUE", 0.85, "short diarrhoea/vomiting while still drinking"
    return "BLUE", 0.5, "diarrhoea/vomiting, not enough detail"


TREES: dict[str, Callable[[dict], Leaf]] = {
    "fever": _fever, "cough": _cough, "headache": _headache,
    "abdominal_pain": _abdominal, "gastro": _gastro,
}


def run_trees(f: dict) -> tuple[str | None, float, list[str]]:
    """Evaluate every recognised complaint; level = most urgent, confidence = weakest."""
    leaves = [(name, *tree(f)) for name, tree in TREES.items() if f.get(name)]
    if not leaves:
        return None, 0.0, []
    level = max((lvl for _, lvl, _, _ in leaves), key=RANK.__getitem__)
    confidence = min(conf for _, _, conf, _ in leaves)
    return level, confidence, [f"{name}: {why} -> {lvl}" for name, lvl, _, why in leaves]


# ---------------------------------------------------------------------------
# L3 — LLM, forced onto the four colours
# ---------------------------------------------------------------------------

L3_PROMPT = """You are a medical triage assistant for Arogya Sethu. Your ONLY job is to
assign an urgency level to the patient's situation. You never diagnose and
never prescribe.

Levels (choose exactly one):
RED    = life-threatening emergency, immediate care
YELLOW = urgent, doctor today
GREEN  = routine, doctor within a few days
BLUE   = self-care at home for now

Safety rules (absolute):
1. When uncertain between two levels, ALWAYS choose the more urgent one.
2. NEVER output a level lower than {level_floor}.
3. You may ask at most ONE follow-up question per turn, and only if it
   materially changes the level. {questions_remaining} questions remain.
   If 0 remain, you MUST conclude.
4. Do not provide diagnosis, medication names, or dosages.

Known structured findings so far: {features_json}

Respond with ONLY this JSON, no other text:
{{"level": "RED|YELLOW|GREEN|BLUE",
 "rationale": "<one plain-language sentence>",
 "followUpQuestion": "<string or null>",
 "specialtyHint": "<one of: General Physician, Cardiologist, Neurologist,
   Pediatrician, Dermatologist, Orthopedic, Gastroenterologist, Pulmonologist,
   ENT, Gynecologist or null>"}}"""

RETRY_INSTRUCTION = "Return ONLY valid JSON."
MUST_CONCLUDE = "You must conclude now."

LLM = Callable[[list[dict]], str]  # OpenAI-style messages -> raw text


def parse_l3(raw: str) -> dict | None:
    """Strict-ish JSON parse; None on anything that isn't a valid 4-colour answer."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    level = str(data.get("level", "")).upper().strip()
    if level not in RANK:
        return None
    q = data.get("followUpQuestion")
    hint = data.get("specialtyHint")
    return {
        "level": level,
        "rationale": str(data.get("rationale") or ""),
        "followUpQuestion": q if isinstance(q, str) and q.strip() and q.lower() != "null" else None,
        "specialtyHint": hint if hint in SPECIALTIES else None,
    }


def default_llm(messages: list[dict]) -> str:
    """Groq if GROQ_API_KEY, else local Ollama if OLLAMA_MODEL is set. Raises otherwise."""
    from django.conf import settings

    if getattr(settings, "GROQ_API_KEY", ""):
        from .services import AIService

        return AIService._groq_chat(messages).get("content") or ""
    model = getattr(settings, "OLLAMA_MODEL", "")
    if model:
        return ollama_llm(model, getattr(settings, "OLLAMA_URL", "http://localhost:11434"))(messages)
    raise RuntimeError("no triage LLM configured (GROQ_API_KEY / OLLAMA_MODEL)")


def ollama_llm(model: str, url: str = "http://localhost:11434", temperature: float = 0.4) -> LLM:
    """Local OpenAI-compatible endpoint (used for offline runs and the evaluation)."""
    import urllib.request

    def call(messages: list[dict]) -> str:
        body = {"model": model, "messages": messages, "temperature": temperature,
                "max_tokens": 300}
        req = urllib.request.Request(
            f"{url}/v1/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"] or ""

    return call


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

@dataclass
class TriageSession:
    """One conversation. `turn()` returns {"kind": "question"|"result", ...}.

    use_l1/use_l2/use_l3 exist for the ablation study; production uses all three.
    `floor_enabled=False` + only L3 reproduces the plain "LLM-only" baseline.
    """

    llm: LLM | None = None
    use_l1: bool = True
    use_l2: bool = True
    use_l3: bool = True
    floor_enabled: bool = True
    messages: list[dict] = field(default_factory=list)  # {"role": patient|assistant, "text"}
    floor: str | None = None
    questions_asked: int = 0
    llm_calls: int = 0
    trace: list[str] = field(default_factory=list)

    def _patient_text(self) -> str:
        return "\n".join(m["text"] for m in self.messages if m["role"] == "patient")

    def _result(self, level: str, layer: str, rationale: str, red_flag: str | None = None,
                specialty: str | None = None) -> dict:
        if self.floor_enabled:
            level = max_level(level, self.floor)
        return {
            "kind": "result", "level": level, "layerUsed": layer, "redFlagHit": red_flag,
            "rationale": rationale, "advice": ADVICE[level], "specialtyHint": specialty,
            "trace": list(self.trace), "questionsAsked": self.questions_asked,
            "llmCalls": self.llm_calls,
        }

    def _raise_floor(self, level: str | None):
        if self.floor_enabled:
            self.floor = max_level(self.floor, level)

    def turn(self, utterance: str) -> dict:
        self.messages.append({"role": "patient", "text": utterance})
        text = self._patient_text()

        # L1 on the FULL accumulated text, before any model.
        if self.use_l1:
            hit = scan_red_flags(text)
            if hit:
                self.floor = "RED"
                self.trace.append(f"L1 red flag '{hit}' -> RED")
                return self._result("RED", "L1", f"Emergency warning sign detected ({hit}).", hit)

        features = extract_features(text)
        if self.use_l2:
            level, conf, path = run_trees(features)
            if level:
                self.trace.extend(f"L2 {p}" for p in path)
                if conf >= L2_CONFIDENCE:
                    self._raise_floor(level)
                    return self._result(level, "L2", "; ".join(path))
                # Uncertain leaf: its level is the minimum the rules already justify.
                self._raise_floor(level)
                self.trace.append(f"L2 not confident ({conf:.2f}) -> defer to L3 with floor {self.floor}")

        if not self.use_l3:
            # Rules-only baseline: nothing confident -> safe default.
            return self._result("YELLOW", "fallback", "No confident rule; defaulting to urgent review.")
        return self._l3(features)

    def _l3(self, features: dict) -> dict:
        must_conclude = self.questions_asked >= MAX_QUESTIONS
        system = L3_PROMPT.format(
            level_floor=(self.floor or "BLUE") if self.floor_enabled else "BLUE",
            questions_remaining=MAX_QUESTIONS - self.questions_asked,
            features_json=json.dumps(features) if self.use_l2 else "{}",
        )
        chat = [{"role": "system", "content": system}] + [
            {"role": "user" if m["role"] == "patient" else "assistant", "content": m["text"]}
            for m in self.messages
        ]
        if must_conclude:
            chat[-1] = {**chat[-1], "content": chat[-1]["content"] + "\n\n" + MUST_CONCLUDE}

        parsed = None
        for attempt in range(2):
            msgs = chat if attempt == 0 else chat + [{"role": "user", "content": RETRY_INSTRUCTION}]
            try:
                self.llm_calls += 1
                parsed = parse_l3((self.llm or default_llm)(msgs))
            except Exception as exc:  # noqa: BLE001 — provider down counts as a failed attempt
                logger.warning("triage L3 call failed: %s", exc)
            if parsed:
                break
        if not parsed:
            self.trace.append("L3 invalid output twice -> fallback YELLOW")
            return self._result("YELLOW", "fallback", "Could not complete the assessment; please see a doctor today.")

        self.trace.append(f"L3 proposed {parsed['level']}: {parsed['rationale']}")
        self._raise_floor(parsed["level"])
        if parsed["followUpQuestion"] and not must_conclude:
            self.questions_asked += 1
            self.messages.append({"role": "assistant", "text": parsed["followUpQuestion"]})
            return {"kind": "question", "text": parsed["followUpQuestion"], "levelFloor": self.floor}
        return self._result(parsed["level"], "L3", parsed["rationale"], specialty=parsed["specialtyHint"])
