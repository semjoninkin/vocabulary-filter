# Sources

## Theory

- `nussbaum-1995`: Martha C. Nussbaum, "Objectification", *Philosophy & Public Affairs* 24(4), 1995. Seven notions: instrumentality, denial of autonomy, inertness, fungibility, violability, ownership, denial of subjectivity.
- `kant-1785`: Immanuel Kant, *Groundwork of the Metaphysics of Morals*, 1785. Formula of humanity: never treat persons merely as a means.
- `buber-1923`: Martin Buber, *I and Thou*, 1923. The I–It relation versus the I–Thou relation.

## Lexicons

- `general-inquirer`: [Harvard General Inquirer](https://inquirer.sites.fas.harvard.edu/). Categories include *Means*, *Power*, *Hostile*.
- `nrc-vad`: [NRC Valence, Arousal, and Dominance Lexicon](https://saifmohammad.com/WebPages/nrc-vad.html), National Research Council Canada. Dominance scores. Free for non-commercial research and educational purposes only under the NRC terms; downloaded at CI runtime and not redistributed here.
- `mfd`: [Moral Foundations Dictionary](https://moralfoundations.org/other-materials/). Words tagged by moral foundations such as harm and authority.
- `wordnet`: [WordNet](https://wordnet.princeton.edu/), Princeton University. Expands seed words through synonyms and related words.

## Style guides and linters

- `google-style`: [Google developer documentation style guide, word list](https://developers.google.com/style/word-list).
- `microsoft-style`: [Microsoft Writing Style Guide](https://learn.microsoft.com/en-us/style-guide/welcome/).
- `vale`: [Vale](https://vale.sh/), prose linter with external style packages.
- `alex`: [alex](https://alexjs.com/), list of insensitive or problematic wording.
- `proselint`: [proselint](https://github.com/amperser/proselint), rules collected from editorial style guides.
- `computer-experiment`: [Computer experiment](https://en.wikipedia.org/wiki/Computer_experiment). Shows that "numerical experiment" is an established term.

## Toxicity classifiers

- `detoxify`: [Detoxify](https://github.com/unitaryai/detoxify), Python package by Unitary. License: Apache 2.0. Models built on BERT and RoBERTa, trained on comments from the Jigsaw toxic-comment classification challenges. Scores text for toxicity, insults, threats and related categories. Text only.

## Statistics and corpora

- `benjamini-hochberg-1995`: Yoav Benjamini and Yosef Hochberg, "Controlling the False Discovery Rate: A Practical and Powerful Approach to Multiple Testing", *Journal of the Royal Statistical Society: Series B* 57(1), 1995.
- `arxiv`: [arXiv](https://arxiv.org/), source of scientific abstracts for the neutral corpus.
- `huggingface`: [Hugging Face](https://huggingface.co/), host of open-weight models.

## Text preparation

- `nltk`: [NLTK (Natural Language Toolkit)](https://www.nltk.org/), Python library for natural language processing; Steven Bird, Ewan Klein and Edward Loper, *Natural Language Processing with Python*, O'Reilly, 2009. License: Apache 2.0. Role: preparation stage before the contextual embedding method, working on text only:
  - tokenization: splitting the prose into sentences and words;
  - lemmatization: reducing inflected forms to a base form (WordNet lemmatizer), so that each word is counted once;
  - [WordNet](https://wordnet.princeton.edu/) access: synonyms and related words for expanding the candidate list (see `wordnet`);
  - VADER: rule-based sentiment analyzer for tonality (C. J. Hutto and Eric Gilbert, "VADER: A Parsimonious Rule-based Model for Sentiment Analysis of Social Media Text", ICWSM 2014).
- NLTK computes no contextual vectors; it prepares the word list for the models below.

## Models for contextual vectors

- `bert`: Jacob Devlin, Ming-Wei Chang, Kenton Lee and Kristina Toutanova, "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding", NAACL 2019, [arXiv:1810.04805](https://arxiv.org/abs/1810.04805). Open weights, for example [bert-base-uncased](https://huggingface.co/google-bert/bert-base-uncased) (Apache 2.0).
- `roberta`: Yinhan Liu, Myle Ott, Naman Goyal and co-authors, "RoBERTa: A Robustly Optimized BERT Pretraining Approach", 2019, [arXiv:1907.11692](https://arxiv.org/abs/1907.11692). Open weights, for example [roberta-base](https://huggingface.co/FacebookAI/roberta-base) (MIT).
- Both are candidates for the contextual embedding method (see Stages in the README); the final choice of two or three models is still open.

## Syntactic parsing

- `spacy`: [spaCy](https://spacy.io/), Python library for natural language processing by [Explosion](https://explosion.ai/), Berlin. License: MIT. Role: syntactic parsing that complements NLTK. Dependency parsing separates the senses of a word by its grammatical context, for example *force* as a physical force from *force the user* as coercion; this is what the `keep` field in [words.yaml](words.yaml) depends on.
- spaCy itself computes no contextual vectors. Through the [spacy-transformers](https://github.com/explosion/spacy-transformers) extension, BERT or RoBERTa can be plugged into a spaCy pipeline.
