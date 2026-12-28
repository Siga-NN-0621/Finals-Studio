# Finals Studio

[中文说明](README.md)　·　[Agent guide](AGENTS.md)　·　[Data format](docs/FORMAT.md)　·　[License](LICENSE)

A local study toolkit for turning course materials into two editable Word handbooks, animated chapter lessons, a second music-ready edition and an offline study room. The interface and the example course are in Chinese.

![Fourteen waiting passengers, ten seats and four people left on the pier](example/boarding.gif)

## Try the offline reader

Download the repository, open **[example/Start.html](example/Start.html)** locally and press play. Search a topic, switch editions or mark a question for another attempt. The fictional course has three chapters, nine concepts and six written exercises. It needs no account, network connection or package installation.

## Ask your agent

> Clone https://github.com/Siga-NN-0621/Finals-Studio and follow AGENTS.md and skills/finals-studio/SKILL.md. Use the files in my course folder as evidence. Reconstruct the instructor's chapter order, check this term's exam instructions and write the course data. Deliver a study handbook, an outline with practice and linked answers, an explanatory and an ambient animation per chapter, the MP4 exports, and an offline study room. Keep my files private. If the exam format is unknown, use topic recall without predicting question types. Verify the results.

The agent handles editorial judgment. Local Python tools extract the source ledger, validate references and allowed question formats, and render the files. They do not call an LLM. Keep private files outside the checkout and review your agent's own data handling policy.

## Reproduce the example

Use Python 3.10+ in a fresh environment. Install Chinese fonts if needed.

```bash
python -m pip install -r requirements.txt
python -m studio check example --source example/inputs
python -m studio build example --out ../demo
python -m studio verify ../demo
python -m unittest discover -s tests -v
```

For video, install `media.txt`. Use an installed Chrome, Edge or Chromium, or run `python -m playwright install chromium`. Add `--video` to build in a new directory. Use `verify DIRECTORY --deep` for full video decoding and offline player checks.

`ingest` reads PPTX slides and notes, PDF pages, DOCX text and tables, Markdown, plain text and optional local OCR. It produces a draft for the agent to complete. `books` can produce only the two handbooks. `shelf` merges one or more courses into a single HTML file. `pack` creates a small ZIP with the two books and the portable reader by default.

No music or voice assets are distributed. To add your own authorized soundtrack use `--music`. Provide recordings named by point ID with `--voice-dir` for the explanatory edition only. The ambient edition has no narration. The final reader may include audio and course text, so check it before sharing.

## License

Source available under [MIT + NO CLAUDE (MITNC-1.0)](LICENSE). See the full text for the scope, exclusions and redistribution terms. Third-party components and user media retain their own terms.
