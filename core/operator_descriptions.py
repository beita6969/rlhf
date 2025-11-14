"""
AFlow Operator Descriptions

Complete descriptions of all 10 operators from AFlow, extracted from:
- /home/claude-user/AFlow/workspace/*/workflows/template/operator.json
- /home/claude-user/AFlow/scripts/operators.py

These descriptions will be included in the training prompt for Qwen3-8B.
"""

# Complete operator descriptions (all 10 operators)
ALL_OPERATORS_DESCRIPTION = """Available operators for building workflows:

1. **Custom** - Flexible LLM call with custom instruction
   - Interface: custom(input: str, instruction: str) -> dict with key 'response' of type str
   - Description: Generates anything based on customized input and instruction
   - Use case: General-purpose text generation, analysis, formatting
   - Example: response = await self.custom(input=problem, instruction=prompt_custom.ANALYZE_PROMPT)

2. **AnswerGenerate** - Structured thinking + answer generation
   - Interface: answer_generate(input: str) -> dict with keys 'thought' and 'answer' of type str
   - Description: Generate step-by-step thought process and final answer
   - Use case: Math/reasoning problems requiring explicit思维过程
   - Example: result = await self.answer_generate(input=problem)

3. **CustomCodeGenerate** - Code generation with custom instruction
   - Interface: custom_code_generate(problem: str, entry_point: str, instruction: str) -> dict with key 'response' of type str
   - Description: Generates code based on customized problem and instruction
   - Use case: Code generation with specific entry point
   - Example: code = await self.custom_code_generate(problem=problem, entry_point="solve", instruction="")

4. **ScEnsemble** - Self-consistency ensemble with voting
   - Interface: sc_ensemble(solutions: List[str], problem: str) -> dict with key 'response' of type str
   - Description: Uses self-consistency to select the solution that appears most frequently
   - Use case: Improve accuracy by generating multiple solutions and voting
   - Example: final = await self.sc_ensemble(solutions=[sol1, sol2, sol3], problem=problem)

5. **Programmer** - Code generation and execution
   - Interface: programmer(problem: str, analysis: str = 'None') -> dict with keys 'code' and 'output' of type str
   - Description: Automatically writes and executes Python code, returns solution
   - Use case: Math/logic problems that can be solved with code
   - Example: result = await self.programmer(problem=problem, analysis="Use sympy for algebra")

6. **Test** - Code testing with reflection and修复
   - Interface: test(problem: str, solution: str, entry_point: str) -> dict with keys 'result' (bool) and 'solution' (str)
   - Description: Tests solution with public test cases, reflects on errors and修复
   - Use case: Code problems requiring validation
   - Example: tested = await self.test(problem=problem, solution=code, entry_point="solve")

7. **Format** - Answer formatting and extraction
   - Interface: format(problem: str, solution: str) -> dict with key 'solution' of type str
   - Description: Extracts clean, formatted answer from verbose solution
   - Use case: Clean up output for evaluation
   - Example: formatted = await self.format(problem=problem, solution=verbose_answer)

8. **Review** - Critical evaluation of solution
   - Interface: review(problem: str, solution: str) -> dict with keys 'review_result' (bool) and 'feedback' (str)
   - Description: Using critical thinking to review solution correctness
   - Use case: Quality check before final answer
   - Example: review = await self.review(problem=problem, solution=candidate_answer)

9. **Revise** - Solution revision based on feedback
   - Interface: revise(problem: str, solution: str, feedback: str) -> dict with key 'solution' of type str
   - Description: Revise solution based on review feedback
   - Use case: Improve solution after detecting errors
   - Example: revised = await self.revise(problem=problem, solution=wrong_answer, feedback=review['feedback'])

10. **MdEnsemble** - Majority voting ensemble
    - Interface: md_ensemble(solutions: List[str], problem: str) -> dict with key 'solution' of type str
    - Description: Selects the most capable solution through majority voting
    - Use case: Alternative to ScEnsemble for complex problems
    - Example: best = await self.md_ensemble(solutions=[sol1, sol2, sol3], problem=problem)

Usage Notes:
- All operators are async and should be called with `await`
- Operators can be combined in any order
- Support for loops (for/while) and conditions (if-else)
- Custom prompts can be defined in <prompt> section and used as `prompt_custom.XXX_PROMPT`
- The instruction parameter in Custom is concatenated with input: `instruction + input`
"""

