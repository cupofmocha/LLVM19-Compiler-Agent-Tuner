# Experiments: can the tuned LLVM build surpass nvcc?

`Tuned LLVM vs nvcc` > 1 means the tuned LLVM build is faster than nvcc (FlashAttention's setup.py flags); measured head to head with full validation, 2 fresh processes, confirmation shapes. `Speedup` is relative to that experiment's own LLVM -O3 baseline (same front-end flags).

- `standard`: the default settings (`discovery.yaml`), no extra front-end flags
- `exp1-ftz`: config `llvm18_kernel_results/experiments/exp1-ftz.yaml`
- `exp2-nvccmath`: config `llvm18_kernel_results/experiments/exp2-nvccmath.yaml`
- `llvm19-agent-tuned`: config `LLVM19_kernel_results/llvm19-agent-tuned.yaml`
- `llvm19-agent-tuned-large`: config `LLVM19_kernel_results/llvm19-agent-tuned-large.yaml`
- `llvm19-nvccmath`: config `LLVM19_kernel_results/llvm19-nvccmath.yaml`

| Kernel | Experiment | LLVM | Speedup | **Tuned LLVM vs nvcc** | Unseen shapes | Max error | Flags |
|---|---|---|---|---|---|---|---|
| bwd_hdim64_fp16 | standard | 18.1.3 | 1.7383x | **0.9232x** | 0.9253x | 1.19e-02 | opt --inline-threshold=14400 --slp-min-reg-size=512 |
| bwd_hdim64_fp16 | exp1-ftz | 18.1.3 | 1.7372x | **0.9301x** | 0.9299x | 1.19e-02 | opt --inline-threshold=14400 --slp-min-reg-size=512 |
| bwd_hdim64_fp16 | exp2-nvccmath | 18.1.3 | 1.7471x | **0.9305x** | 0.9302x | 1.19e-02 | opt --inline-threshold=3600 --slp-min-reg-size=512 |
| bwd_hdim64_fp16 | llvm19-agent-tuned | 19.1.3 | 1.7130x | **0.9279x** | 0.9281x | 1.19e-02 | opt --inline-threshold=14400 --slp-max-vf=1 |
| bwd_hdim64_fp16 | llvm19-agent-tuned-large | 19.1.3 | 1.7213x | **0.9281x** | 0.9287x | 1.19e-02 | opt --inline-threshold=3600 --slp-max-vf=1; ptxas --disable-optimizer-constants |
| bwd_hdim64_fp16 | llvm19-nvccmath | 19.1.3 | 1.7575x | **0.9541x** | 0.9539x | 1.19e-02 | opt --inline-threshold=3600 --slp-max-vf=1; ptxas --def-store-cache=cs |
| fwd_hdim128_bf16 | standard | 18.1.3 | 1.2981x | **0.9848x** | 0.9838x | 1.54e-02 | opt --inline-threshold=3600 --slp-min-reg-size=512; llc --disable-lsr=true |
| fwd_hdim128_bf16 | exp1-ftz | 18.1.3 | 1.3029x | **0.9923x** | 0.9917x | 1.54e-02 | opt --inlinehint-threshold=5200 --slp-min-reg-size=512 |
| fwd_hdim128_bf16 | exp2-nvccmath | 18.1.3 | 1.3064x | **0.9960x** | 0.9960x | 1.54e-02 | opt --inline-threshold=3600 --inlinehint-threshold=83200 --slp-min-reg-size=512; llc --nvptx-prec-divf32=0 |
| fwd_hdim128_bf16 | llvm19-agent-tuned | 19.1.3 | 1.2944x | **0.9902x** | 0.9910x | 1.54e-02 | opt --inline-threshold=3600 --slp-max-vf=1 --slp-threshold=1; llc --disable-lsr=true |
| fwd_hdim128_bf16 | llvm19-agent-tuned-large | 19.1.3 | 1.2956x | **0.9897x** | 0.9902x | 1.54e-02 | opt --inline-threshold=3600 --vectorize-slp=false; llc --disable-lsr=true |
| fwd_hdim128_bf16 | llvm19-nvccmath | 19.1.3 | 1.3075x | **0.9952x** | 0.9936x | 1.54e-02 | opt --inline-threshold=900 --inlinehint-threshold=20800 --slp-min-reg-size=512 --vectorize-slp=false; llc --nvptx-prec-divf32=0 |
| fwd_hdim160_fp16 | standard | 18.1.3 | 1.2799x | **0.9933x** | 0.9905x | 1.95e-03 | opt --inlinehint-threshold=5200 --slp-max-reg-size=512 |
| fwd_hdim160_fp16 | exp1-ftz | 18.1.3 | 1.2823x | **0.9926x** | 0.9888x | 1.95e-03 | opt --inline-threshold=57600 --slp-max-reg-size=512 |
| fwd_hdim160_fp16 | exp2-nvccmath | 18.1.3 | 1.2801x | **0.9934x** | 0.9897x | 1.95e-03 | opt --inline-threshold=14400 --slp-max-reg-size=512 |
| fwd_hdim160_fp16 | llvm19-agent-tuned | 19.1.3 | 1.2905x | **0.9987x** | 0.9969x | 1.95e-03 | opt --inlinehint-threshold=5200 --slp-max-reg-size=512 |
| fwd_hdim160_fp16 | llvm19-agent-tuned-large | 19.1.3 | 1.2949x | **0.9987x** | 0.9968x | 1.95e-03 | opt --inlinehint-threshold=5200 --slp-max-reg-size=512 |
| fwd_hdim160_fp16 | llvm19-nvccmath | 19.1.3 | 1.2872x | **0.9961x** | 0.9931x | 1.95e-03 | opt --inline-threshold=57600 --slp-max-reg-size=512 |
