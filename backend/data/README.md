# data/

Put your own PDFs here (user guides, FAQs, policy pages) and index them with:

```bash
python -m scripts.ingest_pdf data/your-file.pdf --title "Display title"
```

PDFs are git-ignored on purpose: only index documents you are allowed to use.
The demo shipped with a medical encyclopedia, which does not belong in a HelloQ support bot.
