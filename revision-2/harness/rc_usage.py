"""Largest share of the stated bound (r = 1e-4, a = 1e-22) that a candidate uses in test_random_concentrated."""
import importlib.util
import sys
from unittest.mock import patch

import torch

sys.path.insert(0, "/tests")
spec = importlib.util.spec_from_file_location("hidden_tests", "/tests/test_head_loss_precision.py")
tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tests)
from trl.kernels.chunked_divergence import ChunkedDivergenceFunction  # noqa: E402

worst = 0.0
for same_token in (False, True):
    for beta in (0.0, 0.5, 1.0):
        generator = torch.Generator().manual_seed(2026 + int(same_token))
        rows, vocab = 16, 13
        student = torch.randint(-8, 9, (rows, vocab), generator=generator).float() / 4
        teacher = torch.randint(-8, 9, (rows, vocab), generator=generator).float() / 4
        student_gap, teacher_gap = (25.0, 35.0) if same_token else (20.0, 20.0)
        for row in range(rows):
            i = int(torch.randint(0, vocab, (1,), generator=generator))
            j = i if same_token else int(torch.randint(0, vocab, (1,), generator=generator))
            student[row, i] += student_gap
            teacher[row, j] += teacher_gap
        weight = student.t().contiguous().requires_grad_()
        with patch("trl.kernels.chunked_divergence.VOCAB_CHUNK_SIZE", 4):
            out = ChunkedDivergenceFunction.apply(torch.eye(rows), weight, None, torch.eye(rows), teacher.t().contiguous(), None, beta)
            (out[0] if isinstance(out, tuple) else out).sum().backward()
        got = weight.grad.double().t()
        ref = torch.tensor([tests.exact_divergence_grad(student[r].tolist(), teacher[r].tolist(), beta) for r in range(rows)], dtype=torch.float64)
        usage = ((got - ref).abs() / (tests.CONCENTRATED_RTOL * ref.abs() + tests.CONCENTRATED_ATOL)).max().item()
        worst = max(worst, usage)
        print(f"same_token={same_token} beta={beta}: max share of bound {usage:.2%}")
print(f"worst {worst:.2%}")
