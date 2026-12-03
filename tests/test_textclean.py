from superflow.textclean import apply_dictionary, clean_text


def test_removes_fillers_and_fixes_spacing():
    assert clean_text("um so I think , uh, we should ship it .") == "So I think, we should ship it."


def test_keeps_words_that_contain_filler_letters():
    assert clean_text("The umbrella and the hummingbird.") == "The umbrella and the hummingbird."


def test_fillers_kept_when_disabled():
    assert clean_text("um okay then", remove_fillers=False) == "Um okay then"


def test_single_word_is_inline():
    assert clean_text("Yes.") == "yes"
    assert clean_text("GitHub.") == "GitHub"


def test_dictionary_whole_words_case_insensitive():
    words = [("super flow", "SuperFlow"), ("get hub", "GitHub")]
    assert apply_dictionary("Open super flow and push to Get Hub.", words) == "Open SuperFlow and push to GitHub."
    assert apply_dictionary("forget hubris", words) == "forget hubris"


def test_empty():
    assert clean_text("   ") == ""
    assert clean_text("um uh") == ""


def test_clock_times_but_not_prices():
    assert clean_text("Let's meet at 2.30 because I'm busy.") == "Let's meet at 2:30 because I'm busy."
    assert clean_text("My flight lands at 7.15, dinner at 8.") == "My flight lands at 7:15, dinner at 8."
    assert clean_text("The call is 9.45 pm tonight.") == "The call is 9:45 pm tonight."
    assert clean_text("It costs $2.30 and grew 3.75 percent.") == "It costs $2.30 and grew 3.75 percent."
    assert clean_text("Version 1.10 is out at 3.14.15 hours.") == "Version 1.10 is out at 3.14.15 hours."
