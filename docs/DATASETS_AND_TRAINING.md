# Datasets, training and evaluation (Phase 3)

## 1. Get a labelled dataset

Put dataset files in `data/` (this folder is git-ignored; datasets have their own licences).

| Dataset | Language | Labels | Where |
|---|---|---|---|
| **HASOC** (2019–2021 shared tasks) | Hindi, English, Marathi | HOF (hate/offensive) vs NOT | HASOC website (hasocfire.github.io); access needs a short request form |
| **MACD** (ShareChat) | Hindi and other Indic languages | abusive vs not | Published by ShareChat with its paper; check its licence |
| **IFND / HinFakeNews** | English / Hindi | fake vs real news | For the misinformation side (later work) |

Read each dataset's licence and cite its paper in your report.

## 2. Train

Check the column names in the file first (open it in VS Code). For a HASOC Hindi TSV with columns `text` and `task_1`:

```powershell
python -m scripts.train_classifier --data data/hasoc_hindi_train.tsv --text-col text --label-col task_1 --positive HOF
```

If a column name is wrong, the script prints the real column names.

The script prints precision, recall, F1 and the confusion matrix on a held-out 20 %,
the strongest abusive terms it learned (good candidates for `config/lexicons.json`,
after you review them), and saves `models/abuse_model.joblib` + `models/abuse_model_metrics.json`.

From then on, `/analyze` and `scripts.analyze_case` use the model automatically
(`model_version` shows `lexicon-v1+factcheck+tfidf-lr`).

## 3. Evaluate (results table for the report)

Use the dataset's separate **test** file, never the training file:

```powershell
python -m scripts.evaluate --data data/hasoc_hindi_test.tsv --text-col text --label-col task_1 --positive HOF
```

Output (fill with your real numbers):

| Method | Precision | Recall | F1 | Accuracy |
|---|---|---|---|---|
| Lexicon baseline | … | … | … | … |
| ML (tfidf-lr) | … | … | … | … |
| Lexicon OR ML (DRISHTI combined) | … | … | … | … |

Typical pattern to discuss: the lexicon has high precision but low recall (it only knows listed
words); ML has better recall; the combination catches the most while the analyst review step
removes false positives.

## 4. Improve further (optional, for extra marks)

- Fine-tune a transformer (MuRIL or IndicBERT) on the same data in Google Colab (free GPU) and add its row to the table.
- Tune `FC_STRONG` / `FC_WEAK` in `app/analysis/scoring.py` on a set of posts you labelled yourself.
- Report how many flags analysts confirmed vs dismissed on real cases (precision in practice).

## Security note

`joblib` model files can execute code when loaded. Only load models you trained yourself.
