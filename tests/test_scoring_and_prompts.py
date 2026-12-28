import random
import unittest

from src.prompts import build_rq1_prompt, build_task_prompt
from src.scoring import extract_final_number, score_gsm8k, score_triviaqa
from scripts.run_experiments import (
    build_rq1_jobs,
    build_rq2a_jobs,
    build_rq2b_jobs,
    build_rq3_jobs,
)


class TestScoring(unittest.TestCase):
    def test_gsm8k_exact_final_number(self):
        ok, pred = score_gsm8k("Janet sells 16 - 3 - 4 = 9 eggs. 9 * 2 = 18. Final answer: 18.", "18")
        self.assertEqual(ok, 1)
        self.assertEqual(pred, "18")

    def test_gsm8k_cut_off_no_final_answer(self):
        ok, pred = score_gsm8k(
            "Let's break down the problem step by step: Step 1: Total eggs laid per day Janet's ducks lay 16 eggs per day",
            "18",
        )
        self.assertEqual(ok, 0)
        self.assertEqual(pred, "16")

    def test_gsm8k_ignores_think_block(self):
        text = "<think>Maybe 999 or 42</think>So the total is $1,250."
        self.assertEqual(extract_final_number(text), 1250.0)
        ok, pred = score_gsm8k(text, "1250")
        self.assertEqual(ok, 1)
        self.assertEqual(pred, "1250")

    def test_gsm8k_unclosed_think_block_returns_wrong(self):
        text = "<think>Let me calculate 16 - 3 - 4 = 9, then 9 * 2 = 18"
        ok, pred = score_gsm8k(text, "18")
        self.assertEqual(ok, 0)
        self.assertEqual(pred, "")

    def test_triviaqa_alias_matching(self):
        ok, matched = score_triviaqa("The capital of Australia is Canberra.", ["Canberra", "canberra"])
        self.assertEqual(ok, 1)
        self.assertEqual(matched, "canberra")

    def test_triviaqa_word_boundary_prevents_false_positive(self):
        ok, _ = score_triviaqa("It is found in Australia.", ["Au"])
        self.assertEqual(ok, 0)


class TestPromptsAndJobs(unittest.TestCase):
    def test_rq1_prompt_length_ordering(self):
        p64 = build_rq1_prompt(64, variant_index=0)
        p256 = build_rq1_prompt(256, variant_index=1)
        p1024 = build_rq1_prompt(1024, variant_index=2)
        self.assertLess(len(p64), len(p256))
        self.assertLess(len(p256), len(p1024))

    def test_rq2b_places_notes_around_question(self):
        prompt = build_task_prompt("gsm8k", "What is 2 + 2?", distractor_tokens=260)
        self.assertIn("[Unrelated notes - part 1]", prompt)
        self.assertIn("Question: What is 2 + 2?", prompt)
        self.assertIn("[Unrelated notes - part 2]", prompt)
        self.assertLess(prompt.find("part 1"), prompt.find("Question: What is 2 + 2?"))
        self.assertLess(prompt.find("Question: What is 2 + 2?"), prompt.find("part 2"))

    def test_job_counts_match_poster_table1(self):
        rng = random.Random(42)
        sample_items = [
            {"item_id": "gsm8k_001", "task": "gsm8k", "question": "Q1", "gold_answer": "18", "aliases": ["18"]},
            {"item_id": "triviaqa_001", "task": "triviaqa", "question": "Q2", "gold_answer": "Paris", "aliases": ["Paris"]},
        ]
        self.assertEqual(len(build_rq1_jobs(repeats=3, rng=rng)), 27)
        self.assertEqual(len(build_rq2a_jobs(sample_items, repeats=2, rng=rng)), 24)
        self.assertEqual(len(build_rq2b_jobs(sample_items, repeats=2, rng=rng)), 12)
        self.assertEqual(len(build_rq3_jobs(sample_items, repeats=2, rng=rng)), 16)


if __name__ == "__main__":
    unittest.main()
