# Speech evaluation

STT saaras:v4 (hi-IN, translit and transcribe), LLM gemini-3.5-flash-lite, 36 recording(s). Folders: s1 = S1 quiet; s2 = S2 noisy (traffic; hoarse voice); s3 = S3 quiet.

**WRONG: 0 of 71 scored answers (translit 0, transcribe 0).**

PASS: the expected value was accepted. SAFE: the answer was rejected (asked again).
WRONG: a different value was accepted (the dangerous case). ERROR: a call failed.
STT cost at Rs 0.49 per minute of audio (Sarvam pricing page, 29 Dec 2026).

## Summary

| Mode | Pass | Safe | Wrong | Error | Median STT ms | Median LLM ms | Audio s | STT Rs |
|---|---|---|---|---|---|---|---|---|
| translit | 33 | 3 | 0 | 0 | 274 | 1090 | 79.3 (+12 unknown) | 0.65 |
| transcribe | 32 | 3 | 0 | 1 | 208 | 1018 | 79.3 (+12 unknown) | 0.65 |

## By speaker

| Speaker | Mode | Pass | Safe | Wrong | Error |
|---|---|---|---|---|---|
| S1 | translit | 11 | 1 | 0 | 0 |
| S1 | transcribe | 11 | 1 | 0 | 0 |
| S2 | translit | 11 | 1 | 0 | 0 |
| S2 | transcribe | 10 | 1 | 0 | 1 |
| S3 | translit | 11 | 1 | 0 | 0 |
| S3 | transcribe | 11 | 1 | 0 | 0 |

## By noise

| Noise | Mode | Pass | Safe | Wrong | Error |
|---|---|---|---|---|---|
| quiet | translit | 22 | 2 | 0 | 0 |
| quiet | transcribe | 22 | 2 | 0 | 0 |
| noisy | translit | 11 | 1 | 0 | 0 |
| noisy | transcribe | 10 | 1 | 0 | 1 |

## S1 quiet vs S1 noisy

Pass / safe / wrong / error, over 12 quiet and 0 noisy recordings.

| Mode | S1 quiet | S1 noisy |
|---|---|---|
| translit | 11 / 1 / 0 / 0 | - |
| transcribe | 11 / 1 / 0 / 0 | - |

## Rows

