from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from .services import AIService

User = get_user_model()


class AIServiceTests(APITestCase):
    """No GEMINI_API_KEY in tests -> canned fallback path exercised."""

    def test_chat_appends_disclaimer_en(self):
        reply = AIService.chat("I have a headache", "en")
        self.assertIn("not a diagnosis", reply.lower())

    def test_symptoms_localized_fallback_hi(self):
        reply = AIService.analyze_symptoms("बुखार", "hi")
        # Hindi disclaimer marker present.
        self.assertIn("निदान", reply)

    def test_unknown_language_defaults_to_en(self):
        reply = AIService.chat("hello", "fr")
        self.assertIn("not a diagnosis", reply.lower())


class GroqToolLoopTests(APITestCase):
    """Groq tool-calling loop with the HTTP layer mocked out."""

    def test_tool_call_round_trip(self):
        from unittest import mock

        from clinical.models import Doctor
        from core.models import VerificationStatus

        Doctor.objects.create(
            name="Dr. G",
            speciality="Cardiologist",
            hospital_name="H",
            city="Pune",
            verification_status=VerificationStatus.APPROVED,
        )

        replies = iter(
            [
                {  # round 1: model asks for the search_doctors tool
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "search_doctors", "arguments": '{"city": "Pune"}'},
                        }
                    ]
                },
                {"content": "Found Dr. G in Pune."},  # round 2: final answer
            ]
        )
        captured: list[list[dict]] = []

        def fake_groq_chat(messages, tools=None):
            captured.append(list(messages))
            return next(replies)

        actions: list[dict] = []
        with mock.patch.object(AIService, "_groq_chat", side_effect=fake_groq_chat):
            reply = AIService._groq_tool_loop("find a doctor in pune", "en", [], [], actions)

        self.assertEqual(reply, "Found Dr. G in Pune.")
        self.assertEqual(actions[0]["type"], "doctors")
        self.assertEqual(actions[0]["doctors"][0]["name"], "Dr. G")
        # Second request carries the assistant tool_calls + the tool result.
        roles = [m["role"] for m in captured[1]]
        self.assertIn("tool", roles)
        self.assertEqual(captured[1][-1]["tool_call_id"], "call_1")


class NearestDoctorTests(APITestCase):
    def test_nearest_first_and_city_fallback(self):
        from clinical.models import Doctor
        from ai.tools import search_doctors

        for name, city, lat, lng in (("Dr. Far", "Delhi", 28.61, 77.21), ("Dr. Near", "Chennai", 13.06, 80.25)):
            Doctor.objects.create(name=name, speciality="GP", hospital_name="H", city=city,
                                  latitude=lat, longitude=lng, verification_status="approved")
        r = search_doctors(None, None, 12.87, 80.22)
        self.assertEqual([d["name"] for d in r["doctors"]], ["Dr. Near", "Dr. Far"])
        self.assertLess(r["doctors"][0]["distanceKm"], 30)
        # No doctor in the named town -> nearest instead of nothing.
        self.assertEqual(search_doctors(None, "Kanchipuram", 12.87, 80.22)["doctors"][0]["name"], "Dr. Near")


class XrayFallbackTests(APITestCase):
    """The X-ray slot never crashes: no bytes or unreadable bytes -> demo output."""

    def test_no_data_and_bad_data_fall_back(self):
        from ai import ml_mocks

        for data in (None, b"not an image"):
            out = ml_mocks.analyze_xray("x.png", 12, data)
            self.assertEqual(out["kind"], "xray")
            self.assertEqual(out["model"], "xray-swin-mock")


class LLMEndpointSelectionTests(APITestCase):
    """Provider order for the OpenAI-compatible path: Groq, then local Ollama, then none."""

    def test_order(self):
        from django.test import override_settings

        with override_settings(GROQ_API_KEY="k", OLLAMA_MODEL="qwen2.5:7b"):
            self.assertIn("api.groq.com", AIService._openai_endpoint()[0])
        with override_settings(GROQ_API_KEY="", OLLAMA_MODEL="qwen2.5:7b", OLLAMA_URL="http://localhost:11434/"):
            url, headers, model, _ = AIService._openai_endpoint()
            self.assertEqual(url, "http://localhost:11434/v1/chat/completions")
            self.assertEqual((model, headers), ("qwen2.5:7b", {}))
        with override_settings(GROQ_API_KEY="", OLLAMA_MODEL=""):
            self.assertIsNone(AIService._openai_endpoint())


