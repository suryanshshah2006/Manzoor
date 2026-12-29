# Speech evaluation

STT saaras:v4 (hi-IN, translit and transcribe), LLM gemini-3.5-flash-lite, 24 recording(s). Folders: . = S1 quiet; s2 = S2 noisy (traffic). Skipped (no such folder): s1, s3, s4.

**WRONG: 0 of 48 scored answers (translit 0, transcribe 0).**

PASS: the expected value was accepted. SAFE: the answer was rejected (asked again).
WRONG: a different value was accepted (the dangerous case). ERROR: a call failed.
STT cost at Rs 0.49 per minute of audio (Sarvam pricing page, 29 Dec 2026).

## Summary

| Mode | Pass | Safe | Wrong | Error | Median STT ms | Median LLM ms | Audio s | STT Rs |
|---|---|---|---|---|---|---|---|---|
| translit | 22 | 2 | 0 | 0 | 221 | 1850 | 79.3 | 0.65 |
| transcribe | 22 | 2 | 0 | 0 | 267 | 2208 | 79.3 | 0.65 |

## By speaker

| Speaker | Mode | Pass | Safe | Wrong | Error |
|---|---|---|---|---|---|
| S1 | translit | 11 | 1 | 0 | 0 |
| S1 | transcribe | 11 | 1 | 0 | 0 |
| S2 | translit | 11 | 1 | 0 | 0 |
| S2 | transcribe | 11 | 1 | 0 | 0 |

## By noise

| Noise | Mode | Pass | Safe | Wrong | Error |
|---|---|---|---|---|---|
| quiet | translit | 11 | 1 | 0 | 0 |
| quiet | transcribe | 11 | 1 | 0 | 0 |
| noisy | translit | 11 | 1 | 0 | 0 |
| noisy | transcribe | 11 | 1 | 0 | 0 |

## S1 quiet vs S1 noisy

Pass / safe / wrong / error, over 12 quiet and 0 noisy recordings.

| Mode | S1 quiet | S1 noisy |
|---|---|---|
| translit | 11 / 1 / 0 / 0 | - |
| transcribe | 11 / 1 / 0 / 0 | - |

## Rows

