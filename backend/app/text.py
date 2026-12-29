"""Text cleaning and language detection. The same normalization is used for documents AND questions."""
import re
import unicodedata

# harakat (short vowels), tatweel (stretching) and Quranic marks: they change bytes, not meaning
ARABIC_NOISE = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
ARABIC_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})

FRENCH = {"le", "la", "les", "des", "est", "une", "et", "dans", "pour", "que", "qui", "quel", "quelle",
          "du", "au", "sur", "avec", "sont", "combien", "quand", "comment"}
ENGLISH = {"the", "is", "are", "of", "and", "to", "in", "for", "what", "which", "how", "when", "with",
           "on", "this", "that", "be", "does", "many"}


def clean(text: str) -> str:
    """Safe to display: NFKC turns PDF "presentation form" letters back into normal letters."""
    text = unicodedata.normalize("NFKC", text).replace("\x00", "").replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def search_form(text: str) -> str:
    """Only for searching: removes Arabic spelling variations."""
    return ARABIC_NOISE.sub("", clean(text)).translate(ARABIC_LETTERS)


def detect_language(text: str) -> str:
    """Returns "ar", "fr" or "en". Enough for three languages; not a general detector."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum("\u0600" <= c <= "\u06ff" for c in letters) / len(letters) > 0.4:
        return "ar"
    words = re.findall(r"[a-zàâçéèêëîïôûùüœ]+", text.lower())
    french = sum(w in FRENCH for w in words) + len(re.findall(r"[éèàçùêâ]", text.lower())) // 3
    return "fr" if french > sum(w in ENGLISH for w in words) else "en"