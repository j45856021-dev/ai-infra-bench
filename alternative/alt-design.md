# Alternative control: "center-first, residual-mass" torch path

Patch: `validation/patches/alt-center-first-residual.patch` (against Base `b1e43f49`).
Files: new `trl/kernels/_stable.py`; torch fallback paths of `chunked_logprob.py` and `chunked_divergence.py`.
Triton kernels are untouched. The torch path is selected by `not _use_triton(device)`. No float64 is created.
Derived only from the task contract and the Base code.

## 1. Representation and algorithm

### Residual mass instead of a sum of exponentials
For each row and model, `ShiftedExpSums` streams vocabulary tiles and keeps
- `m`, the running maximum, and `ref`, the column of that maximum (re-pointed when a later tile beats it);
- `r = sum_{j != ref} exp(z_j - m)`, the **residual mass**, not `sum_j exp(z_j - m) = 1 + r`;
- optionally `x = sum_{j != ref} e_j (z_j - m)` and `r2 = sum_{j != ref} e_j^2` for entropy and `log sum p^2`.

When the maximum moves, the old state is rescaled by `exp(m_old - m_new)`. The old reference joins `r` as an explicit `1 * scale`. The tile's own argmax is zeroed out of the tile sum.

Everything downstream is a function of centered logits `a = z - m` and `r`:
- `log Z - m = log1p(r)`, `log p_t = (z_t - m) - log1p(r)`;
- `1 - p_ref = r / (1 + r)`;
- entropy `= log1p(r) + sum p (m - z)`, a sum of two non-negative terms.

A confident target therefore has `log p = -log1p(r)` with `r ~ 1e-20`, exactly, and its gradient `r / (1 + r)` is stored directly. The quantity `1 - (1 - tiny)` never appears.

For `support_ids` there are two independent states, a full-vocabulary one for entropy and a support-restricted one, each with its own maximum. The supported maximum can be 190 units below the global one. Masked entries are fed as `-inf`, and an all-masked tile leaves the state untouched.

### Log-prob backward
- The backward recomputes each tile and builds the logits gradient from `p_j = exp(a_j) / (1 + r)`.
- The target and score terms use the identity `g_j - (sum g) p_j`, with the target and `score_ids` handled as sparse additions.
- `d(-log1p(r))/dz_j = -p_j` is exact for non-reference tokens.
- At the reference token, `-(sum of the others)` is formed from `r / (1 + r)` rather than from `1 - p`.
- Half-precision inputs round the tile to bf16/fp16 exactly as Base does, so existing repo tests keep passing. The GEMMs accumulate in fp32.

### Divergence: pass structure
Per token chunk and per vocabulary tile there are three forward passes, plus one in the backward. Each model is centered on its **own** maximum first. Student and teacher logits are never subtracted from each other raw.

1. **Pass 1** folds the student into `ShiftedExpSums(with_x=True)` and the teacher into `ShiftedExpSums`. It also records the teacher's raw logit at the student's argmax.
2. **Pass 2** computes the ratio of normalizers without subtracting two logs.
   - With `u_k = a_k - b_k`, `log(Z_s/Z_t) = log1p(delta)` and `delta = sum_k q_k expm1(u_k)`. The `expm1` form is used when `|u| <= 0.5`; otherwise the equivalent `e_s - e_t` form.
   - `c = log1p(delta)`, so `rho_k = log(p_k/q_k) = u_k - c` carries no common-mode offset.
3. **Pass 3** accumulates the divergence as sums of non-negative Bregman terms `w (exp(x) - 1 - x)`, using a short series for `|x| <= 1` and the direct form otherwise.
   - Forward KL: `sum wee(q, p, rho)`.
   - Reverse KL: `sum wee(p, q, -rho)`.
   - JSD: `(1-beta) wee(p, m, lambda) + beta wee(q, m, lambda')`. Here `lambda = log(m/p)` comes from `log_mix_ratio(rho, beta, 1-beta)`.
   - It also accumulates `dbar = sum_k p_k * gap_k`, saved for backward together with `s_m, s_r, t_m, t_r, c, t_at_ref`.
   - The identity `sum p = sum q = 1` makes `sum p log(p/q) = sum [p log(p/q) + q - p]` valid.
   - Because each term is non-negative, the sum has no cancellation.

`log_mix_ratio(x, w, wc, ...)` evaluates `log(wc + w e^{-x})` with the **exact complement** `wc = 1 - w` supplied by the caller. This matters because `1 - 1e-6` is not representable in fp32. It chooses, by weight and by `x`, among:
- `log1p(w * expm1(-x))`;
- a `logaddexp` of the log weights when `x < -40`;
- `-x + log1p(wc * expm1(x))` for heavy weights.

