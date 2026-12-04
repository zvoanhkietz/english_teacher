"""The notebook's flash cards print IPA the way a learner's dictionary does."""

from tutor.api.schemas import NotebookOut
from tutor.learner.ipa import dictionary_ipa, ipa_of
from tutor.learner.models import NotebookWord
from tutor.learner.notebook import Notebook


def test_misaki_letters_become_plain_ipa_and_stress_starts_the_syllable():
    assert dictionary_ipa("pɹˈIsᵻz") == "ˈpraɪsɪz"
    assert dictionary_ipa("tɛknˈɑləʤi") == "tɛkˈnɑlədʒi"
    assert dictionary_ipa("məstˈAk") == "məˈsteɪk"
    assert dictionary_ipa("kˈɛʧ ðə tɹˈAn") == "ˈkɛtʃ ðə ˈtreɪn"
    assert dictionary_ipa("wˈɔTəɹ") == "ˈwɔtər"


def test_an_unknown_word_gives_no_ipa_rather_than_a_guess():
    assert dictionary_ipa("ɡˈOld ❓") == ""
    assert dictionary_ipa("  ") == ""


def test_real_phrases_read_like_a_dictionary():
    assert ipa_of("gold prices") == "ˈɡoʊld ˈpraɪsɪz"
    assert ipa_of("flight attendant") == "ˈflaɪt əˈtɛndənt"
    assert ipa_of("") == ""


def test_the_notebook_words_carry_their_ipa():
    book = Notebook(mistakes=(), words=(NotebookWord("safe", "an toàn", 2),))
    out = NotebookOut.of(book, ipa=lambda en: f"/{en}/")
    assert out.words == ({"en": "safe", "vi": "an toàn", "count": 2, "ipa": "/safe/"},)
    assert NotebookOut.of(book).words[0]["ipa"] == ""
