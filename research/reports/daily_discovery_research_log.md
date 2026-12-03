# Daily bar discovery (2011–2026)

Splits: train ≤2018 | val 2019-21 | **test ≥2022**
CNC costs ~5.0bps/leg + STT delivery

## Feature IC (train, 5d forward)

   feature     ic_5d        p     n
       gap  0.015257 0.014649 25597
    ret_1d -0.017405 0.005357 25597
 vol_ratio -0.008534 0.172978 25501
 range_pct -0.013305 0.033235 25609
  body_pct -0.004168 0.504839 25609
lower_wick -0.006101 0.328953 25609
upper_wick  0.007929 0.204502 25609

## Hypothesis results

| ID | Name | Train PF | Val PF | Test PF | Test n | Test exp |
|----|------|----------|--------|---------|--------|----------|
| D01 | Gap down MR (regime) | 0.98 | 0.95 | 0.77 | 305 | -0.392% |
| D02 | Gap up fade | 0.94 | 0.70 | 0.72 | 301 | -0.482% |
| D03 | NR7 break up | 0.82 | 0.86 | 0.62 | 133 | -0.759% |
| D04 | NR7 break down | 0.57 | 0.69 | 0.92 | 88 | -0.162% |
| D05 | 20d high break | 0.93 | 1.24 | 0.80 | 448 | -0.388% |
| D06 | 20d low break | 0.63 | 0.86 | 0.78 | 352 | -0.430% |
| D07 | Vol capitulation | 0.89 | 0.80 | 0.71 | 138 | -0.496% |
| D08 | Vol climax short | 0.65 | 0.82 | 0.81 | 157 | -0.282% |
| D09 | 3 down days | 0.91 | 0.92 | 0.86 | 870 | -0.190% |
| D10 | 3 up days | 0.90 | 0.77 | 0.72 | 925 | -0.410% |
| D11 | Strong close | 0.93 | 1.02 | 0.89 | 944 | -0.166% |
| D12 | Weak close | 0.78 | 0.75 | 0.75 | 849 | -0.427% |
| D13 | SMA20 pullback | 1.06 | 1.02 | 1.13 | 423 | 0.222% |
| D14 | Near 52w high | 0.95 | 0.99 | 0.75 | 210 | -0.565% |
| D15 | Failed 20d high | 0.81 | 0.64 | 0.92 | 675 | -0.121% |
| D16 | Inside break up | 0.89 | 1.10 | 0.94 | 503 | -0.100% |
| D17 | Inside break down | 0.71 | 0.71 | 0.67 | 460 | -0.600% |
| D18 | Big down reversal | 0.82 | 1.00 | 0.94 | 124 | -0.125% |
| D19 | Big up reversal | 0.68 | 0.79 | 1.02 | 150 | 0.031% |
| D20 | Vol trend long | 1.02 | 1.37 | 0.82 | 439 | -0.310% |
| D21 | ATR contraction break | 1.14 | 1.05 | 0.76 | 275 | -0.450% |
| D22 | Monday after down week | 0.97 | 1.16 | 0.87 | 565 | -0.177% |
| D23 | Regime trend long | 0.00 | 0.00 | 0.00 | 0 | 0.000% |
| D24 | SMA200 bounce | 1.24 | 1.16 | 1.14 | 229 | 0.239% |
| D25 | Range expansion down | 0.00 | 0.00 | 0.00 | 0 | 0.000% |
| D26 | Low vol drift short | 0.75 | 1.00 | 0.59 | 234 | -0.808% |
| D27 | Gap vol follow | 0.92 | 1.43 | 0.75 | 211 | -0.467% |
| D28 | Lower wick long | 1.01 | 0.85 | 0.88 | 821 | -0.164% |
| D29 | Upper wick short | 0.87 | 0.79 | 0.79 | 843 | -0.300% |
| D30 | Donchian 55 long | 0.96 | 1.03 | 0.62 | 225 | -0.906% |

**Strict pass (train/val/test):** 0 / 30
**No candidate met strict OOS gates.**