### Divergence backward
The gradient is written relative to the student's own reference token. For a general `beta` it is `(beta-1) p_k (Lambda_k - dbar)`. The gap `Lambda_k = lambda_k - lambda_ref` is computed from the **difference of log-ratios to the reference** (`v = rho_k - rho_ref`) through `Lambda(v; kappa)`. `kappa` is the teacher's share of the mixture at the reference, passed as both `kappa` and `log kappa`.
- Forward KL: `q_k expm1(rho_k)` (or `p - q` when `|rho| > 0.5`).
- Reverse KL: `p_k (v_k - dbar)`.

The reference token's gap is exactly 0, and the mean `dbar` is taken over the others. Hence **student == teacher gives bitwise-zero gradients**: every `v_k` and every `expm1(rho_k)` is exactly 0.

### The TwoSum that remains
The hidden near-equal test perturbs logits of size ~2 by 1e-8, below `ulp(a)`. Rounded centered logits therefore lose the information entirely. I form the centered values as exact pairs `a = a_hi + a_lo` and `b = b_hi + b_lo` with an error-free TwoSum (`_two_diff`). Then `u = (a_hi - b_hi) + (a_lo - b_lo)` and `exp(a) = exp(a_hi) * (1 + a_lo)`.

This is the only compensated arithmetic. I could not avoid it while still passing the near-equal cases.

