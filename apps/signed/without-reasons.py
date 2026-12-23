"""Takes the reasons that Ubuntu's Poppler can't give out of the translations, as the tests want no unused ones."""
import json
import sys

REASONS = ('signing was cancelled', 'the certificate is no longer in the database', "the file couldn't be written", "the passphrase didn't work")
for path in sys.argv[1:]:
    with open(path, encoding='utf-8') as file:
        words = json.load(file)
    for reason in REASONS:
        words.pop(reason, None)
    with open(path, 'w', encoding='utf-8') as file:
        json.dump(words, file, ensure_ascii=False, indent=2)
