# Cost and latency per case

One synthetic Ramesh case (hi): LLM gemini-3.5-flash-lite (thinking LOW), STT saaras:v4, TTS bulbul:v4-flash. Typed answers: "papa ka ghar hai, wahi dukaan hai", "nahi"; one voice answer; notice fixture 06.

Voice answer: eval/speech/audio/04.m4a (own recording, 4.2 s): speech-to-text as the upload route sends it, then the heard text through the answer route (the upload route takes WAV, WebM, OGG or MP3, not .m4a).

| Step | Calls | Tokens / seconds / characters | LLM $ | Cost Rs | Latency ms |
|---|---|---|---|---|---|
| start | 0 | - | - | 0.0000 | 0 |
| speak first question | 1 | 123 characters | - | 0.2460 | 1216 |
| typed answer 1 | 1 | 404 in / 41 out / 0 thinking tokens | 0.000224 | 0.0209 | 1156 |
| typed answer 2 | 1 | 273 in / 17 out / 0 thinking tokens | 0.000124 | 0.0116 | 2187 |
| speak result summary | 1 | 108 characters | - | 0.2160 | 1212 |
| voice answer (04.m4a, 4.2 s) | 2 | 405 in / 33 out / 0 thinking tokens; 4.2 s audio | 0.000204 | 0.0530 | 1045 |
| notice 06 | 1 | 905 in / 100 out / 0 thinking tokens | 0.000522 | 0.0488 | 4913 |
| **Total per case** | **7** | **1,987 in / 191 out / 0 thinking tokens; 4.2 s audio; 231 characters** | **0.001074** | **0.5963** | **11730** |

Total per case: Rs 0.5963 (USD_INR 93.49).
Cases per Rs 100: 168.
Latency per case (calls only, no pacing waits): 11,730 ms.

Prices:

- gemini-3.5-flash-lite: $0.30 per 1M input tokens (https://aistudio.google.com/docs/pricing, checked 29 Dec 2026)
- gemini-3.5-flash-lite: $2.50 per 1M output tokens (thinking included) (https://aistudio.google.com/docs/pricing, checked 29 Dec 2026)
- saaras:v4: Rs 0.49 per minute of audio (https://sarvam.ai/api-pricing, checked 29 Dec 2026)
- saaras:v4: Rs 0.49 per minute of real-time audio (https://sarvam.ai/api-pricing, checked 28 Dec 2026)
- bulbul:v4-flash: Rs 2.00 per 1,000 characters (https://sarvam.ai/api-pricing, checked 29 Dec 2026)

Thinking tokens are billed as output tokens. STT is assumed billed per second of audio.
Latency is the sum of each call's own time: pacing waits for the free tier are not in it.
