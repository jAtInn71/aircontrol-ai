import pytest

from app.sentences import make_sentence


@pytest.mark.parametrize(
    "words,expected",
    [
        (["i", "hungry"], "I am hungry."),
        (["me", "want", "water"], "I want water."),
        (["i", "want", "eat"], "I want to eat."),
        (["i", "need", "help", "please"], "I need help, please."),
        (["hello", "my", "name", "Asha"], "Hello, my name is Asha."),
        (["you", "name", "what"], "What is your name?"),
        (["how", "you"], "How are you?"),
        (["toilet", "where"], "Where is the toilet?"),
        (["i", "go", "school"], "I go to the school."),
        (["i", "not", "understand"], "I do not understand."),
        (["i", "not", "happy"], "I am not happy."),
        (["you", "want", "what"], "What do you want?"),
        (["thank you"], "Thank you."),
        (["good morning", "doctor"], "Good morning, doctor."),
        ([], ""),
    ],
)
def test_sentences(words, expected):
    assert make_sentence(words) == expected
