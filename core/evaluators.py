"""
Multi-domain Evaluators for Online Workflow Reward Worker

This module integrates all 6 evaluation types from ROLL:
1. Math Rule Evaluator (29.5% of data)
2. CrossThinkQA Evaluator (21.3% of data)
3. LLM Judge Evaluator (17.6% of data)
4. Code Sandbox Evaluator (16.9% of data)
5. IFEval Evaluator (14.5% of data)
6. GPQA Evaluator (1.7% of data)

All evaluation logic is directly adapted from ROLL's reward workers.
"""

import re
import json
import logging
import multiprocessing
from typing import Optional, Tuple, Dict, Any, List
import requests

logger = logging.getLogger(__name__)

# ============================================================================
# Helper Functions (from ROLL)
# ============================================================================

def extract_after_last_think(input_string: str, end_think: str = "</think>") -> str:
    """
    Extract content after the last </think> tag.
    From: roll/pipeline/rlvr/rewards/math_rule_reward_worker.py
    """
    last_index = input_string.rfind(end_think)
    if last_index == -1:
        return input_string

    start_pos = last_index + len(end_think)
    extracted_part = input_string[start_pos:]
    cleaned_part = extracted_part.lstrip("\n")
    return cleaned_part


# ============================================================================
# 1. Math Rule Evaluator (29.5% of data)
# ============================================================================

class MathRuleEvaluator:
    """
    Math answer verification using math_verify library.

    Tags: deepmath_103k, MATH-500, OlympiadBench, aime2024, aime2025
    Reference: roll/pipeline/rlvr/rewards/math_rule_reward_worker.py
    """

    def __init__(self):
        try:
            from math_verify import parse, verify
            self.parse = parse
            self.verify = verify
            self.available = True
        except ImportError:
            logger.warning("math_verify not available, math evaluation will fail")
            self.available = False

    def _verify_math_sample(self, response: str, answer: str, result: List) -> None:
        """Internal verification function."""
        try:
            cleaned_response = extract_after_last_think(response)
            parsed_answers = self.parse(cleaned_response, fallback_mode="no_fallback")

            if not parsed_answers:
                result.append((False, "", ""))
                return

            exect_answer = parsed_answers[0]
            gold_answer = self.parse(answer)

            if gold_answer is None or exect_answer is None:
                result.append((False, "", ""))
            else:
                ans = self.verify(gold_answer[0], exect_answer)
                result.append((ans, str(gold_answer[0]), str(exect_answer)))
        except Exception as e:
            logger.error(f"Math verification error: {e}")
            result.append((False, "", ""))

    def evaluate(self, response: str, ground_truth: str, timeout_sec: float = 5.0) -> Tuple[bool, str, str]:
        """
        Evaluate math response against ground truth.

        Returns:
            (correct, ground_truth_parsed, response_parsed)
        """
        if not self.available:
            return False, "", ""

        with multiprocessing.Manager() as manager:
            result = manager.list()

            p = multiprocessing.Process(
                target=self._verify_math_sample,
                args=(response, f"${ground_truth}$", result)
            )

            p.start()
            try:
                max_timeout = min(timeout_sec + 1, 10)
                p.join(timeout=max_timeout)
            except Exception:
                pass
            finally:
                if p.is_alive():
                    p.terminate()
                    p.join(timeout=2)
                    if p.is_alive():
                        p.kill()
                p.join(timeout=2)

            if not result:
                return False, "", ""
            return result[0]


# ============================================================================
# 2. CrossThinkQA Evaluator (21.3% of data)
# ============================================================================