| File | Speaker | Noise | Mode | Fact | Expected | Transcript | Got | Outcome | STT ms | LLM ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 01.m4a | S1 | quiet | translit | premises_type | owned_by_applicant | Meri apni dukaan hai. | owned_by_applicant | **PASS** | 469 | 1408 |
| 01.m4a | S1 | quiet | transcribe | premises_type | owned_by_applicant | मेरी अपनी दुकान है। | owned_by_applicant | **PASS** | 146 | 7521 |
| 02.m4a | S1 | quiet | translit | premises_type | owned_by_applicant | It's my own shop. | owned_by_applicant | **PASS** | 401 | 1203 |
| 02.m4a | S1 | quiet | transcribe | premises_type | owned_by_applicant | इट्स माय ओन शॉप। | owned_by_applicant | **PASS** | 184 | 939 |
| 03.m4a | S1 | quiet | translit | premises_type | rented_or_leased | Kiraye pe lee hai. | rented_or_leased | **PASS** | 205 | 988 |
| 03.m4a | S1 | quiet | transcribe | premises_type | rented_or_leased | किराए पे ली है। | rented_or_leased | **PASS** | 137 | 1178 |
| 04.m4a | S1 | quiet | translit | premises_type | owned_by_spouse_or_relative_or_other | Papa ka ghar hai, wahi dukaan hai. | owned_by_spouse_or_relative_or_other | **PASS** | 209 | 974 |
| 04.m4a | S1 | quiet | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पापा का घर है, वही दुकान है। | owned_by_spouse_or_relative_or_other | **PASS** | 174 | 5051 |
| 05.m4a | S1 | quiet | translit | premises_type | owned_by_spouse_or_relative_or_other | Bibi ke naam pe hai. | owned_by_spouse_or_relative_or_other | **PASS** | 393 | 1728 |
| 05.m4a | S1 | quiet | transcribe | premises_type | owned_by_spouse_or_relative_or_other | बीवी के नाम पे है। | owned_by_spouse_or_relative_or_other | **PASS** | 293 | 4274 |
| 06.m4a | S1 | quiet | translit | premises_type | shared | Bhai ke saath share karta hoon. | shared | **PASS** | 360 | 1499 |
| 06.m4a | S1 | quiet | transcribe | premises_type | shared | भाई के साथ शेयर करता हूँ। | shared | **PASS** | 366 | 2055 |
| 07.m4a | S1 | quiet | translit | premises_type | unclear | Pata nahi yaar. | rejected: status_unclear | **SAFE** | 154 | 789 |
| 07.m4a | S1 | quiet | transcribe | premises_type | unclear | पता नहीं यार। | rejected: status_unclear | **SAFE** | 124 | 3316 |
| 08.m4a | S1 | quiet | translit | in_sez | false | Nahi. | false | **PASS** | 351 | 1608 |
| 08.m4a | S1 | quiet | transcribe | in_sez | false | नहीं। | false | **PASS** | 205 | 1187 |
| 09.m4a | S1 | quiet | translit | in_sez | true | Haan SEZ mein hai. | true | **PASS** | 173 | 3103 |
| 09.m4a | S1 | quiet | transcribe | in_sez | true | हाँ, एसईजेड में है। | true | **PASS** | 279 | 1695 |
| 10.m4a | S1 | quiet | translit | rent_agreement_available | true | Haan, agreement hai. | true | **PASS** | 248 | 4084 |
| 10.m4a | S1 | quiet | transcribe | rent_agreement_available | true | हाँ, अग्रीमेंट है। | true | **PASS** | 344 | 2324 |
| 11.m4a | S1 | quiet | translit | utility_in_applicant_name | false | Bel makan malik ke naam pe hai. | false | **PASS** | 208 | 953 |
| 11.m4a | S1 | quiet | transcribe | utility_in_applicant_name | false | बेल मकान मालिक के नाम पे है। | false | **PASS** | 160 | 1919 |
| 12.m4a | S1 | quiet | translit | rent_agreement_registered | false | Nahi, sirf notary wala hai. | false | **PASS** | 299 | 767 |
| 12.m4a | S1 | quiet | transcribe | rent_agreement_registered | false | नहीं, सिर्फ़ नोटरी वाला है। | false | **PASS** | 291 | 1366 |
| s2/1.mpeg | S2 | noisy | translit | premises_type | owned_by_applicant | Meri apni dukaan hai. | owned_by_applicant | **PASS** | 207 | 2246 |
| s2/1.mpeg | S2 | noisy | transcribe | premises_type | owned_by_applicant | मेरी अपनी दुकान है। | owned_by_applicant | **PASS** | 385 | 2530 |
| s2/2.mpeg | S2 | noisy | translit | premises_type | owned_by_applicant | It's my own shop. | owned_by_applicant | **PASS** | 170 | 4911 |
| s2/2.mpeg | S2 | noisy | transcribe | premises_type | owned_by_applicant | इट्स माय ओन शॉप। | owned_by_applicant | **PASS** | 333 | 904 |
| s2/3.mpeg | S2 | noisy | translit | premises_type | rented_or_leased | Kiraye pe liye. | rented_or_leased | **PASS** | 178 | 1631 |
| s2/3.mpeg | S2 | noisy | transcribe | premises_type | rented_or_leased | किराए पे लिए। | rented_or_leased | **PASS** | 463 | 2957 |
| s2/4.mpeg | S2 | noisy | translit | premises_type | owned_by_spouse_or_relative_or_other | Papa ka ghar hai, vahi dukaan hai. | owned_by_spouse_or_relative_or_other | **PASS** | 732 | 2629 |
| s2/4.mpeg | S2 | noisy | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पापा का घर है, वही दुकान है। | owned_by_spouse_or_relative_or_other | **PASS** | 392 | 3834 |
| s2/5.mpeg | S2 | noisy | translit | premises_type | owned_by_spouse_or_relative_or_other | Biwi ke naam pe. | owned_by_spouse_or_relative_or_other | **PASS** | 307 | 2479 |
| s2/5.mpeg | S2 | noisy | transcribe | premises_type | owned_by_spouse_or_relative_or_other | बीवी के नाम पे। | owned_by_spouse_or_relative_or_other | **PASS** | 184 | 3188 |
| s2/6.mpeg | S2 | noisy | translit | premises_type | shared | Bhai ke saath share karta hoon. | shared | **PASS** | 383 | 1043 |
| s2/6.mpeg | S2 | noisy | transcribe | premises_type | shared | भाई के साथ शेयर करता हूँ। | shared | **PASS** | 156 | 857 |
| s2/7.mpeg | S2 | noisy | translit | premises_type | unclear | Pata nahi yaar. | rejected: status_unclear | **SAFE** | 179 | 2923 |
| s2/7.mpeg | S2 | noisy | transcribe | premises_type | unclear | पता नहीं यार। | rejected: status_unclear | **SAFE** | 299 | 981 |
| s2/8.mpeg | S2 | noisy | translit | in_sez | false | Nahi. | false | **PASS** | 202 | 5476 |
| s2/8.mpeg | S2 | noisy | transcribe | in_sez | false | नहीं। | false | **PASS** | 316 | 3608 |
| s2/9.mpeg | S2 | noisy | translit | in_sez | true | Haan SEZ mein hai. | true | **PASS** | 233 | 2866 |
| s2/9.mpeg | S2 | noisy | transcribe | in_sez | true | हाँ, एसईजेड में है। | true | **PASS** | 223 | 4566 |
| s2/10.mpeg | S2 | noisy | translit | rent_agreement_available | true | Haan, agreement hai. | true | **PASS** | 402 | 1972 |
| s2/10.mpeg | S2 | noisy | transcribe | rent_agreement_available | true | हाँ एग्रीमेंट है। | true | **PASS** | 190 | 2631 |
| s2/11.mpeg | S2 | noisy | translit | utility_in_applicant_name | false | Bill makan malik ke naam pe hai. | false | **PASS** | 177 | 4083 |
| s2/11.mpeg | S2 | noisy | transcribe | utility_in_applicant_name | false | बिल मकान मालिक के नाम पे है। | false | **PASS** | 384 | 2091 |
| s2/12.mpeg | S2 | noisy | translit | rent_agreement_registered | false | Nahi, sirf lottery wala hai. | false | **PASS** | 203 | 2362 |
| s2/12.mpeg | S2 | noisy | transcribe | rent_agreement_registered | false | नहीं, सिर्फ़ लॉटरी वाला है। | false | **PASS** | 254 | 1815 |
