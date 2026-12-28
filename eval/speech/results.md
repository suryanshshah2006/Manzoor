# Speech evaluation

STT saaras:v4 (hi-IN, translit and transcribe), LLM gemini-3.5-flash-lite, 12 recording(s).

PASS: the expected value was accepted. SAFE: the answer was rejected (asked again).
WRONG: a different value was accepted (the dangerous case). ERROR: a call failed.
STT cost at Rs 0.49 per minute of audio (Sarvam pricing page, 28 Dec 2026).

## Summary

| Mode | Pass | Safe | Wrong | Error | Median STT ms | Median LLM ms | Audio s | STT Rs |
|---|---|---|---|---|---|---|---|---|
| translit | 11 | 1 | 0 | 0 | 148 | 1643 | 45.1 | 0.37 |
| transcribe | 11 | 1 | 0 | 0 | 121 | 1376 | 45.1 | 0.37 |

## Rows

| File | Mode | Fact | Expected | Transcript | Got | Outcome | STT ms | LLM ms |
|---|---|---|---|---|---|---|---|---|
| 01.m4a | translit | premises_type | owned_by_applicant | Meri apni dukaan hai. | owned_by_applicant | **PASS** | 309 | 1543 |
| 01.m4a | transcribe | premises_type | owned_by_applicant | मेरी अपनी दुकान है। | owned_by_applicant | **PASS** | 108 | 902 |
| 02.m4a | translit | premises_type | owned_by_applicant | It's my own shop. | owned_by_applicant | **PASS** | 146 | 2282 |
| 02.m4a | transcribe | premises_type | owned_by_applicant | इट्स माय ओन शॉप। | owned_by_applicant | **PASS** | 262 | 4784 |
| 03.m4a | translit | premises_type | rented_or_leased | Kiraye pe lee hai. | rented_or_leased | **PASS** | 232 | 3521 |
| 03.m4a | transcribe | premises_type | rented_or_leased | किराए पे ली है। | rented_or_leased | **PASS** | 117 | 1007 |
| 04.m4a | translit | premises_type | owned_by_spouse_or_relative_or_other | Papa ka ghar hai, wahi dukaan hai. | owned_by_spouse_or_relative_or_other | **PASS** | 149 | 601 |
| 04.m4a | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पापा का घर है, वही दुकान है। | owned_by_spouse_or_relative_or_other | **PASS** | 123 | 1229 |
| 05.m4a | translit | premises_type | owned_by_spouse_or_relative_or_other | Bibi ke naam pe hai. | owned_by_spouse_or_relative_or_other | **PASS** | 126 | 1096 |
| 05.m4a | transcribe | premises_type | owned_by_spouse_or_relative_or_other | बीवी के नाम पे है। | owned_by_spouse_or_relative_or_other | **PASS** | 124 | 1306 |
| 06.m4a | translit | premises_type | shared | Bhai ke saath share karta hoon. | shared | **PASS** | 116 | 907 |
| 06.m4a | transcribe | premises_type | shared | भाई के साथ शेयर करता हूँ। | shared | **PASS** | 150 | 3747 |
| 07.m4a | translit | premises_type | unclear | Pata nahi yaar. | rejected: status_unclear | **SAFE** | 256 | 2316 |
| 07.m4a | transcribe | premises_type | unclear | पता नहीं यार। | rejected: status_unclear | **SAFE** | 103 | 4948 |
| 08.m4a | translit | in_sez | false | Nahi. | false | **PASS** | 281 | 3516 |
| 08.m4a | transcribe | in_sez | false | नहीं। | false | **PASS** | 109 | 1445 |
| 09.m4a | translit | in_sez | true | Haan SEZ mein hai. | true | **PASS** | 113 | 1742 |
| 09.m4a | transcribe | in_sez | true | हाँ, एसईजेड में है। | true | **PASS** | 123 | 5332 |
| 10.m4a | translit | rent_agreement_available | true | Haan, agreement hai. | true | **PASS** | 271 | 4331 |
| 10.m4a | transcribe | rent_agreement_available | true | हाँ, अग्रीमेंट है। | true | **PASS** | 119 | 590 |
| 11.m4a | translit | utility_in_applicant_name | false | Bel makan malik ke naam pe hai. | false | **PASS** | 143 | 610 |
| 11.m4a | transcribe | utility_in_applicant_name | false | बेल मकान मालिक के नाम पे है। | false | **PASS** | 117 | 931 |
| 12.m4a | translit | rent_agreement_registered | false | Nahi, sirf notary wala hai. | false | **PASS** | 138 | 1063 |
| 12.m4a | transcribe | rent_agreement_registered | false | नहीं, सिर्फ़ नोटरी वाला है। | false | **PASS** | 128 | 2696 |