class CrossThinkQAEvaluator:
    """
    Multiple choice with boxed format evaluation.

    Tag: crossthinkqa
    Reference: roll/pipeline/rlvr/rewards/crossthinkqa_rule_reward_worker.py
    """

    def __init__(self, reward_type: str = "soft"):
        """
        Args:
            reward_type: "loose", "soft", or "strict"
                - loose: reward correct answer even without format
                - soft: partial reward for correct without format
                - strict: require both correct answer and format
        """
        self.reward_type = reward_type

    def evaluate(self, response: str, ground_truth: str) -> Tuple[float, bool, bool]:
        """
        Evaluate CrossThinkQA response.

        Returns:
            (reward, format_correct, answer_correct)
        """
        response = extract_after_last_think(response)

        format_flag = False
        correct_flag = False

        # 1. Check format: Look for \boxed{}
        box_matches = re.findall(r"\\boxed\{([^}]+)\}", response)

        if not box_matches:
            # Fallback: look for "answer is"
            lower_response = response.lower()
            last_answer_index = lower_response.rfind("answer is")
            if last_answer_index == -1:
                extracted_answer = response
            else:
                extracted_answer = response[last_answer_index + 9:]
        else:
            format_flag = True
            extracted_answer = box_matches[-1]

        # 2. Check correctness: extract first uppercase letter
        for char in extracted_answer:
            if char.isupper():
                if char == ground_truth[0]:
                    correct_flag = True
                break

        # 3. Compute reward based on type
        if correct_flag and format_flag:
            rewards = {"loose": 1.0, "soft": 1.0, "strict": 1.0}
        elif correct_flag and not format_flag:
            rewards = {"loose": 1.0, "soft": 0.5, "strict": -1.0}
        elif not correct_flag and format_flag:
            rewards = {"loose": -1.0, "soft": -0.5, "strict": -1.0}
        else:
            rewards = {"loose": -1.0, "soft": -1.0, "strict": -1.0}

        reward = rewards[self.reward_type]
        return reward, format_flag, correct_flag


# ============================================================================
# 3. LLM Judge Evaluator (17.6% of data)
# ============================================================================

class LLMJudgeEvaluator:
    """
    LLM-as-judge evaluation using OpenAI-compatible API.

    Tag: RLVR
    Reference: roll/pipeline/rlvr/rewards/llm_judge_reward_worker.py
    """

    def __init__(self, api_key: str, api_url: str = "https://api.openai.com/v1",
                 model_name: str = "gpt-4o-mini"):
        self.api_key = api_key
        self.api_url = api_url
        self.model_name = model_name

    def _call_api(self, messages: List[Dict], retry_times: int = 3) -> str:
        """Call OpenAI-compatible API."""
        try:
            from openai import OpenAI
        except ImportError:
            logger.error("openai package not installed")
            return ""

        output = ""
        while retry_times > 0:
            retry_times -= 1
            try:
                client = OpenAI(api_key=self.api_key, base_url=self.api_url)
                completion = client.chat.completions.create(
                    model=self.model_name,
                    messages=messages
                )
                output = completion.choices[0].message.content
                if output:
                    break
            except Exception as e:
                logger.error(f"LLM Judge API error: {e}")
                continue

        return output

    def _extract_score(self, response: str) -> float:
        """Extract yes/no score from response."""
        response = response.lower()
        if "yes" in response:
            return 1.0
        elif "no" in response:
            return 0.0
        else:
            logger.warning(f"Could not extract yes/no from: {response}")
            return 0.0

    def _format_prompt(self, problem: str, response: str, reference: str = None) -> List[Dict]:
        """Format judge prompt."""
        if "user\n" in problem:
            problem = problem.split("user\n")[-1].strip()

        formatted_prompt = f"""You are an expert judge evaluating the quality of a response.

Problem: {problem}

Response: {response}

Reference Answer: {reference}

Is the response correct and helpful? Answer with "yes" or "no" only.
"""

        return [{"role": "user", "content": formatted_prompt}]

    def evaluate(self, problem: str, response: str, reference: str = None) -> float:
        """
        Evaluate response using LLM judge.

        Returns:
            score: 0.0 or 1.0
        """
        messages = self._format_prompt(problem, response, reference)
        llm_response = self._call_api(messages)
        score = self._extract_score(llm_response)
        return score


# ============================================================================
# 4. Code Sandbox Evaluator (16.9% of data)
# ============================================================================

