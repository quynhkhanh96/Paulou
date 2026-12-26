# Contributing to Paulou

Thank you for your interest. Paulou is a personal project built alongside a PhD, so replies may take a while. You do not need to write code to help: a clear report of a wrong result is just as useful.

## Report a wrong result

Paulou's rules have been checked on a small number of sentences, so real examples matter.

The quickest way is in [the app](https://khanhdtq-paulou.hf.space/): **"I don't agree"** in a word's card sends your recording privately, and **"Report a mistake"** under the sentence covers the splitting, the pronunciation and the audio.

To say more, or to discuss it, [open an issue](https://github.com/quynhkhanh96/paulou/issues) with:

- the exact sentence you typed;
- what Paulou showed (a screenshot is ideal);
- what you expected, or what you really said;
- your browser and device, if the problem is with the microphone or the sound.

Useful examples: a sentence split in an odd place, a missing or wrong liaison, a wrong phonetic transcription, a correct sound marked wrong, or a mistake that was not noticed.

Issues are public. Attach a recording only if it is your own voice and you are happy for anyone to hear it.

## Where help is most useful

- **Speech assessment:** recognizing what the learner really said, especially next to nasal vowels, and telling a small mistake from a large one.
- **Reference voice:** more natural French, faster on a CPU, with accurate word timings.
- **French phonetics:** liaison rules, optional *e*, splitting sentences into rhythm groups. Knowing French well counts as much as knowing Python.
- **Browsers:** Safari and Firefox are not tested yet.

The [roadmap](docs/roadmap.md) lists what is known to be missing.

## Before you write code

For a small fix, open a pull request directly. For a new feature, a new model or a change of behavior, open an issue first, so that you do not spend time on something that does not fit.

1. Install the project: [SETUP.md](SETUP.md).
2. See the whole pipeline run from the command line: [docs/pipeline_cli.md](docs/pipeline_cli.md).
3. Run the app: [docs/web_app.md](docs/web_app.md).

## How the code is organized

- `core/` and `stages/` hold the pipeline. They never import from `backend/` or `frontend/`.
- **Parts that depend on a model or an outside service** (parser, phonemes, voice, recognizer) follow an interface in `core/interfaces.py` and are registered by name, so that they can be swapped.
- **Everything else is a plain function:** liaison rules, alignment, feedback. Please do not add an abstraction layer around these.
- Functions called from another module have type hints.
- Code, comments and docstrings are in English.
- API keys come from environment variables, never from the code.
- Recordings sent to the app are scored in memory. Do not store or log them. The only exception is a report the learner chose to send (`backend/api/reports.py`), which is deleted after 6 months at most.

### Adding a voice or a recognizer

1. Write a class that matches the interface (`TTSProvider` or `FreePhoneRecognizer`) in its own file, under `stages/tts/` or `stages/speech_assessment/free_decode/`.
2. Register it with `@register(...)` and add it to `_STAGE_MODULES` in `pipeline.py`. For a recognizer, also import it in `free_decode/__init__.py`.
3. Compare it with the current one, and include the numbers. For recognizers:
   ```bash
   python -m experiments.runners.compare_free_decoder --recognizers wav2vec2_cnam <your_key>
   ```
4. Leave the default in `core/config.py` unchanged. Switching it is a separate decision, based on the results.

Say which license the model has, and pin its version.

## Tests

From the `paulou/` folder:

```bash
pytest tests/unit tests/api            # fast, run before every pull request
pytest tests/model                     # if you touched the French text analysis
cd frontend && npm test                # if you touched the frontend
```

- A fix comes with a test that fails without it.
- Do not test the exact output of a model or an online service. Test what must always hold, for example that no word of the sentence is lost.
- A change to the liaison, chunking or phoneme rules can fix one sentence and break another. List the sentences you tried, with the result before and after.

## Pull requests

- One subject per pull request.
- Start commit messages with the part you touched, for example `liaison: add an exception for "onze"`.
- Explain why, not only what: which alternatives you considered and what the change makes worse.
- For a change to the interface, add a screenshot.

## License of contributions

Paulou is released under the [Functional Source License](LICENSE) (FSL-1.1-ALv2). By contributing, you agree that your contribution is released under the same license, and you confirm that you have the right to submit it.
