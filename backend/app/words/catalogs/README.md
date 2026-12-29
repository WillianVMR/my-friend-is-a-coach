# Catalogs

What the application says, in English, Portuguese and Spanish side by side. The server
works in English inside; as a sentence leaves, it is found here by its English and
worded in the language the request asks for. One that is not here leaves in English.

A catalog is a `.yaml` file, a list of entries, each with exactly three keys:

```yaml
- en: "A made-up sentence about {sport}"
  pt: "Uma frase inventada sobre {sport}"
  es: "Una frase inventada sobre {sport}"
```

A `{name}`, in lower-case letters and underscores, stands for a value, and must be in
all three. A value that is an entry's `en` is worded too. So is one that is wholly a list
of them joined by "; ", such as the rules in the way of a week: each is worded and they are
joined again. If any part of the list is not an entry, the whole value stays as it came.

A sentence is one entry, written as the code writes it: with its last full stop when it
has one there. The same sentence sent without that stop is found too, and worded without
it. Two entries that differ only by that stop are refused.

A text that ends in line breaks, as one folded in a YAML file does, is found without them,
and its wording keeps them. An entry itself may not end in one.

The application reads every catalog when it starts, and one that fails stops
the start with a message naming the file and the entry (`app/words/catalog.py` has the
rules). After a change, run `python -m app.words.export` from `backend/`: the frontend's
mock reads the same words.