class CodeSandboxEvaluator:
    """
    Code execution and testing evaluator.

    Tag: KodCode
    Reference: roll/pipeline/rlvr/rewards/code_sandbox_reward_worker.py
    """

    def __init__(self, use_local: bool = True):
        """
        Args:
            use_local: Use local execution (True) or HTTP sandbox (False)
        """
        self.use_local = use_local

    def _extract_code(self, response: str) -> Optional[str]:
        """Extract code from response."""
        if "</think>" in response:
            response = response.split("</think>")[-1].strip()

        # Try to find code blocks
        if "```" in response:
            code_pattern = r"```(?:python|python3)?\s*\n*(.*?)```"
            matches = re.findall(code_pattern, response, re.DOTALL)
            if matches:
                return matches[-1].strip()

        # No code block found, return as-is
        return response.strip()

    def _run_local_test(self, code: str, test_cases: List[Dict]) -> Tuple[bool, float]:
        """Run code tests locally."""
        try:
            from roll.utils.local_code.evaluator import codegen_check_correctness
            from roll.utils.local_code.extract_utils import extract_code_generation

            # Extract clean code
            extracted_code = extract_code_generation(code)

            # Prepare test data
            evaluation_sample = {
                "inputs": [t.get("stdin", "") for t in test_cases],
                "outputs": [t.get("expected_stdout", "") for t in test_cases],
                "fn_name": "",
            }

            # Run tests
            results, metadata = codegen_check_correctness(
                evaluation_sample, extracted_code, timeout=20, debug=True
            )

            all_passed = all(x == 1 for x in results)
            pass_ratio = sum(results) / len(results) if results else 0.0

            return all_passed, pass_ratio
        except Exception as e:
            logger.error(f"Local code test error: {e}")
            return False, 0.0

    def evaluate(self, response: str, ground_truth: Dict) -> Tuple[bool, float]:
        """
        Evaluate code response.

        Args:
            response: Model response containing code
            ground_truth: Dict with "test_cases" and "case_type"

        Returns:
            (all_passed, pass_ratio)
        """
        code = self._extract_code(response)
        if not code:
            return False, 0.0

        # Extract test cases
        if isinstance(ground_truth, str):
            try:
                ground_truth = json.loads(ground_truth)
            except:
                logger.error(f"Failed to parse ground_truth: {ground_truth}")
                return False, 0.0

        test_cases = ground_truth.get("test_cases", [])
        if not test_cases:
            logger.warning("No test cases provided")
            return False, 0.0

        if self.use_local:
            return self._run_local_test(code, test_cases)
        else:
            # HTTP sandbox not implemented
            logger.error("HTTP sandbox not implemented")
            return False, 0.0


# ============================================================================
# 5. IFEval Evaluator (14.5% of data)
# ============================================================================

