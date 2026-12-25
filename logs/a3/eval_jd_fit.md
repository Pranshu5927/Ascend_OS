# Eval: profile fit on 10 labelled JDs

Graders: gpt-6.1-terra, gpt-5.4-mini, gpt-4.1-mini. Profile: data/private/profile.json. Labels: data/eval/jd_fit.json.

- In labelled range: **6/10**
- Mean distance outside the range: **0.44** points
- Rank correlation with label midpoints (Spearman): **0.732**
- Errors: 0 · cost $0.345 · 157 s

| JD | category | label | median | spread | must cov. | gpt-6.1-terra | gpt-5.4-mini | gpt-4.1-mini | in range |
|---|---|---|---|---|---|---|---|---|---|
| 01_grab_ds_payments | strong | 8–9 | 8.0 | 0.4 | 1.0 | 8.0 | 8.0 | 8.4 | yes |
| 02_airwallex_sds_lending | strong | 7–9 | 6.6 | 0.8 | 1.0 | 6.0 | 6.8 | 6.6 | no (−0.4) |
| 03_grab_sds_finserv | strong | 7–8 | 5.8 | 0.4 | 0.5 | 5.5 | 5.9 | 5.8 | no (−1.2) |
| 04_h2o_ai_engineer | adjacent | 6–8 | 7.4 | 0.3 | 0.62 | 7.4 | 7.5 | 7.2 | yes |
| 05_airwallex_sds_onboarding | adjacent | 6–8 | 5.0 | 0.6 | 0.5 | 5.0 | 5.6 | 5.0 | no (−1.0) |
| 06_maersk_ai_ml_engineer | adjacent | 6–8 | 7.5 | 0.7 | 0.79 | 7.5 | 7.9 | 7.2 | yes |
| 07_grab_sds_transaction_platform | stretch | 5–7 | 6.0 | 1.3 | 0.5 | 6.0 | 6.7 | 5.4 | yes |
| 08_amgen_mle | stretch | 4–6 | 5.4 | 0.3 | 0.62 | 5.5 | 5.4 | 5.2 | yes |
| 09_airwallex_sds_regulatory | stretch | 3–5 | 5.0 | 0.6 | 0.75 | 5.0 | 4.4 | 5.0 | yes |
| 10_michaelpage_dataops | poor | 1–3 | 4.8 | 1.2 | 0.5 | 4.0 | 4.8 | 5.2 | no (+1.8) |
