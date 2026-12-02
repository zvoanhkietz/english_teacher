"""The sentence Emma asked for, from the ways she really asks (lesson journals, 2026-12)."""

import pytest

from tutor.learner.practice import asked_sentence, asks_again, times_said


@pytest.mark.parametrize(
    ("said", "sentence"),
    [
        ('Just one more tiny thing — say it like this: "You\'re cute."', "You're cute."),
        ("Close! Try this: it's a cat. Can you say it one more time for me?", "it's a cat."),
        (
            'Ah, you had dinner already! Say it like this: "Today I worked and then I had dinner."'
            "  What did you eat for dinner?",
            "Today I worked and then I had dinner.",
        ),
        (
            'No worries. Just try saying: "The hardest part is communication."',
            "The hardest part is communication.",
        ),
        ('Helen, can you say "My name is Helen" for me?', "My name is Helen"),
        (
            'Just a quick fix: next time say "I turned the light on," because it already happened.',
            "I turned the light on",
        ),
        (
            "Good start! Now try the whole sentence: I deployed them on AWS.",
            "I deployed them on AWS.",
        ),
        ("Great! Now say: I like tea. Ready?", "I like tea."),
        ('Let\'s try in English, Helen! Can you say "fish"?', "fish"),
    ],
)
def test_the_sentence_she_asked_for_is_found(said, sentence):
    assert asked_sentence(said) == sentence


@pytest.mark.parametrize(
    "said",
    [
        "Sorry, that one's a bit unclear to me too. Could you say it again, a little slower?",
        "Hey Keith, welcome back! How's it going today?",
        "I think I missed it, can you show me again?",
        "Can you hear me clearly right now? Just say yes or no.",
        "Oh wow, that sounds really stressful! What happened next?",
    ],
)
def test_a_question_or_a_comment_names_no_sentence(said):
    assert asked_sentence(said) == ""


def test_the_last_sentence_of_the_turn_wins_and_a_story_is_not_a_sentence():
    two = 'Say it like this: "I like tea." Great. Now try this: I like green tea.'
    assert asked_sentence(two) == "I like green tea."
    long = "Try this: " + " ".join(["word"] * 30) + "."
    assert asked_sentence(long) == ""


def test_one_more_time_keeps_the_sentence():
    assert asks_again("Great job, that was perfect! One more time for me.")
    assert asks_again("Can you say that for me two or three times?")
    assert not asks_again("Perfect! So what did you do on the weekend?")


def test_a_sentence_said_several_times_in_one_go():
    model = "I turned the light on."
    assert times_said(model, "I turned the light on") == 1
    assert (
        times_said(model, "I turned the light on. I turned the light on. I turn the light on") == 3
    )
    assert times_said(model, "Turdy tree, is it right?") == 1  # other words: once
    assert times_said("fish", "fish fish fish fish fish") == 3
    assert times_said("", "anything") == 1


# ---------- what the practice showed, and what it does to the grade ----------
def test_tries_are_grouped_by_sentence_and_the_last_try_counts():
    from tutor.learner.models import PronAttempt
    from tutor.learner.practice import mean_percent, practised, weak_sounds

    attempts = (
        PronAttempt("I think so.", 62, ("θ→t",)),
        PronAttempt("I turned the light on.", 90),
        PronAttempt("i think so", 88),  # the same sentence, said again after the tip
        PronAttempt("My friend went home.", 70, ("t→∅", "d→∅")),
    )
    said = practised(attempts)
    assert [(p.text, p.tries, p.first, p.last) for p in said] == [
        ("I think so.", 2, 62, 88),
        ("I turned the light on.", 1, 90, 90),
        ("My friend went home.", 1, 70, 70),
    ]
    assert said[0].weak == () and said[2].weak == ("t→∅", "d→∅")  # fixed sounds are gone
    assert mean_percent(said) == (88 + 90 + 70) / 3
    assert mean_percent(said, first=True) == (62 + 90 + 70) / 3
    assert weak_sounds(said) == ("t→∅", "d→∅")
    assert practised(()) == () and mean_percent(()) is None


def test_fixing_a_sound_after_the_correction_raises_the_lesson_score():
    from tutor.learner.metrics import compute_metrics
    from tutor.learner.models import PronAttempt, Turn
    from tutor.learner.scoring import score_lesson

    turns = tuple(
        Turn("L", i, "learner", "I went to the market with my friend", seconds=25.0)
        for i in range(1, 9)
    )
    once = (PronAttempt("I think so.", 62, ("θ→t",)),)
    fixed = (*once, PronAttempt("I think so.", 90))
    none = compute_metrics(turns, (), 300.0)
    assert none.pron_percent is None and "pronunciation" not in score_lesson(none, None).parts
    before = compute_metrics(turns, (), 300.0, pron=once)
    after = compute_metrics(turns, (), 300.0, pron=fixed)
    assert (before.pron_sentences, before.pron_tries, before.pron_percent) == (1, 1, 62.0)
    assert (after.pron_tries, after.pron_first_percent, after.pron_percent) == (2, 62.0, 90.0)
    low, high = score_lesson(before, None), score_lesson(after, None)
    assert low.parts["pronunciation"] < 60 < high.parts["pronunciation"]
    assert high.speaking > low.speaking


def test_the_grader_is_given_the_measured_practice():
    from tutor.learner.evaluator import EvalInput, build_eval_prompt
    from tutor.learner.metrics import LessonMetrics
    from tutor.learner.practice import Practised

    said = (Practised("I think so.", 2, 62, 88), Practised("He went home.", 1, 70, 70, ("t→∅",)))
    prompt = build_eval_prompt(
        EvalInput("Kiet", "adult", "A2", (), (), LessonMetrics(learner_turns=4), practised=said)
    )
    assert "pronunciation practice (share of sounds right, measured by the app)" in prompt
    assert '- "I think so.": 62% at first, 88% at the last try (2 tries)' in prompt
    assert '- "He went home.": 70% at first, 70% at the last try (1 try); still off: t→∅' in prompt
    plain = build_eval_prompt(EvalInput("Kiet", "adult", "A2", (), (), LessonMetrics()))
    assert "pronunciation practice" not in plain