class IFEvalEvaluator:
    """
    Instruction following evaluation with 26 constraint types.

    Tag: ifeval
    Reference: roll/pipeline/rlvr/rewards/ifeval_rule_reward_worker.py
    """

    def __init__(self):
        # Build function map
        self.functions_map = {
            "verify_keywords": self._verify_keywords,
            "validate_forbidden_words": self._validate_forbidden_words,
            "verify_letter_frequency": self._verify_letter_frequency,
            "validate_word_constraint": self._validate_word_constraint,
            "verify_sentence_constraint": self._verify_sentence_constraint,
            "validate_json_format": self._validate_json_format,
            "validate_uppercase": self._validate_uppercase,
            "validate_lowercase": self._validate_lowercase,
            "validate_no_commas": self._validate_no_commas,
            "validate_end": self._validate_end,
            # Add more as needed...
        }

    def _verify_keywords(self, text: str, keyword_list: List[str]) -> bool:
        """Check if all keywords are in text."""
        text_lower = text.lower()
        return all(kw.lower() in text_lower for kw in keyword_list)

    def _validate_forbidden_words(self, text: str, forbidden_words: List[str]) -> bool:
        """Check that forbidden words are not in text."""
        text_lower = text.lower()
        return all(word.lower() not in text_lower for word in forbidden_words)

    def _verify_letter_frequency(self, text: str, letter: str, N: int) -> bool:
        """Check that letter appears exactly N times."""
        return text.count(letter) == N

    def _validate_word_constraint(self, text: str, N: int, quantifier: str) -> bool:
        """Validate word count constraint."""
        words = text.strip().split()
        actual_count = len(words)
        tolerance = max(round(N * 0.1), 1)

        if quantifier == "at least":
            return actual_count >= N
        elif quantifier == "at most":
            return actual_count <= N
        elif quantifier == "around":
            return abs(actual_count - N) <= tolerance
        return False

    def _verify_sentence_constraint(self, text: str, N: int, quantifier: str) -> bool:
        """Validate sentence count constraint."""
        sentences = re.split(r"(?<!\w\.\w.)(?<![A-Z][a-z]\.)(?<=\.|\?)\s", text)
        actual_count = len(sentences)

        if quantifier == "at least":
            return actual_count >= N
        elif quantifier == "around":
            return abs(actual_count - N) <= 1
        elif quantifier == "at most":
            return actual_count <= N
        return False

    def _validate_json_format(self, text: str) -> bool:
        """Check if text is valid JSON."""
        try:
            json.loads(text)
            return True
        except:
            return False

    def _validate_uppercase(self, text: str) -> bool:
        """Check if text is all uppercase."""
        return text == text.upper()

    def _validate_lowercase(self, text: str) -> bool:
        """Check if text is all lowercase."""
        return text == text.lower()

    def _validate_no_commas(self, text: str) -> bool:
        """Check that text has no commas."""
        return "," not in text

    def _validate_end(self, text: str, end_phrase: str) -> bool:
        """Check that text ends with specific phrase."""
        return text.endswith(end_phrase)

    def evaluate(self, response: str, ground_truth: Dict) -> bool:
        """
        Evaluate instruction following.

        Args:
            response: Model response
            ground_truth: Dict with "func_name" and constraint parameters

        Returns:
            True if constraints satisfied, False otherwise
        """
        response = extract_after_last_think(response)

        # Parse ground truth
        if isinstance(ground_truth, str):
            try:
                ground_truth = json.loads(ground_truth)
            except:
                logger.error(f"Failed to parse ground_truth: {ground_truth}")
                return False

        func_name = ground_truth.get("func_name")
        if not func_name or func_name not in self.functions_map:
            logger.warning(f"Unknown function: {func_name}")
            return False

        # Get function
        func = self.functions_map[func_name]

        # Extract parameters (remove func_name)
        params = {k: v for k, v in ground_truth.items() if k != "func_name"}

        # Call function
        try:
            result = func(response, **params)
            return bool(result)
        except Exception as e:
            logger.error(f"IFEval error for {func_name}: {e}")
            return False


# ============================================================================
# 6. GPQA Evaluator (1.7% of data)
# ============================================================================

class GPQAEvaluator:
    """
    GPQA multiple choice with boxed format.

    Tag: gpqa_diamond_boxed
    Reference: roll/pipeline/rlvr/rewards/multiple_choice_boxed_rule_reward_worker.py
    """

    def evaluate(self, response: str, ground_truth: str) -> Tuple[float, bool, bool]:
        """
        Evaluate GPQA response.

        Returns:
            (reward, format_correct, answer_correct)
        """
        response = extract_after_last_think(response)

        format_flag = False
        correct_flag = False

        # Look for \boxed{}
        box_matches = re.findall(r"\\boxed\{([^}]+)\}", response)

        if not box_matches:
            # Fallback: look for "answer is"
            lower_response = response.lower()
            last_answer_index = lower_response.rfind("answer is")
            if last_answer_index == -1:
                extracted_answer = response
            else:
                extracted_answer = response[last_answer_index + 9:]
        else:
            format_flag = True
            extracted_answer = box_matches[-1]

        # Check correctness
        for char in extracted_answer:
            if char.isupper():
                if char == ground_truth[0]:
                    correct_flag = True
                break

        # GPQA only rewards if both correct and formatted
        reward = 1.0 if (correct_flag and format_flag) else 0.0

        return reward, format_flag, correct_flag


# ============================================================================
# Evaluator Factory
# ============================================================================