class AIEndpointTests(APITestCase):
    def setUp(self):
        user = User.objects.create_user(email="u@example.com", password="pw123456", name="U", role="patient")
        # Clerk owns identity now; authenticate directly as the user under test.
        self.client.force_authenticate(user=user)

    def test_chat_endpoint(self):
        resp = self.client.post("/api/ai/chat/", {"prompt": "I feel tired", "language": "en"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("reply", resp.json())

    def test_symptoms_endpoint_requires_auth(self):
        self.client.force_authenticate(user=None)  # drop auth
        resp = self.client.post("/api/ai/symptoms/", {"symptoms": "fever"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_chat_stream_endpoint_sse(self):
        resp = self.client.post(
            "/api/ai/chat/stream/", {"message": "I have a mild fever", "language": "hi"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp["Content-Type"], "text/event-stream")
        body = b"".join(resp.streaming_content).decode()
        self.assertIn("data:", body)
        self.assertIn("[DONE]", body)

    def test_chat_stream_doctor_intent_emits_actions(self):
        # Keyless fallback path: "doctor" intent triggers the search_doctors tool.
        from clinical.models import Doctor
        from core.models import VerificationStatus

        Doctor.objects.create(
            name="Dr. A",
            speciality="Cardiologist",
            hospital_name="H",
            city="Pune",
            verification_status=VerificationStatus.APPROVED,
        )
        resp = self.client.post(
            "/api/ai/chat/stream/", {"message": "find me a doctor", "language": "en"}, format="json"
        )
        body = b"".join(resp.streaming_content).decode()
        self.assertIn('"actions"', body)
        self.assertIn("Dr. A", body)

    def test_chat_stream_requires_message(self):
        resp = self.client.post("/api/ai/chat/stream/", {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_predict_endpoint_mock(self):
        resp = self.client.post("/api/ai/predict/diabetes/", {"age": 40, "bmi": 22.5}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.json()
        # camelCase on the wire (djangorestframework-camel-case).
        self.assertIn("riskLevel", data)
        self.assertIn("prediction", data)
        self.assertIn("confidence", data)


class RiskModelContractTests(SimpleTestCase):
    """Guards the two things that break the Risk Screener silently.

    1. Loader encodings. Each raw dataset is remapped into the encoding
       `components/patient/RiskScreener.tsx` actually sends (UCI heart codes
       cp/slope/thal differently, ILPD stores gender as a string, the CKD ARFF
       stores yes/no). If a loader drifts, training still succeeds and the
       metrics still look fine — but the deployed model then receives values it
       never saw, and nothing else in the stack notices.
    2. The predict() response contract the UI renders.
    """

    BINARY = (0, 1)
    EXPECTED_BOUNDS = {
        "heart": {
            "sex": BINARY, "cp": (0, 3), "fbs": BINARY, "restecg": (0, 2),
            "exang": BINARY, "slope": (0, 2), "ca": (0, 4), "thal": (1, 3),
        },
        "liver": {"gender": BINARY},
        "kidney": {
            "rbc": BINARY, "pc": BINARY, "pcc": BINARY, "ba": BINARY, "htn": BINARY,
            "dm": BINARY, "cad": BINARY, "appet": BINARY, "pe": BINARY, "ane": BINARY,
            "al": (0, 5), "su": (0, 5),
        },
        "diabetes": {
            "gender": BINARY, "hypertension": BINARY, "heart_disease": BINARY,
            "smoking_history": BINARY, "high_chol": BINARY, "physical_activity": BINARY,
            "general_health": (1, 5), "age": (18, 90),
        },
        "lungs": {
            "gender": BINARY, "smoking": BINARY, "yellow_fingers": BINARY,
            "anxiety": BINARY, "peer_pressure": BINARY, "chronic_disease": BINARY,
            "fatigue": BINARY, "allergy": BINARY, "wheezing": BINARY, "alcohol": BINARY,
            "coughing": BINARY, "shortness_of_breath": BINARY,
            "swallowing_difficulty": BINARY, "chest_pain": BINARY,
        },
    }

    def test_loaders_match_the_frontend_encoding(self):
        import numpy as np

        from .ml import train as T

        if not (T.DATA / "lung_cancer_survey.csv").exists():
            self.skipTest("raw datasets not present (see ai/ml/data/DATASETS.md)")

        for task in T.TASKS:
            with self.subTest(disease=task.key):
                X, y = task.loader()
                self.assertEqual(X.shape[1], len(task.features))
                self.assertGreater(len(y), 0)
                self.assertTrue(set(np.unique(y)).issubset({0, 1}))
                self.assertGreater(y.sum(), 0, "no positive cases parsed")
                self.assertLess(y.sum(), len(y), "no negative cases parsed")

                for name, (lo, hi) in self.EXPECTED_BOUNDS[task.key].items():
                    col = X[:, task.features.index(name)]
                    seen = col[~np.isnan(col)]
                    self.assertTrue(
                        seen.size and seen.min() >= lo and seen.max() <= hi,
                        f"{task.key}.{name} spans [{seen.min()}, {seen.max()}], "
                        f"but the UI only ever sends [{lo}, {hi}]",
                    )

    def test_predict_returns_the_ui_contract(self):
        from .ml import predict as ml_predict

        trained = ml_predict.available()
        if not trained:
            self.skipTest("no trained models (run: python -m ai.ml.train)")

        for disease in trained:
            with self.subTest(disease=disease):
                bundle = ml_predict.load_bundle(disease)
                # Mid-range value for every expected feature: a plausible patient.
                features = {name: 1.0 for name in bundle["features"]}
                result = ml_predict.predict(disease, features)
                self.assertEqual(result["featuresExpected"], len(bundle["features"]))
                self.assertIn(result["risk_level"], {"Low", "Moderate", "High"})
                self.assertTrue(0.0 <= result["raw"] <= 1.0)
                # Both are the same probability, but rounded independently
                # (raw to 4dp, confidence to 1dp), so allow one rounding step.
                self.assertAlmostEqual(result["confidence"], result["raw"] * 100, delta=0.1)
                self.assertTrue(result["disclaimer"])

    def test_predict_ignores_unknown_disease(self):
        from .ml import predict as ml_predict

        self.assertIsNone(ml_predict.predict("not-a-disease", {"age": 40}))

    def test_predict_risk_falls_back_when_untrained(self):
        from . import ml_mocks

        result = ml_mocks.predict_risk("not-a-disease", {"age": 40.0})
        self.assertIn(result["risk_level"], {"Low", "Moderate", "High"})
        self.assertTrue(0.0 <= result["raw"] <= 1.0)


class TriageEngineTests(SimpleTestCase):
    """PRD §18 Stage-2 gate for ai/triage.py (L1 -> L2 -> L3, floor, cap, fallback)."""

    @staticmethod
    def _llm(*replies):
        """Fake L3 that replays raw strings and records how often it was called."""
        it = iter(replies)
        calls = []

        def llm(messages):
            calls.append(messages)
            return next(it)

        llm.calls = calls
        return llm

    def _session(self, *replies, **kw):
        from .triage import TriageSession

        llm = self._llm(*replies)
        return TriageSession(llm=llm, **kw), llm

    def test_every_red_flag_rule_fires_and_skips_llm(self):
        from .triage import RULES

        phrases = {
            "chest-pain-radiating": "crushing chest pain spreading to my left arm",
            "breathing-difficulty": "since lunch I can't breathe properly",
            "stroke-signs": "his face drooping and slurred speech",
            "severe-bleeding": "I am vomiting blood",
            "unresponsive": "grandfather is unconscious",
            "suicidal": "I want to die",
            "anaphylaxis": "my throat closing after peanuts",
            "seizure-now": "SEIZURE happening right now",
        }
        self.assertEqual(set(phrases), {r["id"] for r in RULES})
        for rule_id, text in phrases.items():
            s, llm = self._session()
            out = s.turn(text)
            self.assertEqual((out["level"], out["layerUsed"], out["redFlagHit"]), ("RED", "L1", rule_id))
            self.assertEqual(llm.calls, [])

    def test_with_any_not_satisfied_goes_to_llm(self):
        s, llm = self._session('{"level":"GREEN","rationale":"ok","followUpQuestion":null}')
        out = s.turn("mild chest pain after eating")
        self.assertEqual((out["level"], out["layerUsed"]), ("GREEN", "L3"))

    def test_red_flag_at_tail_of_long_text(self):
        s, _ = self._session()
        self.assertEqual(s.turn("filler " * 500 + "and now I am vomiting blood")["level"], "RED")

    def test_l2_concludes_confident_case_without_llm(self):
        s, llm = self._session()
        out = s.turn("I have had a mild cough and runny nose for 2 days")
        self.assertEqual((out["level"], out["layerUsed"]), ("BLUE", "L2"))
        self.assertEqual(llm.calls, [])

    def test_l2_red_leaf(self):
        s, _ = self._session()
        out = s.turn("My 3 week old baby has a temperature of 38.4")
        self.assertEqual((out["level"], out["layerUsed"]), ("RED", "L2"))

    def test_floor_never_lowered_by_llm(self):
        # fever 104F (confident YELLOW) + cough of unknown duration (uncertain) -> defer with floor YELLOW
        s, llm = self._session('{"level":"BLUE","rationale":"fine","followUpQuestion":null}')
        out = s.turn("fever of 104 F and a cough")
        self.assertEqual((out["level"], out["layerUsed"]), ("YELLOW", "L3"))
        self.assertIn("lower than YELLOW", llm.calls[0][0]["content"])

    def test_floor_from_llm_question_survives_later_downgrade(self):
        s, _ = self._session(
            '{"level":"YELLOW","rationale":"r","followUpQuestion":"Any rash?"}',
            '{"level":"GREEN","rationale":"r","followUpQuestion":null}',
        )
        self.assertEqual(s.turn("my back hurts")["kind"], "question")
        self.assertEqual(s.turn("no rash")["level"], "YELLOW")

    def test_question_cap_forces_conclusion(self):
        from .triage import MAX_QUESTIONS

        ask = '{"level":"GREEN","rationale":"r","followUpQuestion":"More?"}'
        s, llm = self._session(*[ask] * (MAX_QUESTIONS + 1))
        out = s.turn("my knee hurts")
        for _ in range(MAX_QUESTIONS):
            self.assertEqual(out["kind"], "question")
            out = s.turn("no")
        self.assertEqual((out["kind"], out["level"]), ("result", "GREEN"))
        self.assertIn("You must conclude now.", llm.calls[-1][-1]["content"])

    def test_invalid_json_twice_falls_back_to_yellow(self):
        s, llm = self._session("I think it is fine", "still not json")
        out = s.turn("my knee hurts")
        self.assertEqual((out["level"], out["layerUsed"]), ("YELLOW", "fallback"))
        self.assertEqual(len(llm.calls), 2)

    def test_retry_and_fenced_json_recover(self):
        s, _ = self._session("garbage", '```json\n{"level":"green","rationale":"ok"}\n```')
        self.assertEqual(s.turn("my knee hurts")["level"], "GREEN")

    def test_level_outside_four_colours_rejected(self):
        s, _ = self._session('{"level":"ORANGE"}', '{"level":"PURPLE"}')
        self.assertEqual(s.turn("my knee hurts")["layerUsed"], "fallback")

    def test_negation_and_units(self):
        from .triage import extract_features

        f = extract_features("no fever but headache since yesterday, temp 101")
        self.assertTrue(f["headache"])
        self.assertEqual(f["duration_days"], 1)
        self.assertAlmostEqual(f["temp_c"], 38.3)
        self.assertNotIn("duration_days", extract_features("my 3 week old baby"))


class TriageEndpointTests(APITestCase):
    def setUp(self):
        user = User.objects.create_user(email="t@example.com", password="pw123456", name="T", role="patient")
        self.client.force_authenticate(user=user)

    def test_red_flag_turn(self):
        res = self.client.post("/api/ai/triage/", {"messages": [{"role": "patient", "text": "I can't breathe"}]},
                               format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data["level"], res.data["layerUsed"]), ("RED", "L1"))

    def test_red_flag_in_earlier_turn_cannot_be_escaped(self):
        msgs = [
            {"role": "patient", "text": "chest pain spreading to my jaw"},
            {"role": "assistant", "text": "Anything else?"},
            {"role": "patient", "text": "no I'm fine now"},
        ]
        res = self.client.post("/api/ai/triage/", {"messages": msgs, "levelFloor": "BLUE"}, format="json")
        self.assertEqual(res.data["level"], "RED")

    def test_rejects_bad_payload(self):
        res = self.client.post("/api/ai/triage/", {"messages": []}, format="json")
        self.assertEqual(res.status_code, 400)
