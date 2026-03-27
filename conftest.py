# conftest.py — pytest configuration for CyberSage deepeval tests
#
# This file is automatically loaded by pytest before running any tests.
# It configures deepeval to use our OpenAI key and sets global options.
#
# Run tests:
#   pytest evals/deepeval_tests.py -v
#   pytest evals/deepeval_tests.py -v --tb=short   # shorter failure output
#   pytest evals/deepeval_tests.py -v -k "accuracy" # only accuracy tests
#
# What the output means:
#   PASSED  — all metrics above threshold
#   FAILED  — one or more metrics below threshold (check "reason" in output)
#   The reason field tells you WHY it failed — use that to fix the prompt or KB

import os
from dotenv import load_dotenv

load_dotenv()

# deepeval uses OPENAI_API_KEY from environment — no extra config needed
# All judge calls use gpt-4o-mini as specified in deepeval_tests.py