class EvaluatorFactory:
    """
    Factory to create appropriate evaluator based on tag.
    """

    # Tag to evaluator type mapping
    TAG_TO_EVALUATOR = {
        'deepmath_103k': 'math',
        'MATH-500': 'math',
        'OlympiadBench': 'math',
        'aime2024': 'math',
        'aime2025': 'math',
        'KodCode': 'code',
        'crossthinkqa': 'crossthinkqa',
        'ifeval': 'ifeval',
        'RLVR': 'llm_judge',
        'gpqa_diamond_boxed': 'gpqa',
    }

    def __init__(self, llm_config: Dict[str, Any]):
        """
        Initialize all evaluators.

        Args:
            llm_config: Configuration for LLM (used by LLM judge)
        """
        self.llm_config = llm_config

        # Initialize evaluators
        self.evaluators = {
            'math': MathRuleEvaluator(),
            'crossthinkqa': CrossThinkQAEvaluator(reward_type="soft"),
            'llm_judge': LLMJudgeEvaluator(
                api_key=llm_config.get('api_key', ''),
                api_url=llm_config.get('base_url', 'https://api.openai.com/v1'),
                model_name=llm_config.get('model', 'gpt-4o-mini')
            ),
            'code': CodeSandboxEvaluator(use_local=True),
            'ifeval': IFEvalEvaluator(),
            'gpqa': GPQAEvaluator(),
        }

        logger.info("EvaluatorFactory initialized with 6 evaluator types")

    def get_evaluator(self, tag: str):
        """
        Get appropriate evaluator for a given tag.

        Args:
            tag: Data tag (e.g., "deepmath_103k", "KodCode")

        Returns:
            Evaluator instance
        """
        evaluator_type = self.TAG_TO_EVALUATOR.get(tag)

        if evaluator_type is None:
            logger.warning(f"Unknown tag '{tag}', defaulting to math evaluator")
            evaluator_type = 'math'

        return self.evaluators[evaluator_type]

    def evaluate(self, tag: str, response: str, ground_truth: Any,
                 problem: str = None) -> Dict[str, Any]:
        """
        Evaluate response using appropriate evaluator.

        Args:
            tag: Data tag
            response: Model response
            ground_truth: Ground truth answer/constraints
            problem: Original problem (for LLM judge)

        Returns:
            Dict with evaluation results
        """
        evaluator_type = self.TAG_TO_EVALUATOR.get(tag, 'math')
        evaluator = self.evaluators[evaluator_type]

        try:
            if evaluator_type == 'math':
                correct, gt_parsed, resp_parsed = evaluator.evaluate(response, ground_truth)
                return {
                    'correct': correct,
                    'score': 1.0 if correct else 0.0,
                    'ground_truth_parsed': gt_parsed,
                    'response_parsed': resp_parsed
                }

            elif evaluator_type == 'crossthinkqa':
                reward, format_flag, correct_flag = evaluator.evaluate(response, ground_truth)
                return {
                    'correct': correct_flag,
                    'score': reward,
                    'format_correct': format_flag,
                    'answer_correct': correct_flag
                }

            elif evaluator_type == 'llm_judge':
                score = evaluator.evaluate(problem or "", response, ground_truth)
                return {
                    'correct': score > 0.5,
                    'score': score
                }

            elif evaluator_type == 'code':
                all_passed, pass_ratio = evaluator.evaluate(response, ground_truth)
                return {
                    'correct': all_passed,
                    'score': pass_ratio,
                    'pass_ratio': pass_ratio
                }

            elif evaluator_type == 'ifeval':
                result = evaluator.evaluate(response, ground_truth)
                return {
                    'correct': result,
                    'score': 1.0 if result else 0.0
                }

            elif evaluator_type == 'gpqa':
                reward, format_flag, correct_flag = evaluator.evaluate(response, ground_truth)
                return {
                    'correct': correct_flag and format_flag,
                    'score': reward,
                    'format_correct': format_flag,
                    'answer_correct': correct_flag
                }

            else:
                logger.error(f"Unknown evaluator type: {evaluator_type}")
                return {'correct': False, 'score': 0.0}

        except Exception as e:
            logger.error(f"Evaluation error for tag={tag}: {e}")
            return {'correct': False, 'score': 0.0, 'error': str(e)}