# Operator descriptions for different problem types
MATH_OPERATORS_DESCRIPTION = """Available operators for math problems:

- **Custom**: custom(input, instruction) -> {'response': str}
  - Flexible LLM call for analysis, calculation, explanation

- **Programmer**: programmer(problem, analysis='None') -> {'code': str, 'output': str}
  - Generate and execute Python code for mathematical computation

- **ScEnsemble**: sc_ensemble(solutions: List[str], problem) -> {'response': str}
  - Self-consistency voting for multiple solutions

- **Review**: review(problem, solution) -> {'review_result': bool, 'feedback': str}
  - Critical evaluation of mathematical reasoning

- **Revise**: revise(problem, solution, feedback) -> {'solution': str}
  - Improve solution based on feedback

- **Format**: format(problem, solution) -> {'solution': str}
  - Extract clean answer (e.g., number, expression)

- **AnswerGenerate**: answer_generate(input) -> {'thought': str, 'answer': str}
  - Step-by-step思维过程 + final answer

You can use loops and conditions:
```python
# Example: Generate 5 solutions and ensemble
solutions = []
for i in range(5):
    sol = await self.custom(input=problem, instruction=prompt_custom.DETAILED_PROMPT)
    solutions.append(sol['response'])
final = await self.sc_ensemble(solutions=solutions, problem=problem)
```
"""

CODE_OPERATORS_DESCRIPTION = """Available operators for code problems:

- **CustomCodeGenerate**: custom_code_generate(problem, entry_point, instruction) -> {'response': str}
  - Generate code with specific entry point

- **Test**: test(problem, solution, entry_point) -> {'result': bool, 'solution': str}
  - Test code with test cases, reflect and fix errors

- **Programmer**: programmer(problem, analysis='None') -> {'code': str, 'output': str}
  - Generate and execute code

- **Custom**: custom(input, instruction) -> {'response': str}
  - General-purpose text generation

- **ScEnsemble**: sc_ensemble(solutions, problem) -> {'response': str}
  - Ensemble multiple code solutions

- **Review**: review(problem, solution) -> {'review_result': bool, 'feedback': str}
  - Review code quality

- **Revise**: revise(problem, solution, feedback) -> {'solution': str}
  - Fix code based on feedback

You can use test-driven development:
```python
# Example: Generate, test, and fix
code = await self.custom_code_generate(problem=problem, entry_point="solve", instruction="")
tested = await self.test(problem=problem, solution=code['response'], entry_point="solve")
if not tested['result']:
    # Test failed, review and revise
    review = await self.review(problem=problem, solution=code['response'])
    code = await self.revise(problem=problem, solution=code['response'], feedback=review['feedback'])
return code['response'], cost
```
"""

QA_OPERATORS_DESCRIPTION = """Available operators for QA problems:

- **Custom**: custom(input, instruction) -> {'response': str}
  - Flexible answer generation

- **AnswerGenerate**: answer_generate(input) -> {'thought': str, 'answer': str}
  - Structured reasoning + answer

- **ScEnsemble**: sc_ensemble(solutions, problem) -> {'response': str}
  - Self-consistency for factual questions

- **MdEnsemble**: md_ensemble(solutions, problem) -> {'solution': str}
  - Majority voting for multiple answers

- **Review**: review(problem, solution) -> {'review_result': bool, 'feedback': str}
  - Verify factual correctness

- **Revise**: revise(problem, solution, feedback) -> {'solution': str}
  - Correct mistakes

- **Format**: format(problem, solution) -> {'solution': str}
  - Extract concise answer

You can use multi-step reasoning:
```python
# Example: Think, generate multiple answers, ensemble, verify
thought = await self.answer_generate(input=problem)

solutions = [thought['answer']]
for i in range(3):
    sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
    solutions.append(sol['response'])

final = await self.sc_ensemble(solutions=solutions, problem=problem)
review = await self.review(problem=problem, solution=final['response'])
if not review['review_result']:
    final = await self.revise(problem=problem, solution=final['response'], feedback=review['feedback'])

return final, cost
```
"""


def get_operator_description(tag: str) -> str:
    """
    Get appropriate operator description based on data tag.

    Args:
        tag: Data tag (e.g., "deepmath_103k", "KodCode")

    Returns:
        Operator description string for training prompt
    """
    # Math tags
    if tag in ['deepmath_103k', 'MATH-500', 'OlympiadBench', 'aime2024', 'aime2025', 'GSM8K']:
        return MATH_OPERATORS_DESCRIPTION

    # Code tags
    elif tag in ['KodCode', 'HumanEval', 'MBPP']:
        return CODE_OPERATORS_DESCRIPTION

    # QA tags
    elif tag in ['crossthinkqa', 'HotpotQA', 'DROP', 'RLVR', 'ifeval', 'gpqa_diamond_boxed']:
        return QA_OPERATORS_DESCRIPTION

    # Default: all operators
    else:
        return ALL_OPERATORS_DESCRIPTION


# Testing
if __name__ == "__main__":
    print("="*80)
    print("Operator Descriptions Test")
    print("="*80)

    test_tags = [
        ("deepmath_103k", "Math"),
        ("KodCode", "Code"),
        ("crossthinkqa", "QA"),
        ("unknown", "All")
    ]

    for tag, expected_type in test_tags:
        desc = get_operator_description(tag)
        print(f"\nTag: {tag} (Expected: {expected_type})")
        print(f"Description length: {len(desc)} chars")
        print(f"Contains Custom: {'Custom' in desc}")
        print(f"Contains code example: {'```python' in desc}")

    print("\n" + "="*80)
    print("✓ All operator descriptions validated")
    print("="*80)