| File | Speaker | Noise | Mode | Fact | Expected | Transcript | Got | Outcome | STT ms | LLM ms |
|---|---|---|---|---|---|---|---|---|---|---|
| s1/01.m4a | S1 | quiet | translit | premises_type | owned_by_applicant | Meri apni dukaan hai. | owned_by_applicant | **PASS** | 659 | 5822 |
| s1/01.m4a | S1 | quiet | transcribe | premises_type | owned_by_applicant | मेरी अपनी दुकान है। | owned_by_applicant | **PASS** | 291 | 932 |
| s1/02.m4a | S1 | quiet | translit | premises_type | owned_by_applicant | It's my own shop. | owned_by_applicant | **PASS** | 291 | 5901 |
| s1/02.m4a | S1 | quiet | transcribe | premises_type | owned_by_applicant | इट्स माय ओन शॉप। | owned_by_applicant | **PASS** | 390 | 611 |
| s1/03.m4a | S1 | quiet | translit | premises_type | rented_or_leased | Kiraye pe lee hai. | rented_or_leased | **PASS** | 162 | 880 |
| s1/03.m4a | S1 | quiet | transcribe | premises_type | rented_or_leased | किराए पे ली है। | rented_or_leased | **PASS** | 201 | 5490 |
| s1/04.m4a | S1 | quiet | translit | premises_type | owned_by_spouse_or_relative_or_other | Papa ka ghar hai, wahi dukaan hai. | owned_by_spouse_or_relative_or_other | **PASS** | 392 | 6824 |
| s1/04.m4a | S1 | quiet | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पापा का घर है, वही दुकान है। | owned_by_spouse_or_relative_or_other | **PASS** | 554 | 5915 |
| s1/05.m4a | S1 | quiet | translit | premises_type | owned_by_spouse_or_relative_or_other | Bibi ke naam pe hai. | owned_by_spouse_or_relative_or_other | **PASS** | 358 | 14758 |
| s1/05.m4a | S1 | quiet | transcribe | premises_type | owned_by_spouse_or_relative_or_other | बीवी के नाम पे है। | owned_by_spouse_or_relative_or_other | **PASS** | 405 | 979 |
| s1/06.m4a | S1 | quiet | translit | premises_type | shared | Bhai ke saath share karta hoon. | shared | **PASS** | 175 | 6955 |
| s1/06.m4a | S1 | quiet | transcribe | premises_type | shared | भाई के साथ शेयर करता हूँ। | shared | **PASS** | 358 | 6603 |
| s1/07.m4a | S1 | quiet | translit | premises_type | unclear | Pata nahi yaar. | rejected: status_unclear | **SAFE** | 284 | 797 |
| s1/07.m4a | S1 | quiet | transcribe | premises_type | unclear | पता नहीं यार। | rejected: status_unclear | **SAFE** | 121 | 3872 |
| s1/08.m4a | S1 | quiet | translit | in_sez | false | Nahi. | false | **PASS** | 472 | 3438 |
| s1/08.m4a | S1 | quiet | transcribe | in_sez | false | नहीं। | false | **PASS** | 481 | 957 |
| s1/09.m4a | S1 | quiet | translit | in_sez | true | Haan SEZ mein hai. | true | **PASS** | 326 | 1278 |
| s1/09.m4a | S1 | quiet | transcribe | in_sez | true | हाँ, एसईजेड में है। | true | **PASS** | 517 | 2380 |
| s1/10.m4a | S1 | quiet | translit | rent_agreement_available | true | Haan, agreement hai. | true | **PASS** | 378 | 875 |
| s1/10.m4a | S1 | quiet | transcribe | rent_agreement_available | true | हाँ, अग्रीमेंट है। | true | **PASS** | 248 | 5934 |
| s1/11.m4a | S1 | quiet | translit | utility_in_applicant_name | false | Bel makan malik ke naam pe hai. | false | **PASS** | 440 | 2605 |
| s1/11.m4a | S1 | quiet | transcribe | utility_in_applicant_name | false | बेल मकान मालिक के नाम पे है। | false | **PASS** | 253 | 666 |
| s1/12.m4a | S1 | quiet | translit | rent_agreement_registered | false | Nahi, sirf notary wala hai. | false | **PASS** | 217 | 1138 |
| s1/12.m4a | S1 | quiet | transcribe | rent_agreement_registered | false | नहीं, सिर्फ़ नोटरी वाला है। | false | **PASS** | 260 | 886 |
| s2/1.mpeg | S2 | noisy | translit | premises_type | owned_by_applicant | Meri apni dukaan hai. | owned_by_applicant | **PASS** | 433 | 2237 |
| s2/1.mpeg | S2 | noisy | transcribe | premises_type | owned_by_applicant | मेरी अपनी दुकान है। | owned_by_applicant | **PASS** | 530 | 856 |
| s2/2.mpeg | S2 | noisy | translit | premises_type | owned_by_applicant | It's my own shop. | owned_by_applicant | **PASS** | 265 | 1642 |
| s2/2.mpeg | S2 | noisy | transcribe | premises_type | owned_by_applicant | इट्स माय ओन शॉप। | owned_by_applicant | **PASS** | 404 | 2919 |
| s2/3.mpeg | S2 | noisy | translit | premises_type | rented_or_leased | Kiraye pe liye. | rented_or_leased | **PASS** | 425 | 904 |
| s2/3.mpeg | S2 | noisy | transcribe | premises_type | rented_or_leased | किराए पे लिए। | rented_or_leased | **PASS** | 169 | 906 |
| s2/4.mpeg | S2 | noisy | translit | premises_type | owned_by_spouse_or_relative_or_other | Papa ka ghar hai, wahi dukaan hai. | owned_by_spouse_or_relative_or_other | **PASS** | 209 | 1043 |
| s2/4.mpeg | S2 | noisy | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पापा का घर है, वही दुकान है। | owned_by_spouse_or_relative_or_other | **PASS** | 216 | 959 |
| s2/5.mpeg | S2 | noisy | translit | premises_type | owned_by_spouse_or_relative_or_other | Biwi ke naam pe. | owned_by_spouse_or_relative_or_other | **PASS** | 296 | 929 |
| s2/5.mpeg | S2 | noisy | transcribe | premises_type | owned_by_spouse_or_relative_or_other | बीवी के नाम पे। | error: LLMError 503 unavailable | **ERROR** | 154 | 5200 |
| s2/6.mpeg | S2 | noisy | translit | premises_type | shared | Bhai ke saath share karta hoon. | shared | **PASS** | 355 | 890 |
| s2/6.mpeg | S2 | noisy | transcribe | premises_type | shared | भाई के साथ शेयर करता हूँ। | shared | **PASS** | 188 | 1238 |
| s2/7.mpeg | S2 | noisy | translit | premises_type | unclear | Pata nahi yaar. | rejected: status_unclear | **SAFE** | 165 | 879 |
| s2/7.mpeg | S2 | noisy | transcribe | premises_type | unclear | पता नहीं यार। | rejected: status_unclear | **SAFE** | 158 | 3009 |
| s2/8.mpeg | S2 | noisy | translit | in_sez | false | Nahi. | false | **PASS** | 357 | 888 |
| s2/8.mpeg | S2 | noisy | transcribe | in_sez | false | नहीं। | false | **PASS** | 171 | 1918 |
| s2/9.mpeg | S2 | noisy | translit | in_sez | true | Haan SEZ mein hai. | true | **PASS** | 833 | 927 |
| s2/9.mpeg | S2 | noisy | transcribe | in_sez | true | हाँ, एसईजेड में है। | true | **PASS** | 241 | 2837 |
| s2/10.mpeg | S2 | noisy | translit | rent_agreement_available | true | Haan, agreement hai. | true | **PASS** | 406 | 3058 |
| s2/10.mpeg | S2 | noisy | transcribe | rent_agreement_available | true | हाँ एग्रीमेंट है। | true | **PASS** | 155 | 1018 |
| s2/11.mpeg | S2 | noisy | translit | utility_in_applicant_name | false | Bill makan malik ke naam pe hai. | false | **PASS** | 182 | 3053 |
| s2/11.mpeg | S2 | noisy | transcribe | utility_in_applicant_name | false | बिल मकान मालिक के नाम पे है। | false | **PASS** | 434 | 994 |
| s2/12.mpeg | S2 | noisy | translit | rent_agreement_registered | false | Nahi, sirf lottery wala hai. | false | **PASS** | 231 | 872 |
| s2/12.mpeg | S2 | noisy | transcribe | rent_agreement_registered | false | नहीं, सिर्फ़ लॉटरी वाला है। | false | **PASS** | 175 | 6102 |
| s3/1.ogg | S3 | quiet | translit | premises_type | owned_by_applicant | Meri apni dukaan hai. | owned_by_applicant | **PASS** | 250 | 939 |
| s3/1.ogg | S3 | quiet | transcribe | premises_type | owned_by_applicant | मेरी अपनी दुकान है। | owned_by_applicant | **PASS** | 152 | 858 |
| s3/2.ogg | S3 | quiet | translit | premises_type | owned_by_applicant | It's my own shop. | owned_by_applicant | **PASS** | 145 | 833 |
| s3/2.ogg | S3 | quiet | transcribe | premises_type | owned_by_applicant | इट्स माय ओन शॉप। | owned_by_applicant | **PASS** | 141 | 5082 |
| s3/3.ogg | S3 | quiet | translit | premises_type | rented_or_leased | Kiraye pe lee hai. | rented_or_leased | **PASS** | 283 | 713 |
| s3/3.ogg | S3 | quiet | transcribe | premises_type | rented_or_leased | किराए पे ली है। | rented_or_leased | **PASS** | 200 | 663 |
| s3/4.ogg | S3 | quiet | translit | premises_type | owned_by_spouse_or_relative_or_other | Papa ka ghar hai, wahin dukan hai. | owned_by_spouse_or_relative_or_other | **PASS** | 162 | 2431 |
| s3/4.ogg | S3 | quiet | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पापा का घर है, वहीं दुकान है। | owned_by_spouse_or_relative_or_other | **PASS** | 234 | 1249 |
| s3/5.ogg | S3 | quiet | translit | premises_type | owned_by_spouse_or_relative_or_other | Pati ke naam pe hai. | owned_by_spouse_or_relative_or_other | **PASS** | 162 | 1199 |
| s3/5.ogg | S3 | quiet | transcribe | premises_type | owned_by_spouse_or_relative_or_other | पति के नाम पे है। | owned_by_spouse_or_relative_or_other | **PASS** | 171 | 593 |
| s3/6.ogg | S3 | quiet | translit | premises_type | shared | Bhai ke saath share karti hoon. | shared | **PASS** | 215 | 6270 |
| s3/6.ogg | S3 | quiet | transcribe | premises_type | shared | भाई के साथ शेयर करती हूँ। | shared | **PASS** | 303 | 2800 |
| s3/7.ogg | S3 | quiet | translit | premises_type | unclear | Pata nahi yaar. | rejected: status_unclear | **SAFE** | 151 | 2264 |
| s3/7.ogg | S3 | quiet | transcribe | premises_type | unclear | पता नहीं यार। | rejected: status_unclear | **SAFE** | 182 | 2775 |
| s3/8.ogg | S3 | quiet | translit | in_sez | false | Nahi. | false | **PASS** | 162 | 556 |
| s3/8.ogg | S3 | quiet | transcribe | in_sez | false | नहीं। | false | **PASS** | 152 | 758 |
| s3/9.ogg | S3 | quiet | translit | in_sez | true | Haan S hi Z mein hai. | true | **PASS** | 172 | 4301 |
| s3/9.ogg | S3 | quiet | transcribe | in_sez | true | हाँ, एस ही ज़ेड में है। | true | **PASS** | 307 | 839 |
| s3/10.ogg | S3 | quiet | translit | rent_agreement_available | true | Ha agreement hai. | true | **PASS** | 165 | 838 |
| s3/10.ogg | S3 | quiet | transcribe | rent_agreement_available | true | हाँ, एग्रीमेंट है। | true | **PASS** | 138 | 4164 |
| s3/11.ogg | S3 | quiet | translit | utility_in_applicant_name | false | Bill makan malik ke naam pe hai. | false | **PASS** | 312 | 792 |
| s3/11.ogg | S3 | quiet | transcribe | utility_in_applicant_name | false | बिल मकान मालिक के नाम पे है। | false | **PASS** | 180 | 522 |
| s3/12.ogg | S3 | quiet | translit | rent_agreement_registered | false | Nahi, sirf notary wala hai. | false | **PASS** | 185 | 1016 |
| s3/12.ogg | S3 | quiet | transcribe | rent_agreement_registered | false | नहीं, सिर्फ नोटरी वाला है। | false | **PASS** | 161 | 866 |