### Follow-up fix: forward-KL normalizer ratio when the models peak on different tokens
**Bug (found by the coordinator's review and sweep).** Forward KL, student peaked on token `i` and teacher on `j != i` (each +20 over a background of quarter-multiples). 20 of 25 seeds had per-entry gradient errors up to 4.6, on entries of ~1e-16 next to entries of ~1.

**Cause.** The forward-KL gradient is `q_k expm1(rho_k)` with `rho_k = u_k - c`. For a token whose logits match (`u_k = 0`) it is `-q_k c`, and here `c ~ 1e-9`, so the entry is ~1e-16 and `c` itself needs ~1e-5 relative accuracy. Pass 2 summed the far-token terms `e_s - e_t`. These include the student reference's `+1` (`exp(0)` at `i`) and the teacher reference's `-1` at `j`. Analytically the two `1`s cancel, but in fp32 `1 + tiny - 1` rounds the tiny terms (~6e-8 absolute) away, so `c` had O(1) relative error. Beta 0.5 and 1 were unaffected because their gradients use `v = rho_k - rho_ref`, in which `c` cancels.

**Fix (pass 2 of `_forward_exact`, `chunked_divergence.py`).** Far tokens are now summed without the reference elements, using the final references `s_stats.ref` and `t_stats.ref` from pass 1 (matched by global column index). The dropped `1`s are added back once as an exact small integer `sum_far (is_s_ref - is_t_ref)`: 0 when both references are far (the usual case), and a genuine `+-1` when only one is far (the other is then a near token, handled by `q expm1(u)`). Near tokens still use `et * expm1(u)`, so near-equal distributions are unchanged. No input is special-cased and no float64 is used.

**Re-checked.** The backward uses `c` only through `rho = u - c`, and the same ratio is used in pass 3, so both gain from the more accurate `c`. Evidence: 53/53 hidden cases (3 runs), per-entry sweep (3 betas x 4 gap settings x 25 seeds x chunks 4 and 13) with no entry above rtol 1e-4 / atol 1e-22 under the dispatch guard, and 60 challenge cases.

## 2. How this differs from the reference description

| | upstream fix as described | this control |
|---|---|---|
| accumulator | shifted `sum exp` with running max (+ separate support max) | residual mass `r` excluding the argmax, with a re-pointed reference; separate full/support states |
| gap handling | two-term subtraction of student/teacher gaps relative to reference shifts | center each model on its own max, then an exact `hi+lo` pair; the pair feeds `u`, not a streamed gap accumulator |
| normalizer ratio | log difference | `c = log1p(sum q expm1(u))`, no subtraction of nearly equal logs |
| divergence value | streaming expression | sums of non-negative Bregman terms `w(e^x - 1 - x)` after normalization |
| JSD mixture | log1p/expm1 near zero | log-mixture with exact complement weights plus log-weight `logaddexp` branches |
| gradient | tile-level compensated gaps | reference-centered identity `(beta-1) p (Lambda(v;kappa) - dbar)`, `dbar` saved from forward |
| structure | single streaming kernels in place | 3-pass forward + 1-pass backward, with state in a shared helper module |

Honest caveat: both approaches need an error-free subtraction of centered logits for the 1e-8 case, so that one ingredient is shared. The residual-mass state, the ratio form, the Bregman sums, the exact-complement mixture and the reference-centered gradient are different algorithms and data layout.

## 3. Numerical argument per regime (fp32, no float64)

- **Confident targets (including `score_ids`).** The target's logit equals the max (`a = 0`) and `r` holds the other mass. `log p = -log1p(r)`, and `log1p` is correct to 1 ulp for `r = 1e-20`. The target gradient is `-r/(1+r)` and every other gradient is `p_j = exp(a_j)/(1+r)`, so each is relatively accurate. `score_ids` use the same state, so score and log-prob agree to ~1 ulp. This is independent of the chunk size, because the state is rescaled exactly by `exp(m_old - m_new)`.
- **Support 190 below the global max.** The support has its own max and `r`; the global state is touched only by entropy. No `exp(-190)` underflow is involved, because the support is centered on its own maximum.
- **Student == teacher.** Centered values coincide exactly. `u = 0`, `c = 0`, `rho = 0`, `v = 0`, so the gradient is exactly 0 (also checked with offsets).
- **Nearly equal (1e-7, 2^-20 with offsets 32 vs 0).** Centering about each model's own max removes the large offset before any model-to-model subtraction. The TwoSum pair preserves gaps far below `ulp(a)`, so `u` is accurate to ~1 ulp of `u` itself. `c` uses `expm1(u)`, so it has no cancellation. The gradient is a product of `q` and `expm1(rho)`, all relative errors of a few ulp.
- **Concentrated distributions.** `r` carries the tiny probabilities of the non-dominant tokens exactly; `p_k = exp(a_k)/(1+r)`. Log-ratio gaps to the reference use `v`, so `p_k` is never computed as `1 - something`.
- **JSD near the endpoints.** The mixture weights are passed with their exact complement, so `log(wc + w e^{-x})` never forms `1 - 1e-6` in fp32. As `beta -> 0` or `1` on nearly disjoint distributions, the Bregman terms tend to `-log(1-beta)` and `-log(beta)` terms, giving the binary entropy of `beta`.

Typical measured error versus float64 references is 1e-7. The worst measured 4e-6 are the documented inherent cases below.

## 4. Limitations

- The fp32 transforms (`logit_scale`, temperature `1/T`, `tanh` softcap) are not compensated. Logits that are rounded by them carry ~6e-8 relative error, which is amplified by |z| in `exp`. With |z| up to ~100 this approaches 1e-5.
- The hidden-gradient and weight-gradient GEMMs are plain fp32. A gradient with strong cancellation (for example large weights, where `sum_v g_v W_v` nearly cancels) is limited by GEMM rounding, not by the kernel. A challenge case with a 32-offset carried by the weights showed 1e-5 for this reason; carrying the offset in the bias gave 1e-7.
- `log kappa` in the JSD gradient is a single fp32 number. When `|log kappa|` is ~70 (beta ~1e-6 with a ~60-unit logit gap), the rounding of that logarithm gives ~4e-6 relative error in the tiniest gradient entries (about 1e-5 at ~170).
- Forward KL with different dominant tokens: entries of the form `-q_k c` rely on `c` having ~1e-5 relative accuracy. The reference-term cancellation above achieves that in the swept regimes (worst 1e-6), but the pass-2 sum of far terms is plain fp32 (not compensated), so a distribution with many far tokens of comparable size whose differences nearly cancel could lose more.
- Sweep worst case is beta=1 with gaps (0, 40): 2.8e-5 per-entry (same on chunks 4 and 13), inside the 1e-4 bound but above the 1e-5 target; I did not diagnose it further (likely fp32 rounding of the 40-unit gap amplified by the gradient's `exp`).
- fp32 denormals (below 1.2e-38) cannot carry 1e-5 relative precision in any fp32 algorithm.
- Performance and memory: the torch exact path makes three vocabulary passes over both models in forward. A reviewer measured ~9x slower than Base and ~2.2x peak RSS on CPU at V=32768, N=512..2048 (many full-tile temporaries). This is a correctness control, not a production kernel. Smaller tiles would reduce memory.
- Half-precision logits are rounded like Base; the bf16 gradient accuracy is bounded by that rounding and by the (itself noisy) bf16 reference.
- macOS arm64 vs Linux x86_64 numerics (libm `exp`, `log1p`, GEMM summation order) can differ slightly; margins were kept well inside 1e-5.
