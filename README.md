# Paulou

[![Try it on Hugging Face Spaces](https://img.shields.io/badge/%F0%9F%A4%97_Spaces-try_it_live-da624a)](https://khanhdtq-paulou.hf.space/)
[![License: FSL-1.1-ALv2](https://img.shields.io/badge/license-FSL--1.1--ALv2-56628a)](LICENSE)
[![Python 3.11 or 3.12](https://img.shields.io/badge/python-3.11_%7C_3.12-56628a)](SETUP.md)
[![Contributions welcome](https://img.shields.io/badge/contributions-welcome-2c6650)](CONTRIBUTING.md)

![Paulou turns any French sentence into a pronunciation lesson](docs/assets/hero.jpg)

**Practice the pronunciation of any French sentence you type.** Paulou splits it into short rhythm groups, lets you listen and record yourself, and shows which sounds were right, close, replaced, missing or extra.

**[Try Paulou in your browser](https://khanhdtq-paulou.hf.space/)** — nothing to install, no account. Use Chrome and allow the microphone. If nobody has visited for a while, the app needs a moment to wake up.

## Why Paulou

Pronunciation exercises usually come with their own sentences. Paulou starts from yours: a presentation, a conversation you are preparing for, a sentence you got wrong last week.

It also takes **liaison** seriously. In *les enfants*, the silent *s* comes back as a /z/ that belongs to the next word: /lezɑ̃fɑ̃/. Paulou treats the linked words as one unit to listen to, record and check, instead of two separate words.

## How it works for a learner

1. **Type a French sentence.** Numbers and common abbreviations are written out for you ("J'ai 21 ans" becomes "J'ai vingt et un ans").
2. **Practice it piece by piece.** "Les enfants ont acheté des pommes." becomes *Les enfants* | *ont acheté des pommes*. Listen to each piece at normal or slow speed, or drill a single word or liaison.
3. **Record yourself.** You see what to fix first and what you did well. Open a word to see it sound by sound, and to compare the model voice with your own.
4. **Say the whole sentence** in one go.

A pronunciation guide covers each French sound, with examples to listen to.

Recordings are scored on the server and not stored. The exception is one you choose to send: next to a result you disagree with, a button sends that recording to the maker of Paulou, to find the mistake.

<!-- Demo video goes here:
## Demo
-->

## Run it locally

You need Docker. No API key, and nothing to download by hand.

```bash
git clone https://github.com/quynhkhanh96/paulou.git
cd paulou/paulou
docker compose up --build
```

Open <http://localhost:8080> (use `localhost`: browsers only allow the microphone there or over https). The first start downloads the French lexicon and the speech models; the page tells you when recording is ready.

To work on the code without Docker, see [SETUP.md](SETUP.md). Settings and the API are in [docs/web_app.md](docs/web_app.md). To run the pipeline from the command line, see [docs/pipeline_cli.md](docs/pipeline_cli.md).

## Under the hood

```
sentence
   │  text normalization, rule-based chunking          stages/parsing
   ▼
rhythm groups
   │  phonemes, liaison and elision rules              stages/chunk_analyzer
   ▼
units to practice ──► reference voice, cut per unit    stages/tts
   │
   │  your recording
   ▼
phoneme recognition ──► alignment with the expected    stages/speech_assessment
                        sounds ──► feedback
```

| Part | Built with |
|---|---|
| Chunking | Hand-written rules on spaCy part-of-speech tags; never cuts inside an obligatory liaison |
| Phonemes | Lexique 4.00, with eSpeak NG for words it does not have |
| Reference voice | Kokoro-82M, running locally |
| Speech assessment | A wav2vec2 French phoneme recognizer, then an alignment between the sounds expected and the sounds heard |
| App | FastAPI backend, React + TypeScript frontend |

Everything runs on CPU. The pipeline in [`paulou/`](paulou/) is plain Python and does not depend on the web app; the parser, the voice and the recognizer can each be swapped through a small registry.

**Why not a commercial scoring API?** Azure Pronunciation Assessment was evaluated first. It gives no control over the sequence of sounds being scored, which liaison needs, and less phoneme detail for French than for English.

Measurements: [does the recognizer hide learners' mistakes?](paulou/experiments/results/canonicalizer_bias/RESULTS.md) and [response times on 2 CPU cores](paulou/experiments/results/latency_http/RESULTS.md).

## Known limits

Paulou is an early version. Its rules were checked by hand on a small number of sentences, and its feedback has not been validated on real learners.

- **No score out of 100.** Paulou counts correct words and sounds; a meaningful score needs calibration on native speech first.
- **Some correct pronunciations are marked wrong:** a dropped optional *e* (*acheté* said "ach'té") shows as missing, and a liaison the rules did not expect shows as an extra sound.
- **Sounds next to nasal vowels** (*on, an, in*) are less reliable.
- **Rare words, names and borrowed words** may get the wrong expected pronunciation.
- **"Listen slowly"** can take a few seconds the first time on a long sentence.
- **Browsers:** tested in Chrome, on a laptop and a phone. Safari and Firefox are not tested yet.

What comes next is in the [roadmap](docs/roadmap.md).

## Contributing

Paulou is a personal project built alongside a PhD, so replies may be slow, but issues and pull requests are welcome. Reporting a sentence Paulou gets wrong already helps a lot, with the button in the app or in an issue. For code, help is most useful on the **reference voice** and the **speech assessment**. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Functional Source License](https://fsl.software/) (FSL-1.1-ALv2): free to use, modify and share for any purpose except a competing commercial product or service. Each version is also available under Apache 2.0 two years after its release. Full terms in [LICENSE](LICENSE).

## Acknowledgments

[Lexique](http://www.lexique.org/) · [eSpeak NG](https://github.com/espeak-ng/espeak-ng) · [spaCy](https://spacy.io/) · [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) · [wav2vec2-french-phonemizer](https://huggingface.co/Cnam-LMSSC/wav2vec2-french-phonemizer) by Cnam-LMSSC · [Piper](https://github.com/rhasspy/piper), used for test audio. The recognition-then-alignment approach was informed by [OpenPronounce](https://github.com/Halleck45/OpenPronounce) and [Echoic](https://github.com/xialeistudio/echoic).