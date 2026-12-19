"""List the entries a candidate gets wrong in test_random_concentrated[False-0.0] (forward KL, dominant tokens differ).

Rebuilds the test's inputs exactly (same seed and construction), runs the candidate's ChunkedDivergenceFunction
in-process with VOCAB_CHUNK_SIZE = 4, and compares the student-weight gradient with the test's mpmath reference
using the test's tolerance (rtol 1e-4, atol 1e-22).
"""

import importlib.util
import json
import sys
from unittest.mock import patch

import torch

sys.path.insert(0, "/tests")  # the test module imports verifier_lib from /tests
spec = importlib.util.spec_from_file_location("hidden_tests", "/tests/test_head_loss_precision.py")
tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tests)

from trl.kernels.chunked_divergence import ChunkedDivergenceFunction  # noqa: E402

beta, same_token = 0.0, False
generator = torch.Generator().manual_seed(2026 + int(same_token))
rows, vocab = 16, 13
student = torch.randint(-8, 9, (rows, vocab), generator=generator).float() / 4
teacher = torch.randint(-8, 9, (rows, vocab), generator=generator).float() / 4
refs = []
for row in range(rows):
    i = int(torch.randint(0, vocab, (1,), generator=generator))
    j = i if same_token else int(torch.randint(0, vocab, (1,), generator=generator))
    student[row, i] += 20.0
    teacher[row, j] += 20.0
    refs.append((i, j))

hidden = torch.eye(rows)
student_weight = student.t().contiguous().requires_grad_()
teacher_weight = teacher.t().contiguous()
with patch("trl.kernels.chunked_divergence.VOCAB_CHUNK_SIZE", 4):
    outputs = ChunkedDivergenceFunction.apply(hidden, student_weight, None, hidden, teacher_weight, None, beta)
    if not isinstance(outputs, tuple):
        outputs = (outputs,)
    outputs[0].sum().backward()
got = student_weight.grad.double().t()
reference = torch.tensor(
    [tests.exact_divergence_grad(student[r].tolist(), teacher[r].tolist(), beta) for r in range(rows)], dtype=torch.float64
)
bad = ~torch.isclose(got, reference, rtol=1e-4, atol=1e-22)
entries = []
for r, c in bad.nonzero().tolist():
    entries.append({
        "row": r, "col": c, "exact": float(reference[r, c]), "got": float(got[r, c]),
        "rel_err": float(abs(got[r, c] - reference[r, c]) / abs(reference[r, c])) if reference[r, c] != 0 else None,
        "student_peak": refs[r][0], "teacher_peak": refs[r][1],
        "logit_gap_student_minus_teacher": float(student[r, c] - teacher[r, c]),
    })
print(json.dumps({"mismatched": len(entries), "of": rows * vocab, "entries": entries}))
